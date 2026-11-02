"""Fixture-only fulfillment reads: exact routes, account boundaries and cursors."""
import unittest

from seller_backend.errors import Rejected
from seller_backend.fulfillment_ops import FulfillmentOperations, operation_descriptor, INBOUND, OUTBOUND

MARKET = 'ATVPDKIKX0DER'
BASE = {'region': 'NA', 'marketplace_id': MARKET}
PLAN = 'wf1234abcd-1234-abcd-5678-1234abcd5678'
SHIP = 'sh1234abcd-1234-abcd-5678-1234abcd5678'
OP = '1234abcd-1234-abcd-5678-1234abcd5678'
P = {**BASE, 'inbound_plan_id': PLAN}
S = {**P, 'shipment_id': SHIP}


def plan(**extra):
    return {'inboundPlanId': PLAN, 'marketplaceIds': [MARKET], 'shipments': [{'shipmentId': SHIP, 'status': 'WORKING'}], **extra}


class GatewayFixture:
    def __init__(self, responses=()):
        self.responses = list(responses)
        self.calls = []
        self.markets = []

    async def ensure_market(self, subject, region, market):
        self.markets.append((subject, region, market))
        if subject != 'alice' or market != MARKET:
            raise Rejected('marketplace_not_participating')

    async def request(self, subject, provider, region, method, path, **kwargs):
        # Emulates mandatory production Gateway credential ownership, including
        # account-scoped calls which do not have a marketplace parameter.
        if subject != 'alice':
            raise Rejected('connection_unavailable')
        self.calls.append((subject, provider, region, method, path, kwargs))
        return self.responses.pop(0)


