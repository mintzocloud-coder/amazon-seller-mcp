"""Family wiring regressions, authored for the deferred combined test phase."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path

import httpx
from cryptography.fernet import Fernet

from seller_backend.app import Config
from seller_backend.contract_catalog import groups, operations
from seller_backend.family_tools import register_family_tools
from seller_backend.gateway import Gateway
from seller_backend.store import Store
from seller_backend.worker import Worker


class FamilyIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store('sqlite:///' + str(Path(tmp.name) / 'families.db'), Fernet.generate_key())
        self.addCleanup(self.store.engine.dispose)
        self.store.initialize()
        self.store.provision('alice', 'a')
        self.store.provision('bob', 'b')
        self.store.connect('alice', 'seller', 'NA', 'seller-a', 'refresh-a')
        self.store.cache_marketplaces('alice', 'NA', ['ATVPDKIKX0DER'])
        self.calls = []
        self.rdt_grant_fails = False
        self.rdt_get_fails = False
        self.config = Config(base_url='http://localhost', issuer='https://issuer.example',
            audience='http://localhost/mcp', jwks_url='https://issuer.example/jwks',
            seller_id='client', seller_secret='secret')
        self.gateway = Gateway(self.store, self.config, httpx.MockTransport(self.transport))
        self.tools = {}
        def register():
            def save(fn):
                self.tools[fn.__name__] = fn
                return fn
            return save
        register_family_tools(register, lambda: 'alice', self.store, self.gateway)

    def transport(self, request):
        self.calls.append(request)
        if request.url.path == '/auth/o2/token':
            return httpx.Response(200, json={'access_token': 'access-a', 'expires_in': 3600})
        if request.url.path == '/tokens/2021-03-01/restrictedDataToken':
            self.assertEqual(request.headers['x-amz-access-token'], 'access-a')
            if self.rdt_grant_fails:
                return httpx.Response(400, json={'errors': [{'code': '400', 'message': 'Invalid input'}]})
            return httpx.Response(200, json={'restrictedDataToken': 'rdt-1'})
        if request.url.path.startswith('/reports/2021-06-30/documents/'):
            token = request.headers.get('x-amz-access-token')
            self.assertIn(token, ('access-a', 'rdt-1'))
            if token == 'rdt-1' and self.rdt_get_fails:
                return httpx.Response(400, json={'errors': [{'code': '400', 'message': 'Invalid input'}]})
            return httpx.Response(200, json={'reportDocumentId': 'amzn1.spdoc.test',
                'url': 'https://d34o8swod1owfl.cloudfront.net/doc.txt', 'compressionAlgorithm': 'GZIP'})
        self.assertEqual(request.headers['x-amz-access-token'], 'access-a')
        if request.url.path == '/reports/2021-06-30/schedules':
            self.assertEqual(request.method, 'POST')
            return httpx.Response(201, json={'reportScheduleId': 'schedule-1'})
        raise AssertionError('Unexpected outbound request')

    def call(self, name, **kwargs):
        return asyncio.run(self.tools[name](**kwargs))

    def test_all_family_interfaces_have_fixed_operation_enum(self):
        self.assertEqual(set(groups()), set(self.tools))
        self.assertEqual(47, len(self.tools))
        for group, fn in self.tools.items():
            self.assertEqual(set(operations(group)), set(fn.__annotations__['operation'].__args__))
        self.assertFalse(self.calls)

    def test_mutation_queues_then_receipt_is_not_success(self):
        args = {'operation': 'POST /reports/2021-06-30/schedules', 'region': 'NA',
            'request_id': 'create-schedule-1', 'payload': {'body': {'reportType': 'GET_MERCHANT_LISTINGS_ALL_DATA',
            'marketplaceIds': ['ATVPDKIKX0DER'], 'period': 'P1D'}}}
        queued = self.call('seller_api_reports', **args)
        self.assertEqual('queued', queued['status'])
        self.assertEqual([], self.calls)
        self.assertEqual(queued, self.call('seller_api_reports', **args))
        outcome = asyncio.run(Worker(self.store, self.gateway).run(queued['job_id']))
        self.assertEqual('needs_reconciliation', outcome['status'])
        self.assertFalse(outcome['result']['verified'])
        self.assertEqual('idle', asyncio.run(Worker(self.store, self.gateway).run(queued['job_id']))['status'])
        self.assertEqual(1, len([r for r in self.calls if r.url.path == '/reports/2021-06-30/schedules']))

    def test_unknown_route_and_cross_seller_rejected_before_transport(self):
        with self.assertRaises(ValueError):
            self.call('seller_api_reports', operation='POST https://other.example/', region='NA')
        request = {'group': 'seller_api_listings_items',
            'operation': 'DELETE /listings/2021-08-01/items/{sellerId}/{sku}',
            'region': 'NA', 'path_parameters': {'sellerId': 'seller-b', 'sku': 'sku'},
            'query': {'marketplaceIds': ['ATVPDKIKX0DER']}}
        entry, policy, _, _ = self.gateway.families.prepare(request)
        with self.assertRaises(PermissionError):
            asyncio.run(self.gateway.families.authorize('alice', request, entry, policy))
        self.assertEqual([], self.calls)

    def test_getfeeds_requires_feedtypes_or_nexttoken_before_transport(self):
        from seller_backend.contracts import ContractError
        from seller_backend.errors import Rejected
        base = {'group': 'seller_api_feeds', 'operation': 'GET /feeds/2021-06-30/feeds',
                'region': 'NA'}
        for query in ({}, {'feedTypes': []}, {'feedTypes': ['']}, {'marketplaceIds': ['ATVPDKIKX0DER']}):
            with self.assertRaises(Rejected) as caught:
                self.gateway.families.prepare({**base, 'query': query})
            self.assertEqual('getfeeds_requires_feedtypes_or_nexttoken', str(caught.exception))
        with self.assertRaises(Rejected) as caught:
            self.gateway.families.prepare({**base, 'query': {
                'nextToken': 'token-1', 'feedTypes': ['JSON_LISTINGS_FEED']}})
        self.assertEqual('getfeeds_nexttoken_must_be_sole_query_parameter', str(caught.exception))
        # A scalar feedTypes passes the gate but the contract layer rejects
        # it (array type required) — still before any Amazon call.
        with self.assertRaises(ContractError):
            self.gateway.families.prepare({**base, 'query': {'feedTypes': 'JSON_LISTINGS_FEED'}})
        for query in ({'feedTypes': ['JSON_LISTINGS_FEED']},
                      {'feedTypes': ['JSON_LISTINGS_FEED'], 'marketplaceIds': ['ATVPDKIKX0DER']},
                      {'nextToken': 'token-1'}):
            self.gateway.families.prepare({**base, 'query': query})
        self.assertEqual([], self.calls)

    def test_getreports_requires_reporttypes_or_nexttoken_before_transport(self):
        from seller_backend.contracts import ContractError
        from seller_backend.errors import Rejected
        base = {'group': 'seller_api_reports', 'operation': 'GET /reports/2021-06-30/reports',
                'region': 'NA'}
        for query in ({}, {'reportTypes': []}, {'reportTypes': ['']}, {'marketplaceIds': ['ATVPDKIKX0DER']}):
            with self.assertRaises(Rejected) as caught:
                self.gateway.families.prepare({**base, 'query': query})
            self.assertEqual('getreports_requires_reporttypes_or_nexttoken', str(caught.exception))
        # A scalar reportTypes passes the gate but the contract layer rejects
        # it (array type required) — still before any Amazon call.
        with self.assertRaises(ContractError):
            self.gateway.families.prepare({**base, 'query': {'reportTypes': 'GET_FLAT_FILE_OPEN_LISTINGS_DATA'}})
        for query in ({'reportTypes': ['GET_FLAT_FILE_OPEN_LISTINGS_DATA']},
                      {'reportTypes': ['GET_FLAT_FILE_OPEN_LISTINGS_DATA'], 'marketplaceIds': ['ATVPDKIKX0DER']},
                      {'nextToken': 'token-1'}):
            self.gateway.families.prepare({**base, 'query': query})
        self.assertEqual([], self.calls)

    def test_idempotency_cannot_change_payload(self):
        request = {'group': 'seller_api_reports', 'operation': 'POST /reports/2021-06-30/schedules',
                   'region': 'NA', 'body': {'reportType': 'GET_MERCHANT_LISTINGS_ALL_DATA', 'period': 'PT24H'}}
        self.store.enqueue('alice', 'family_operation', request, 'family:request-1')
        request['body']['period'] = 'PT12H'
        with self.assertRaises(ValueError):
            self.store.enqueue('alice', 'family_operation', request, 'family:request-1')

    def test_job_readback_remains_tenant_scoped(self):
        jobid = self.store.enqueue('alice', 'family_operation', {'region': 'NA'}, 'family:test-tenant')
        from seller_backend.family_workflow import readback_family
        with self.assertRaises(LookupError):
            asyncio.run(readback_family(self.store, self.gateway, 'bob', jobid))

    def test_report_document_falls_back_to_plain_token_when_rdt_get_rejected(self):
        self.rdt_get_fails = True
        result = self.call('seller_api_reports',
            operation='GET /reports/2021-06-30/documents/{reportDocumentId}', region='NA',
            payload={'path_parameters': {'reportDocumentId': 'amzn1.spdoc.test'}})
        doc_gets = [r for r in self.calls if r.url.path.startswith('/reports/2021-06-30/documents/')]
        self.assertEqual([r.headers['x-amz-access-token'] for r in doc_gets], ['rdt-1', 'access-a'])
        self.assertEqual(result['data']['reportDocumentId'], 'amzn1.spdoc.test')
        self.assertTrue(result['data']['url'].startswith('[redacted'))

    def test_report_document_falls_back_to_plain_token_when_rdt_grant_rejected(self):
        self.rdt_grant_fails = True
        result = self.call('seller_api_reports',
            operation='GET /reports/2021-06-30/documents/{reportDocumentId}', region='NA',
            payload={'path_parameters': {'reportDocumentId': 'amzn1.spdoc.test'}})
        doc_gets = [r for r in self.calls if r.url.path.startswith('/reports/2021-06-30/documents/')]
        self.assertEqual([r.headers['x-amz-access-token'] for r in doc_gets], ['access-a'])
        self.assertEqual(result['data']['reportDocumentId'], 'amzn1.spdoc.test')
        self.assertTrue(result['data']['url'].startswith('[redacted'))

    def test_regulated_info_never_falls_back_to_plain_token(self):
        from seller_backend.errors import Rejected
        self.rdt_grant_fails = True
        with self.assertRaises(Rejected):
            self.call('seller_api_orders',
                operation='GET /orders/v0/orders/{orderId}/regulatedInfo', region='NA',
                payload={'path_parameters': {'orderId': '111-1111111-1111111'}})
        self.assertFalse([r for r in self.calls if 'regulatedInfo' in r.url.path])


class GrantlessFamilyRequestTests(unittest.TestCase):
    """Regression: grantless family calls failed with TypeError before any
    Amazon request (5 Nov 2026 live check 53). authorize() returns a
    GrantlessAuthority dataclass for grantless policies, but
    Gateway.family_request subscripted it as a connection dict
    (connection['external_id']) when building quota buckets. The call must
    reach Amazon and return validated data."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store('sqlite:///' + str(Path(tmp.name) / 'grantless-req.db'),
                           Fernet.generate_key())
        self.addCleanup(self.store.engine.dispose)
        self.store.initialize()
        self.store.provision('op', 'c', admin=True)
        self.calls = []
        self.config = Config(base_url='http://localhost', issuer='https://issuer.example',
            audience='http://localhost/mcp', jwks_url='https://issuer.example/jwks',
            seller_id='client', seller_secret='secret')
        self.gateway = Gateway(self.store, self.config, httpx.MockTransport(self.transport))
        self.tools = {}
        def register():
            def save(fn):
                self.tools[fn.__name__] = fn
                return fn
            return save
        register_family_tools(register, lambda: 'op', self.store, self.gateway)

    def transport(self, request):
        self.calls.append(request)
        if request.url.path == '/auth/o2/token':
            return httpx.Response(200, json={'access_token': 'access-a', 'expires_in': 3600})
        if request.url.path == '/notifications/v1/destinations':
            return httpx.Response(200, json={'payload': []})
        raise AssertionError('Unexpected outbound request: ' + str(request.url))

    def test_grantless_get_destinations_reaches_amazon(self):
        out = asyncio.run(self.tools['seller_api_notifications'](
            operation='GET /notifications/v1/destinations', region='NA',
            payload={'query': {}}))
        self.assertEqual({'payload': []}, out['data'])
        self.assertEqual(
            ['https://api.amazon.com/auth/o2/token',
             'https://sellingpartnerapi-na.amazon.com/notifications/v1/destinations'],
            [str(r.url) for r in self.calls])
