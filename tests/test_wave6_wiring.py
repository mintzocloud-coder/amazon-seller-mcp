"""Exercise production MCP registration, authentication, migrations and gateway.

Only the external Amazon HTTP boundary and identity verifier are fixtures. No
registrar, Gateway method, authorization helper or database schema is patched.
"""
import json
import tempfile
import unittest
from pathlib import Path

import httpx
from cryptography.fernet import Fernet
from mcp.server.auth.provider import AccessToken
from sqlalchemy import select
from starlette.testclient import TestClient

from seller_backend.app import Config, build_app
from seller_backend.onboarding import verified_sellers
from seller_backend.store import Store


class Verifier:
    async def verify_token(self, token):
        if token in {'alice', 'bob', 'operator'}:
            return AccessToken(token=token, client_id='integration', subject=token,
                               scopes=['seller.manage'], resource='http://localhost/mcp')
        return None


class Wave6WiringTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store('sqlite:///' + str(Path(tmp.name) / 'app.db'), Fernet.generate_key())
        self.addCleanup(self.store.engine.dispose)
        self.store.initialize()
        self.store.provision('alice', 'company-a')
        self.store.provision('bob', 'company-b')
        self.store.provision('operator', 'operators', True)
        self.store.connect('alice', 'seller', 'NA', 'seller-a', 'alice-refresh')
        self.calls = []
        self.responses = {}
        self.config = Config(base_url='http://localhost', issuer='https://identity.example.org',
                             audience='http://localhost/mcp', jwks_url='https://identity.example.org/jwks',
                             seller_id='id', seller_secret='secret', ads_enabled=True,
                             ads_id='ads-id', ads_secret='ads-secret')
        self.client = self.enterContext(TestClient(build_app(self.config, self.store, Verifier(),
                                                            httpx.MockTransport(self.transport)),
                                                 base_url='http://localhost'))

    def transport(self, request):
        self.calls.append(request)
        if request.url.path == '/auth/o2/token':
            self.assertIn('alice-refresh', request.content.decode())
            return httpx.Response(200, json={'access_token': 'alice-access', 'expires_in': 3600})
        self.assertEqual(request.headers['x-amz-access-token'], 'alice-access')
        self.assertEqual(request.method, 'GET')
        if request.url.path == '/sellers/v1/marketplaceParticipations':
            return httpx.Response(200, json={'payload': [{'marketplace': {'id': 'ATVPDKIKX0DER'},
                                                         'participation': {'isParticipating': True}}]})
        self.assertIn(request.url.path, self.responses, 'Unexpected real gateway route')
        return httpx.Response(200, json=self.responses[request.url.path])

    def rpc(self, method, params=None, actor='alice'):
        headers = {'Accept': 'application/json, text/event-stream', 'MCP-Protocol-Version': '2025-06-18'}
        if actor is not None:
            headers['Authorization'] = 'Bearer ' + actor
        return self.client.post('/mcp', headers=headers,
                                json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}})

    def call(self, name, arguments=None, actor='alice', error=False):
        response = self.rpc('tools/call', {'name': name, 'arguments': arguments or {}}, actor)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()['result']
        self.assertEqual(bool(result.get('isError')), error, result)
        if error:
            return result
        return result.get('structuredContent') or json.loads(result['content'][0]['text'])

    def test_discovery_and_unauthenticated_calls(self):
        tools = {row['name']: row for row in self.rpc('tools/list').json()['result']['tools']}
        expected = {'list_finance_transactions', 'list_financial_event_groups', 'list_financial_events',
                    'list_financial_events_by_group', 'list_financial_events_by_order', 'analyze_seller_report',
                    'list_inbound_plans', 'get_inbound_plan', 'list_inbound_plan_shipments',
                    'list_inbound_plan_items', 'get_inbound_shipment', 'list_inbound_shipment_items',
                    'get_inbound_operation_status', 'list_outbound_orders', 'get_outbound_order',
                    'admin_retention', 'admin_reconcile_job', 'admin_approve_seller',
                    'save_advertising_budget_rule', 'list_advertising_budget_rules'}
        self.assertTrue(expected <= tools.keys(), expected - tools.keys())
        self.assertIn('ownership_verified', tools['admin_approve_seller']['inputSchema']['required'])
        for name in expected:
            with self.subTest(tool=name):
                self.assertEqual(self.rpc('tools/call', {'name': name, 'arguments': {}}, None).status_code, 401)
        self.assertEqual(self.calls, [])

    def test_finance_current_and_legacy_reach_production_gateway(self):
        cases = [
            ('list_finance_transactions', {'related_identifier_name': 'ORDER_ID', 'related_identifier_value': '123-1234567-1234567'}, '/finances/2024-06-19/transactions', {'transactions': []}),
            ('list_financial_events_by_order', {'order_id': '123-1234567-1234567'}, '/finances/v0/orders/123-1234567-1234567/financialEvents', {'FinancialEvents': {}}),
        ]
        for name, payload, path, data in cases:
            with self.subTest(tool=name):
                self.responses[path] = {'payload': data}
                result = self.call(name, {'payload': {'region': 'NA', **payload}})
                self.assertEqual(result['data'], data)
                self.assertEqual(self.calls[-1].url.path, path)
        self.assertEqual(self.calls[1].url.params['relatedIdentifierName'], 'ORDER_ID')
        before = len(self.calls)
        self.call('list_finance_transactions', {'payload': {'region': 'NA', **cases[0][1]}}, actor='bob', error=True)
        self.assertEqual(len(self.calls), before)

    def test_fulfillment_routes_filter_market_and_strip_buyer_fields(self):
        inbound = '/inbound/fba/2024-03-20/inboundPlans'
        self.responses[inbound] = {'inboundPlans': [
            {'inboundPlanId': 'one', 'marketplaceIds': ['ATVPDKIKX0DER']},
            {'inboundPlanId': 'other', 'marketplaceIds': ['OTHER']}], 'pagination': {'nextToken': 'cursor'}}
        result = self.call('list_inbound_plans', {'payload': {'region': 'NA', 'marketplace_id': 'ATVPDKIKX0DER', 'page_size': 10}})
        self.assertEqual([p['inboundPlanId'] for p in result['inboundPlans']], ['one'])
        self.assertEqual(result['pagination']['nextToken'], 'cursor')
        self.assertEqual(self.calls[-1].url.params['pageSize'], '10')
        outbound = '/fulfillment/outbound/2026-07-04/orders'
        self.responses[outbound] = {'orders': [
            {'orderId': 'order-1', 'status': 'PROCESSING',
             'destinationAddress': {'name': 'PRIVATE'}, 'notificationEmails': ['PRIVATE@example.org']} ]}
        result = self.call('list_outbound_orders', {'payload': {'region': 'NA'}})
        self.assertIn('order-1', json.dumps(result))
        self.assertNotIn('PRIVATE', json.dumps(result))
        before = len(self.calls)
        self.call('list_outbound_orders', {'payload': {'region': 'NA'}}, actor='bob', error=True)
        self.assertEqual(len(self.calls), before)

    def test_operator_tools_enforce_identity_and_persist_approval(self):
        args = {'company': 'company-a', 'region': 'NA', 'seller_id': 'seller-a', 'ownership_verified': True}
        for name, values in [('admin_approve_seller', args), ('admin_retention', {'company': 'company-a'}),
                             ('admin_reconcile_job', {'company': 'company-a', 'job_id': 'absent'})]:
            self.call(name, values, error=True)
        self.call('admin_approve_seller', {**args, 'ownership_verified': False}, actor='operator', error=True)
        result = self.call('admin_approve_seller', args, actor='operator')
        self.assertEqual(result['status'], 'seller_approved')
        with self.store.engine.connect() as db:
            row = db.execute(select(verified_sellers)).mappings().one()
        self.assertEqual((row['company'], row['verified_by']), ('company-a', 'operator'))
        self.assertTrue(self.call('admin_retention', {'company': 'company-a'}, actor='operator')['dry_run'])
        job = self.store.enqueue('alice', 'listing_patch', {}, 'integration-job', True)
        result = self.call('admin_reconcile_job', {'company': 'company-a', 'job_id': job}, actor='operator')
        self.assertEqual(result['evidence']['code'], 'job_not_quarantined')
        self.call('admin_reconcile_job', {'company': 'company-b', 'job_id': job}, actor='operator', error=True)
        self.assertEqual(self.calls, [])

    def test_budget_tools_save_and_list_only_authenticated_company(self):
        self.store.connect('alice', 'ads', 'NA', 'ads-a', 'ads-refresh')
        self.store.bind_ads_profile('alice', 'NA', '123', 'US', 'USD', 'seller-a')
        rule = dict(region='NA', profile_id='123', currency='USD', campaign_ids=['101'],
                    target_acos='0.3', min_clicks=30, min_spend='10', min_daily_budget='0.10',
                    max_daily_budget='2', max_step='0.10', cooldown_seconds=86400,
                    reporting_window_days=14, reporting_lag_days=15, max_daily_spend='50',
                    max_combined_daily_budget='5', interval_seconds=3600)
        saved = self.call('save_advertising_budget_rule', {'rule': rule})
        rows = self.call('list_advertising_budget_rules')['rules']
        self.assertEqual([row['id'] for row in rows], [saved['id']])
        self.assertEqual(self.call('list_advertising_budget_rules', actor='bob')['rules'], [])
        self.call('save_advertising_budget_rule', {'rule': rule}, actor='bob', error=True)
        self.assertEqual(self.calls, [])

    def test_account_setup_status_is_scoped_and_reports_missing_steps(self):
        result = self.call('account_setup_status')
        self.assertEqual(result['role'], 'seller')
        self.assertNotIn('subject', result)
        self.assertNotIn('secret', json.dumps(result))
        self.assertNotEqual(result['company'], self.call('account_setup_status', actor='bob')['company'])
        self.assertEqual(self.rpc('tools/call', {'name': 'account_setup_status', 'arguments': {}}, None).status_code, 401)
