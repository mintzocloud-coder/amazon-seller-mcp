"""Verified, bounded Seller API read adapters.

Only Gateway resolves tenant credentials and fixed SP-API destinations. Report
URLs are accepted exclusively from an authenticated getReportDocument response.
Presigned URLs and report contents are never written to disk by this module.
"""
import asyncio
import base64
import ipaddress
import math
import re
import zlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlsplit

import httpx
from .errors import Rejected, Retryable


# Default operation quotas, not a promise of account-specific throughput.
# Root Gateway should use operation_descriptor before broad prefix matching.
OPERATIONS = (
    ('searchOrders', 'GET', r'/orders/2026-01-01/orders', .0056, 20),
    ('getOrder', 'GET', r'/orders/2026-01-01/orders/[^/?#]+', .5, 30),
    ('searchCatalogItems', 'GET', r'/catalog/2022-04-01/items', 2, 2),
    ('getCatalogItem', 'GET', r'/catalog/2022-04-01/items/[A-Z0-9]{10}', 2, 2),
    ('getItemOffers', 'GET', r'/products/pricing/v0/items/[A-Z0-9]{10}/offers', .5, 1),
    ('getMyFeesEstimateForASIN', 'POST', r'/products/fees/v0/items/[A-Z0-9]{10}/feesEstimate', 1, 2),
    ('getReports', 'GET', r'/reports/2021-06-30/reports', .0222, 10),
    ('getReport', 'GET', r'/reports/2021-06-30/reports/[^/?#]+', 2, 15),
    ('getReportDocument', 'GET', r'/reports/2021-06-30/documents/[^/?#]+', .0167, 15),
)


def operation_descriptor(method, path):
    """Return a fresh quota descriptor for a verified method/path, else None."""
    if not isinstance(path, str):
        return None
    for name, verb, pattern, rate, burst in OPERATIONS:
        if method == verb and re.fullmatch(pattern, path):
            return {'operation': name, 'rate': rate, 'burst': burst}
    return None


_LISTING_ROLES = ('Inventory and Order Tracking', 'Pricing', 'Product Listing', 'Direct to Consumer Shipping (Restricted)')
REPORT_TYPES = {
    name: {'restricted': False, 'roles': _LISTING_ROLES, 'regions': ('NA', 'EU', 'FE')}
    for name in (
        'GET_FLAT_FILE_OPEN_LISTINGS_DATA', 'GET_MERCHANT_LISTINGS_ALL_DATA',
        'GET_MERCHANT_LISTINGS_DATA', 'GET_MERCHANT_LISTINGS_DATA_BACK_COMPAT',
        'GET_MERCHANT_LISTINGS_DATA_LITE', 'GET_MERCHANT_LISTINGS_DATA_LITER',
        'GET_MERCHANT_CANCELLED_LISTINGS_DATA')
}
REPORT_TYPES['GET_MERCHANT_LISTINGS_INACTIVE_DATA'] = {
    'restricted': False, 'roles': ('Inventory and Order Tracking', 'Pricing', 'Product Listing'), 'regions': ('NA', 'EU', 'FE')}
REPORT_TYPES['GET_MERCHANTS_LISTINGS_FYP_REPORT'] = {
    'restricted': False, 'roles': ('Product Listing',), 'regions': ('NA', 'EU', 'FE')}
# Analyzer-supported types (report_analytics REPORT_TYPES): the analysis
# tools download these via _document, so the download gate must admit them.
# Their absence here made EVERY analyze call fail with report_type_unsupported
# before any download — the analyzer existed but could never run.
REPORT_TYPES['GET_FBA_FULFILLMENT_CUSTOMER_RETURNS_DATA'] = {
    'restricted': False, 'roles': _LISTING_ROLES, 'regions': ('NA', 'EU', 'FE')}
REPORT_TYPES['GET_SALES_AND_TRAFFIC_REPORT'] = {
    'restricted': False, 'roles': _LISTING_ROLES, 'regions': ('NA', 'EU', 'FE')}
REPORT_TYPES['GET_V2_SETTLEMENT_REPORT_DATA_FLAT_FILE_V2'] = {
    'restricted': False, 'roles': _LISTING_ROLES, 'regions': ('NA', 'EU', 'FE')}
REPORT_TYPES['GET_V2_SETTLEMENT_REPORT_DATA_FLAT_FILE'] = {
    'restricted': False, 'roles': _LISTING_ROLES, 'regions': ('NA', 'EU', 'FE')}
