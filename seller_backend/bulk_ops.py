"""Staged JSON_LISTINGS_FEED adapter. Persistence and replay decisions belong to worker.

No method retries a mutation. Feed acceptance and message acceptance are not listing
verification. Presigned storage uses a separate, credential-free HTTP boundary.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import zlib
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Literal, Mapping, Protocol, Sequence
from urllib.parse import parse_qs, quote, urlsplit

import httpx

from .errors import Blocked, UncertainWrite


BASE = '/feeds/2021-06-30'
CONTENT_TYPE = 'application/json; charset=UTF-8'
MAX_MESSAGES = 25_000
# Local conservative memory/transport budgets, not Amazon service limits.
MAX_DOCUMENT_BYTES = 16 * 1024 * 1024
MAX_RESULT_BYTES = 32 * 1024 * 1024
MAX_WIRE_BYTES = 16 * 1024 * 1024
TERMINAL = frozenset({'DONE', 'CANCELLED', 'FATAL'})


def operation_descriptor(method: str, path: str) -> dict | None:
    """Exact Gateway route/quota metadata; no fallback for arbitrary feed paths.

    createFeed additionally needs the persisted JSON-specific five-per-300-second
    account quota; this descriptor alone is not that rolling-window limiter.
    """
    routes = {
        ('POST', BASE + '/documents'): ('create_feed_document', 0.5, 15, False),
        ('POST', BASE + '/feeds'): ('create_feed', 0.0083, 15, False),
    }
    row = routes.get((method, path))
    if row is None and method == 'GET' and re.fullmatch(BASE + r'/feeds/[^/?#]+', path):
        row = ('get_feed', 2, 15, True)
    if row is None and method == 'GET' and re.fullmatch(BASE + r'/documents/[^/?#]+', path):
        row = ('get_feed_document', 0.0222, 10, True)
    if row is None:
        return None
    operation, rate, burst, read_only = row
    return {'operation': operation, 'rate': rate, 'burst': burst, 'read_only': read_only}


class FeedError(ValueError):
    """Malformed, unsafe, mismapped or oversized feed data; no automatic replay."""


class FeedGateway(Protocol):
    store: Any

    async def ensure_market(self, subject: str, region: str, marketplace_id: str) -> None: ...

    async def request(self, subject: str, provider: str, region: str, method: str,
                      path: str, **kwargs: Any) -> dict: ...


class FeedStorage(Protocol):
    async def upload(self, url: str, content: bytes) -> None: ...

    async def download(self, url: str, *, compression: str | None = None) -> bytes: ...


Eligibility = Callable[[str, str, str, Sequence[Mapping[str, Any]]], Awaitable[bool]]
ItemValidator = Callable[[Mapping[str, Any], str], bool]


@dataclass(frozen=True)
class PreparedFeed:
    company: str
    region: str
    marketplace_id: str
    seller_id: str
    content: bytes = field(repr=False)
    sha256: str
    message_skus: tuple[tuple[int, str], ...]


@dataclass(frozen=True)
class FeedDocument:
    document_id: str
    sha256: str
    url: str = field(repr=False)


@dataclass(frozen=True)
class UploadedFeed:
    document_id: str
    sha256: str


@dataclass(frozen=True)
class FeedSubmission:
    feed_id: str
    document_id: str
    sha256: str
    state: Literal['submission_accepted'] = 'submission_accepted'


@dataclass(frozen=True)
class FeedStatus:
    feed_id: str
    processing_status: str
    result_document_id: str | None

    @property
    def terminal(self) -> bool:
        return self.processing_status in TERMINAL


@dataclass(frozen=True)
class ItemOutcome:
    message_id: int
    sku: str
    state: Literal['accepted', 'invalid', 'unknown']
    next_action: Literal['verify_listing', 'correct_before_retry', 'reconcile']
    issues: tuple[dict, ...] = ()


@dataclass(frozen=True)
class FeedResult:
    feed_id: str
    outcomes: tuple[ItemOutcome, ...]
    summary: dict
    feed_issues: tuple[dict, ...]
    listings_verified: bool = False

    @property
    def retry_manifest(self) -> tuple[int, ...]:
        """Only definitively invalid IDs; requires correction and a new authorized job."""
        return tuple(x.message_id for x in self.outcomes if x.state == 'invalid')


def _text(value: Any, name: str, maximum: int = 255) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= maximum or any(ord(x) < 32 for x in value):
        raise FeedError('invalid_' + name)
    return value


def _integer(value: Any, name: str, minimum: int = 0, maximum: int = 2_147_483_647) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise FeedError('invalid_' + name)
    return value


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise FeedError('duplicate_json_key')
        result[key] = value
    return result


def _load(content: bytes, limit: int) -> dict:
    if not isinstance(content, bytes) or len(content) > limit:
        raise FeedError('document_size_exceeded')
    try:
        data = json.loads(content.decode('utf-8'), object_pairs_hook=_no_duplicates,
                          parse_constant=lambda _: (_ for _ in ()).throw(FeedError('nonfinite_json')))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise FeedError('invalid_json_document') from None
    if not isinstance(data, dict):
        raise FeedError('json_object_required')
    return data


def _selectors(value: Any, market: str, depth: int = 0) -> None:
    if depth > 30:
        raise FeedError('json_nesting_exceeded')
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str):
                raise FeedError('json_string_keys_required')
            if key in {'marketplace_id', 'marketplaceId'} and child != market:
                raise FeedError('cross_marketplace_selector')
            if key in {'marketplace_ids', 'marketplaceIds'} and child != [market]:
                raise FeedError('cross_marketplace_selector')
            _selectors(child, market, depth + 1)
    elif isinstance(value, list):
        for child in value:
            _selectors(child, market, depth + 1)
    elif isinstance(value, str) and len(value) > MAX_DOCUMENT_BYTES:
        raise FeedError('json_string_size_exceeded')


def _validate_messages(messages: Any, market: str) -> tuple[tuple[int, str], ...]:
    if not isinstance(messages, list) or not 1 <= len(messages) <= MAX_MESSAGES:
        raise FeedError('feed_requires_1_to_25000_messages')
    ids, skus, mapping = set(), set(), []
    for message in messages:
        if not isinstance(message, dict) or set(message) - {
            'messageId', 'sku', 'operationType', 'productType', 'requirements', 'attributes', 'patches'
        }:
            raise FeedError('invalid_message_fields')
        mid = _integer(message.get('messageId'), 'message_id', 1)
        sku = _text(message.get('sku'), 'sku')
        if mid in ids or sku in skus:
            raise FeedError('unique_message_ids_and_skus_required')
        ids.add(mid); skus.add(sku); mapping.append((mid, sku))
        operation = message.get('operationType')
        if operation not in {'UPDATE', 'PARTIAL_UPDATE', 'PATCH', 'DELETE'}:
            raise FeedError('invalid_operation_type')
        fields = set(message) - {'messageId', 'sku', 'operationType'}
        if operation == 'DELETE':
            if fields:
                raise FeedError('delete_forbids_attributes_product_type_requirements_and_patches')
        else:
            if not re.fullmatch(r'[A-Z0-9_]{1,100}', str(message.get('productType', ''))):
                raise FeedError('invalid_product_type')
            if operation == 'PATCH':
                if fields != {'productType', 'patches'}:
                    raise FeedError('patch_requires_product_type_and_patches_only')
                patches = message['patches']
                if not isinstance(patches, list) or not 1 <= len(patches) <= 100:
                    raise FeedError('invalid_patch_count')
                paths = set()
                for patch in patches:
                    if not isinstance(patch, dict) or set(patch) != {'op', 'path', 'value'}:
                        raise FeedError('invalid_patch_fields')
                    # Deliberately restricted to the existing reconciliation semantics.
                    if patch['op'] not in {'add', 'replace'}:
                        raise FeedError('patch_supports_add_replace_only')
                    path = patch['path']
                    if not isinstance(path, str) or not re.fullmatch(r'/attributes/[a-z][a-z0-9_]{0,150}', path) or path in paths:
                        raise FeedError('unique_top_level_attribute_paths_required')
                    paths.add(path)
                    if not isinstance(patch['value'], list) or not all(isinstance(x, dict) for x in patch['value']):
                        raise FeedError('patch_value_requires_object_array')
            else:
                allowed = {'productType', 'attributes', 'requirements'} if operation == 'UPDATE' else {'productType', 'attributes'}
                if not {'productType', 'attributes'} <= fields or fields - allowed:
                    raise FeedError('invalid_attributes_operation_fields')
                if not isinstance(message['attributes'], dict) or not message['attributes']:
                    raise FeedError('nonempty_attributes_required')
                if 'requirements' in message and message['requirements'] not in {
                    'LISTING', 'LISTING_PRODUCT_ONLY', 'LISTING_OFFER_ONLY'
                }:
                    raise FeedError('invalid_requirements')
        _selectors(message, market)
    return tuple(mapping)


def validate_presigned_url(url: str) -> str:
    """S3-only presigned destinations; never accept caller-configured hosts."""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ''
        # Both virtual-host and path-style endpoints, including Amazon's legacy
        # s3-external-1 endpoint. Arbitrary AWS services and suffix lookalikes fail.
        s3 = r'(?:[a-z0-9][a-z0-9.-]{0,61}\.)?s3(?:[.-](?:[a-z]{2}(?:-gov)?-[a-z]+-\d|external-1))?\.amazonaws\.com'
        valid = (parts.scheme == 'https' and parts.username is None and parts.password is None
                 and parts.port in {None, 443} and not parts.fragment and bool(parts.path)
                 and bool(re.fullmatch(s3, host)) and '..' not in host
                 and len(url) <= 8192 and not any(ord(x) < 33 for x in url))
        query = parse_qs(parts.query)
        signed = bool(query.get('X-Amz-Signature')) or bool(query.get('AWSAccessKeyId') and query.get('Signature'))
        if not valid or not signed:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise FeedError('unsafe_presigned_storage_url') from None
    return url


class BoundedFeedStorage:
    """No seller client, auth, cookie jar, proxy environment, redirects or retries.

    Inject only a transport, never a pre-authenticated client. aiter_raw keeps
    Content-Encoding from bypassing compressed and decompressed byte ceilings.
    """
    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None,
                 max_wire_bytes: int = MAX_WIRE_BYTES, max_decoded_bytes: int = MAX_RESULT_BYTES,
                 max_upload_bytes: int = MAX_DOCUMENT_BYTES):
        for value in (max_wire_bytes, max_decoded_bytes, max_upload_bytes):
            if type(value) is not int or value < 1:
                raise ValueError('positive_storage_limits_required')
        self.transport = transport
        self.max_wire_bytes = max_wire_bytes
        self.max_decoded_bytes = max_decoded_bytes
        self.max_upload_bytes = max_upload_bytes

    async def upload(self, url: str, content: bytes) -> None:
        validate_presigned_url(url)
        if not isinstance(content, bytes) or len(content) > self.max_upload_bytes:
            raise FeedError('upload_size_exceeded')
        try:
            async with asyncio.timeout(60), httpx.AsyncClient(transport=self.transport, trust_env=False, follow_redirects=False,
                                         timeout=httpx.Timeout(30, connect=10)) as client:
                async with client.stream('PUT', url, content=content, headers={'Content-Type': CONTENT_TYPE}) as response:
                    if not 200 <= response.status_code < 300:
                        raise FeedError('storage_upload_http_' + str(response.status_code))
        except (httpx.TransportError, TimeoutError):
            # Upload can be repeated only with the exact immutable bytes; it does
            # not submit a listing operation. Worker must retain that distinction.
            raise FeedError('storage_upload_transport') from None

    async def download(self, url: str, *, compression: str | None = None) -> bytes:
        validate_presigned_url(url)
        if compression not in {None, 'GZIP'}:
            raise FeedError('unsupported_document_compression')
        wire = bytearray()
        try:
            async with asyncio.timeout(60), httpx.AsyncClient(transport=self.transport, trust_env=False, follow_redirects=False,
                                         timeout=httpx.Timeout(30, connect=10)) as client:
                async with client.stream('GET', url, headers={'Accept-Encoding': 'identity'}) as response:
                    if response.status_code != 200:
                        raise FeedError('storage_download_http_' + str(response.status_code))
                    encoding = response.headers.get('Content-Encoding', 'identity').lower()
                    if encoding not in {'identity', 'gzip'} or (encoding == 'gzip' and compression != 'GZIP'):
                        raise FeedError('unexpected_storage_content_encoding')
                    async for chunk in response.aiter_raw():
                        if len(wire) + len(chunk) > self.max_wire_bytes:
                            raise FeedError('download_wire_size_exceeded')
                        wire.extend(chunk)
        except (httpx.TransportError, TimeoutError):
            raise FeedError('storage_download_transport') from None
        if compression == 'GZIP':
            try:
                decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
                decoded = decoder.decompress(bytes(wire), self.max_decoded_bytes + 1)
                if len(decoded) > self.max_decoded_bytes or decoder.unconsumed_tail:
                    raise FeedError('download_decoded_size_exceeded')
                if not decoder.eof or decoder.unused_data:
                    raise FeedError('invalid_gzip_document')
            except zlib.error:
                raise FeedError('invalid_gzip_document') from None
        else:
            decoded = bytes(wire)
        if len(decoded) > self.max_decoded_bytes:
            raise FeedError('download_decoded_size_exceeded')
        return decoded


class BulkFeeds:
    def __init__(self, gateway: FeedGateway, storage: FeedStorage, *,
                 eligibility: Eligibility | None = None, validate_item: ItemValidator | None = None):
        self.gateway = gateway
        self.storage = storage
        self.eligibility = eligibility
        self.validate_item = validate_item

    def _identity(self, subject: str, region: str) -> tuple[str, str]:
        if region not in {'NA', 'EU', 'FE'}:
            raise FeedError('invalid_region')
        company = self.gateway.store.identity(subject)['company']
        connections = [c for c in self.gateway.store.connections(subject)
                       if c['provider'] == 'seller' and c['region'] == region and c['active']]
        if len(connections) != 1:
            raise Blocked('one_active_regional_seller_connection_required')
        return company, _text(connections[0]['external_id'], 'seller_id')

    async def prepare(self, subject: str, region: str, marketplace_id: str,
                      messages: Sequence[Mapping[str, Any]]) -> PreparedFeed:
        company, seller = self._identity(subject, region)
        market = _text(marketplace_id, 'marketplace_id', 30)
        await self.gateway.ensure_market(subject, region, market)
        if not isinstance(messages, (list, tuple)):
            raise FeedError('messages_array_required')
        _validate_messages(list(messages), market)
        # Serialize immediately to detach mutable caller objects and reject NaN.
        try:
            envelope = {'header': {'sellerId': seller, 'version': '2.0',
                'report': {'includedData': ['issues'], 'apiVersion': '2021-08-01'}},
                'messages': messages}
            content = bytearray()
            encoder = json.JSONEncoder(ensure_ascii=False, allow_nan=False, separators=(',', ':'), sort_keys=True)
            for fragment in encoder.iterencode(envelope):
                chunk = fragment.encode('utf-8')
                if len(content) + len(chunk) > MAX_DOCUMENT_BYTES:
                    raise FeedError('document_size_exceeded')
                content.extend(chunk)
            content = bytes(content)
        except (TypeError, ValueError, RecursionError):
            raise FeedError('invalid_json_feed') from None
        data = _load(content, MAX_DOCUMENT_BYTES)
        mapping = _validate_messages(data['messages'], market)
        prepared = PreparedFeed(company, region, market, seller, content,
                                hashlib.sha256(content).hexdigest(), mapping)
        await self._check(subject, prepared, mutation=True)
        return prepared

    async def _check(self, subject: str, feed: PreparedFeed, *, mutation: bool = False) -> dict:
        company, seller = self._identity(subject, feed.region)
        if (company, seller) != (feed.company, feed.seller_id):
            raise Blocked('feed_identity_changed')
        if hashlib.sha256(feed.content).hexdigest() != feed.sha256:
            raise FeedError('feed_content_digest_mismatch')
        data = _load(feed.content, MAX_DOCUMENT_BYTES)
        if data.get('header', {}).get('sellerId') != seller or data['header'].get('version') != '2.0':
            raise FeedError('feed_header_identity_mismatch')
        if _validate_messages(data.get('messages'), feed.marketplace_id) != feed.message_skus:
            raise FeedError('feed_message_mapping_mismatch')
        await self.gateway.ensure_market(subject, feed.region, feed.marketplace_id)
        if mutation:
            if self.eligibility is None or self.validate_item is None:
                raise Blocked('bulk_eligibility_and_product_schema_validation_required')
            if await self.eligibility(subject, feed.region, feed.marketplace_id, data['messages']) is not True:
                raise Blocked('bulk_feed_not_eligible')
            for message in data['messages']:
                if self.validate_item(message, feed.marketplace_id) is not True:
                    raise Blocked('bulk_product_schema_not_validated')
        return data

    def _before_send(self, subject: str, feed: PreparedFeed, callback):
        def check():
            if self._identity(subject, feed.region) != (feed.company, feed.seller_id):
                raise Blocked('feed_identity_changed')
            if callback is not None:
                callback()
        return check

    async def create_document(self, subject: str, feed: PreparedFeed, *, before_send=None) -> FeedDocument:
        await self._check(subject, feed, mutation=True)
        data = await self.gateway.request(subject, 'seller', feed.region, 'POST', BASE + '/documents',
            body={'contentType': CONTENT_TYPE}, before_send=self._before_send(subject, feed, before_send))
        try:
            document_id = _text(data.get('feedDocumentId'), 'document_id', 500)
            url = validate_presigned_url(data.get('url'))
        except (FeedError, AttributeError):
            raise UncertainWrite('feed_document_response_requires_reconciliation') from None
        return FeedDocument(document_id, feed.sha256, url)

    async def upload(self, subject: str, feed: PreparedFeed, document: FeedDocument) -> UploadedFeed:
        await self._check(subject, feed, mutation=True)
        if not isinstance(document, FeedDocument) or document.sha256 != feed.sha256:
            raise FeedError('feed_document_binding_mismatch')
        _text(document.document_id, 'document_id', 500)
        self._before_send(subject, feed, None)()
        await self.storage.upload(validate_presigned_url(document.url), feed.content)
        return UploadedFeed(document.document_id, feed.sha256)

    async def submit(self, subject: str, feed: PreparedFeed, uploaded: UploadedFeed, *, before_send=None) -> FeedSubmission:
        await self._check(subject, feed, mutation=True)
        if not isinstance(uploaded, UploadedFeed) or uploaded.sha256 != feed.sha256:
            raise FeedError('uploaded_feed_binding_required')
        _text(uploaded.document_id, 'document_id', 500)
        data = await self.gateway.request(subject, 'seller', feed.region, 'POST', BASE + '/feeds',
            body={'feedType': 'JSON_LISTINGS_FEED', 'marketplaceIds': [feed.marketplace_id],
                  'inputFeedDocumentId': uploaded.document_id}, before_send=self._before_send(subject, feed, before_send))
        try:
            feed_id = _text(data.get('feedId'), 'feed_id', 500)
        except (FeedError, AttributeError):
            raise UncertainWrite('feed_submission_response_requires_reconciliation') from None
        return FeedSubmission(feed_id, uploaded.document_id, feed.sha256)

    def _submission(self, feed: PreparedFeed, submission: FeedSubmission) -> None:
        if not isinstance(submission, FeedSubmission) or submission.sha256 != feed.sha256:
            raise FeedError('feed_submission_binding_mismatch')
        _text(submission.feed_id, 'feed_id', 500)

    async def get_status(self, subject: str, feed: PreparedFeed, submission: FeedSubmission) -> FeedStatus:
        await self._check(subject, feed)
        self._submission(feed, submission)
        data = await self.gateway.request(subject, 'seller', feed.region, 'GET',
            BASE + '/feeds/' + quote(submission.feed_id, safe=''))
        if (not isinstance(data, dict) or data.get('feedId') != submission.feed_id
                or data.get('feedType') != 'JSON_LISTINGS_FEED' or data.get('marketplaceIds') != [feed.marketplace_id]
                or data.get('processingStatus') not in {'IN_QUEUE', 'IN_PROGRESS', *TERMINAL}):
            raise FeedError('invalid_feed_status_response')
        result_id = data.get('resultFeedDocumentId')
        if result_id is not None:
            _text(result_id, 'result_document_id', 500)
        return FeedStatus(submission.feed_id, data['processingStatus'], result_id)

    async def get_result(self, subject: str, feed: PreparedFeed, submission: FeedSubmission,
                         status: FeedStatus) -> FeedResult:
        await self._check(subject, feed)
        self._submission(feed, submission)
        if not isinstance(status, FeedStatus) or status.feed_id != submission.feed_id or not status.terminal:
            raise FeedError('terminal_feed_status_required')
        if not status.result_document_id:
            return _unknown_result(feed, submission.feed_id)
        data = await self.gateway.request(subject, 'seller', feed.region, 'GET',
            BASE + '/documents/' + quote(status.result_document_id, safe=''),
            params={'enableContentEncodingUrlHeader': 'false'})
        if not isinstance(data, dict) or data.get('feedDocumentId') != status.result_document_id:
            raise FeedError('result_document_identity_mismatch')
        content = await self.storage.download(validate_presigned_url(data.get('url')),
                                               compression=data.get('compressionAlgorithm'))
        return parse_processing_report(content, feed, submission.feed_id,
                                       fatal=status.processing_status != 'DONE')


def _unknown_result(feed: PreparedFeed, feed_id: str) -> FeedResult:
    return FeedResult(feed_id, tuple(ItemOutcome(mid, sku, 'unknown', 'reconcile')
                                    for mid, sku in feed.message_skus), {}, ())


def parse_processing_report(content: bytes, feed: PreparedFeed, feed_id: str, *, fatal: bool = False) -> FeedResult:
    """Infer accepted IDs only when counts and message-level errors reconcile.

    A FATAL feed may apply some operations. It must never be replayed wholesale.
    """
    data = _load(content, MAX_RESULT_BYTES)
    header, summary, issues = data.get('header'), data.get('summary'), data.get('issues')
    if (not isinstance(header, dict) or header.get('sellerId') != feed.seller_id
            or header.get('feedId') != feed_id or header.get('version') != '2.0'):
        raise FeedError('processing_report_identity_mismatch')
    if not isinstance(summary, dict) or not isinstance(issues, list) or len(issues) > 100_000:
        raise FeedError('invalid_processing_report')
    for key in ('errors', 'warnings', 'messagesProcessed', 'messagesAccepted', 'messagesInvalid'):
        _integer(summary.get(key), 'summary_' + key)
    mapping = dict(feed.message_skus)
    sku_ids = {sku: mid for mid, sku in feed.message_skus}
    by_id: dict[int, list[dict]] = {mid: [] for mid in mapping}
    feed_issues, invalid_ids = [], set()
    for issue in issues:
        if not isinstance(issue, dict) or issue.get('severity') not in {'ERROR', 'WARNING', 'INFO'}:
            raise FeedError('invalid_processing_issue')
        _text(issue.get('message'), 'issue_message', MAX_RESULT_BYTES)
        mid, sku = issue.get('messageId'), issue.get('sku')
        if mid is not None:
            _integer(mid, 'issue_message_id', 1)
            if mid not in mapping or (sku is not None and sku != mapping[mid]):
                raise FeedError('processing_issue_mapping_mismatch')
        elif sku is not None:
            if not isinstance(sku, str) or sku not in sku_ids:
                raise FeedError('processing_issue_mapping_mismatch')
            # Official schema allows absent messageId for feed-level issues; SKU
            # alone is insufficient to claim a definite message rejection.
        if mid is None:
            feed_issues.append(issue)
        else:
            by_id[mid].append(issue)
            if issue['severity'] == 'ERROR':
                invalid_ids.add(mid)
    reconciled = (not fatal and not any(x['severity'] == 'ERROR' for x in feed_issues)
                  and summary['messagesProcessed'] == len(mapping)
                  and summary['messagesAccepted'] + summary['messagesInvalid'] == len(mapping)
                  and summary['messagesInvalid'] == len(invalid_ids)
                  and summary['errors'] == sum(x['severity'] == 'ERROR' for x in issues))
    outcomes = []
    for mid, sku in feed.message_skus:
        if mid in invalid_ids:
            state, action = 'invalid', 'correct_before_retry'
        elif reconciled:
            state, action = 'accepted', 'verify_listing'
        else:
            state, action = 'unknown', 'reconcile'
        outcomes.append(ItemOutcome(mid, sku, state, action, tuple(by_id[mid])))
    return FeedResult(feed_id, tuple(outcomes), summary, tuple(feed_issues))
