"""Bounded typed-adapter transport; fixed destinations and no request retries."""
import asyncio
import hashlib
import json
import math
import time
import httpx
from .errors import Retryable, Rejected, UncertainWrite

SELLER = {'NA': 'https://sellingpartnerapi-na.amazon.com', 'EU': 'https://sellingpartnerapi-eu.amazon.com', 'FE': 'https://sellingpartnerapi-fe.amazon.com'}
ADS = {'NA': 'https://advertising-api.amazon.com', 'EU': 'https://advertising-api-eu.amazon.com', 'FE': 'https://advertising-api-fe.amazon.com'}


class _InvalidResponse(ValueError):
    """Internal response failure; its message never contains provider data."""


def _finite_float(value):
    result = float(value)
    if not math.isfinite(result):
        raise _InvalidResponse('nonfinite_json')
    return result


def _constant(value):
    raise _InvalidResponse('nonfinite_json')


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise _InvalidResponse('duplicate_json_key')
        result[key] = value
    return result


def _token(value):
    return (isinstance(value, str) and 1 <= len(value) <= 16384
            and all(33 <= ord(c) <= 126 for c in value))


def _expiry(value):
    return type(value) is int and 1 <= value <= 86400


def _retry_after_delay(headers):
    """Amazon Ads API Retry-After, in seconds; 5 when absent or unparsable.

    Clamped to 300s so one throttling response cannot stall a job past the
    worker's own backoff ceiling.
    """
    try:
        value = int(str(headers.get('retry-after', '')).strip())
    except (ValueError, TypeError, AttributeError):
        return 5
    return max(1, min(value, 300))


