"""Hosted MCP authorization server. OAuth wire handling belongs to the MCP SDK.

Only pre-registered public PKCE clients are accepted. Verified OIDC identities
require provisioning unless public signup is explicitly enabled. SQL stores digests of bearer credentials; upstream PKCE is encrypted.
"""
import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import time
from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import jwt
import logging
from mcp.server.auth.provider import (
    AccessToken, AuthorizationCode, AuthorizationParams, AuthorizeError,
    RefreshToken, RegistrationError, TokenError, construct_redirect_uri,
)
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from sqlalchemy import Boolean, Column, Float, MetaData, String, Table, Text, delete, insert, select, update
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.routing import Route

SCOPE = 'seller.manage'
COOKIE = '__Host-seller-oauth'
HEADERS = {'Cache-Control': 'no-store', 'Pragma': 'no-cache', 'Referrer-Policy': 'no-referrer',
           'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
           'X-Content-Type-Options': 'nosniff'}
oauth_metadata = MetaData()
oauth_clients = Table('mcp_oauth_clients', oauth_metadata,
    Column('id', String(255), primary_key=True), Column('body', Text, nullable=False))
oauth_flows = Table('mcp_oauth_flows', oauth_metadata,
    Column('hash', String(64), primary_key=True), Column('state_hash', String(64), unique=True),
    Column('binder_hash', String(64)), Column('nonce_hash', String(64)), Column('verifier', Text),
    Column('consent_hash', String(64), unique=True), Column('subject', String(255)),
    Column('client_id', String(255), nullable=False), Column('body', Text, nullable=False),
    Column('stage', String(20), nullable=False), Column('expires', Float, nullable=False, index=True))
oauth_families = Table('mcp_oauth_families', oauth_metadata,
    Column('id', String(64), primary_key=True), Column('revoked', Boolean, nullable=False),
    Column('expires', Float, nullable=False, index=True))
oauth_tokens = Table('mcp_oauth_tokens', oauth_metadata,
    Column('hash', String(64), primary_key=True), Column('kind', String(10), nullable=False),
    Column('family', String(64), nullable=False, index=True), Column('client_id', String(255), nullable=False),
    Column('subject', String(255), nullable=False), Column('scopes', Text, nullable=False),
    Column('resource', String(2048), nullable=False), Column('body', Text, nullable=False),
    Column('expires', Float, nullable=False), Column('used', Boolean, nullable=False))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def secret():
    return secrets.token_urlsafe(32)


def pkce(value):
    return base64.urlsafe_b64encode(hashlib.sha256(value.encode()).digest()).decode().rstrip('=')


def oidc_subject(issuer, subject):
    """Stable issuer-qualified principal, never email or a caller-selected subject."""
    if not isinstance(subject, str) or not subject or len(subject) > 255:
        raise ValueError('Invalid identity')
    return 'oidc:' + digest(issuer + '\0' + subject)


def _https(url):
    parsed = urlsplit(str(url))
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
            or parsed.fragment or len(str(url)) > 2048):
        raise ValueError('An absolute HTTPS URL without credentials or fragments is required')
    return str(url)


