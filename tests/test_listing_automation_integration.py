"""Standing listing rules require direct provider preview and final live policy checks."""
import copy
import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
from sqlalchemy import update
from seller_backend.store import Store,runtime
from seller_backend.worker import Worker
from seller_backend.listing_rules import ListingRule,ListingRules


class ListingFixture:
    def __init__(self,store):
        self.store=store;self.calls=[];self.preview='VALID';self.before=None
        self.attributes={'item_name':[{'value':'  Seller approved   title  ','marketplace_id':'US','language_tag':'en_US'}]}
    async def ensure_market(self,*args):pass
    async def get_listing(self,*args):return {'attributes':copy.deepcopy(self.attributes)}
    def path(self,*args):return '/listings/2021-08-01/items/seller-a/sku'
    async def request(self,*args,**kwargs):
        self.assert_preview(kwargs)
        if kwargs.get('before_send'):kwargs['before_send']()
        self.calls.append('preview')
        return {'status':self.preview,'issues':[]}
    def assert_preview(self,kwargs):
        if kwargs['params']['mode']!='VALIDATION_PREVIEW':raise AssertionError('Not provider validation')
    async def patch_listing(self,subject,payload,before_send=None):
        if self.before:self.before()
        if before_send:before_send()
        self.calls.append('patch')
        self.attributes['item_name']=copy.deepcopy(payload['patches'][0]['value'])
        return {'status':'ACCEPTED','submissionId':'one'}


class ListingAutomationIntegrationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'l.db'),Fernet.generate_key())
        self.store.initialize();self.store.provision('alice','a');self.store.connect('alice','seller','NA','seller-a','refresh')
        self.rules=ListingRules(self.store);self.remote=ListingFixture(self.store);self.worker=Worker(self.store,self.remote)
        self.rules.save('alice',ListingRule(region='NA',marketplace_id='US',sku='sku',product_type='PRODUCT',attribute='item_name',language_tag='en_US',transform='normalize_whitespace'))
    def tearDown(self):self.store.engine.dispose();self.tmp.cleanup()
    async def schedule(self):
        queued=await self.rules.schedule(self.remote);self.assertEqual(len(queued),1)
        return queued[0]
    async def test_preview_then_patch_then_verified_readback(self):
        ident=await self.schedule()
        first=await self.worker.run(ident);self.assertEqual(first['status'],'submitted',first)
        self.assertEqual(self.remote.calls,['preview','patch'])
        with self.store.engine.begin() as db:db.execute(update(runtime).where(runtime.c.job_id==ident).values(next_at=0))
        second=await self.worker.run(ident);self.assertEqual(second['status'],'succeeded',second)
        self.assertEqual(self.remote.attributes['item_name'][0]['value'],'Seller approved title')
        self.assertEqual(self.remote.calls,['preview','patch'])
    async def test_invalid_preview_cannot_authorize_a_patch(self):
        ident=await self.schedule();self.remote.preview='INVALID'
        result=await self.worker.run(ident);self.assertEqual(result['status'],'blocked',result)
        self.assertEqual(self.remote.calls,['preview'])
    async def test_pause_after_preview_blocks_actual_send(self):
        ident=await self.schedule();self.remote.before=lambda:self.store.set_enabled('alice',False)
        result=await self.worker.run(ident);self.assertEqual(result['status'],'blocked',result)
        self.assertEqual(self.remote.calls,['preview'])