class Amazon:
    def __init__(self, client, client_id, client_secret, ads_id='', ads_secret='', cache=None, *,
                 max_json_bytes=8 * 1024 * 1024, max_lwa_bytes=64 * 1024, deadline_seconds=30):
        # Test/operator injection can tighten bounds, never expand production caps.
        if type(max_json_bytes) is not int or not 1 <= max_json_bytes <= 8 * 1024 * 1024:
            raise ValueError('Invalid JSON size bound')
        if type(max_lwa_bytes) is not int or not 1 <= max_lwa_bytes <= 64 * 1024:
            raise ValueError('Invalid LWA size bound')
        if (isinstance(deadline_seconds, bool) or not isinstance(deadline_seconds, (int, float))
                or not math.isfinite(deadline_seconds) or not 0 < deadline_seconds <= 30):
            raise ValueError('Invalid request deadline')
        self.client = client
        self.creds = {'seller': (client_id, client_secret), 'ads': (ads_id, ads_secret)}
        self.cache = {} if cache is None else cache
        self.max_json_bytes = max_json_bytes
        self.max_lwa_bytes = max_lwa_bytes
        self.deadline_seconds = deadline_seconds

    def _credentials(self, provider):
        if provider not in self.creds:
            raise ValueError('Unknown provider')
        cid, secret = self.creds[provider]
        if not cid or not secret:
            raise ValueError('Provider credentials not configured')
        return cid, secret

    async def _json(self, method, url, limit, *, before_send=None, with_metadata=False, **kwargs):
        # Build/serialize before the write fence; a local invalid body must not
        # mark a mutation as sent. This hook runs once, after token refresh, with
        # no awaits or other work between it and the actual HTTP send.
        request = self.client.build_request(method, url, timeout=self.deadline_seconds, **kwargs)
        request.headers['Accept-Encoding'] = 'identity'
        if before_send is not None:
            before_send()
        response = await self.client.send(request, stream=True, follow_redirects=False)
        try:
            status = response.status_code
            def result(data):
                if with_metadata:
                    return (status, data, response.headers.get('content-type'), response.headers)
                return (status, data)
            if not 200 <= status < 300:
                # Do not read error/redirect bodies or reflect their contents.
                return result(None)
            # httpx decodes each wire chunk before yielding aiter_bytes(). A
            # compressed chunk can therefore allocate past the bound before our
            # length check. Require identity encoding before reading any bytes.
            if response.headers.get('content-encoding', 'identity').strip().lower() not in {'', 'identity'}:
                raise _InvalidResponse('compressed_json_response')
            content = bytearray()
            async for chunk in response.aiter_bytes():
                if len(chunk) > limit - len(content):
                    raise _InvalidResponse('json_response_too_large')
                content.extend(chunk)
            if not content:
                return result({})
            try:
                parsed = json.loads(content.decode('utf-8'), parse_float=_finite_float,
                                    parse_constant=_constant, object_pairs_hook=_pairs)
            except (ValueError, UnicodeError, RecursionError, OverflowError):
                raise _InvalidResponse('invalid_json') from None
            return result(parsed)
        finally:
            await response.aclose()

    async def exchange(self, provider, code, redirect):
        cid, secret = self._credentials(provider)
        try:
            async with asyncio.timeout(self.deadline_seconds):
                status, data = await self._json('POST', 'https://api.amazon.com/auth/o2/token', self.max_lwa_bytes, data={
                    'grant_type': 'authorization_code', 'code': code, 'redirect_uri': redirect,
                    'client_id': cid, 'client_secret': secret})
        except (httpx.HTTPError, TimeoutError, _InvalidResponse):
            raise Retryable('token_endpoint_unavailable') from None
        if status == 429 or status >= 500:
            raise Retryable('token_endpoint_unavailable')
        if status != 200:
            raise Rejected('amazon_code_exchange_rejected')
        if not isinstance(data, dict) or not _token(data.get('refresh_token')):
            raise Rejected('amazon_code_exchange_invalid_response')
        if ('access_token' in data or 'expires_in' in data) and not (
                _token(data.get('access_token')) and _expiry(data.get('expires_in'))):
            raise Rejected('amazon_code_exchange_invalid_response')
        return data

    async def access(self, provider, refresh):
        cid, secret = self._credentials(provider)
        if not _token(refresh):
            raise Rejected('amazon_token_reconnect_required')
        key = (provider, hashlib.sha256(refresh.encode()).hexdigest())
        cached = self.cache.get(key)
        if (isinstance(cached, tuple) and len(cached) == 2 and _token(cached[0])
                and isinstance(cached[1], (int, float)) and not isinstance(cached[1], bool)
                and math.isfinite(cached[1]) and cached[1] > time.time() + 60):
            return cached[0]
        try:
            async with asyncio.timeout(self.deadline_seconds):
                status, data = await self._json('POST', 'https://api.amazon.com/auth/o2/token', self.max_lwa_bytes, data={
                    'grant_type': 'refresh_token', 'refresh_token': refresh,
                    'client_id': cid, 'client_secret': secret})
        except (httpx.HTTPError, TimeoutError, _InvalidResponse):
            raise Retryable('token_endpoint_unavailable') from None
        if status == 429 or status >= 500:
            raise Retryable('token_endpoint_unavailable')
        if status != 200:
            raise Rejected('amazon_token_reconnect_required')
        if not isinstance(data, dict) or not _token(data.get('access_token')) or not _expiry(data.get('expires_in')):
            raise Rejected('amazon_token_response_invalid')
        token = data['access_token']
        if key not in self.cache:
            while len(self.cache) >= 256:
                self.cache.pop(next(iter(self.cache)))
        self.cache[key] = (token, time.time() + data['expires_in'])
        return token

    async def grantless_access(self, scope):
        """Backend-selected app authority; never accept a scope from tool input."""
        if scope not in {'sellingpartnerapi::notifications', 'sellingpartnerapi::migration',
                         'sellingpartnerapi::client_credential:rotation'}:
            raise ValueError('Unsupported grantless scope')
        cid, secret = self._credentials('seller')
        try:
            async with asyncio.timeout(self.deadline_seconds):
                status, data = await self._json('POST', 'https://api.amazon.com/auth/o2/token',
                    self.max_lwa_bytes, data={'grant_type': 'client_credentials',
                    'scope': scope, 'client_id': cid, 'client_secret': secret})
        except (httpx.HTTPError, TimeoutError, _InvalidResponse):
            raise Retryable('grantless_token_unavailable') from None
        if status == 429 or status >= 500:
            raise Retryable('grantless_token_unavailable')
        if status != 200 or not isinstance(data, dict) or not _token(data.get('access_token')):
            raise Rejected('grantless_authority_unavailable')
        return data['access_token']

    async def call(self, provider, region, refresh, method, path, *, params=None, body=None,
                   profile=None, before_send=None, media_type=None, accept_type=None,
                   read_only=False, restricted_token=None, request_headers=None,
                   grantless_scope=None, return_metadata=False, capture_redirect=False):
        if provider not in self.creds or region not in SELLER:
            raise ValueError('Unknown provider/region')
        if not isinstance(path, str) or not path.startswith('/') or path.startswith('//') or '://' in path:
            raise ValueError('Relative Amazon path required')
        if media_type is not None and (provider != 'ads' or not isinstance(media_type, str)
                or len(media_type) > 150 or '\r' in media_type or '\n' in media_type):
            raise ValueError('Invalid media type')
        if accept_type is not None and (provider != 'ads' or not isinstance(accept_type, str)
                or len(accept_type) > 150 or '\r' in accept_type or '\n' in accept_type):
            raise ValueError('Invalid response media type')
        extra_headers = {} if request_headers is None else dict(request_headers)
        reserved = {'authorization', 'host', 'content-length', 'transfer-encoding', 'connection',
                    'cookie', 'x-amz-access-token', 'amazon-advertising-api-clientid',
                    'amazon-advertising-api-scope', 'accept-encoding'}
        for name, value in extra_headers.items():
            if (not isinstance(name, str) or name.lower() in reserved or not isinstance(value, str)
                    or any(ord(c) < 32 or ord(c) == 127 for c in name + value)
                    or len(name) > 200 or len(value) > 8192):
                raise ValueError('Invalid additional request header')
        if grantless_scope is not None and (provider != 'seller' or restricted_token is not None):
            raise ValueError('Invalid grantless request')
        safe_read = method in {'GET', 'HEAD'} or read_only
        sent = False

        def send_fence():
            nonlocal sent
            if before_send is not None:
                before_send()
            sent = True

        try:
            # One absolute wall-clock deadline includes refresh, headers and all
            # chunks. A slow stream cannot keep extending a per-chunk timeout.
            async with asyncio.timeout(self.deadline_seconds):
                access = (await self.grantless_access(grantless_scope) if grantless_scope is not None
                          else restricted_token if restricted_token is not None else await self.access(provider, refresh))
                if not _token(access):
                    raise Rejected('amazon_access_token_invalid')
                if provider == 'seller':
                    headers = {'x-amz-access-token': access}
                else:
                    headers = {'Authorization': 'Bearer ' + access, 'Amazon-Advertising-API-ClientId': self.creds['ads'][0]}
                    if profile:
                        headers['Amazon-Advertising-API-Scope'] = str(profile)
                if media_type is not None:
                    headers['Accept'] = media_type
                    if body is not None:
                        headers['Content-Type'] = media_type
                if accept_type is not None:
                    headers['Accept'] = accept_type
                headers.update(extra_headers)
                status, data, response_content_type, response_headers = await self._json(method, (SELLER if provider == 'seller' else ADS)[region] + path,
                    self.max_json_bytes, headers=headers, params=params, json=body, before_send=send_fence, with_metadata=True)
        except (httpx.HTTPError, TimeoutError):
            if safe_read or not sent:
                raise Retryable('amazon_read_transport') from None
            raise UncertainWrite('amazon_write_transport') from None
        except _InvalidResponse:
            if safe_read or not sent:
                raise Retryable('amazon_invalid_read_response') from None
            raise UncertainWrite('amazon_invalid_write_response') from None
        if status == 429:
            raise Retryable('amazon_throttled', delay=_retry_after_delay(response_headers))
        if status >= 500:
            if safe_read:
                raise Retryable('amazon_read_server_error')
            raise UncertainWrite('amazon_write_server_error')
        if 300 <= status < 400 or status < 200:
            if capture_redirect and safe_read and status in (301, 302, 303, 307, 308):
                # Redirect CAPTURE, never redirect following: the client was
                # created with follow_redirects=False, and the Location value
                # is returned raw for a worker-only contract to validate.
                # No auth header, cookie or credential ever travels with it.
                location = response_headers.get('location', '')
                if isinstance(location, str) and location:
                    return {'status_code': status, 'location': location}
                raise Retryable('amazon_read_redirect_without_location')
            if safe_read:
                raise Retryable('amazon_read_redirect_or_invalid_status')
            raise UncertainWrite('amazon_write_redirect_or_invalid_status')
        if status >= 400:
            from .errors import ProviderRejected
            raise ProviderRejected(status, response_headers.get('x-amzn-requestid'))
        return {'status_code': status, 'data': data, 'content_type': response_content_type} if return_metadata else data