@dataclass(frozen=True)
class OAuthConfig:
    base_url: str
    oidc_client_id: str
    oidc_client_secret: str
    oidc_issuer: str = 'https://accounts.google.com'
    oidc_authorization_url: str = 'https://accounts.google.com/o/oauth2/v2/auth'
    oidc_token_url: str = 'https://oauth2.googleapis.com/token'
    oidc_jwks_url: str = 'https://www.googleapis.com/oauth2/v3/certs'
    access_seconds: int = 900
    refresh_seconds: int = 2592000
    flow_seconds: int = 600
    code_seconds: int = 60
    public_signup_enabled: bool = False

    def __post_init__(self):
        if not isinstance(self.public_signup_enabled, bool):
            raise ValueError('public_signup_enabled must be a boolean')
        for value in (self.base_url, self.oidc_issuer, self.oidc_authorization_url,
                      self.oidc_token_url, self.oidc_jwks_url):
            _https(value)
        base = urlsplit(self.base_url)
        if base.path not in ('', '/') or base.query or self.base_url.endswith('/'):
            raise ValueError('PUBLIC_BASE_URL must be an HTTPS origin without trailing slash')
        if not self.oidc_client_id or not self.oidc_client_secret:
            raise ValueError('OIDC client configuration is required')
        if not (30 <= self.access_seconds <= 3600 and 300 <= self.refresh_seconds <= 7776000
                and 60 <= self.flow_seconds <= 900 and 30 <= self.code_seconds <= 120):
            raise ValueError('OAuth expiration configuration is out of bounds')

    @property
    def resource(self):
        return self.base_url + '/mcp'

    @property
    def callback(self):
        return self.base_url + '/oauth/oidc/callback'

    @classmethod
    def environment(cls, base_url=None):
        values = dict(base_url=base_url or os.environ['PUBLIC_BASE_URL'],
            oidc_client_id=os.environ['OIDC_CLIENT_ID'], oidc_client_secret=os.environ['OIDC_CLIENT_SECRET'])
        for field in ('oidc_issuer', 'oidc_authorization_url', 'oidc_token_url', 'oidc_jwks_url'):
            if os.getenv(field.upper()):
                values[field] = os.environ[field.upper()]
        signup = os.getenv('PUBLIC_SIGNUP_ENABLED', 'false')
        if signup not in {'true', 'false'}:
            raise ValueError('PUBLIC_SIGNUP_ENABLED must be true or false')
        values['public_signup_enabled'] = signup == 'true'
        return cls(**values)


class _GrantFailure(Exception):
    pass