class FulfillmentTests(unittest.IsolatedAsyncioTestCase):
    async def test_list_plan_filters_and_current_cursor(self):
        g = GatewayFixture([{'inboundPlans': [plan(), plan(marketplaceIds=['OTHER'])], 'pagination': {'nextToken': 'opaque+/='}}])
        result = await FulfillmentOperations(g).list_inbound_plans('alice', {**BASE, 'page_size': 30, 'pagination_token': 'opaque+/=', 'status': 'ACTIVE', 'sort_by': 'CREATION_TIME', 'sort_order': 'DESC'})
        self.assertEqual(len(result['inboundPlans']), 1)
        self.assertEqual(result['pagination']['nextToken'], 'opaque+/=')
        self.assertEqual(g.calls[0][4], INBOUND + '/inboundPlans')
        self.assertEqual(g.calls[0][5]['params'], {'pageSize': 30, 'paginationToken': 'opaque+/=', 'status': 'ACTIVE', 'sortBy': 'CREATION_TIME', 'sortOrder': 'DESC'})
        self.assertEqual(g.markets, [('alice', 'NA', MARKET)])

    async def test_empty_scoped_page_preserves_cursor(self):
        g = GatewayFixture([{'inboundPlans': [plan(marketplaceIds=['OTHER'])], 'pagination': {'nextToken': 'next'}}])
        result = await FulfillmentOperations(g).list_inbound_plans('alice', BASE)
        self.assertEqual(result['inboundPlans'], [])
        self.assertEqual(result['pagination']['nextToken'], 'next')

    async def test_plan_scope_and_id_checked(self):
        for response in [plan(marketplaceIds=['OTHER']), plan(inboundPlanId='OTHER'), plan(marketplaceIds=[]), {}]:
            g = GatewayFixture([response])
            with self.subTest(response=response), self.assertRaises(Rejected):
                await FulfillmentOperations(g).get_inbound_plan('alice', P)

    async def test_plan_child_fetches_parent_on_every_page(self):
        g = GatewayFixture([plan(), {'items': [], 'pagination': {'nextToken': 'next'}}])
        result = await FulfillmentOperations(g).list_inbound_plan_items('alice', {**P, 'page_size': 1000, 'pagination_token': 'next'})
        self.assertEqual(len(g.calls), 2)
        self.assertEqual(g.calls[0][4], INBOUND + '/inboundPlans/' + PLAN)
        self.assertEqual(g.calls[1][5]['params'], {'pageSize': 1000, 'paginationToken': 'next'})
        self.assertEqual(result['pagination']['nextToken'], 'next')

    async def test_no_invented_shipments_list_route(self):
        g = GatewayFixture([plan()])
        result = await FulfillmentOperations(g).list_inbound_plan_shipments('alice', P)
        self.assertEqual(result['shipments'][0]['shipmentId'], SHIP)
        self.assertEqual(g.calls[0][4], INBOUND + '/inboundPlans/' + PLAN)
        self.assertIsNone(operation_descriptor('GET', INBOUND + '/inboundPlans/' + PLAN + '/shipments'))

    async def test_shipments_optional_until_generated(self):
        value = plan(); del value['shipments']
        g = GatewayFixture([value])
        self.assertEqual((await FulfillmentOperations(g).list_inbound_plan_shipments('alice', P))['shipments'], [])

    async def test_shipment_cannot_escape_parent(self):
        for response in [plan(shipments=[]), plan(marketplaceIds=['OTHER'])]:
            g = GatewayFixture([response])
            with self.assertRaises(Rejected):
                await FulfillmentOperations(g).get_shipment('alice', S)
            self.assertEqual(len(g.calls), 1)

    async def test_shipment_and_item_read(self):
        g = GatewayFixture([plan(), {'shipmentId': SHIP, 'status': 'WORKING'}, plan(), {'items': []}])
        ops = FulfillmentOperations(g)
        await ops.get_shipment('alice', S)
        await ops.list_shipment_items('alice', {**S, 'page_size': 1000})
        self.assertEqual(g.calls[1][4], INBOUND + '/inboundPlans/' + PLAN + '/shipments/' + SHIP)
        self.assertEqual(g.calls[3][4], g.calls[1][4] + '/items')
        self.assertTrue(all(c[3] == 'GET' for c in g.calls))

    async def test_shipment_response_id_mismatch(self):
        g = GatewayFixture([plan(), {'shipmentId': 'other'}])
        with self.assertRaises(Rejected):
            await FulfillmentOperations(g).get_shipment('alice', S)

    async def test_status_is_company_account_scoped(self):
        g = GatewayFixture([{'operationId': OP, 'operationStatus': 'IN_PROGRESS'}])
        await FulfillmentOperations(g).get_inbound_operation_status('alice', {'region': 'NA', 'operation_id': OP})
        self.assertEqual(g.calls[0][4], INBOUND + '/operations/' + OP)
        self.assertEqual(g.markets, [])
        for response in [{'operationId': 'other', 'operationStatus': 'SUCCESS'}, {'operationId': OP, 'operationStatus': 'OTHER'}, {'operationId': OP, 'operationStatus': []}]:
            with self.assertRaises(Rejected):
                await FulfillmentOperations(GatewayFixture([response])).get_inbound_operation_status('alice', {'region': 'NA', 'operation_id': OP})

    async def test_all_company_credentials_are_gateway_owned(self):
        for method, payload in [('get_inbound_plan', P), ('list_outbound_orders', {'region': 'NA'}), ('get_inbound_operation_status', {'region': 'NA', 'operation_id': OP})]:
            g = GatewayFixture()
            with self.subTest(method=method), self.assertRaises(Rejected):
                await getattr(FulfillmentOperations(g), method)('bob', payload)
            self.assertEqual(g.calls, [])

    async def test_payload_rejections_before_gateway(self):
        cases = [
            ('get_inbound_plan', {**P, 'company_id': 'other'}),
            ('get_inbound_plan', {**P, 'access_token': 'caller'}),
            ('get_inbound_plan', {**P, 'inbound_plan_id': '../' + PLAN}),
            ('get_shipment', {**S, 'shipment_id': SHIP + '?x=1'}),
            ('list_inbound_plans', {**BASE, 'page_size': True}),
            ('list_inbound_plans', {**BASE, 'page_size': 31}),
            ('list_inbound_plans', {**BASE, 'status': 'ERRORED'}),
            ('list_inbound_plans', {**BASE, 'sort_order': []}),
            ('list_inbound_plans', {**BASE, 'pagination_token': 'x' * 1025}),
            ('list_inbound_plan_items', {**P, 'page_size': 1001}),
            ('get_inbound_plan', {**P, 'region': 'US'}),
            ('get_inbound_plan', {'region': 'NA', 'inbound_plan_id': PLAN}),
            ('list_outbound_orders', {**BASE}),
            ('list_outbound_orders', {'region': 'NA', 'page_size': 10}),
            ('list_outbound_orders', {'region': 'NA', 'page_token': 'x' * 4097}),
            ('list_outbound_orders', {'region': 'NA', 'company_id': 'other'}),
            ('list_outbound_orders', {'region': 'NA', 'updated_after': '2025-01-01'}),
            ('list_outbound_orders', {'region': 'NA', 'updated_after': '2025-02-30T00:00:00Z'}),
            ('list_outbound_orders', {'region': 'NA', 'updated_after': '2999-01-01T00:00:00Z'}),
            ('get_outbound_order', {'region': 'NA', 'order_id': '..'}),
            ('get_outbound_order', {'region': 'NA', 'order_id': 'x/y'}),
            ('get_outbound_order', {'region': 'NA', 'order_id': 'x', 'shipments': True}),
            ('get_inbound_operation_status', {**BASE, 'operation_id': OP}),
        ]
        for method, payload in cases:
            g = GatewayFixture()
            with self.subTest(method=method, payload=payload), self.assertRaises(ValueError):
                await getattr(FulfillmentOperations(g), method)('alice', payload)
            self.assertEqual(g.calls, [])
            self.assertEqual(g.markets, [])

    async def test_outbound_current_version_and_safe_projection(self):
        tracking = {'carrier': {'carrierCode': 'UPS', 'trackingNumber': 'trk', 'trackingUrl': 'https://secret'},
                    'amazon': {'trackingNumber': 'trk2', 'email': 'secret'},
                    'proofOfDelivery': {'receivedBy': 'Secret Name'}}
        order = {'orderId': 'order-1', 'status': 'PROCESSING',
                 'destination': {'deliveryAddress': {'name': 'Secret Name', 'email': 'secret'}},
                 'lineItems': [{'giftMessage': 'secret'}], 'paymentInformation': {'secret': 'secret'},
                 'shipments': [{'amazonShipmentId': 'sh1', 'status': 'SHIPPED',
                                'packages': [{'packageId': 'pk1', 'status': 'DELIVERED', 'tracking': tracking}],
                                'contact': {'email': 'secret'}}]}
        g = GatewayFixture([{'orders': [order], 'pagination': {'nextToken': 'next', 'secret': 'secret'}, 'secret': 'secret'},
                            {'order': order, 'secret': 'secret'}])
        ops = FulfillmentOperations(g)
        result = await ops.list_outbound_orders('alice', {'region': 'EU', 'updated_after': '2025-01-01T00:00:00Z',
                                                         'page_token': 'next', 'shipments': 'INCLUDE'})
        self.assertEqual(g.calls[0][4], OUTBOUND + '/orders')
        self.assertEqual(g.calls[0][5]['params'], {'updatedAfter': '2025-01-01T00:00:00Z', 'pageToken': 'next', 'shipments': 'INCLUDE'})
        self.assertEqual(result['pagination'], {'nextToken': 'next'})
        self.assertNotIn('secret', str(result).lower())
        self.assertEqual(result['orders'][0]['shipments'][0]['packages'][0]['tracking'],
                         {'carrier': {'carrierCode': 'UPS', 'trackingNumber': 'trk'}, 'amazon': {'trackingNumber': 'trk2'}})
        one = await ops.get_outbound_order('alice', {'region': 'EU', 'order_id': 'order-1'})
        self.assertEqual(one['order'], result['orders'][0])
        self.assertEqual(g.markets, [])

    async def test_outbound_malformed_or_mismatched_response(self):
        for response in [{'order': {'orderId': 'other', 'status': 'PROCESSING'}},
                         {'order': {'orderId': 'order-1', 'status': {}}},
                         {'order': {'orderId': 'order-1'}},
                         {'order': {'orderId': 'order-1', 'status': 'SHIPPED', 'shipments': 'bad'}}]:
            with self.assertRaises(Rejected):
                await FulfillmentOperations(GatewayFixture([response])).get_outbound_order('alice', {'region': 'NA', 'order_id': 'order-1'})

    async def test_malformed_rows_and_cursor_fail_closed(self):
        for response in [{'items': 'wrong'}, {'items': [], 'pagination': {'nextToken': '\n'}}, {'items': [{}] * 11}]:
            g = GatewayFixture([plan(), response])
            with self.assertRaises(Rejected):
                await FulfillmentOperations(g).list_inbound_plan_items('alice', P)

    def test_exact_descriptor_and_current_quotas(self):
        self.assertEqual(operation_descriptor('GET', INBOUND + '/inboundPlans/' + PLAN + '/shipments/' + SHIP), {'operation': 'getShipment', 'rate': 5, 'burst': 6, 'read_only': True})
        self.assertEqual(operation_descriptor('GET', INBOUND + '/operations/' + OP)['rate'], 5)
        self.assertEqual(operation_descriptor('GET', OUTBOUND + '/orders')['operation'], 'listOrders')
        for method, path in [('POST', INBOUND + '/inboundPlans'), ('GET', '/fba/outbound/2020-07-01/fulfillmentOrders'), ('GET', INBOUND + '/inboundPlans/' + PLAN + '/labels'), ('GET', INBOUND + '/inboundPlans/' + PLAN + '?other=1'), ('GET', OUTBOUND + '/orders/x%2fy'), ('GET', OUTBOUND + '/orders/..')]:
            with self.subTest(method=method, path=path):
                self.assertIsNone(operation_descriptor(method, path))

    def test_outbound_identifier_descriptor_dots(self):
        for order_id in ['.', '..']:
            self.assertIsNone(operation_descriptor('GET', OUTBOUND + '/orders/' + order_id))
        for order_id in ['order.1', '.order', 'order..1', '...']:
            self.assertEqual(operation_descriptor('GET', OUTBOUND + '/orders/' + order_id)['operation'], 'getOrder')


