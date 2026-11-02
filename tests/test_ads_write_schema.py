"""SP write-tool schema visibility: the 1 Nov 2026 retry round proved the
model could not build valid calls from the exposed schemas alone
(update_advertising 'Unsupported Ads entity', create_advertising_campaign
'Campaign fields required', rule objects with no documented fields, and an
advertising_data TypeError from an undocumented options key). These tests
pin the fixed schemas and the payloads that must pass validation.
Transport fixtures never contact Amazon.
"""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import httpx
from cryptography.fernet import Fernet
from mcp.server.auth.provider import AccessToken
from pydantic import ValidationError
from starlette.testclient import TestClient

from seller_backend.ads_ops import (
    AdsLimits,
    AdsOps,
    ENTITIES,
    validate_create_campaign_keys,
)
from seller_backend.ads_rules import AdsRule
from seller_backend.app import Config, build_app
from seller_backend.budget_rules import BudgetRule
from seller_backend.store import Store


class ToolStore:
    def __init__(self):
        self.links = [{'provider': 'ads', 'region': 'NA', 'active': True, 'external_id': 'advertiser'}]

    def identity(self, subject):
        if subject != 'alice':
            raise PermissionError('unknown')
        return {'company': 'company-a', 'admin': False}

    def connections(self, subject):
        self.identity(subject)
        return self.links


class ToolGateway:
    def __init__(self, responses=()):
        self.responses = list(responses)
        self.calls = []

    async def request(self, subject, provider, region, method, path, **kwargs):
        self.calls.append((subject, provider, region, method, path, kwargs))
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class TestVerifier:
    async def verify_token(self, token):
        if token == 'valid-owner':
            return AccessToken(token='valid-owner', client_id='test', subject='alice',
                               scopes=['seller.manage'], resource='http://localhost/mcp')
        return None


HEADERS = {'Authorization': 'Bearer valid-owner',
           'Accept': 'application/json, text/event-stream',
           'MCP-Protocol-Version': '2025-06-18'}


def handler(req):
    if req.url.path == '/auth/o2/token':
        return httpx.Response(200, json={'access_token': 'access', 'expires_in': 3600})
    raise AssertionError('unexpected Amazon path: ' + req.url.path)


