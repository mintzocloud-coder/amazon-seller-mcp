"""Multi-seller-per-region support (31 Oct 2026, Harshal's yes).

A company may hold several verified sellers per region. Token selection is
marketplace-driven: the seller that participates in the operation's
marketplace supplies the token. Anything unresolvable fails closed — it
never silently falls back to another seller's token.
"""
import unittest
import httpx
from cryptography.fernet import Fernet
from seller_backend.store import Store
from seller_backend.onboarding import CompanyOnboarding
from seller_backend.app import Config
from seller_backend.gateway import Gateway


class MultiSellerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = Store('sqlite:///:memory:', Fernet.generate_key())
        self.store.initialize()
        self.store.provision('operator', 'operator-company', True)
        self.store.provision('alice', 'company-a')
        self.onboarding = CompanyOnboarding(self.store)
        self.onboarding.approve_seller('operator', 'company-a', 'EU', 'seller-eu')
        self.onboarding.approve_seller('operator', 'company-a', 'EU', 'seller-ae')
        self.store.connect('alice', 'seller', 'EU', 'seller-eu', 'refresh-eu')
        self.store.connect('alice', 'seller', 'EU', 'seller-ae', 'refresh-ae')
        self.store.record_seller_marketplaces('alice', 'EU', 'seller-eu', ['UK-MKT'])
        self.store.record_seller_marketplaces('alice', 'EU', 'seller-ae', ['AE-MKT'])

    def tearDown(self):
        self.store.engine.dispose()

    def test_second_seller_same_region_connects(self):
        connected = {(c['provider'], c['region'], c['external_id'])
                     for c in self.store.connections('alice')}
        self.assertIn(('seller', 'EU', 'seller-eu'), connected)
        self.assertIn(('seller', 'EU', 'seller-ae'), connected)

    def test_token_ambiguous_without_seller_selection(self):
        with self.assertRaises(LookupError):
            self.store.token('alice', 'seller', 'EU')
        self.assertEqual(self.store.token('alice', 'seller', 'EU', seller_id='seller-eu'), 'refresh-eu')
        self.assertEqual(self.store.token('alice', 'seller', 'EU', seller_id='seller-ae'), 'refresh-ae')
        with self.assertRaises(LookupError):
            self.store.token('alice', 'seller', 'EU', seller_id='nope')

    def test_same_seller_reconnect_updates_refresh(self):
        self.store.connect('alice', 'seller', 'EU', 'seller-eu', 'refresh-eu-2')
        self.assertEqual(self.store.token('alice', 'seller', 'EU', seller_id='seller-eu'), 'refresh-eu-2')
        self.assertEqual(self.store.token('alice', 'seller', 'EU', seller_id='seller-ae'), 'refresh-ae')

    def test_disconnect_requires_selection_then_leaves_other(self):
        with self.assertRaises(LookupError):
            self.store.disconnect('alice', 'seller', 'EU')
        self.store.disconnect('alice', 'seller', 'EU', seller_id='seller-eu')
        self.assertEqual(self.store.token('alice', 'seller', 'EU'), 'refresh-ae')
        remaining = [c for c in self.store.connections('alice') if c['active']]
        self.assertEqual([c['external_id'] for c in remaining], ['seller-ae'])

    def test_marketplace_mapping_replace_and_resolve(self):
        self.assertEqual(self.store.resolve_seller('alice', 'EU', 'UK-MKT'), 'seller-eu')
        self.assertEqual(self.store.resolve_seller('alice', 'EU', 'AE-MKT'), 'seller-ae')
        self.assertIsNone(self.store.resolve_seller('alice', 'EU', 'XX-MKT'))
        self.store.record_seller_marketplaces('alice', 'EU', 'seller-ae', ['AE-MKT', 'IN-MKT'])
        self.assertEqual(self.store.resolve_seller('alice', 'EU', 'IN-MKT'), 'seller-ae')
        self.store.record_seller_marketplaces('alice', 'EU', 'seller-ae', ['IN-MKT'])
        self.assertIsNone(self.store.resolve_seller('alice', 'EU', 'AE-MKT'))

    def test_onboarding_second_seller_and_require_each(self):
        self.onboarding.require_seller('alice', 'EU', 'seller-eu')
        self.onboarding.require_seller('alice', 'EU', 'seller-ae')
        with self.assertRaises(PermissionError):
            self.onboarding.require_seller('alice', 'EU', 'seller-other')

    async def test_gateway_listing_uses_mapped_seller(self):
        seen = []

        def handle(r):
            if r.url.path == '/auth/o2/token':
                return httpx.Response(200, json={'access_token': 'access', 'expires_in': 3600})
            seen.append(r.url.path)
            return httpx.Response(200, json={})

        config = Config('http://localhost', 'https://issuer.example.org',
                        'http://localhost/mcp', 'https://issuer.example.org/keys',
                        seller_id='id', seller_secret='secret')
        gateway = Gateway(self.store, config, httpx.MockTransport(handle))
        await gateway.get_listing('alice', {'region': 'EU', 'marketplace_id': 'AE-MKT', 'sku': 'sku1'})
        self.assertTrue(any('seller-ae' in p for p in seen), seen)
        await gateway.get_listing('alice', {'region': 'EU', 'marketplace_id': 'UK-MKT', 'sku': 'sku1'})
        self.assertTrue(any('seller-eu' in p for p in seen), seen)

    def test_worker_heartbeat_roundtrip(self):
        self.assertIsNone(self.store.last_heartbeat('worker'))
        self.store.heartbeat('worker')
        seen = self.store.last_heartbeat('worker')
        import time as _time
        self.assertTrue(0 <= _time.time() - seen < 5)

    def test_worker_execution_status_derivation(self):
        from seller_backend.app import worker_execution_status
        self.assertEqual(worker_execution_status(None, 1000), ('worker_never_seen', None))
        self.assertEqual(worker_execution_status(940, 1000), ('worker_live', 60))
        self.assertEqual(worker_execution_status(400, 1000), ('worker_live', 600))
        self.assertEqual(worker_execution_status(399, 1000), ('worker_stale', 601))

    async def test_authorize_cross_marketplace_rejected(self):
        config = Config('http://localhost', 'https://issuer.example.org',
                        'http://localhost/mcp', 'https://issuer.example.org/keys',
                        seller_id='id', seller_secret='secret')
        gateway = Gateway(self.store, config, httpx.MockTransport(lambda r: httpx.Response(200, json={})))
        entry = {'provider': 'seller'}
        policy = {'authority': 'seller'}
        conn = await gateway.families.authorize(
            'alice', {'region': 'EU', 'body': {'marketplaceIds': ['AE-MKT']}}, entry, policy)
        self.assertEqual(conn['external_id'], 'seller-ae')
        with self.assertRaises(PermissionError):
            await gateway.families.authorize(
                'alice', {'region': 'EU', 'body': {'marketplaceIds': ['AE-MKT', 'UK-MKT']}}, entry, policy)
        with self.assertRaises(PermissionError):
            await gateway.families.authorize(
                'alice', {'region': 'EU', 'body': {'marketplaceIds': ['AE-MKT'], 'sellerId': 'seller-eu'}}, entry, policy)
