"""End-to-end research tests through the real app construction path.

build_app + TestClient + a MockTransport standing in for Amazon: no live calls,
no credentials. The transport answers with REAL SP-API envelope shapes
({'payload': ...}) to prove the layer reads through them.
"""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import httpx
from cryptography.fernet import Fernet
from mcp.server.auth.provider import AccessToken
from starlette.testclient import TestClient

from seller_backend.app import build_app, Config
from seller_backend.store import Store
from test_research_ops import MARKET, catalog_item, fee_response, offers_response

ASIN = 'B0AAAAAAAA'


class TestVerifier:
    async def verify_token(self, token):
        if token == 'valid-owner':
            return AccessToken(token=token, client_id='test', subject='alice',
                               scopes=['seller.manage'], resource='http://localhost/mcp')
        return None


HEADERS = {'Authorization': 'Bearer valid-owner',
           'Accept': 'application/json, text/event-stream',
           'MCP-Protocol-Version': '2025-06-18'}


def handler(req):
    if req.url.path == '/auth/o2/token':
        return httpx.Response(200, json={'access_token': 'access', 'expires_in': 3600})
    if req.url.path == '/sellers/v1/marketplaceParticipations':
        return httpx.Response(200, json={'payload': [
            {'marketplace': {'id': MARKET}, 'participation': {'isParticipating': True}}]})
    if req.url.path == '/catalog/2022-04-01/items':
        return httpx.Response(200, json={'payload': {'items': [catalog_item(ASIN)]}})
    if req.url.path == '/catalog/2022-04-01/items/' + ASIN:
        return httpx.Response(200, json={'payload': catalog_item(ASIN)})
    if req.url.path == '/products/pricing/v0/items/' + ASIN + '/offers':
        return httpx.Response(200, json=offers_response(['19.99', '24.50']))
    if req.url.path == '/products/fees/v0/items/' + ASIN + '/feesEstimate':
        return httpx.Response(200, json=fee_response('5.50'))
    raise AssertionError('unexpected Amazon path: ' + req.url.path)


class ResearchIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'app.db'), Fernet.generate_key())
        self.store.initialize()
        self.store.provision('alice', 'company-a', True)
        self.store.connect('alice', 'seller', 'NA', 'seller-a', 'refresh')
        base = Config(base_url='http://localhost', issuer='https://identity.example.org',
                      audience='http://localhost/mcp',
                      jwks_url='https://identity.example.org/jwks')
        self.config = replace(base, seller_id='id', seller_secret='secret')

    def tearDown(self):
        self.store.engine.dispose()
        self.tmp.cleanup()

    def _client(self):
        return TestClient(build_app(self.config, self.store, TestVerifier(),
                                    httpx.MockTransport(handler)), base_url='http://localhost')

    def _rpc(self, client, rid, method, params=None):
        body = {'jsonrpc': '2.0', 'id': rid, 'method': method}
        if params is not None:
            body['params'] = params
        return client.post('/mcp', headers=HEADERS, json=body)

    def _call(self, client, rid, name, arguments):
        r = self._rpc(client, rid, 'tools/call',
                      {'name': name, 'arguments': arguments})
        self.assertEqual(r.status_code, 200)
        result = r.json()['result']
        self.assertFalse(result.get('isError', False), result)
        return json.loads(result['content'][0]['text'])

    def test_live_tool_list_matches_registry(self):
        with self._client() as client:
            self._rpc(client, 1, 'initialize', {'protocolVersion': '2025-06-18',
                                                'capabilities': {},
                                                'clientInfo': {'name': 'test', 'version': '1'}})
            r = self._rpc(client, 2, 'tools/list')
            live = {t['name'] for t in r.json()['result']['tools']}
            registry = json.load(open('docs/IMPLEMENTED_TOOLS.json'))
            documented = {t['name'] for t in registry['tools']}
            for name in ('research_product_opportunity', 'analyze_competitor',
                         'compare_competitor_asins', 'calculate_product_profitability',
                         'score_product_launch_opportunity'):
                self.assertIn(name, live)
            self.assertEqual(live, documented)
            self.assertEqual(len(live), 120)
            self.assertEqual(registry["count"], 120)
            report_tool = next(t for t in r.json()['result']['tools'] if t['name'] == 'verify_report_job')
            self.assertEqual(set(report_tool['inputSchema']['properties']), {'job_id'})
            self.assertTrue(report_tool['annotations']['readOnlyHint'])
            self.assertFalse(report_tool['annotations']['destructiveHint'])

    def test_opportunity_through_real_gateway(self):
        with self._client() as client:
            self._rpc(client, 1, 'initialize', {'protocolVersion': '2025-06-18',
                                                'capabilities': {},
                                                'clientInfo': {'name': 'test', 'version': '1'}})
            out = self._call(client, 2, 'research_product_opportunity',
                             {'region': 'NA', 'marketplace_id': MARKET,
                              'keywords': ['widget']})
            self.assertEqual(out['candidate_count'], 1)
            self.assertEqual(out['candidates'][0]['asin'], ASIN)

    def test_analyze_and_profitability_through_real_gateway(self):
        with self._client() as client:
            self._rpc(client, 1, 'initialize', {'protocolVersion': '2025-06-18',
                                                'capabilities': {},
                                                'clientInfo': {'name': 'test', 'version': '1'}})
            out = self._call(client, 2, 'analyze_competitor',
                             {'region': 'NA', 'marketplace_id': MARKET, 'asin': ASIN})
            self.assertNotIn('sales_estimate', json.dumps(out))
            out = self._call(client, 3, 'calculate_product_profitability',
                             {'region': 'NA', 'marketplace_id': MARKET, 'asin': ASIN,
                              'currency': 'USD', 'price': '29.99', 'landed_cost': '10.00',
                              'inbound_cost': '2.50'})
            self.assertEqual(out['contribution'], '11.99')
            self.assertTrue(out['break_even_approximate'])


if __name__ == '__main__':
    unittest.main()
