"""Exact-route SP-API fulfillment adapters; reads plus two family-dispatched writes.

Gateway alone selects company credentials and destination. IDs are locators, never
local authorization. Child reads validate the authenticated parent and marketplace.
No pagination loop, presigned download, or shipping purchase is exposed.
Dated note, 4 Nov 2026 (329 group A): operation_descriptor also routes the two
fulfillment-outbound PUTs (updateOrderStatus, updatePackage) so the family path
can dispatch them with its lease fence, authorization gate and readback
observation. No convenience adapter method is added for them — mutations go
through the family path only, never through this module's read helpers — and
live use still needs the Amazon Fulfillment role plus per-action approval.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Protocol

from .errors import Rejected

INBOUND = '/inbound/fba/2024-03-20'
OUTBOUND = '/fulfillment/outbound/2026-07-04'
_ID = r'[A-Za-z0-9-]{38}'
_ORDER = r'[A-Za-z0-9_.-]{1,40}'
OPERATIONS = (
    ('listInboundPlans', INBOUND + r'/inboundPlans', 2, 6),
    ('getInboundPlan', INBOUND + r'/inboundPlans/' + _ID, 2, 6),
    ('listInboundPlanItems', INBOUND + r'/inboundPlans/' + _ID + r'/items', 2, 6),
    ('getShipment', INBOUND + r'/inboundPlans/' + _ID + r'/shipments/' + _ID, 5, 6),
    ('listShipmentItems', INBOUND + r'/inboundPlans/' + _ID + r'/shipments/' + _ID + r'/items', 2, 30),
    ('getInboundOperationStatus', INBOUND + r'/operations/[A-Za-z0-9-]{36,38}', 5, 6),
    ('listOrders', OUTBOUND + r'/orders', 2, 30),
    ('getOrder', OUTBOUND + r'/orders/' + _ORDER, 2, 30),
)
# 329 group A, family-dispatched only (see module note): the pinned
# 2026-07-04 model answers both PUTs with 204 and no content, so the
# family readback (policy readback via getOrder) is observation only.
# updatePackage here is the fulfillment-outbound operation, never the
# External Fulfillment updatePackage of the same name.
WRITE_OPERATIONS = (
    ('updateOrderStatus', OUTBOUND + r'/orders/' + _ORDER + r'/status', 2, 30),
    ('updatePackage', OUTBOUND + r'/orders/' + _ORDER + r'/packages/' + _ORDER, 2, 30),
)


def operation_descriptor(method: str, path: str) -> dict | None:
    """Exact route whitelist and current default quotas; unknown routes fail closed."""
    if method not in {'GET', 'PUT'} or not isinstance(path, str):
        return None
    # HTTP clients normalize dot segments before sending. Reject them at the
    # route boundary as well as in the public adapter's identifier validation.
    if any(segment in {'.', '..'} for segment in path.split('/')):
        return None
    for name, pattern, rate, burst in OPERATIONS:
        if method == 'GET' and re.fullmatch(pattern, path):
            return {'operation': name, 'rate': rate, 'burst': burst, 'read_only': True}
    for name, pattern, rate, burst in WRITE_OPERATIONS:
        if method == 'PUT' and re.fullmatch(pattern, path):
            return {'operation': name, 'rate': rate, 'burst': burst, 'read_only': False}
    return None


class FulfillmentGateway(Protocol):
    async def ensure_market(self, subject: str, region: str, marketplace_id: str) -> None: ...
    async def request(self, subject: str, provider: str, region: str, method: str,
                      path: str, **kwargs: Any) -> dict: ...


def _text(value: Any, name: str, maximum: int, pattern: str | None = None) -> str:
    if (not isinstance(value, str) or not 1 <= len(value) <= maximum
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
            or (pattern is not None and re.fullmatch(pattern, value) is None)):
        raise ValueError('Invalid ' + name)
    return value


def _fields(payload: dict, allowed: set[str], required: set[str] | None = None,
            *, market: bool = True) -> None:
    base = {'region', 'marketplace_id'} if market else {'region'}
    if (not isinstance(payload, dict) or set(payload) - (base | allowed)
            or not (base | (required or set())) <= set(payload)):
        raise ValueError('Unknown or missing fulfillment operation field')
    if not isinstance(payload['region'], str) or payload['region'] not in {'NA', 'EU', 'FE'}:
        raise ValueError('Invalid Amazon region')
    if market:
        _text(payload['marketplace_id'], 'marketplace_id', 20, r'[A-Z0-9]+')


def _params(payload: dict, maximum: int) -> dict:
    result = {}
    if 'page_size' in payload:
        n = payload['page_size']
        if type(n) is not int or not 1 <= n <= maximum:
            raise ValueError('Invalid page_size')
        result['pageSize'] = n
    if 'pagination_token' in payload:
        result['paginationToken'] = _text(payload['pagination_token'], 'pagination_token', 1024)
    return result


def _object(value: Any) -> dict:
    if not isinstance(value, dict):
        raise Rejected('invalid_fulfillment_response')
    return value


def _rows(value: dict, key: str, maximum: int) -> list:
    rows = value.get(key)
    if not isinstance(rows, list) or len(rows) > maximum or any(not isinstance(x, dict) for x in rows):
        raise Rejected('invalid_fulfillment_response')
    return rows


def _pagination(value: dict, maximum: int = 1024) -> None:
    if 'pagination' in value:
        pagination = _object(value['pagination'])
        token = pagination.get('nextToken')
        if token is not None:
            try:
                _text(token, 'nextToken', maximum)
            except ValueError:
                raise Rejected('invalid_fulfillment_pagination') from None


def _plan_market(plan: dict, market: str) -> bool:
    markets = plan.get('marketplaceIds')
    if not isinstance(markets, list) or not markets or any(not isinstance(x, str) for x in markets):
        raise Rejected('invalid_inbound_plan_marketplaces')
    return market in markets


def _safe_strings(value: dict, fields: tuple[str, ...]) -> dict:
    """Fixed response allowlist: never forward arbitrary provider/contact data."""
    result = {}
    for key in fields:
        if key in value:
            try:
                result[key] = _text(value[key], key, 1024)
            except ValueError:
                raise Rejected('invalid_outbound_response') from None
    return result


def _safe_order(value: Any) -> dict:
    value = _object(value)
    result = _safe_strings(value, ('orderId', 'status', 'receiveTime', 'statusUpdateTime'))
    if 'orderId' not in result or 'status' not in result:
        raise Rejected('invalid_outbound_response')
    if 'shipments' in value:
        result['shipments'] = []
        for shipment in _rows(value, 'shipments', 1000):
            safe_shipment = _safe_strings(shipment, ('amazonShipmentId', 'status', 'shipTime', 'deliveryTime'))
            if 'packages' in shipment:
                safe_shipment['packages'] = []
                for package in _rows(shipment, 'packages', 1000):
                    safe_package = _safe_strings(package, ('packageId', 'status', 'deliveryTime'))
                    if 'tracking' in package:
                        tracking = _object(package['tracking'])
                        safe_tracking = {}
                        for carrier, fields in [('carrier', ('carrierCode', 'trackingNumber')),
                                                ('amazon', ('trackingNumber',))]:
                            if carrier in tracking:
                                safe_tracking[carrier] = _safe_strings(_object(tracking[carrier]), fields)
                        safe_package['tracking'] = safe_tracking
                    safe_shipment['packages'].append(safe_package)
            result['shipments'].append(safe_shipment)
    return result


class FulfillmentOperations:
    def __init__(self, gateway: FulfillmentGateway):
        self.gateway = gateway

    async def _read(self, subject: str, payload: dict, path: str, params: dict | None = None) -> dict:
        if operation_descriptor('GET', path) is None:
            raise Rejected('unsupported_fulfillment_operation')
        return _object(await self.gateway.request(subject, 'seller', payload['region'], 'GET', path, params=params or {}))

    async def _plan(self, subject: str, payload: dict) -> dict:
        await self.gateway.ensure_market(subject, payload['region'], payload['marketplace_id'])
        result = await self._read(subject, payload, INBOUND + '/inboundPlans/' + payload['inbound_plan_id'])
        if result.get('inboundPlanId') != payload['inbound_plan_id'] or not _plan_market(result, payload['marketplace_id']):
            raise Rejected('inbound_plan_scope_mismatch')
        return result

    @staticmethod
    def _plan_id(payload: dict) -> str:
        return _text(payload['inbound_plan_id'], 'inbound_plan_id', 38, _ID)

    @staticmethod
    def _shipment_id(payload: dict) -> str:
        return _text(payload['shipment_id'], 'shipment_id', 38, _ID)

    @staticmethod
    def _shipments(plan: dict) -> list:
        # Optional until placement is confirmed; only selected placement appears.
        shipments = _rows({'shipments': plan.get('shipments', [])}, 'shipments', 10000)
        ids = []
        for row in shipments:
            try:
                ids.append(_text(row.get('shipmentId'), 'shipmentId', 38, _ID))
            except ValueError:
                raise Rejected('invalid_inbound_shipment_summary') from None
        if len(ids) != len(set(ids)):
            raise Rejected('invalid_inbound_shipment_summary')
        return shipments

    async def list_inbound_plans(self, subject: str, payload: dict) -> dict:
        _fields(payload, {'page_size', 'pagination_token', 'status', 'sort_by', 'sort_order'})
        params = _params(payload, 30)
        for key, provider, choices in (
            ('status', 'status', {'ACTIVE', 'VOIDED', 'SHIPPED'}),
            ('sort_by', 'sortBy', {'LAST_UPDATED_TIME', 'CREATION_TIME'}),
            ('sort_order', 'sortOrder', {'ASC', 'DESC'}),
        ):
            if key in payload:
                if not isinstance(payload[key], str) or payload[key] not in choices:
                    raise ValueError('Invalid ' + key)
                params[provider] = payload[key]
        await self.gateway.ensure_market(subject, payload['region'], payload['marketplace_id'])
        result = await self._read(subject, payload, INBOUND + '/inboundPlans', params)
        rows = _rows(result, 'inboundPlans', payload.get('page_size', 10))
        _pagination(result)
        # Provider list is account/region wide. Scope locally, preserving the
        # provider cursor, including an empty local page with a nextToken.
        return {**result, 'inboundPlans': [row for row in rows if _plan_market(row, payload['marketplace_id'])]}

    async def get_inbound_plan(self, subject: str, payload: dict) -> dict:
        _fields(payload, {'inbound_plan_id'}, {'inbound_plan_id'})
        self._plan_id(payload)
        return await self._plan(subject, payload)

    async def list_inbound_plan_shipments(self, subject: str, payload: dict) -> dict:
        """Local getInboundPlan.shipments projection; no such provider list route."""
        plan = await self.get_inbound_plan(subject, payload)
        return {'inboundPlanId': plan['inboundPlanId'], 'shipments': self._shipments(plan)}

    async def list_inbound_plan_items(self, subject: str, payload: dict) -> dict:
        _fields(payload, {'inbound_plan_id', 'page_size', 'pagination_token'}, {'inbound_plan_id'})
        plan_id = self._plan_id(payload)
        params = _params(payload, 1000)
        await self._plan(subject, payload)
        result = await self._read(subject, payload, INBOUND + '/inboundPlans/' + plan_id + '/items', params)
        _rows(result, 'items', payload.get('page_size', 10)); _pagination(result)
        return result

    async def _shipment_parent(self, subject: str, payload: dict) -> None:
        plan = await self._plan(subject, payload)
        if payload['shipment_id'] not in {row['shipmentId'] for row in self._shipments(plan)}:
            raise Rejected('shipment_not_in_inbound_plan')

    async def get_shipment(self, subject: str, payload: dict) -> dict:
        _fields(payload, {'inbound_plan_id', 'shipment_id'}, {'inbound_plan_id', 'shipment_id'})
        plan_id, shipment_id = self._plan_id(payload), self._shipment_id(payload)
        await self._shipment_parent(subject, payload)
        result = await self._read(subject, payload, INBOUND + '/inboundPlans/' + plan_id + '/shipments/' + shipment_id)
        if result.get('shipmentId') != shipment_id:
            raise Rejected('shipment_id_mismatch')
        return result

    async def list_shipment_items(self, subject: str, payload: dict) -> dict:
        _fields(payload, {'inbound_plan_id', 'shipment_id', 'page_size', 'pagination_token'}, {'inbound_plan_id', 'shipment_id'})
        plan_id, shipment_id = self._plan_id(payload), self._shipment_id(payload)
        params = _params(payload, 1000)
        await self._shipment_parent(subject, payload)
        result = await self._read(subject, payload, INBOUND + '/inboundPlans/' + plan_id + '/shipments/' + shipment_id + '/items', params)
        _rows(result, 'items', payload.get('page_size', 10)); _pagination(result)
        return result

    async def get_inbound_operation_status(self, subject: str, payload: dict) -> dict:
        # Status has no marketplace/plan reference in Amazon's response schema.
        # Authorization is strictly the company-bound account credential at Gateway.
        _fields(payload, {'operation_id'}, {'operation_id'}, market=False)
        operation_id = _text(payload['operation_id'], 'operation_id', 38, r'[A-Za-z0-9-]{36,38}')
        result = await self._read(subject, payload, INBOUND + '/operations/' + operation_id)
        status = result.get('operationStatus')
        if (result.get('operationId') != operation_id or not isinstance(status, str)
                or status not in {'IN_PROGRESS', 'SUCCESS', 'FAILED'}):
            raise Rejected('inbound_operation_scope_mismatch')
        return result

    @staticmethod
    def _outbound_params(payload: dict) -> dict:
        params = {}
        if 'shipments' in payload:
            if not isinstance(payload['shipments'], str) or payload['shipments'] not in {'INCLUDE', 'EXCLUDE'}:
                raise ValueError('Invalid shipments')
            params['shipments'] = payload['shipments']
        return params

    async def list_outbound_orders(self, subject: str, payload: dict) -> dict:
        """Current outbound orders are account/region scoped, not marketplace scoped."""
        _fields(payload, {'updated_after', 'page_token', 'shipments'}, market=False)
        params = self._outbound_params(payload)
        if 'updated_after' in payload:
            value = _text(payload['updated_after'], 'updated_after', 35)
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})', value):
                raise ValueError('Timezone-qualified ISO 8601 timestamp required')
            try:
                parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            except ValueError:
                raise ValueError('Invalid updated_after') from None
            if parsed > datetime.now(timezone.utc):
                raise ValueError('updated_after is in future')
            params['updatedAfter'] = value
        if 'page_token' in payload:
            params['pageToken'] = _text(payload['page_token'], 'page_token', 4096)
        result = await self._read(subject, payload, OUTBOUND + '/orders', params)
        rows = _rows(result, 'orders', 10000)
        _pagination(result, 4096)
        safe = {'orders': [_safe_order(row) for row in rows]}
        token = result.get('pagination', {}).get('nextToken')
        if token is not None:
            safe['pagination'] = {'nextToken': token}
        return safe

    async def get_outbound_order(self, subject: str, payload: dict) -> dict:
        _fields(payload, {'order_id', 'shipments'}, {'order_id'}, market=False)
        order_id = _text(payload['order_id'], 'order_id', 40, _ORDER)
        if order_id in {'.', '..'}:
            raise ValueError('Invalid order_id')
        params = self._outbound_params(payload)
        result = await self._read(subject, payload, OUTBOUND + '/orders/' + order_id, params)
        if _object(result.get('order')).get('orderId') != order_id:
            raise Rejected('outbound_order_id_mismatch')
        return {'order': _safe_order(result['order'])}
