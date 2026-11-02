import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
from sqlalchemy import select, update
from seller_backend.store import Store, jobs
from seller_backend.worker import Worker, fingerprint
from seller_backend.errors import Retryable, UncertainWrite


class Remote:
    def __init__(self):
        self.attributes={'item_name':[{'value':'Old','marketplace_id':'US-ID'}]}
        self.calls=[]; self.error=None; self.on_read=None

    async def get_listing(self,subject,payload):
        if self.on_read: self.on_read()
        return {'attributes':self.attributes}

    async def patch_listing(self,subject,payload,before_send=None):
        if before_send:before_send()
        self.calls.append(payload)
        if self.error: raise self.error
        return {'status':'ACCEPTED','submissionId':'submission-1'}

    async def create_report(self,subject,payload,before_send=None):
        if before_send:before_send()
        self.calls.append(payload)
        return {'reportId':'report-1'}


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'worker.db'),Fernet.generate_key())
        self.store.initialize();self.store.provision('alice','a');self.store.provision('bob','b')
        self.store.connect('alice','seller','NA','seller-a','refresh')
        self.remote=Remote();self.worker=Worker(self.store,self.remote)

    def tearDown(self):
        self.store.engine.dispose();self.tmp.cleanup()

    def enqueue(self,autonomous=False):
        self.payload={'region':'NA','marketplace_id':'US-ID','sku':'s','product_type':'PRODUCT',
          'patches':[{'op':'replace','path':'/attributes/item_name','value':[{'value':'New','marketplace_id':'US-ID'}]}],
          'expected':fingerprint(self.remote.attributes)}
        return self.store.enqueue('alice','listing_patch',self.payload,'key',autonomous)

    def state(self): return self.store.jobs('alice')[0]

    async def test_accepted_is_submitted_then_verified(self):
        job=self.enqueue()
        self.assertEqual((await self.worker.run(job))['status'],'submitted')
        self.assertEqual(self.state()['status'],'submitted')
        self.remote.attributes={'item_name':self.payload['patches'][0]['value']}
        from seller_backend.store import runtime
        with self.store.engine.begin() as db: db.execute(update(runtime).values(next_at=0))
        self.assertEqual((await self.worker.run(job))['status'],'succeeded')
        self.assertEqual(len(self.remote.calls),1)

    async def test_duplicate_delivery_does_not_repeat_write(self):
        job=self.enqueue();await self.worker.run(job);await self.worker.run(job)
        self.assertEqual(len(self.remote.calls),1)

    async def test_manual_edit_blocks_queued_patch(self):
        job=self.enqueue();self.remote.attributes={'item_name':[{'value':'Manual'}]}
        self.assertEqual((await self.worker.run(job))['status'],'blocked')
        self.assertEqual(self.remote.calls,[])

    async def test_price_rule_missing_listing_named_failure(self):
        from decimal import Decimal
        from seller_backend.errors import Rejected
        from seller_backend.policies import Policies, PriceRule
        rule = PriceRule(marketplace='US', sku='ghost-sku', currency='USD', product_type='PRODUCT',
                         minimum_price=Decimal('1'), maximum_price=Decimal('10'), target_price=Decimal('5'),
                         fixed_fee=Decimal('0'), fee_rate=Decimal('0'), margin_rate=Decimal('0'), tax_rate=Decimal('0'))
        saved = Policies(self.store).save('alice', rule)
        job = self.store.enqueue('alice', 'price_rule', {'rule_id': saved['id'], 'version': saved['version'], 'region': 'NA'}, 'price-key')

        class Failing:
            async def get_listing(self, subject, payload):
                raise Rejected('amazon_http_404')

        self.worker.gateway = Failing()
        out = await self.worker.run(job)
        self.assertEqual(out['status'], 'failed')
        self.assertEqual(out['result']['code'], 'price_rule_listing_not_found')

    async def test_disconnect_after_enqueue_blocks(self):
        job=self.enqueue();self.store.disconnect('alice','seller','NA')
        self.assertEqual((await self.worker.run(job))['status'],'blocked')
        self.assertEqual(self.remote.calls,[])

    async def test_pause_during_preflight_blocks_autonomous_write(self):
        job=self.enqueue(True)
        self.remote.on_read=lambda:self.store.set_enabled('alice',False)
        self.assertEqual((await self.worker.run(job))['status'],'blocked')
        self.assertEqual(self.remote.calls,[])

    async def test_timeout_after_send_is_not_retried(self):
        job=self.enqueue();self.remote.error=UncertainWrite('ambiguous_transport')
        self.assertEqual((await self.worker.run(job))['status'],'needs_reconciliation')
        await self.worker.run(job)
        self.assertEqual(len(self.remote.calls),1)

    async def test_throttled_write_can_be_rescheduled(self):
        job=self.enqueue();self.remote.error=Retryable('throttled',delay=30)
        self.assertEqual((await self.worker.run(job))['status'],'queued')
        self.assertEqual(self.state()['status'],'queued')
        self.assertEqual((await self.worker.run(job))['status'],'idle')

    async def test_report_creation_has_report_id(self):
        job=self.store.enqueue('alice','create_report',{'region':'NA','marketplace_id':'US-ID','report_type':'GET_MERCHANT_LISTINGS_ALL_DATA'},'report')
        self.assertEqual((await self.worker.run(job))['status'],'succeeded')
        self.assertIn('report-1',self.state()['result'])

    async def test_wrong_subject_cannot_read_job(self):
        job=self.enqueue()
        with self.assertRaises(LookupError): self.store.get_job('bob',job)

    async def test_price_rule_plans_then_executes_with_cost_guard(self):
        from seller_backend.policies import PriceRule,Policies
        from seller_backend.service import Service
        from test_policies import rule,listing
        from seller_backend.store import runtime
        self.remote.attributes=listing()
        Service(self.store).import_costs('alice','marketplace,sku,currency,product,shipping,duty\nUS,sku1,USD,6,1,1\n')
        policies=Policies(self.store);saved=policies.save('alice',rule())
        parent=policies.schedule()[0]
        result=await self.worker.run(parent)
        child=result['result']['child_job']
        self.assertEqual((await self.worker.run(child))['status'],'submitted')
        self.assertEqual(len(self.remote.calls),1)
        self.assertEqual(self.remote.calls[0]['patches'][0]['value'][0]['our_price'][0]['schedule'][0]['value_with_tax'],22)
        history=self.store.history('alice',child)
        self.assertEqual([e['event'] for e in history],['before_patch','submitted'])
        with self.assertRaises(LookupError):self.store.history('bob',child)

    async def test_cost_change_before_child_write_blocks(self):
        from seller_backend.policies import Policies
        from seller_backend.service import Service
        from test_policies import rule,listing
        self.remote.attributes=listing();service=Service(self.store)
        service.import_costs('alice','marketplace,sku,currency,product,shipping,duty\nUS,sku1,USD,6,1,1\n')
        policies=Policies(self.store);policies.save('alice',rule())
        parent=policies.schedule()[0];child=(await self.worker.run(parent))['result']['child_job']
        service.import_costs('alice','marketplace,sku,currency,product,shipping,duty\nUS,sku1,USD,25,1,1\n')
        self.assertEqual((await self.worker.run(child))['status'],'blocked')
        self.assertEqual(self.remote.calls,[])

    async def test_paused_autonomy_still_reconciles_existing_acceptance(self):
        from seller_backend.store import runtime
        job=self.enqueue(True);await self.worker.run(job)
        self.store.set_enabled('alice',False)
        self.remote.attributes={'item_name':self.payload['patches'][0]['value']}
        with self.store.engine.begin() as db:db.execute(update(runtime).where(runtime.c.job_id==job).values(next_at=0))
        self.assertEqual((await self.worker.run(job))['status'],'succeeded')
        self.assertEqual(len(self.remote.calls),1)

    async def test_crashed_preflight_is_requeued_with_new_lease(self):
        job=self.enqueue();old=self.store.claim(job)
        with self.store.engine.begin() as db:db.execute(update(jobs).where(jobs.c.id==job).values(lease_until=0))
        self.store.recover_expired()
        self.assertEqual(self.state()['status'],'queued')
        current=self.store.claim(job)
        self.assertNotEqual(old['lease'],current['lease'])
        with self.assertRaises(ValueError):self.store.complete(job,old['lease'],{})

    async def test_crashed_after_send_is_never_automatically_requeued(self):
        job=self.enqueue();claimed=self.store.claim(job);self.store.guard(claimed,mark_write=True)
        with self.store.engine.begin() as db:db.execute(update(jobs).where(jobs.c.id==job).values(lease_until=0))
        self.store.recover_expired()
        self.assertEqual(self.state()['status'],'needs_reconciliation')
        self.assertIsNone(self.store.claim(job))
