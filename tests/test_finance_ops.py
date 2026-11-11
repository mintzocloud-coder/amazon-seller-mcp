import copy
import tempfile
import unittest
from pathlib import Path
import httpx
from cryptography.fernet import Fernet
from seller_backend.finance_ops import FinanceOperations, operation_descriptor
from seller_backend.errors import Rejected, Retryable
from seller_backend.gateway import Gateway
from seller_backend.app import Config
from seller_backend.store import Store


class FixtureGateway:
    def __init__(self):
        self.calls = []
        self.markets = []
        self.response = {'payload': {'transactions': [], 'nextToken': 'opaque+/='}, 'warnings': [{'code': 'Lag', 'message': 'Delayed'}]}
        self.failure = None

    async def ensure_market(self, subject, region, market):
        self.markets.append((subject, region, market))
        if market != 'ATVPDKIKX0DER':
            raise Rejected('marketplace_not_participating')

    async def request(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.failure:
            raise self.failure
        return copy.deepcopy(self.response)


class FinanceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.g = FixtureGateway()
        self.ops = FinanceOperations(self.g)
        self.range = {'region': 'NA', 'posted_after': '2026-01-01T00:00:00Z', 'posted_before': '2026-01-31T00:00:00Z'}

    async def test_current_exact_filters_preserves_empty_page_and_warnings(self):
        payload = {**self.range, 'next_token': 'opaque+/=', 'marketplace_id': 'ATVPDKIKX0DER', 'transaction_status': 'DEFERRED'}
        output = await self.ops.list_transactions('alice', payload)
        args, kwargs = self.g.calls[0]
        self.assertEqual(args, ('alice', 'seller', 'NA', 'GET', '/finances/2024-06-19/transactions'))
        self.assertEqual(kwargs, {'params': {'postedAfter': self.range['posted_after'], 'postedBefore': self.range['posted_before'], 'nextToken': 'opaque+/=', 'marketplaceId': 'ATVPDKIKX0DER', 'transactionStatus': 'DEFERRED'}})
        self.assertEqual(self.g.markets, [('alice', 'NA', 'ATVPDKIKX0DER')])
        self.assertEqual(output['next_token'], 'opaque+/=')
        self.assertEqual(output['data']['transactions'], [])
        self.assertEqual(output['provider_warnings'], self.g.response['warnings'])
        self.assertGreaterEqual(len(output['warnings']), 3)

    async def test_identifier_only_current_no_undocumented_page_size(self):
        await self.ops.list_transactions('alice', {'region': 'EU', 'related_identifier_name': 'ORDER_ID', 'related_identifier_value': '123-1234567-1234567'})
        self.assertEqual(self.g.calls[0][1]['params'], {'relatedIdentifierName': 'ORDER_ID', 'relatedIdentifierValue': '123-1234567-1234567'})
        self.assertEqual(self.g.markets, [])
        with self.assertRaises(ValueError):
            await self.ops.list_transactions('alice', {**self.range, 'page_size': 100})

    async def test_legacy_exact_paths_and_query_casing(self):
        self.g.response = {'payload': {'NextToken': 'legacy'}}
        await self.ops.list_financial_event_groups('a', {'region': 'NA', 'started_after': self.range['posted_after'], 'started_before': self.range['posted_before'], 'max_results_per_page': 10, 'next_token': 'old'})
        self.assertEqual(self.g.calls[-1][1]['params'], {'FinancialEventGroupStartedAfter': self.range['posted_after'], 'FinancialEventGroupStartedBefore': self.range['posted_before'], 'MaxResultsPerPage': 10, 'NextToken': 'old'})
        await self.ops.list_financial_events('a', {**self.range, 'next_token': 'old'})
        self.assertEqual(self.g.calls[-1][0][-1], '/finances/v0/financialEvents')
        self.assertIn('PostedAfter', self.g.calls[-1][1]['params'])
        await self.ops.list_financial_events_by_group('a', {'region': 'FE', 'event_group_id': 'group-123', 'next_token': 'old'})
        self.assertEqual(self.g.calls[-1][0][-1], '/finances/v0/financialEventGroups/group-123/financialEvents')
        result = await self.ops.list_financial_events_by_order('a', {'region': 'FE', 'order_id': '123-1234567-1234567'})
        self.assertEqual(self.g.calls[-1][0][-1], '/finances/v0/orders/123-1234567-1234567/financialEvents')
        self.assertEqual(result['next_token'], 'legacy')

    async def test_by_group_accepts_documented_group_key_aliases(self):
        # 2026-11-05 (sequential Test 044): the connected caller guessed
        # 'financial_event_group_id' and 'group_id' because the key was never
        # documented; both guesses failed validation. Aliases now map to the
        # canonical 'event_group_id'; conflicting values fail closed.
        self.g.response = {'payload': {}}
        for key in ('financial_event_group_id', 'group_id'):
            await self.ops.list_financial_events_by_group('a', {'region': 'NA', key: 'group-123'})
            self.assertEqual(self.g.calls[-1][0][-1], '/finances/v0/financialEventGroups/group-123/financialEvents')
        with self.assertRaises(ValueError):
            await self.ops.list_financial_events_by_group('a', {'region': 'NA', 'event_group_id': 'group-123', 'group_id': 'other-456'})
        with self.assertRaises(ValueError):
            await self.ops.list_financial_events_by_group('a', {'region': 'NA', 'financial_event_group_id': 'aaa', 'group_id': 'bbb'})

    async def test_no_cross_currency_aggregation(self):
        rows = [{'totalAmount': {'currencyCode': 'USD', 'currencyAmount': 10}}, {'totalAmount': {'currencyCode': 'EUR', 'currencyAmount': 20}}]
        self.g.response = {'payload': {'transactions': rows}}
        result = await self.ops.list_transactions('a', self.range)
        self.assertEqual(result['data']['transactions'], rows)
        self.assertNotIn('total', result)

    async def test_unknown_credentials_company_endpoint_and_pii_fields_rejected(self):
        for key in ['company', 'company_id', 'seller_id', 'refresh_token', 'access_token', 'endpoint', 'headers', 'included_data', 'read_only']:
            with self.subTest(key=key), self.assertRaises(ValueError):
                await self.ops.list_transactions('a', {**self.range, key: 'anything'})
        self.assertEqual(self.g.calls, [])

    async def test_invalid_dates_tokens_status_and_filter_pairs_never_sent(self):
        cases = [
            {'posted_after': '2026-01-01'}, {'posted_after': '2026-01-01T00:00:00'},
            {'posted_before': '2025-01-01T00:00:00Z'}, {'posted_before': '2027-01-01T00:00:00Z'},
            {'posted_after': '2025-01-01T00:00:00Z'}, {'posted_before': self.range['posted_after']},
            {'next_token': 'x' * 8193}, {'next_token': 'x\r\ny'}, {'transaction_status': ['RELEASED']},
            {'related_identifier_name': 'ORDER_ID'}, {'related_identifier_name': 'OTHER', 'related_identifier_value': 'x'},
            {'related_identifier_name': 'ORDER_ID', 'related_identifier_value': '../../bad'},
            {'marketplace_id': 'https://bad'}, {'region': ['NA']},
        ]
        for change in cases:
            with self.subTest(change=change), self.assertRaises(ValueError):
                await self.ops.list_transactions('a', {**self.range, **change})
        self.assertEqual(self.g.calls, [])

    async def test_legacy_limits_and_traversal(self):
        for size in [True, 0, 101, '10']:
            with self.assertRaises(ValueError):
                await self.ops.list_financial_events('a', {**self.range, 'max_results_per_page': size})
        for value in ['../x', 'x%2fy', 'x?other=1', '//bad', 'x' * 257]:
            with self.assertRaises(ValueError):
                await self.ops.list_financial_events_by_group('a', {'region': 'NA', 'event_group_id': value})
        with self.assertRaises(ValueError):
            await self.ops.list_financial_events_by_order('a', {'region': 'NA', 'order_id': '123'})
        with self.assertRaises(ValueError):
            await self.ops.list_financial_events('a', {**self.range, 'marketplace_id': 'ATVPDKIKX0DER'})
        self.assertEqual(self.g.calls, [])

    async def test_market_participation_before_finance_request(self):
        with self.assertRaises(Rejected):
            await self.ops.list_transactions('a', {**self.range, 'marketplace_id': 'OTHER'})
        self.assertEqual(self.g.calls, [])

    async def test_safe_provider_errors(self):
        for failure, kind, code in [(Rejected('secret token raw body'), Rejected, 'finance_provider_rejected'), (Retryable('secret', delay=8), Retryable, 'finance_provider_retryable')]:
            self.g.failure = failure
            with self.assertRaises(kind) as ctx:
                await self.ops.list_transactions('a', self.range)
            self.assertEqual(str(ctx.exception), code)
            if isinstance(ctx.exception, Retryable):
                self.assertEqual(ctx.exception.delay, 8)

    async def test_malformed_provider_envelopes(self):
        for response in [[], {}, {'errors': [{'message': 'secret'}]}, {'payload': []}, {'payload': {'nextToken': 1}}, {'payload': {'nextToken': '\nsecret'}}, {'payload': {'transactions': {}}}, {'payload': {'transactions': [None]}}, {'payload': {'transactions': [{'sellingPartnerMetadata': []}]}}, {'payload': {'transactions': [{'sellingPartnerMetadata': {'sellingPartnerId': []}}]}}]:
            self.g.response = response
            with self.subTest(response=response), self.assertRaises(Rejected):
                await self.ops.list_transactions('a', self.range)

    def test_descriptor_exact_allowlist(self):
        self.assertEqual(operation_descriptor('GET', '/finances/2024-06-19/transactions')['burst'], 10)
        self.assertEqual(operation_descriptor('GET', '/finances/v0/financialEvents')['rate'], .5)
        for method, path in [('POST', '/finances/2024-06-19/transactions'), ('GET', '/finances/v0/financialEvents/extra'), ('GET', '/finances/2024-06-19/transactions?x=1'), ('GET', '/finances/v0/orders/../financialEvents'), ('GET', '/finances/v0/financialEventGroups/a%2fb/financialEvents')]:
            self.assertIsNone(operation_descriptor(method, path))


class FinanceGatewayIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'finance.db'), Fernet.generate_key())
        self.store.initialize()
        for subject in ['alice', 'bob']:
            self.store.provision(subject, subject + '-company')
            self.store.connect(subject, 'seller', 'NA', subject + '-seller', subject + '-refresh')
        self.requests = []
        self.response_seller = None
        def handle(request):
            self.requests.append(request)
            if request.url.path == '/auth/o2/token':
                if b'alice-refresh' in request.content:
                    token = 'alice-access'
                else:
                    token = 'bob-access'
                return httpx.Response(200, json={'access_token': token, 'expires_in': 3600})
            token = request.headers['x-amz-access-token']
            seller = self.response_seller or token.replace('-access', '-seller')
            return httpx.Response(200, json={'payload': {'transactions': [{'sellingPartnerMetadata': {'sellingPartnerId': seller}, 'totalAmount': {'currencyCode': 'USD', 'currencyAmount': 11}}]}})
        config = Config('http://localhost', 'https://issuer.example.org', 'http://localhost/mcp', 'https://issuer.example.org/keys', seller_id='app-id', seller_secret='app-secret')
        self.gateway = Gateway(self.store, config, transport=httpx.MockTransport(handle))
        self.ops = FinanceOperations(self.gateway)
        # Exercise the integrated Gateway descriptor chain without dispatch patches.
        self.payload = {'region': 'NA', 'related_identifier_name': 'ORDER_ID', 'related_identifier_value': '123-1234567-1234567'}

    async def asyncTearDown(self):
        self.store.engine.dispose()
        self.tmp.cleanup()

    async def test_real_gateway_tenant_credentials_and_fixed_host(self):
        alice = await self.ops.list_transactions('alice', self.payload)
        bob = await self.ops.list_transactions('bob', self.payload)
        self.assertEqual(alice['data']['transactions'][0]['sellingPartnerMetadata']['sellingPartnerId'], 'alice-seller')
        self.assertEqual(bob['data']['transactions'][0]['sellingPartnerMetadata']['sellingPartnerId'], 'bob-seller')
        reads = [r for r in self.requests if r.url.path != '/auth/o2/token']
        self.assertEqual([r.headers['x-amz-access-token'] for r in reads], ['alice-access', 'bob-access'])
        self.assertTrue(all(r.url.host == 'sellingpartnerapi-na.amazon.com' and r.method == 'GET' for r in reads))

    async def test_response_cannot_introduce_other_company_seller(self):
        self.response_seller = 'bob-seller'
        with self.assertRaisesRegex(Rejected, 'finance_seller_mismatch'):
            await self.ops.list_transactions('alice', self.payload)

    async def test_unprovisioned_subject_cannot_borrow_tenant(self):
        with self.assertRaises((Rejected, PermissionError, LookupError)):
            await self.ops.list_transactions('mallory', self.payload)
        self.assertEqual(self.requests, [])

    async def test_integrated_gateway_all_legacy_operation_descriptors(self):
        bounds = {'region': 'NA', 'posted_after': '2026-01-01T00:00:00Z', 'posted_before': '2026-01-31T00:00:00Z'}
        await self.ops.list_financial_events('alice', bounds)
        await self.ops.list_financial_event_groups('alice', {'region': 'NA', 'started_after': bounds['posted_after'], 'started_before': bounds['posted_before']})
        await self.ops.list_financial_events_by_group('alice', {'region': 'NA', 'event_group_id': 'group-123'})
        await self.ops.list_financial_events_by_order('alice', {'region': 'NA', 'order_id': '123-1234567-1234567'})
        reads = [r for r in self.requests if r.url.path != '/auth/o2/token']
        self.assertEqual(len(reads), 4)
        self.assertTrue(all(r.method == 'GET' and r.headers['x-amz-access-token'] == 'alice-access' for r in reads))
        self.assertEqual(reads[0].url.params['PostedAfter'], bounds['posted_after'])
        self.assertEqual(reads[1].url.params['FinancialEventGroupStartedAfter'], bounds['posted_after'])
