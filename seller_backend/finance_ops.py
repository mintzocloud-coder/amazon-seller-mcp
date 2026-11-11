"""Bounded, tenant-scoped read-only SP-API Finances adapters.

Gateway owns authentication, host selection, authorization, and quotas. One call
returns one page; amounts and currency codes remain unaggregated provider data.
"""
import copy
import json
import re
from datetime import datetime, timedelta, timezone
from .errors import Rejected, Retryable

_CURRENT = '/finances/2024-06-19/transactions'
_GROUP = r'[A-Za-z0-9_-]{1,256}'
_ORDER = r'[0-9]{3}-[0-9]{7}-[0-9]{7}'
_OPERATIONS = (
    ('listTransactions', _CURRENT, 10),
    ('listFinancialEventGroups', '/finances/v0/financialEventGroups', 30),
    ('listFinancialEvents', '/finances/v0/financialEvents', 30),
    ('listFinancialEventsByGroupId', '/finances/v0/financialEventGroups/' + _GROUP + '/financialEvents', 30),
    ('listFinancialEventsByOrderId', '/finances/v0/orders/' + _ORDER + '/financialEvents', 30),
)


def operation_descriptor(method, path):
    """Exact GET allowlist; documented default quotas, not account guarantees."""
    if method != 'GET' or not isinstance(path, str):
        return None
    for name, pattern, burst in _OPERATIONS:
        if re.fullmatch(pattern, path):
            return {'operation': name, 'rate': .5, 'burst': burst,
                    'read_only': True, 'quota_source': 'documented_default'}
    return None


def _text(value, name, limit=256, pattern=None):
    if not isinstance(value, str) or not 1 <= len(value) <= limit or any(ord(c) < 33 or ord(c) == 127 for c in value):
        raise ValueError('Invalid ' + name)
    if pattern is not None and not re.fullmatch(pattern, value):
        raise ValueError('Invalid ' + name)
    return value


def _fields(payload, allowed, required=()):
    if not isinstance(payload, dict) or set(payload) - ({'region'} | set(allowed)):
        raise ValueError('Unknown finance operation fields')
    if not {'region', *required} <= set(payload):
        raise ValueError('Required finance operation field missing')
    if not isinstance(payload['region'], str) or payload['region'] not in {'NA', 'EU', 'FE'}:
        raise ValueError('Invalid Amazon region')


def _date(value):
    _text(value, 'timestamp', 40, r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})')
    try:
        date = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('ISO 8601 timestamp required') from None
    if date >= datetime.now(timezone.utc) - timedelta(minutes=2):
        raise ValueError('Finance timestamp must be more than two minutes old')
    return date


def _dates(payload, start='posted_after', end='posted_before', required=False):
    if required and start not in payload:
        raise ValueError('Finance start timestamp required')
    if end in payload and start not in payload:
        raise ValueError('Finance end requires start timestamp')
    if start not in payload:
        return
    after = _date(payload[start])
    before = _date(payload[end]) if end in payload else datetime.now(timezone.utc) - timedelta(minutes=2)
    if not after < before or before - after > timedelta(days=180):
        raise ValueError('Finance date range must be positive and at most 180 days')


def _query(payload, mapping):
    result = {wire: payload[key] for key, wire in mapping.items() if key in payload}
    if 'next_token' in payload:
        result['nextToken' if 'postedAfter' in mapping.values() else 'NextToken'] = _text(payload['next_token'], 'next token', 8192)
    if 'max_results_per_page' in payload:
        size = payload['max_results_per_page']
        if type(size) is not int or not 1 <= size <= 100:
            raise ValueError('Finance page size must be between 1 and 100')
        result['MaxResultsPerPage'] = size
    return result


