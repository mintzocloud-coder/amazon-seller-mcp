import unittest
import tempfile
from pathlib import Path
from datetime import datetime, timezone, timedelta
from cryptography.fernet import Fernet
import httpx

from seller_backend.store import Store
from seller_backend.service import Service
from seller_backend.amazon import Amazon


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store('sqlite:///' + str(Path(self.tmp.name)/'test.db'), Fernet.generate_key())
        self.store.initialize()
        self.store.provision('alice', 'company-a', True)
        self.store.provision('bob', 'company-b', False)
        self.service = Service(self.store)

    def tearDown(self):
        self.store.engine.dispose()
        self.tmp.cleanup()

    def test_identity_is_not_caller_company(self):
        self.assertEqual(self.store.identity('alice')['company'], 'company-a')
        with self.assertRaises(PermissionError): self.store.identity('unknown')

    def test_cannot_move_identity_to_another_company(self):
        with self.assertRaises(ValueError): self.store.provision('alice', 'company-b', False)

    def test_encrypted_tokens_and_tenant_isolation(self):
        self.store.connect('alice', 'seller', 'NA', 'seller-a', 'secret-refresh')
        self.assertNotIn('secret-refresh', str(self.store.connections('alice')))
        self.assertEqual(self.store.connections('bob'), [])
        self.assertEqual(self.store.token('alice', 'seller', 'NA'), 'secret-refresh')
        with self.assertRaises(LookupError): self.store.token('bob', 'seller', 'NA')

    def test_state_single_use_and_provider_binding(self):
        state = self.store.issue_state('alice', 'seller', 'NA')
        with self.assertRaises(ValueError): self.store.consume_state(state, 'ads')
        self.assertEqual(self.store.consume_state(state, 'seller')['subject'], 'alice')
        with self.assertRaises(ValueError): self.store.consume_state(state, 'seller')

    def test_job_dedup_and_isolation(self):
        a = self.store.enqueue('alice', 'sync', {'marketplace':'US'}, 'one')
        self.assertEqual(a, self.store.enqueue('alice', 'sync', {'marketplace':'US'}, 'one'))
        self.assertEqual(self.store.jobs('bob'), [])
        with self.assertRaises(ValueError): self.store.enqueue('alice', 'sync', {'marketplace':'UK'}, 'one')

    def test_pause_prevents_autonomous_enqueue(self):
        self.service.set_automation('alice', False)
        with self.assertRaises(ValueError): self.service.queue('alice','sync',{},'one',True)

    def test_worker_rechecks_pause(self):
        self.service.queue('alice','sync',{},'one',True)
        self.service.set_automation('alice', False)
        self.assertIsNone(self.store.claim())
        self.assertEqual(self.store.jobs('alice')[0]['status'], 'blocked')

    def test_worker_claim_once(self):
        self.service.queue('alice','sync',{},'one',False)
        job = self.store.claim()
        self.assertIsNotNone(job)
        self.assertIsNone(self.store.claim())
        self.store.complete(job['id'], job['lease'], {'ok': True})
        self.assertEqual(self.store.jobs('alice')[0]['status'], 'succeeded')

    def test_admin_access(self):
        with self.assertRaises(PermissionError): self.service.admin_status('bob')
        self.assertEqual(self.service.admin_status('alice')['companies'], 2)

    def test_disconnect_revokes_token(self):
        self.store.connect('alice','seller','NA','seller-a','refresh')
        self.store.disconnect('alice','seller','NA')
        with self.assertRaises(LookupError): self.store.token('alice','seller','NA')

    def test_schema_reinitialize(self):
        self.store.initialize()
        self.assertEqual(self.store.identity('alice')['company'],'company-a')

    def test_marketplace_cache_isolation_and_disconnect_invalidation(self):
        self.store.connect('alice','seller','NA','seller-a','refresh')
        self.store.cache_marketplaces('alice','NA',['US-ID'])
        self.assertEqual(self.store.cached_marketplaces('alice','NA'),['US-ID'])
        self.assertIsNone(self.store.cached_marketplaces('bob','NA'))
        self.store.disconnect('alice','seller','NA')
        self.assertIsNone(self.store.cached_marketplaces('alice','NA'))

    def test_cost_csv_validation_atomicity(self):
        report = self.service.import_costs('alice', 'marketplace,sku,currency,product,shipping,duty\nUS,x,USD,4,1,1\nUS,y,USD,NaN,1,1\n')
        self.assertFalse(report['imported'])
        self.assertEqual(self.service.costs('alice'), [])
        report = self.service.import_costs('alice', 'marketplace,sku,currency,product,shipping,duty\nUS,x,USD,4,1,1\n')
        self.assertTrue(report['imported'])
        self.assertEqual(self.service.costs('alice')[0]['landed_cost'],'6')
        self.assertEqual(self.service.costs('bob'),[])


class AmazonTests(unittest.IsolatedAsyncioTestCase):
    async def test_lwa_and_marketplaces_headers(self):
        seen=[]
        def handler(req):
            seen.append(req)
            if req.url.path == '/auth/o2/token':
                return httpx.Response(200,json={'access_token':'access','expires_in':3600})
            return httpx.Response(200,json={'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'}}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            api=Amazon(client,'cid','csecret')
            result=await api.call('seller','NA','refresh','GET','/sellers/v1/marketplaceParticipations')
        self.assertEqual(result['payload'][0]['marketplace']['id'],'ATVPDKIKX0DER')
        self.assertEqual(seen[1].headers['x-amz-access-token'],'access')
        self.assertNotIn('refresh',str(seen[1].url))

    async def test_invalid_region_before_network(self):
        async with httpx.AsyncClient(trust_env=False) as client:
            with self.assertRaises(ValueError):
                await Amazon(client,'id','secret').call('seller','WRONG','r','GET','/x')

    async def test_no_blind_write_retry(self):
        count=0
        def handler(req):
            nonlocal count
            if req.url.path == '/auth/o2/token': return httpx.Response(200,json={'access_token':'a','expires_in':3600})
            count+=1
            return httpx.Response(429,json={'message':'slow'})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(RuntimeError):
                await Amazon(client,'id','secret').call('seller','NA','r','PATCH','/x',body={})
        self.assertEqual(count,1)
