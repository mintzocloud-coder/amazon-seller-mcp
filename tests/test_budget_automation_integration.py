"""Provider-report provenance, all-campaign cap and durable budget readback integration."""
import copy
import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
from sqlalchemy import select,update
from seller_backend.store import Store,runtime
from seller_backend.worker import Worker
from seller_backend.budget_rules import BudgetRule,BudgetRules,budget_rules
from seller_backend.errors import UncertainWrite


class CampaignFixture:
    def __init__(self,store):
        self.store=store;self.ads=self;self.reports={};self.writes=[];self.scope_reads=[];self.error=None
        self.current={i:{'campaignId':i,'state':'ENABLED','budget':{'budgetType':'DAILY','budget':1.0}} for i in ['101','102']}
    def _authorized(self,*args):pass
    async def ads_profile_timezone(self,*args):return 'UTC'
    async def create_report(self,subject,region,profile,start,end,*,report_kind,today,before_send=None):
        if before_send:before_send()
        identifier='11111111-1111-1111-1111-111111111111' if start!=end else '22222222-2222-2222-2222-222222222222'
        self.reports[identifier]=(start,end)
        return {'report_id':identifier,'status':'requested'}
    async def report_status(self,*args):return {'status':'COMPLETED'}
    async def ads_report_rows(self,subject,region,profile,identifier):
        start,end=self.reports[identifier]
        if start==end:return [{'date':end,'campaignId':i,'cost':.1,'campaignBudgetCurrencyCode':'USD'} for i in self.current]
        # One performer can grow; the other stays in the target ACOS deadband.
        return [{'date':end,'campaignId':i,'cost':1 if i=='101' else 3,'sales14d':10,'clicks':100,'purchases14d':2,'impressions':1000,'campaignBudgetCurrencyCode':'USD'} for i in self.current]
    async def list_campaigns(self,*args,campaign_ids,**kwargs):
        self.scope_reads.append(list(campaign_ids))
        return {'campaigns':[copy.deepcopy(self.current[i]) for i in campaign_ids],'nextToken':None}
    async def ads_snapshot(self,subject,payload):
        return [copy.deepcopy(self.current[i]) for i in sorted(c['campaignId'] for c in payload['changes'])]
    async def ads_update(self,subject,payload,before_send=None):
        if before_send:before_send()
        if self.error:raise self.error
        self.writes.append(copy.deepcopy(payload['changes']))
        for change in payload['changes']:self.current[change['campaignId']]['budget']['budget']=change['budget']
        return {'results':[{'index':i,'status':'submitted'} for i,_ in enumerate(payload['changes'])]}
    async def ads_verify(self,subject,payload):
        return {'results':[{'index':i,'status':'succeeded' if self.current[c['campaignId']]['budget']['budget']==c['budget'] else 'submitted'} for i,c in enumerate(payload['changes'])]}


class BudgetAutomationIntegrationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'b.db'),Fernet.generate_key())
        self.store.initialize();self.store.provision('alice','a');self.store.connect('alice','seller','NA','seller-a','refresh')
        self.store.connect('alice','ads','NA','ads-a','refresh');self.store.bind_ads_profile('alice','NA','123','US','USD','seller-a')
        self.rules=BudgetRules(self.store)
        self.rule=BudgetRule(region='NA',profile_id='123',currency='USD',campaign_ids=['101','102'],target_acos='.3',min_clicks=30,min_spend='.5',min_daily_budget='.1',max_daily_budget=2,max_step='.1',max_combined_daily_budget='2.10',max_daily_spend=10)
        self.saved=self.rules.save('alice',self.rule);self.gateway=CampaignFixture(self.store);self.worker=Worker(self.store,self.gateway)
    def tearDown(self):self.store.engine.dispose();self.tmp.cleanup()
    async def plan(self):
        identifiers=self.rules.schedule();self.assertEqual(len(identifiers),1)
        result=await self.worker.run(identifiers[0]);self.assertEqual(result['status'],'succeeded',result)
        self.assertTrue(result['result']['planned'],result)
        self.assertEqual(self.gateway.writes,[])
        return result['result']['child_job']
    def pending(self):
        with self.store.engine.connect() as db:return db.scalar(select(budget_rules.c.pending_job).where(budget_rules.c.id==self.saved['id']))
    async def test_combined_ceiling_then_submitted_readback_and_cooldown(self):
        identifier=await self.plan()
        first=await self.worker.run(identifier);self.assertEqual(first['status'],'submitted',first)
        self.assertEqual(self.gateway.writes,[[{'campaignId':'101','budget':1.1}]])
        self.assertEqual(sum(c['budget']['budget'] for c in self.gateway.current.values()),2.1)
        self.assertTrue(all(set(ids)=={'101','102'} for ids in self.gateway.scope_reads))
        self.assertEqual(self.pending(),identifier)
        with self.store.engine.begin() as db:db.execute(update(runtime).where(runtime.c.job_id==identifier).values(next_at=0))
        second=await self.worker.run(identifier);self.assertEqual(second['status'],'succeeded',second)
        self.assertIsNone(self.pending());self.assertEqual(len(self.gateway.writes),1)
    async def test_changed_held_campaign_is_detected_before_send(self):
        identifier=await self.plan();self.gateway.current['102']['budget']['budget']=1.5
        result=await self.worker.run(identifier);self.assertEqual(result['status'],'blocked',result)
        self.assertEqual(self.gateway.writes,[]);self.assertIsNone(self.pending())
    async def test_uncertain_budget_write_holds_reservation(self):
        identifier=await self.plan();self.gateway.error=UncertainWrite('ambiguous_budget')
        result=await self.worker.run(identifier);self.assertEqual(result['status'],'needs_reconciliation',result)
        self.assertEqual(self.pending(),identifier)
        await self.worker.run(identifier);self.assertEqual(self.gateway.writes,[])