class FinanceOperations:
    def __init__(self, gateway):
        self.gateway = gateway

    async def _read(self, subject, payload, path, params):
        # No credentials, company IDs, headers, endpoints or provider kwargs
        # originate from caller data. No tokens/results cached across subjects.
        if 'marketplace_id' in payload:
            await self.gateway.ensure_market(subject, payload['region'], payload['marketplace_id'])
        try:
            response = await self.gateway.request(subject, 'seller', payload['region'], 'GET', path, params=params)
        except Retryable as exc:
            raise Retryable('finance_provider_retryable', delay=exc.delay) from None
        except Rejected:
            raise Rejected('finance_provider_rejected') from None
        if not isinstance(response, dict) or response.get('errors'):
            raise Rejected('finance_provider_response_invalid')
        data = response.get('payload')
        if not isinstance(data, dict):
            raise Rejected('finance_provider_response_invalid')
        # Bound both provider shape and response size; no automatic page expansion.
        try:
            wire = json.dumps(response, allow_nan=False)
        except (ValueError, TypeError, RecursionError):
            raise Rejected('finance_provider_response_invalid') from None
        if len(wire.encode()) > 10 * 1024 * 1024:
            raise Rejected('finance_provider_response_too_large')
        token = data.get('nextToken', data.get('NextToken'))
        if token is not None:
            try:
                _text(token, 'provider next token', 8192)
            except ValueError:
                raise Rejected('finance_provider_response_invalid') from None
        transactions = data.get('transactions', [])
        if path == _CURRENT and (not isinstance(transactions, list) or len(transactions) > 10000):
            raise Rejected('finance_provider_response_invalid')
        if path == _CURRENT:
            for row in transactions:
                if not isinstance(row, dict) or ('sellingPartnerMetadata' in row and not isinstance(row['sellingPartnerMetadata'], dict)):
                    raise Rejected('finance_provider_response_invalid')
                seller = row.get('sellingPartnerMetadata', {}).get('sellingPartnerId')
                if seller is not None:
                    try:
                        _text(seller, 'provider seller ID', 256)
                    except ValueError:
                        raise Rejected('finance_provider_response_invalid') from None
        # Provider metadata must never introduce a different connected seller.
        store = getattr(self.gateway, 'store', None)
        if path == _CURRENT and store is not None:
            sellers = {c['external_id'] for c in store.connections(subject)
                       if c['provider'] == 'seller' and c['region'] == payload['region'] and c['active']}
            for row in transactions:
                seller = row.get('sellingPartnerMetadata', {}).get('sellingPartnerId')
                if seller is not None and seller not in sellers:
                    raise Rejected('finance_seller_mismatch')
        warnings = ['Financial data can omit orders from the last 48 hours.',
                    'One page only; use next_token with the same filters, even after an empty page.',
                    'Amounts retain their original currencies and are not aggregated.']
        if path == _CURRENT and 'marketplace_id' not in payload:
            warnings.append('Seller account scope across marketplaces; marketplace filter is omitted (needed for US MFN orders).')
        if path != _CURRENT:
            warnings.append('Legacy v0 events exclude deferred events until released; group event history is limited to two years.')
        return {'api_version': '2024-06-19' if path == _CURRENT else 'v0',
                'region': payload['region'], 'data': copy.deepcopy(data), 'next_token': token,
                'warnings': warnings, 'provider_warnings': copy.deepcopy(response.get('warnings', []))}

    async def list_transactions(self, subject, payload: dict) -> dict:
        _fields(payload, {'posted_after', 'posted_before', 'marketplace_id', 'transaction_status',
                          'related_identifier_name', 'related_identifier_value', 'next_token'})
        related = 'related_identifier_name' in payload
        if related != ('related_identifier_value' in payload):
            raise ValueError('Related identifier name and value required together')
        if related:
            name = payload['related_identifier_name']
            if name not in ('FINANCIAL_EVENT_GROUP_ID', 'ORDER_ID'):
                raise ValueError('Unsupported related identifier name')
            _text(payload['related_identifier_value'], 'related identifier', 256,
                  _ORDER if name == 'ORDER_ID' else _GROUP)
        _dates(payload, required=not related)
        if 'transaction_status' in payload and payload['transaction_status'] not in ('DEFERRED', 'RELEASED', 'DEFERRED_RELEASED'):
            raise ValueError('Unsupported transaction status')
        if 'marketplace_id' in payload:
            _text(payload['marketplace_id'], 'marketplace ID', 50, r'[A-Z0-9]+')
        params = _query(payload, {'posted_after': 'postedAfter', 'posted_before': 'postedBefore',
                                 'marketplace_id': 'marketplaceId', 'transaction_status': 'transactionStatus',
                                 'related_identifier_name': 'relatedIdentifierName', 'related_identifier_value': 'relatedIdentifierValue'})
        return await self._read(subject, payload, _CURRENT, params)

    async def list_financial_event_groups(self, subject, payload: dict) -> dict:
        _fields(payload, {'started_after', 'started_before', 'max_results_per_page', 'next_token'}, {'started_after'})
        _dates(payload, 'started_after', 'started_before', required=True)
        params = _query(payload, {'started_after': 'FinancialEventGroupStartedAfter', 'started_before': 'FinancialEventGroupStartedBefore'})
        return await self._read(subject, payload, '/finances/v0/financialEventGroups', params)

    async def list_financial_events(self, subject, payload: dict) -> dict:
        _fields(payload, {'posted_after', 'posted_before', 'max_results_per_page', 'next_token'}, {'posted_after'})
        _dates(payload, required=True)
        params = _query(payload, {'posted_after': 'PostedAfter', 'posted_before': 'PostedBefore'})
        return await self._read(subject, payload, '/finances/v0/financialEvents', params)

    async def list_financial_events_by_group(self, subject, payload: dict) -> dict:
        # 2026-11-05 (sequential Test 044): callers guessed 'financial_event_group_id'
        # and 'group_id' because the tool schema never documented the key, and both
        # guesses failed validation. Accept those aliases for the canonical
        # 'event_group_id'; conflicting values fail closed instead of silently
        # picking one.
        payload = dict(payload)
        supplied = [payload[key] for key in ('event_group_id', 'financial_event_group_id', 'group_id') if key in payload]
        if any(value != supplied[0] for value in supplied[1:]):
            raise ValueError('Conflicting finance operation fields')
        if 'event_group_id' not in payload and supplied:
            payload['event_group_id'] = supplied[0]
        for alias in ('financial_event_group_id', 'group_id'):
            payload.pop(alias, None)
        _fields(payload, {'event_group_id', 'posted_after', 'posted_before', 'max_results_per_page', 'next_token'}, {'event_group_id'})
        group = _text(payload['event_group_id'], 'event group ID', 256, _GROUP)
        _dates(payload)
        params = _query(payload, {'posted_after': 'PostedAfter', 'posted_before': 'PostedBefore'})
        return await self._read(subject, payload, '/finances/v0/financialEventGroups/' + group + '/financialEvents', params)

    async def list_financial_events_by_order(self, subject, payload: dict) -> dict:
        _fields(payload, {'order_id', 'max_results_per_page', 'next_token'}, {'order_id'})
        order = _text(payload['order_id'], 'Amazon order ID', 19, _ORDER)
        return await self._read(subject, payload, '/finances/v0/orders/' + order + '/financialEvents', _query(payload, {}))
