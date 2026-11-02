import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
import httpx
from seller_backend.store import Store
from seller_backend.app import Config
from seller_backend.gateway import Gateway,validate_patch
from seller_backend.errors import UncertainWrite,Rejected


class GatewayTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'g.db'),Fernet.generate_key())
        self.store.initialize();self.store.provision('alice','a');self.store.connect('alice','seller','NA','seller-a','refresh')
        self.config=Config('http://localhost','https://issuer.example.org','http://localhost/mcp','https://issuer.example.org/keys',seller_id='id',seller_secret='secret')

    def tearDown(self):self.store.engine.dispose();self.tmp.cleanup()

    async def test_patch_transport_and_shared_token_cache(self):
        calls=[]
        def handle(r):
            calls.append(r)
            if r.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
            if r.method=='GET' and '/sellers/' in r.url.path:return httpx.Response(200,json={'payload':[{'marketplace':{'id':'US-ID'},'participation':{'isParticipating':True}}]})
            if r.method=='PATCH':return httpx.Response(200,json={'status':'ACCEPTED','submissionId':'s1'})
            return httpx.Response(200,json={'attributes':{}})
        gateway=Gateway(self.store,self.config,httpx.MockTransport(handle))
        payload={'region':'NA','marketplace_id':'US-ID','sku':'sku1','product_type':'PRODUCT','patches':[{'op':'replace','path':'/attributes/item_name','value':[{'value':'New','marketplace_id':'US-ID'}]}]}
        await gateway.get_listing('alice',payload)
        self.assertEqual((await gateway.patch_listing('alice',payload))['status'],'ACCEPTED')
        self.assertEqual(sum(r.url.path=='/auth/o2/token' for r in calls),1)

    async def test_write_transport_timeout_is_uncertain(self):
        def handle(r):
            if r.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
            raise httpx.ReadTimeout('timeout',request=r)
        gateway=Gateway(self.store,self.config,httpx.MockTransport(handle))
        with self.assertRaises(UncertainWrite):await gateway.request('alice','seller','NA','PATCH','/listings/2021-08-01/items/a/b',body={})

    def test_nested_patch_and_cross_marketplace_rejected(self):
        for patches in ([{'op':'replace','path':'/attributes/item_name/0/value','value':[]}],
                        [{'op':'replace','path':'/attributes/item_name','value':[{'marketplace_id':'OTHER'}]}]):
            with self.assertRaises(ValueError):validate_patch({'marketplace_id':'US-ID','product_type':'PRODUCT','patches':patches})

    def test_unverifiable_merge_and_selective_delete_rejected_before_queue(self):
        for op in ['merge','delete']:
            with self.assertRaises(ValueError):validate_patch({'marketplace_id':'US-ID','product_type':'PRODUCT','patches':[{'op':op,'path':'/attributes/item_name','value':[]}]})

    async def test_pause_during_token_refresh_prevents_patch(self):
        from seller_backend.worker import Worker,fingerprint
        seen=[];tokens=0;attrs={'item_name':[{'value':'Old'}]}
        self.store.cache_marketplaces('alice','NA',['US-ID'])
        def handle(request):
            nonlocal tokens
            if request.url.path=='/auth/o2/token':
                tokens+=1
                if tokens==2:self.store.set_enabled('alice',False)
                return httpx.Response(200,json={'access_token':'access','expires_in':1})
            if request.method=='GET':return httpx.Response(200,json={'attributes':attrs})
            seen.append(request)
            return httpx.Response(200,json={'status':'ACCEPTED'})
        gateway=Gateway(self.store,self.config,httpx.MockTransport(handle))
        payload={'region':'NA','marketplace_id':'US-ID','sku':'sku1','product_type':'PRODUCT','patches':[{'op':'replace','path':'/attributes/item_name','value':[{'value':'New'}]}],'expected':fingerprint(attrs)}
        job=self.store.enqueue('alice','listing_patch',payload,'race',True)
        self.assertEqual((await Worker(self.store,gateway).run(job))['status'],'blocked')
        self.assertEqual(seen,[])


class DisconnectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'd.db'), Fernet.generate_key())
        self.store.initialize()
        self.store.provision('alice', 'a')
        self.store.connect('alice', 'seller', 'NA', 'seller-a', 'refresh')

    def tearDown(self):
        self.store.engine.dispose()
        self.tmp.cleanup()

    def test_unknown_provider_leaves_connection_active(self):
        with self.assertRaises(LookupError):
            self.store.disconnect('alice', 'bogus', 'NA')
        conns = self.store.connections('alice')
        self.assertEqual(len(conns), 1)
        self.assertTrue(conns[0]['active'])

    def test_real_disconnect_deactivates_and_clears_secret(self):
        self.store.disconnect('alice', 'seller', 'NA')
        conns = self.store.connections('alice')
        self.assertEqual(len(conns), 1)
        self.assertFalse(conns[0]['active'])
        with self.assertRaises(LookupError):
            self.store.token('alice', 'seller', 'NA')