for _name, _role, _regions in (
    ('GET_FLAT_FILE_ACTIONABLE_ORDER_DATA_SHIPPING', 'Direct to Consumer Shipping (Restricted)', ('NA', 'EU', 'FE')),
    ('GET_ORDER_REPORT_DATA_SHIPPING', 'Direct to Consumer Shipping (Restricted)', ('NA', 'EU', 'FE')),
    ('GET_FLAT_FILE_ORDER_REPORT_DATA_SHIPPING', 'Direct to Consumer Shipping (Restricted)', ('NA', 'EU', 'FE')),
    ('GET_ORDER_REPORT_DATA_INVOICING', 'Tax Invoicing (Restricted)', ('EU',)),
    ('GET_FLAT_FILE_ORDER_REPORT_DATA_INVOICING', 'Tax Invoicing (Restricted)', ('EU',)),
    ('GET_ORDER_REPORT_DATA_TAX', 'Tax Remittance (Restricted)', ('NA',)),
    ('GET_FLAT_FILE_ORDER_REPORT_DATA_TAX', 'Tax Remittance (Restricted)', ('NA',)),
):
    REPORT_TYPES[_name] = {'restricted': True, 'roles': (_role,), 'regions': _regions}

_ORDER_DATA = {'PROCEEDS', 'EXPENSE', 'PROMOTION', 'CANCELLATION', 'FULFILLMENT', 'PACKAGES'}
_ORDER_STATUSES = {'PENDING_AVAILABILITY', 'PENDING', 'UNSHIPPED', 'PARTIALLY_SHIPPED', 'SHIPPED', 'CANCELLED', 'UNFULFILLABLE'}
_CATALOG_DATA = {'attributes', 'classifications', 'dimensions', 'identifiers', 'images', 'productTypes', 'relationships', 'salesRanks', 'summaries'}
_CONDITIONS = {'New', 'Used', 'Collectible', 'Refurbished', 'Club'}
_REPORT_STATUSES = {'CANCELLED', 'DONE', 'FATAL', 'IN_PROGRESS', 'IN_QUEUE'}
_BASE = {'region', 'marketplace_id'}


def _fields(payload, allowed, required=()):
    if not isinstance(payload, dict) or set(payload) - (_BASE | set(allowed)):
        raise ValueError('Unknown operation fields')
    if any(k not in payload for k in _BASE | set(required)):
        raise ValueError('Required operation field missing')
    if not isinstance(payload['region'], str) or payload['region'] not in {'NA', 'EU', 'FE'}:
        raise ValueError('Invalid Amazon region')
    _text(payload['marketplace_id'], 'marketplace_id', 50, r'[A-Z0-9]+')


def _text(value, name, maximum=1024, pattern=None):
    if not isinstance(value, str) or not 1 <= len(value) <= maximum or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError('Invalid ' + name)
    if pattern is not None and not re.fullmatch(pattern, value):
        raise ValueError('Invalid ' + name)
    return value


def _integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError('Integer outside operation bounds')
    return value


def _sequence(value, name, maximum, choices=None, item_maximum=255):
    if not isinstance(value, list) or not 1 <= len(value) <= maximum:
        raise ValueError('Invalid ' + name)
    values = [_text(x, name, item_maximum) for x in value]
    if len(set(values)) != len(values) or any(',' in x for x in values):
        raise ValueError('Ambiguous ' + name)
    if choices is not None and not set(values) <= choices:
        raise ValueError('Unsupported ' + name)
    return ','.join(values)


def _date(value):
    _text(value, 'timestamp', 50)
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('ISO 8601 timestamp required') from None
    if parsed.utcoffset() is None:
        raise ValueError('Timezone required')
    return parsed


def _amount(value):
    if isinstance(value, bool) or value is None or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError('Invalid monetary amount')
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0 or amount > Decimal('1000000000'):
            raise ValueError('Invalid monetary amount')
        result = float(amount)
        if not math.isfinite(result):
            raise ValueError('Invalid monetary amount')
        return result
    except (InvalidOperation, OverflowError):
        raise ValueError('Invalid monetary amount') from None


def _report_type(name, region):
    if not isinstance(name, str) or name not in REPORT_TYPES or region not in REPORT_TYPES[name]['regions']:
        raise Rejected('report_type_unsupported')
    return REPORT_TYPES[name]