class SchemaTests(unittest.TestCase):
    """The exposed tool schemas must document the exact valid values."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'app.db'), Fernet.generate_key())
        self.store.initialize()
        self.store.provision('alice', 'company-a', True)
        self.store.connect('alice', 'seller', 'NA', 'seller-a', 'refresh')
        base = Config(base_url='http://localhost', issuer='https://identity.example.org',
                      audience='http://localhost/mcp',
                      jwks_url='https://identity.example.org/jwks')
        self.config = replace(base, seller_id='id', seller_secret='<redacted>')
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.store.engine.dispose)

    def _tools(self):
        with TestClient(build_app(self.config, self.store, TestVerifier(),
                                  httpx.MockTransport(handler)), base_url='http://localhost') as client:
            client.post('/mcp', headers=HEADERS, json={'jsonrpc': '2.0', 'id': 1,
                        'method': 'initialize',
                        'params': {'protocolVersion': '2025-06-18', 'capabilities': {},
                                   'clientInfo': {'name': 'test', 'version': '1'}}})
            r = client.post('/mcp', headers=HEADERS, json={'jsonrpc': '2.0', 'id': 2,
                            'method': 'tools/list'})
            self.assertEqual(r.status_code, 200)
            return {t['name']: t for t in r.json()['result']['tools']}

    def test_update_advertising_entity_is_a_documented_enum(self):
        tools = self._tools()
        entity = tools['update_advertising']['inputSchema']['properties']['entity']
        self.assertEqual(set(entity['enum']), {'campaigns', 'adGroups', 'keywords', 'targets'})
        self.assertIn('campaignId', entity['description'])
        changes = tools['update_advertising']['inputSchema']['properties']['changes']
        self.assertIn('defaultBid', changes['description'])
        self.assertIn('budget', changes['description'])

    def test_create_campaign_schema_documents_exact_keys(self):
        tools = self._tools()
        campaign = tools['create_advertising_campaign']['inputSchema']['properties']['campaign']
        for key in ('name', 'daily_budget', 'targeting_type', 'start_date', 'dynamic_bidding'):
            self.assertIn(key, campaign['description'])
        self.assertIn('PAUSED', campaign['description'])
        self.assertIn('state', campaign['description'])

    def test_advertising_data_options_schema_documents_keys(self):
        tools = self._tools()
        options = tools['advertising_data']['inputSchema']['properties']['options']
        for key in ('campaign_ids', 'max_results', 'next_token'):
            self.assertIn(key, options['description'])
        self.assertIn('snake_case', options['description'])

    def test_rule_schemas_document_required_fields(self):
        tools = self._tools()
        keyword = tools['save_advertising_rule']['inputSchema']['properties']['rule']
        for key in ('keyword_ids', 'target_acos', 'min_bid', 'max_bid', 'max_daily_spend'):
            self.assertIn(key, keyword['description'])
        budget = tools['save_advertising_budget_rule']['inputSchema']['properties']['rule']
        for key in ('campaign_ids', 'min_daily_budget', 'max_daily_budget',
                    'max_combined_daily_budget', 'target_acos'):
            self.assertIn(key, budget['description'])


class ValidationTests(unittest.IsolatedAsyncioTestCase):
    def make(self, responses=(), **kwargs):
        self.store = ToolStore()
        self.gateway = ToolGateway(responses)
        mapping = {'123': {'company': 'company-a', 'region': 'NA', 'currency': 'USD'}}
        config = SimpleNamespace(ads_enabled=True, ads_id='ads-client', ads_secret='<redacted>')
        return AdsOps(self.store, self.gateway, config,
                      allowed_profiles=lambda subject, region: mapping,
                      limits=AdsLimits(max_daily_budget=100, max_bid=3), **kwargs)

    def test_entity_enum_matches_backend_exactly(self):
        self.assertEqual(set(ENTITIES), {'campaigns', 'adGroups', 'keywords', 'targets'})
        for misspelling in ('campaign', 'adGroup', 'ad_group', 'keyword', 'target',
                            'sp_campaigns', 'campaigns_list'):
            self.assertNotIn(misspelling, ENTITIES)

    def test_retry_round_update_shapes_pass_validation(self):
        ops = self.make()
        budget = ops._changes('campaigns', [{'campaignId': '6029771922406', 'budget': 5.01}])
        self.assertEqual(budget, [{'campaignId': '6029771922406',
                                   'budget': {'budgetType': 'DAILY', 'budget': 5.01}}])
        bid = ops._changes('adGroups', [{'adGroupId': '389808948873245', 'defaultBid': 0.41}])
        self.assertEqual(bid, [{'adGroupId': '389808948873245', 'defaultBid': 0.41}])
        self.assertEqual(ops._changes('keywords', [{'keywordId': '7', 'bid': 0.50, 'state': 'PAUSED'}]),
                         [{'keywordId': '7', 'bid': 0.5, 'state': 'PAUSED'}])
        self.assertEqual(ops._changes('targets', [{'targetId': '9', 'state': 'PAUSED'}]),
                         [{'targetId': '9', 'state': 'PAUSED'}])
        self.assertEqual(ops._changes('campaigns', [{'campaignId': '10', 'state': 'PAUSED'}]),
                         [{'campaignId': '10', 'state': 'PAUSED'}])

    def test_update_shapes_reject_bad_changes(self):
        ops = self.make()
        for change in ({'campaignId': '10'}, {'campaignId': '10', 'budget': 5.01, 'state': 'PAUSED',
                                             'surprise': 1},
                       {'campaignId': '10', 'budget': 0.99}, {'campaignId': '10', 'state': 'ARCHIVED'},
                       {'adGroupId': '10', 'defaultBid': 0.01}):
            entity = 'campaigns' if 'campaignId' in change else 'adGroups'
            with self.assertRaises(ValueError):
                ops._changes(entity, [change])
        self.assertEqual(self.gateway.calls, [])

    def test_create_campaign_key_gate(self):
        valid = {'name': 'DE_SP_VERIFICATION_TEST_PAUSED_01NOV', 'daily_budget': 1.00,
                 'targeting_type': 'AUTO', 'start_date': '2026-11-01'}
        validate_create_campaign_keys(valid)
        validate_create_campaign_keys(dict(valid, dynamic_bidding={'strategy': 'MANUAL'}))
        for bad in (dict(valid, state='PAUSED'),
                    {'name': 'X', 'dailyBudget': 1.00, 'targetingType': 'AUTO',
                     'startDate': '2026-11-01'},
                    {'name': 'X', 'daily_budget': 1.00, 'targeting_type': 'AUTO'},
                    {'name': 'X', 'daily_budget': 1.00, 'targeting_type': 'AUTO',
                     'start_date': '2026-11-01', 'portfolioId': '5'},
                    ['name']):
            with self.assertRaises(ValueError):
                validate_create_campaign_keys(bad)

    async def test_create_campaign_documented_payload_is_paused(self):
        ops = self.make([{'campaigns': {'success': [{'index': 0, 'campaignId': '77'}], 'error': []}}])
        result = await ops.create_campaign('alice', 'NA', '123',
                                           name='DE_SP_VERIFICATION_TEST_PAUSED_01NOV',
                                           daily_budget=1.00, targeting_type='AUTO',
                                           start_date='2026-11-01')
        self.assertEqual(result['results'][0]['status'], 'submitted')
        body = self.gateway.calls[0][5]['body']['campaigns'][0]
        self.assertEqual(body['state'], 'PAUSED')
        self.assertEqual(body['targetingType'], 'AUTO')
        self.assertEqual(body['startDate'], '2026-11-01')
        self.assertEqual(body['budget'], {'budgetType': 'DAILY', 'budget': 1.0})

    def test_scoped_rule_payloads_validate(self):
        budget = BudgetRule.model_validate(dict(
            region='EU', profile_id='3192608968854521', currency='EUR',
            campaign_ids=['6029771922406'], target_acos='0.30', min_clicks=20,
            min_spend='10', min_daily_budget='1.00', max_daily_budget='5.01',
            max_combined_daily_budget='5.01', max_daily_spend='100'))
        self.assertEqual(budget.campaign_ids, ['6029771922406'])
        keyword = AdsRule.model_validate(dict(
            region='EU', profile_id='3192608968854521', currency='EUR',
            keyword_ids=['101'], target_acos='0.30', min_clicks=20, min_spend='10',
            min_bid='0.02', max_bid='0.41', max_daily_spend='100'))
        self.assertEqual(keyword.keyword_ids, ['101'])
        with self.assertRaises(ValidationError):
            AdsRule.model_validate(dict(region='EU', profile_id='3192608968854521',
                                        currency='EUR', keyword_ids=['101'],
                                        min_clicks=20, min_spend='10', min_bid='0.02',
                                        max_bid='0.41', max_daily_spend='100'))
        with self.assertRaises(ValidationError):
            BudgetRule.model_validate(dict(
                region='EU', profile_id='3192608968854521', currency='EUR',
                campaign_ids=['6029771922406'], target_acos='0.30', min_clicks=20,
                min_spend='10', min_daily_budget='1.00', max_daily_budget='5.01',
                max_combined_daily_budget='5.01', max_daily_spend='100', surprise=1))

    async def test_pagination_token_passes_through_verbatim(self):
        page_one = {'campaigns': [{'campaignId': str(i)} for i in range(10)],
                    'nextToken': 'opaque-page-two-token'}
        ops = self.make([page_one, {'campaigns': [{'campaignId': '11'}], 'nextToken': None}])
        first = await ops.list_campaigns('alice', 'NA', '123', max_results=10)
        self.assertEqual(first['nextToken'], 'opaque-page-two-token')
        await ops.list_campaigns('alice', 'NA', '123', max_results=10,
                                 next_token=first['nextToken'])
        self.assertEqual(self.gateway.calls[1][5]['body'],
                         {'maxResults': 10, 'nextToken': 'opaque-page-two-token'})


if __name__ == '__main__':
    unittest.main()