class FulfillmentRegistrationTests(unittest.IsolatedAsyncioTestCase):
    def register(self, gateway, subject):
        from seller_backend.fulfillment_tools import register_fulfillment_tools
        registered = {}
        def safe_tool():
            def capture(fn):
                registered[fn.__name__] = fn
                return fn
            return capture
        register_fulfillment_tools(safe_tool, subject, gateway)
        return registered

    async def test_only_reviewed_reads_registered(self):
        g = GatewayFixture([plan()])
        registered = self.register(g, lambda: 'alice')
        self.assertEqual(set(registered), {
            'list_inbound_plans', 'get_inbound_plan', 'list_inbound_plan_shipments',
            'list_inbound_plan_items', 'get_inbound_shipment',
            'list_inbound_shipment_items', 'get_inbound_operation_status',
            'list_outbound_orders', 'get_outbound_order'})
        self.assertEqual((await registered['get_inbound_plan'](P))['inboundPlanId'], PLAN)
        self.assertEqual(g.calls[0][0], 'alice')

    async def test_every_tool_requires_authenticated_subject_before_gateway(self):
        g = GatewayFixture()
        def denied():
            raise PermissionError('Authenticated subject required')
        for fn in self.register(g, denied).values():
            with self.subTest(tool=fn.__name__), self.assertRaises(PermissionError):
                await fn({})
        self.assertEqual(g.calls, [])
        self.assertEqual(g.markets, [])


if __name__ == '__main__':
    unittest.main()