def _check_order(order, marketplace):
    if not isinstance(order, dict) or not isinstance(order.get('salesChannel'), dict) or order['salesChannel'].get('marketplaceId') != marketplace:
        raise Rejected('order_marketplace_mismatch')
    # These datasets are intentionally unavailable until role/PII controls are wired.
    if 'buyer' in order or 'recipient' in order:
        raise Rejected('unexpected_restricted_order_data')


class SellerOperations:
    def __init__(self, gateway, *, download_hosts=(), transport=None,
                 max_wire_bytes=2 * 1024 * 1024, max_decoded_bytes=8 * 1024 * 1024,
                 max_compression_ratio=100, download_timeout_seconds=30):
        self.gateway = gateway
        if not isinstance(download_hosts, (list, tuple, set, frozenset)) or len(download_hosts) > 100:
            raise ValueError('Download hosts must be a bounded exact hostname sequence')
        self.download_hosts = frozenset(self._configured_host(x) for x in download_hosts)
        self.transport = transport
        self.max_wire_bytes = _integer(max_wire_bytes, 1, 16 * 1024 * 1024)
        self.max_decoded_bytes = _integer(max_decoded_bytes, 1, 32 * 1024 * 1024)
        self.max_compression_ratio = _integer(max_compression_ratio, 1, 1000)
        if isinstance(download_timeout_seconds, bool) or not isinstance(download_timeout_seconds, (int, float)) or not math.isfinite(download_timeout_seconds) or not 0 < download_timeout_seconds <= 120:
            raise ValueError('Bounded download deadline required')
        self.download_timeout_seconds = download_timeout_seconds

    @staticmethod
    def _configured_host(host):
        if not isinstance(host, str) or not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?', host) or '.' not in host or '..' in host:
            raise ValueError('Exact lowercase download hostname required')
        try:
            ipaddress.ip_address(host)
        except ValueError:
            # AWS-owned public storage namespaces plus an exact operator
            # allowlist avoid arbitrary DNS names and numeric-IP aliases.
            cloudfront = r'[a-z0-9][a-z0-9-]{0,62}\.cloudfront\.net'
            s3 = r'(?:[a-z0-9][a-z0-9.-]{0,61}\.)?s3(?:[.-](?:[a-z]{2}(?:-gov)?-[a-z]+-\d|external-1))?\.amazonaws\.com'
            if not (re.fullmatch(cloudfront, host) or re.fullmatch(s3, host)):
                raise ValueError('Verified AWS storage hostname required')
            return host
        raise ValueError('IP download destinations prohibited')

    async def _market(self, subject, payload):
        await self.gateway.ensure_market(subject, payload['region'], payload['marketplace_id'])

    async def _request(self, subject, payload, method, path, **kwargs):
        return await self.gateway.request(subject, 'seller', payload['region'], method, path, **kwargs)

    async def search_orders(self, subject, payload):
        _fields(payload, {'created_after', 'created_before', 'updated_after', 'updated_before', 'statuses', 'fulfilled_by', 'page_size', 'pagination_token', 'included_data'})
        created = 'created_after' in payload
        if created == ('updated_after' in payload) or (created and 'updated_before' in payload) or (not created and 'created_before' in payload):
            raise ValueError('Exactly one created or updated time range required')
        params = {'marketplaceIds': payload['marketplace_id']}
        start_key, end_key = ('created_after', 'created_before') if created else ('updated_after', 'updated_before')
        start = _date(payload[start_key])
        if start > datetime.now(timezone.utc) - timedelta(minutes=2):
            raise ValueError('Order start must be at least two minutes old')
        for key, provider_key in [('created_after', 'createdAfter'), ('created_before', 'createdBefore'), ('updated_after', 'lastUpdatedAfter'), ('updated_before', 'lastUpdatedBefore')]:
            if key in payload:
                parsed = _date(payload[key])
                if key == end_key and (parsed < start or parsed > datetime.now(timezone.utc) - timedelta(minutes=2)):
                    raise ValueError('Invalid order end time')
                params[provider_key] = payload[key]
        for key, provider_key, choices in [('statuses', 'fulfillmentStatuses', _ORDER_STATUSES), ('fulfilled_by', 'fulfilledBy', {'AMAZON', 'MERCHANT'}), ('included_data', 'includedData', _ORDER_DATA)]:
            if key in payload:
                params[provider_key] = _sequence(payload[key], key, len(choices), choices)
        if 'page_size' in payload:
            params['maxResultsPerPage'] = _integer(payload['page_size'], 1, 100)
        if 'pagination_token' in payload:
            params['paginationToken'] = _text(payload['pagination_token'], 'pagination_token', 4096)
        await self._market(subject, payload)
        result = await self._request(subject, payload, 'GET', '/orders/2026-01-01/orders', params=params)
        if not isinstance(result, dict) or not isinstance(result.get('orders'), list):
            raise Rejected('invalid_orders_response')
        for order in result['orders']:
            _check_order(order, payload['marketplace_id'])
        return result

    async def get_order(self, subject, payload):
        _fields(payload, {'order_id', 'included_data'}, {'order_id'})
        order_id = _text(payload['order_id'], 'order_id', 50, r'[A-Za-z0-9-]+')
        params = {}
        if 'included_data' in payload:
            params['includedData'] = _sequence(payload['included_data'], 'included_data', len(_ORDER_DATA), _ORDER_DATA)
        await self._market(subject, payload)
        result = await self._request(subject, payload, 'GET', '/orders/2026-01-01/orders/' + quote(order_id, safe=''), params=params)
        if not isinstance(result, dict) or not isinstance(result.get('order'), dict) or result['order'].get('orderId') != order_id:
            raise Rejected('invalid_order_response')
        _check_order(result['order'], payload['marketplace_id'])
        return result

    def _catalog_params(self, payload):
        params = {'marketplaceIds': payload['marketplace_id']}
        if 'included_data' in payload:
            params['includedData'] = _sequence(payload['included_data'], 'included_data', len(_CATALOG_DATA), _CATALOG_DATA)
        if 'locale' in payload:
            params['locale'] = _text(payload['locale'], 'locale', 35, r'[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8}){0,3}')
        return params

    async def search_catalog(self, subject, payload):
        _fields(payload, {'keywords', 'identifiers', 'identifier_type', 'included_data', 'locale', 'page_size', 'page_token'})
        if ('keywords' in payload) == ('identifiers' in payload):
            raise ValueError('Exactly one catalog search method required')
        params = self._catalog_params(payload)
        if 'keywords' in payload:
            if 'identifier_type' in payload:
                raise ValueError('Identifier type requires identifiers')
            params['keywords'] = _sequence(payload['keywords'], 'keywords', 20, item_maximum=200)
        else:
            params['identifiers'] = _sequence(payload['identifiers'], 'identifiers', 20)
            # SKU search needs a verified seller ID; absent from this initial adapter.
            if not isinstance(payload.get('identifier_type'), str) or payload['identifier_type'] not in {'ASIN', 'EAN', 'GTIN', 'ISBN', 'JAN', 'MINSAN', 'UPC'}:
                raise ValueError('Supported identifier type required')
            params['identifiersType'] = payload['identifier_type']
        if 'page_size' in payload:
            params['pageSize'] = _integer(payload['page_size'], 1, 20)
        if 'page_token' in payload:
            params['pageToken'] = _text(payload['page_token'], 'page_token', 4096)
        await self._market(subject, payload)
        return await self._request(subject, payload, 'GET', '/catalog/2022-04-01/items', params=params)

    async def get_catalog_item(self, subject, payload):
        _fields(payload, {'asin', 'included_data', 'locale'}, {'asin'})
        asin = _text(payload['asin'], 'asin', 10, r'[A-Z0-9]{10}')
        params = self._catalog_params(payload)
        await self._market(subject, payload)
        return await self._request(subject, payload, 'GET', '/catalog/2022-04-01/items/' + asin, params=params)

    async def get_item_offers(self, subject, payload):
        _fields(payload, {'asin', 'condition', 'customer_type'}, {'asin'})
        asin = _text(payload['asin'], 'asin', 10, r'[A-Z0-9]{10}')
        condition = payload.get('condition', 'New')
        customer = payload.get('customer_type', 'Consumer')
        if not isinstance(condition, str) or condition not in _CONDITIONS or not isinstance(customer, str) or customer not in {'Consumer', 'Business'}:
            raise ValueError('Invalid offer condition/customer type')
        await self._market(subject, payload)
        return await self._request(subject, payload, 'GET', '/products/pricing/v0/items/' + asin + '/offers',
                                   params={'MarketplaceId': payload['marketplace_id'], 'ItemCondition': condition, 'CustomerType': customer})

    async def estimate_fees(self, subject, payload):
        _fields(payload, {'asin', 'currency', 'price', 'shipping', 'amazon_fulfilled', 'identifier'}, {'asin', 'currency', 'price', 'amazon_fulfilled', 'identifier'})
        asin = _text(payload['asin'], 'asin', 10, r'[A-Z0-9]{10}')
        currency = _text(payload['currency'], 'currency', 3, r'[A-Z]{3}')
        if type(payload['amazon_fulfilled']) is not bool:
            raise ValueError('amazon_fulfilled must be boolean')
        price = {'ListingPrice': {'CurrencyCode': currency, 'Amount': _amount(payload['price'])}}
        if 'shipping' in payload:
            price['Shipping'] = {'CurrencyCode': currency, 'Amount': _amount(payload['shipping'])}
        request = {'MarketplaceId': payload['marketplace_id'], 'IsAmazonFulfilled': payload['amazon_fulfilled'],
                   'Identifier': _text(payload['identifier'], 'identifier', 100), 'PriceToEstimateFees': price}
        await self._market(subject, payload)
        return await self._request(subject, payload, 'POST', '/products/fees/v0/items/' + asin + '/feesEstimate', body={'FeesEstimateRequest': request})

    async def list_reports(self, subject, payload):
        _fields(payload, {'report_types', 'statuses', 'page_size', 'created_since', 'created_until', 'next_token'})
        if 'next_token' in payload:
            if set(payload) - (_BASE | {'next_token'}):
                raise ValueError('next_token must be the only report filter')
            params = {'nextToken': _text(payload['next_token'], 'next_token', 4096)}
        else:
            types = payload.get('report_types')
            params = {'marketplaceIds': payload['marketplace_id'], 'reportTypes': _sequence(types, 'report_types', 10)}
            for name in types:
                _report_type(name, payload['region'])
            if 'statuses' in payload:
                params['processingStatuses'] = _sequence(payload['statuses'], 'statuses', 5, _REPORT_STATUSES)
            if 'page_size' in payload:
                params['pageSize'] = _integer(payload['page_size'], 1, 100)
            for key, provider_key in [('created_since', 'createdSince'), ('created_until', 'createdUntil')]:
                if key in payload:
                    _date(payload[key]); params[provider_key] = payload[key]
            if 'created_since' in payload and 'created_until' in payload and _date(payload['created_since']) > _date(payload['created_until']):
                raise ValueError('Invalid report time range')
        await self._market(subject, payload)
        result = await self._request(subject, payload, 'GET', '/reports/2021-06-30/reports', params=params)
        if not isinstance(result, dict) or not isinstance(result.get('reports'), list):
            raise Rejected('invalid_reports_response')
        # Pagination tokens may originate in a previous context; recheck every row.
        for report in result['reports']:
            self._check_report(report, payload)
        return result

    @staticmethod
    def _check_report(report, payload):
        if not isinstance(report, dict) or not isinstance(report.get('marketplaceIds'), list) or not all(isinstance(x, str) for x in report['marketplaceIds']) or payload['marketplace_id'] not in report['marketplaceIds']:
            raise Rejected('report_marketplace_mismatch')
        _report_type(report.get('reportType'), payload['region'])

    async def get_report(self, subject, payload):
        _fields(payload, {'report_id'}, {'report_id'})
        report_id = _text(payload['report_id'], 'report_id', 255, r'[A-Za-z0-9_-]+')
        await self._market(subject, payload)
        result = await self._request(subject, payload, 'GET', '/reports/2021-06-30/reports/' + quote(report_id, safe=''))
        self._check_report(result, payload)
        if result.get('reportId') != report_id:
            raise Rejected('report_id_mismatch')
        return result

    async def _document(self, subject, payload):
        report = await self.get_report(subject, payload)
        if report.get('processingStatus') != 'DONE':
            raise Rejected('report_not_ready')
        try:
            doc_id = _text(report.get('reportDocumentId'), 'reportDocumentId', 1024, r'[A-Za-z0-9_.:-]+')
        except ValueError:
            raise Rejected('invalid_report_document_id') from None
        path = '/reports/2021-06-30/documents/' + quote(doc_id, safe='')
        params = {'enableContentEncodingUrlHeader': 'false'}
        if _report_type(report['reportType'], payload['region'])['restricted']:
            restricted = getattr(self.gateway, 'request_restricted', None)
            if restricted is None:
                raise Rejected('restricted_report_authorization_unavailable')
            document = await restricted(subject, payload['region'], 'GET', path, params=params)
        else:
            document = await self._request(subject, payload, 'GET', path, params=params)
        if not isinstance(document, dict) or document.get('reportDocumentId') != doc_id or not isinstance(document.get('url'), str):
            raise Rejected('invalid_report_document_response')
        if document.get('compressionAlgorithm') not in (None, 'GZIP'):
            raise Rejected('unsupported_report_compression')
        return report, document

    @staticmethod
    def _document_metadata(report, document):
        return {'report_id': report['reportId'], 'report_type': report['reportType'],
                'report_document_id': document['reportDocumentId'], 'compression': document.get('compressionAlgorithm')}

    async def get_report_document(self, subject, payload):
        report, document = await self._document(subject, payload)
        return self._document_metadata(report, document)

    def _download_url(self, url):
        if len(url) > 16384 or any(ord(c) < 33 or ord(c) == 127 for c in url) or '\\' in url:
            raise Rejected('report_download_destination_rejected')
        try:
            parsed = urlsplit(url)
            valid = (parsed.scheme == 'https' and parsed.hostname in self.download_hosts and
                     parsed.netloc == parsed.hostname and not parsed.username and not parsed.password and
                     parsed.port is None and not parsed.fragment)
        except (ValueError, TypeError):
            valid = False
        if not valid:
            host = ''
            try:
                host = urlsplit(url).hostname or ''
            except (ValueError, TypeError):
                host = ''
            # Log detail codes allow only alnum, '_' and '-', so the hostname is
            # logged with dots as dashes (decodable against the known S3/CloudFront
            # suffix patterns); never log the URL, query, or signature itself.
            if host and re.fullmatch(r'[a-z0-9.-]+', host):
                raise Rejected('report_download_destination_rejected-' + host.replace('.', '-'))
            raise Rejected('report_download_destination_rejected')
        return url

    async def download_report(self, subject, payload):
        report, document = await self._document(subject, payload)
        url = self._download_url(document['url'])
        compressed = document.get('compressionAlgorithm') == 'GZIP'
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS) if compressed else None
        output = bytearray()
        wire_size = 0
        content_type = ''
        try:
            # Separate unauthenticated client: never share token headers, cookies,
            # proxy configuration, redirects, or client auth with the API client.
            async with asyncio.timeout(self.download_timeout_seconds), httpx.AsyncClient(timeout=httpx.Timeout(30, connect=10), follow_redirects=False,
                                         trust_env=False, transport=self.transport) as client:
                async with client.stream('GET', url, headers={'Accept-Encoding': 'identity'}) as response:
                    if response.status_code == 429 or response.status_code >= 500:
                        raise Retryable('report_download_unavailable')
                    if response.status_code != 200:
                        raise Rejected('report_download_http_' + str(response.status_code))
                    encoding = response.headers.get('content-encoding', 'identity').lower()
                    if encoding not in {'identity', ''} and not (compressed and encoding == 'gzip'):
                        raise Rejected('report_download_encoding_rejected')
                    length = response.headers.get('content-length')
                    if length is not None:
                        try:
                            if int(length) < 0 or int(length) > self.max_wire_bytes:
                                raise Rejected('report_download_too_large')
                        except ValueError:
                            raise Rejected('report_download_invalid_length') from None
                    content_type = response.headers.get('content-type', 'application/octet-stream')[:200]
                    async for chunk in response.aiter_raw():
                        wire_size += len(chunk)
                        if wire_size > self.max_wire_bytes:
                            raise Rejected('report_download_too_large')
                        if decoder is not None:
                            decoded = decoder.decompress(chunk, self.max_decoded_bytes - len(output) + 1)
                        else:
                            decoded = chunk
                        output.extend(decoded)
                        if len(output) > self.max_decoded_bytes or (decoder is not None and decoder.unconsumed_tail):
                            raise Rejected('report_decoded_too_large')
                    if decoder is not None:
                        if not decoder.eof or decoder.unused_data:
                            raise Rejected('report_compression_invalid')
                        if len(output) > max(1, wire_size) * self.max_compression_ratio:
                            raise Rejected('report_compression_ratio_exceeded')
        except (httpx.TransportError, TimeoutError):
            raise Retryable('report_download_transport') from None
        except zlib.error:
            raise Rejected('report_compression_invalid') from None
        metadata = self._document_metadata(report, document)
        metadata.update({'byte_count': len(output), 'content_type': content_type})
        try:
            metadata.update({'encoding': 'utf-8', 'content': bytes(output).decode('utf-8-sig')})
        except UnicodeDecodeError:
            metadata.update({'encoding': 'base64', 'content': base64.b64encode(output).decode('ascii')})
        return metadata