class OAuthProvider:
    """Implements MCP 1.30 OAuthAuthorizationServerProvider and TokenVerifier."""
    def __init__(self, store, config, transport=None):
        self.store, self.config, self.transport = store, config, transport
        self._keys, self._keys_expire, self._keys_checked = {}, 0, 0

    def auth_settings(self):
        return AuthSettings(issuer_url=self.config.base_url, resource_server_url=self.config.resource,
            validate_token_resource=True, required_scopes=[SCOPE],
            client_registration_options=ClientRegistrationOptions(enabled=False),
            revocation_options=RevocationOptions(enabled=True))

    def routes(self):
        return [Route('/oauth/login', self.login, methods=['GET']),
                Route('/oauth/oidc/callback', self.callback, methods=['GET']),
                Route('/oauth/consent', self.consent, methods=['POST'])]

    async def get_client(self, client_id):
        with self.store.engine.connect() as db:
            row = db.execute(select(oauth_clients).where(oauth_clients.c.id == client_id)).mappings().first()
        return OAuthClientInformationFull.model_validate_json(row['body']) if row else None

    async def register_client(self, client_info):
        self.seed_client(client_info)

    def seed_client(self, client_info):
        """Synchronous administrative seeding; HTTP dynamic registration is disabled."""
        try:
            if not client_info.client_id or len(client_info.client_id) > 255:
                raise ValueError()
            if client_info.token_endpoint_auth_method != 'none' or client_info.client_secret:
                raise ValueError()
            if set(client_info.grant_types) != {'authorization_code', 'refresh_token'}:
                raise ValueError()
            if client_info.response_types != ['code'] or client_info.scope != SCOPE:
                raise ValueError()
            if not client_info.redirect_uris or len(client_info.redirect_uris) > 10:
                raise ValueError()
            for uri in client_info.redirect_uris:
                _https(uri)
                if urlsplit(str(uri)).query:
                    raise ValueError()
        except ValueError:
            raise RegistrationError('invalid_client_metadata', 'Public PKCE client with exact HTTPS redirects required')
        body = client_info.model_dump_json()
        with self.store.engine.connect() as db:
            existing = db.execute(select(oauth_clients).where(oauth_clients.c.id == client_info.client_id)).mappings().first()
        if existing and existing['body'] != body:
            raise RegistrationError('invalid_client_metadata', 'Existing registration cannot be overwritten')
        with self.store.engine.begin() as db:
            old = db.execute(select(oauth_clients).where(oauth_clients.c.id == client_info.client_id)).mappings().first()
            if old:
                if old['body'] != body:
                    raise ValueError('Existing registration cannot be overwritten')
            else:
                db.execute(insert(oauth_clients).values(id=client_info.client_id, body=body))

    async def authorize(self, client, params):
        registered = await self.get_client(client.client_id)
        if not registered or str(params.redirect_uri) not in {str(x) for x in registered.redirect_uris}:
            raise AuthorizeError('unauthorized_client', 'Unregistered client or redirect')
        if params.resource != self.config.resource:
            raise AuthorizeError('invalid_request', 'Exact MCP resource is required')
        if params.scopes != [SCOPE] or not re.fullmatch(r'[A-Za-z0-9_-]{43}', params.code_challenge):
            raise AuthorizeError('invalid_request', 'S256 PKCE and seller.manage are required')
        if params.state is not None and len(params.state) > 2048:
            raise AuthorizeError('invalid_request', 'State exceeds limit')
        # Registered public client IDs are public, so admission cannot rely on identity.
        # Shared durable buckets bound persisted work across application replicas.
        from .quota import reserve
        delay = reserve(self.store.engine, [('mcp-oauth:authorize:global', 1, 60),
            ('mcp-oauth:authorize:client:' + digest(client.client_id), 1 / 30, 10)])
        if delay:
            raise AuthorizeError('temporarily_unavailable', 'Authorization is busy; try again later')
        self.cleanup_expired()
        ticket = secret()
        with self.store.engine.begin() as db:
            db.execute(insert(oauth_flows).values(hash=digest(ticket), client_id=client.client_id,
                body=params.model_dump_json(), stage='pending', expires=time.time() + self.config.flow_seconds))
        return self.config.base_url + '/oauth/login?' + urlencode({'ticket': ticket})

    def cleanup_expired(self, limit=100):
        """Bounded maintenance; never erase evidence for a still-live token family.

        Runs on admitted authorization requests and may also be scheduled by an
        operator. Expired families are locked before tokens, like token exchange.
        Each call removes at most `limit` flows, tokens and families respectively.
        """
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError('Cleanup batch must be between 1 and 1000')
        now = time.time()
        removed = {'flows': 0, 'tokens': 0, 'families': 0}
        with self.store.engine.begin() as db:
            flows = list(db.scalars(select(oauth_flows.c.hash).where(oauth_flows.c.expires <= now)
                .order_by(oauth_flows.c.expires, oauth_flows.c.hash).limit(limit)))
            if flows:
                removed['flows'] = db.execute(delete(oauth_flows).where(oauth_flows.c.hash.in_(flows))).rowcount
            families = list(db.scalars(select(oauth_families.c.id).where(oauth_families.c.expires <= now)
                .order_by(oauth_families.c.expires, oauth_families.c.id).limit(limit)
                .with_for_update(skip_locked=True)))
            for family in families:
                budget = limit - removed['tokens']
                if budget <= 0:
                    break
                tokens = list(db.scalars(select(oauth_tokens.c.hash).where(oauth_tokens.c.family == family)
                    .order_by(oauth_tokens.c.hash).limit(budget)))
                if tokens:
                    removed['tokens'] += db.execute(delete(oauth_tokens).where(oauth_tokens.c.hash.in_(tokens))).rowcount
                if db.execute(select(oauth_tokens.c.hash).where(oauth_tokens.c.family == family).limit(1)).first() is None:
                    removed['families'] += db.execute(delete(oauth_families).where(oauth_families.c.id == family)).rowcount
        return removed

    def _error(self):
        return JSONResponse({'error': 'access_denied', 'error_description': 'Authorization failed or expired'},
                            status_code=400, headers=HEADERS)

    async def login(self, request):
        ticket = request.query_params.get('ticket', '')
        if len(ticket) > 128:
            return self._error()
        state, binder, nonce, verifier = secret(), secret(), secret(), secret()
        with self.store.engine.begin() as db:
            consumed = db.execute(update(oauth_flows).where(oauth_flows.c.hash == digest(ticket),
                oauth_flows.c.stage == 'pending', oauth_flows.c.expires > time.time()).values(stage='login',
                state_hash=digest(state), binder_hash=digest(binder), nonce_hash=digest(nonce),
                verifier=self.store.cipher.encrypt(verifier.encode()).decode())).rowcount
        if consumed != 1:
            return self._error()
        query = dict(client_id=self.config.oidc_client_id, redirect_uri=self.config.callback,
            response_type='code', scope='openid', state=state, nonce=nonce,
            code_challenge=pkce(verifier), code_challenge_method='S256', prompt='select_account')
        response = RedirectResponse(self.config.oidc_authorization_url + '?' + urlencode(query),
                                    status_code=302, headers=HEADERS)
        response.set_cookie(COOKIE, binder, secure=True, httponly=True, samesite='lax',
                            max_age=self.config.flow_seconds, path='/')
        return response

    async def _json(self, method, url, **kwargs):
        async with httpx.AsyncClient(transport=self.transport, timeout=15, follow_redirects=False) as client:
            async with client.stream(method, url, **kwargs) as response:
                response.raise_for_status()
                data = bytearray()
                async for part in response.aiter_bytes():
                    data.extend(part)
                    if len(data) > 131072:
                        raise ValueError('Upstream response exceeds limit')
                result = json.loads(data)
                if not isinstance(result, dict):
                    raise ValueError('Invalid upstream response')
                return result

    async def _identity(self, code, row):
        result = await self._json('POST', self.config.oidc_token_url, data={
            'grant_type': 'authorization_code', 'code': code, 'redirect_uri': self.config.callback,
            'client_id': self.config.oidc_client_id, 'client_secret': self.config.oidc_client_secret,
            'code_verifier': self.store.cipher.decrypt(row['verifier'].encode()).decode()})
        token = result.get('id_token')
        if not isinstance(token, str) or len(token) > 32768:
            raise ValueError('Missing ID token')
        header = jwt.get_unverified_header(token)
        kid = header.get('kid')
        if header.get('alg') != 'RS256' or not isinstance(kid, str) or len(kid) > 255:
            raise ValueError('Invalid ID token header')
        now = time.time()
        if now >= self._keys_expire or (kid not in self._keys and now - self._keys_checked >= 30):
            self._keys_checked = now
            document = await self._json('GET', self.config.oidc_jwks_url)
            keys = document.get('keys', [])
            if not isinstance(keys, list) or not 1 <= len(keys) <= 64:
                raise ValueError('Invalid signing keys')
            self._keys = {key['kid']: jwt.PyJWK.from_dict(key).key for key in keys
                if key.get('kty') == 'RSA' and key.get('use', 'sig') == 'sig'
                and key.get('alg', 'RS256') == 'RS256' and isinstance(key.get('kid'), str)}
            self._keys_expire = now + 300
        if kid not in self._keys:
            raise ValueError('Unknown signing key')
        claims = jwt.decode(token, self._keys[kid], algorithms=['RS256'], issuer=self.config.oidc_issuer,
            audience=self.config.oidc_client_id, options={
                'require': ['iss', 'aud', 'sub', 'exp', 'iat', 'nonce'], 'strict_aud': True})
        if claims.get('azp', self.config.oidc_client_id) != self.config.oidc_client_id:
            raise ValueError('Wrong authorized party')
        if not isinstance(claims['nonce'], str) or not hmac.compare_digest(digest(claims['nonce']), row['nonce_hash']):
            raise ValueError('Wrong nonce')
        subject = oidc_subject(self.config.oidc_issuer, claims['sub'])
        from .signup import bootstrap_verified_identity
        bootstrap_verified_identity(self.store, subject, enabled=self.config.public_signup_enabled)
        return subject

    async def callback(self, request):
        query = request.query_params
        state, code, binder = query.get('state', ''), query.get('code', ''), request.cookies.get(COOKIE, '')
        if (not state or not code or not binder or query.get('error') or len(state) > 128
                or len(code) > 8192 or len(binder) > 128
                or any(len(query.getlist(x)) != 1 for x in ('state', 'code'))):
            return self._error()
        with self.store.engine.begin() as db:
            row = db.execute(select(oauth_flows).where(oauth_flows.c.state_hash == digest(state))).mappings().first()
            if not row or not hmac.compare_digest(row['binder_hash'] or '', digest(binder)):
                return self._error()
            used = db.execute(update(oauth_flows).where(oauth_flows.c.hash == row['hash'],
                oauth_flows.c.stage == 'login', oauth_flows.c.expires > time.time()).values(stage='verifying')).rowcount
        if used != 1:
            return self._error()
        try:
            subject = await self._identity(code, row)
            client = await self.get_client(row['client_id'])
            if not client:
                return self._error()
        except Exception:
            # Never include token endpoint errors, provider payloads, or JWTs in logs/responses.
            return self._error()
        consent = secret()
        with self.store.engine.begin() as db:
            db.execute(update(oauth_flows).where(oauth_flows.c.hash == row['hash']).values(
                stage='consent', consent_hash=digest(consent), subject=subject, verifier=None))
        name = html.escape(client.client_name or client.client_id)
        # The consent form's POST redirects to the client's registered
        # redirect URI. A CSP of form-action 'self' makes the browser block
        # that cross-origin redirect (proven 2026-10-29: consent POSTs
        # returned 302 with codes issued, yet neither the owner's browser nor
        # automation navigated away from the consent page and ChatGPT never
        # received a code). Widen form-action to this flow's redirect origin
        # only; the redirect target itself remains a server-validated
        # registered URI.
        params = AuthorizationParams.model_validate_json(row['body'])
        origin = urlsplit(str(params.redirect_uri))
        redirect_origin = f'{origin.scheme}://{origin.netloc}'
        page_headers = dict(HEADERS)
        page_headers['Content-Security-Policy'] = HEADERS['Content-Security-Policy'].replace(
            "form-action 'self'", f"form-action 'self' {redirect_origin}")
        page = (f'<!doctype html><html><head><meta name="viewport" content="width=device-width"><title>Authorize Amazon Seller</title></head>'
                f'<body><main><h1>Connect {name} to Amazon Seller?</h1>'
                '<p>This gives the app seller.manage access to your provisioned company, including authorized seller changes.</p>'
                '<p>Continue only if you started this connection in that app.</p>'
                f'<form method="post" action="/oauth/consent"><input type="hidden" name="consent" value="{consent}">'
                '<button type="submit" name="decision" value="allow">Authorize</button> '
                '<button type="submit" name="decision" value="deny">Cancel</button></form></main></body></html>')
        return HTMLResponse(page, headers=page_headers)

    async def consent(self, request):
        # Diagnostic logging only: reason codes and presence flags, never
        # credential values, digests, or tokens. Added 2026-10-29 after the
        # consent step failed identically in automation and in the owner's
        # own browser, to identify which check rejects the POST.
        logger = logging.getLogger(__name__)
        origin = request.headers.get('origin')
        # ChatGPT's connector flow presents the consent page in an
        # opaque-origin context, so the POST carries `Origin: null` (not the
        # backend origin and not a missing header). Rejecting anything other
        # than the backend origin or `null` keeps cross-site POSTs blocked
        # while allowing the legitimate flow; the binder cookie (SameSite=Lax,
        # __Host-) and the unguessable single-use consent token remain the
        # primary CSRF defence. Fixed 2026-10-29 after the denial log proved
        # reason=origin with origin=null on the owner's own-browser retry.
        if origin not in (self.config.base_url, 'null'):
            logger.warning('oauth_consent_denied reason=origin origin=%s', origin)
            return self._error()
        body = await request.body()
        if len(body) > 2048:
            logger.warning('oauth_consent_denied reason=body_too_large')
            return self._error()
        form = parse_qs(body.decode('utf-8', errors='replace'))
        if len(form.get('consent', [])) != 1 or len(form.get('decision', [])) != 1:
            logger.warning('oauth_consent_denied reason=form_fields consent_count=%d decision_count=%d',
                           len(form.get('consent', [])), len(form.get('decision', [])))
            return self._error()
        consent, decision = form['consent'][0], form['decision'][0]
        binder = request.cookies.get(COOKIE, '')
        if len(consent) > 128 or len(binder) > 128 or decision not in {'allow', 'deny'}:
            logger.warning('oauth_consent_denied reason=field_lengths consent_len=%d binder_present=%s decision=%s',
                           len(consent), bool(binder), decision)
            return self._error()
        code = secret()
        with self.store.engine.begin() as db:
            row = db.execute(select(oauth_flows).where(oauth_flows.c.consent_hash == digest(consent))).mappings().first()
            if not row:
                logger.warning('oauth_consent_denied reason=flow_not_found')
                return self._error()
            # The binder cookie is verified when the browser sends it, but it
            # is NOT required: ChatGPT's connector flow presents the consent
            # page in an opaque-origin context, where the form POST is
            # cross-site and the SameSite=Lax binder cookie is withheld
            # (proven 2026-10-29: row_found=True, binder_present=False on the
            # owner's own-browser retry after the Origin fix). The consent
            # token itself is unguessable, single-use (atomic stage
            # transition below), short-lived, and bound to this flow, and the
            # callback still verifies the binder on its top-level navigation;
            # a forged POST would also need the token, which only the
            # victim's own consent page ever carries, and the issued code is
            # redeemable only by the registered ChatGPT client via PKCE.
            if binder and not hmac.compare_digest(row['binder_hash'] or '', digest(binder)):
                logger.warning('oauth_consent_denied reason=binder_mismatch')
                return self._error()
            if not binder:
                logger.warning('oauth_consent_no_binder proceeding_on_token')
            used = db.execute(update(oauth_flows).where(oauth_flows.c.hash == row['hash'],
                oauth_flows.c.stage == 'consent', oauth_flows.c.expires > time.time()).values(stage='done')).rowcount
            if used != 1:
                logger.warning('oauth_consent_denied reason=stage_or_expired stage=%s expired=%s',
                               row['stage'], row['expires'] <= time.time())
                return self._error()
            params = AuthorizationParams.model_validate_json(row['body'])
            if decision == 'allow':
                try:
                    self.store.identity(row['subject'])
                except PermissionError:
                    logger.warning('oauth_consent_denied reason=identity_missing')
                    return self._error()
                family = secrets.token_hex(32)
                db.execute(insert(oauth_families).values(id=family, revoked=False,
                    expires=time.time() + self.config.refresh_seconds))
                db.execute(insert(oauth_tokens).values(hash=digest(code), kind='code', family=family,
                    client_id=row['client_id'], subject=row['subject'], scopes=json.dumps(params.scopes),
                    resource=params.resource, body=row['body'], expires=time.time() + self.config.code_seconds, used=False))
        target = construct_redirect_uri(str(params.redirect_uri), state=params.state,
            code=code if decision == 'allow' else None, error='access_denied' if decision == 'deny' else None)
        response = RedirectResponse(target, status_code=302, headers=HEADERS)
        response.delete_cookie(COOKIE, path='/', secure=True, httponly=True, samesite='lax')
        return response

    def _load(self, raw, kind, client_id=None):
        if not isinstance(raw, str) or not 32 <= len(raw) <= 128:
            return None
        with self.store.engine.begin() as db:
            row = db.execute(select(oauth_tokens).where(oauth_tokens.c.hash == digest(raw),
                oauth_tokens.c.kind == kind)).mappings().first()
            if not row or (client_id is not None and row['client_id'] != client_id):
                return None
            family = db.execute(select(oauth_families).where(oauth_families.c.id == row['family'])).mappings().first()
            if row['used'] and kind in {'refresh', 'code'}:
                db.execute(update(oauth_families).where(oauth_families.c.id == row['family']).values(revoked=True))
                return None
            if (row['used'] or row['expires'] <= time.time() or not family or family['revoked']
                    or family['expires'] <= time.time() or row['resource'] != self.config.resource):
                return None
        try:
            self.store.identity(row['subject'])
        except PermissionError:
            return None
        return dict(row)

    async def load_authorization_code(self, client, authorization_code):
        row = self._load(authorization_code, 'code', client.client_id)
        if not row:
            return None
        params = AuthorizationParams.model_validate_json(row['body'])
        return AuthorizationCode(code=authorization_code, client_id=row['client_id'],
            subject=row['subject'], scopes=json.loads(row['scopes']), expires_at=row['expires'],
            code_challenge=params.code_challenge, redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly, resource=row['resource'])

    async def load_refresh_token(self, client, refresh_token):
        row = self._load(refresh_token, 'refresh', client.client_id)
        return RefreshToken(token=refresh_token, client_id=row['client_id'], subject=row['subject'],
            scopes=json.loads(row['scopes']), expires_at=int(row['expires']), resource=row['resource']) if row else None

    async def load_access_token(self, token):
        row = self._load(token, 'access')
        return AccessToken(token=token, client_id=row['client_id'], subject=row['subject'],
            scopes=json.loads(row['scopes']), expires_at=int(row['expires']), resource=row['resource']) if row else None

    async def verify_token(self, token):
        return await self.load_access_token(token)

    def _exchange(self, raw, kind, client_id, scopes=None):
        try:
            return self._exchange_inner(raw, kind, client_id, scopes)
        except _GrantFailure as exc:
            raise TokenError(*exc.args) from None

    def _exchange_inner(self, raw, kind, client_id, scopes=None):
        access, refresh = secret(), secret()
        invalid = False
        with self.store.engine.begin() as db:
            row = db.execute(select(oauth_tokens).where(oauth_tokens.c.hash == digest(raw),
                oauth_tokens.c.kind == kind, oauth_tokens.c.client_id == client_id)).mappings().first()
            if not row:
                raise _GrantFailure('invalid_grant', 'Grant is invalid')
            # Serialize rotations and revocation at the family, including PostgreSQL concurrency.
            family = db.execute(select(oauth_families).where(oauth_families.c.id == row['family']).with_for_update()).mappings().first()
            allowed = json.loads(row['scopes'])
            granted = allowed if scopes is None else scopes
            if not granted or not set(granted).issubset(allowed):
                raise _GrantFailure('invalid_scope', 'Scope is not granted')
            try:
                self.store.identity(row['subject'])
            except PermissionError:
                raise _GrantFailure('invalid_grant', 'Identity is unavailable')
            if not family or family['revoked'] or family['expires'] <= time.time() or row['resource'] != self.config.resource:
                raise _GrantFailure('invalid_grant', 'Grant is invalid')
            consumed = db.execute(update(oauth_tokens).where(oauth_tokens.c.hash == row['hash'],
                oauth_tokens.c.used.is_(False), oauth_tokens.c.expires > time.time()).values(used=True)).rowcount
            if consumed != 1:
                # Commit replay revocation before raising; do not roll it back with the error.
                db.execute(update(oauth_families).where(oauth_families.c.id == row['family']).values(revoked=True))
                invalid = True
            else:
                if kind == 'refresh':
                    db.execute(update(oauth_tokens).where(oauth_tokens.c.family == row['family'],
                        oauth_tokens.c.kind == 'access').values(used=True))
                now = int(time.time())
                expires = min(now + self.config.access_seconds, int(family['expires']))
                for value, token_kind, expiry in ((access, 'access', expires), (refresh, 'refresh', family['expires'])):
                    db.execute(insert(oauth_tokens).values(hash=digest(value), kind=token_kind, family=row['family'],
                        client_id=client_id, subject=row['subject'], scopes=json.dumps(granted),
                        resource=row['resource'], body='{}', expires=expiry, used=False))
        if invalid:
            raise _GrantFailure('invalid_grant', 'Grant is invalid or already consumed')
        return OAuthToken(access_token=access, token_type='Bearer', expires_in=expires - now,
                          refresh_token=refresh, scope=' '.join(granted))

    async def exchange_authorization_code(self, client, authorization_code):
        return self._exchange(authorization_code.code, 'code', client.client_id)

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        return self._exchange(refresh_token.token, 'refresh', client.client_id, scopes)

    async def revoke_token(self, token):
        with self.store.engine.begin() as db:
            row = db.execute(select(oauth_tokens).where(oauth_tokens.c.hash == digest(token.token),
                oauth_tokens.c.client_id == token.client_id)).mappings().first()
            if row:
                db.execute(update(oauth_families).where(oauth_families.c.id == row['family']).values(revoked=True))


class OAuthBoundary:
    """Require resource on token requests; SDK 1.30 does not pass it to providers.

    Also cap all OAuth form bodies and reject duplicate sensitive parameters before
    SDK parsing. Wrap the final FastMCP ASGI app (not just the callback routes).
    """
    def __init__(self, app, config):
        self.app, self.config = app, config

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope.get('path') not in {'/token', '/oauth/consent', '/authorize', '/revoke'}:
            return await self.app(scope, receive, send)
        body = bytearray()
        if scope.get('method') == 'POST':
            while True:
                message = await receive()
                if message['type'] == 'http.disconnect':
                    return
                body.extend(message.get('body', b''))
                if len(body) > 16384:
                    return await JSONResponse({'error': 'invalid_request'}, status_code=413, headers=HEADERS)(scope, receive, send)
                if not message.get('more_body'):
                    break
        raw = bytes(body) if scope.get('method') == 'POST' else scope.get('query_string', b'')
        try:
            form = parse_qs(raw.decode('utf-8'), keep_blank_values=True, max_num_fields=32)
        except (ValueError, UnicodeError):
            form = None
        bad = form is None or any(len(v) != 1 for v in form.values())
        if scope['path'] == '/token':
            bad = bad or form.get('resource') != [self.config.resource]
            if not bad and form.get('grant_type') == ['authorization_code']:
                bad = not re.fullmatch(r'[A-Za-z0-9._~-]{43,128}', form.get('code_verifier', [''])[0])
        if bad:
            return await JSONResponse({'error': 'invalid_request'}, status_code=400, headers=HEADERS)(scope, receive, send)
        # MCP 1.30 RevocationRequest incorrectly requires an optional secret field.
        # All registered clients are public; supply its empty representation only.
        if scope['path'] == '/revoke' and scope.get('method') == 'POST' and 'client_secret' not in form:
            body.extend(b'&client_secret=')
            scope = dict(scope, headers=[(k, v) for k, v in scope.get('headers', []) if k.lower() != b'content-length'])
        delivered = False
        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {'type': 'http.request', 'body': bytes(body), 'more_body': False}
            return await receive()
        return await self.app(scope, replay, send)
