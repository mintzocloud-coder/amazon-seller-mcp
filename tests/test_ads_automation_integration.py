"""Rule/report/worker integration; provider is a scoped backend fixture."""
import copy
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from cryptography.fernet import Fernet
from sqlalchemy import select,update
from seller_backend.store import Store,runtime
from seller_backend.worker import Worker
from seller_backend.ads_rules import AdsRule,AdsRules,ads_rules
from seller_backend.errors import Retryable,UncertainWrite


class AdsFixture:
    def __init__(self,store):
        self.store=store;self.ads=self;self.report_requests=[];self.writes=[];self.error=None;self.before=None
        self.current={'keywordId':'101','campaignId':'11','adGroupId':'22','bid':1.0,'state':'ENABLED'}
        self.reports={}

    def _authorized(self,*args):pass
    async def ads_profile_timezone(self,*args):return 'UTC'

    async def create_report(self,subject,region,profile,start,end,*,report_kind='campaigns',today=None,before_send=None):
        if before_send:before_send()
        ident='11111111-1111-1111-1111-111111111111' if report_kind=='keywords' else '22222222-2222-2222-2222-222222222222'
        self.reports[ident]=(report_kind,start,end);self.report_requests.append(report_kind)
        return {'report_id':ident,'status':'requested'}

    async def report_status(self,*args):return {'status':'COMPLETED'}

    async def ads_report_rows(self,subject,region,profile,ident):
        kind,start,end=self.reports[ident]
        if kind=='campaigns':return [{'campaignId':'11','date':start,'cost':10,'campaignBudgetCurrencyCode':'USD'}]
        return [{'keywordId':'101','campaignId':'11','adGroupId':'22','date':start,'cost':40,'sales14d':100,
                 'purchases14d':10,'clicks':100,'impressions':1000,'campaignBudgetCurrencyCode':'USD','matchType':'EXACT'}]

    async def list_keywords(self,*args,**kwargs):return {'keywords':[dict(self.current)],'nextToken':None}
    async def ads_snapshot(self,*args):return [dict(self.current)]
    async def ads_update(self,subject,payload,before_send=None):
        if self.before:self.before()
        if before_send:before_send()
        if self.error:raise self.error
        self.writes.append(copy.deepcopy(payload['changes']))
        self.current['bid']=payload['changes'][0]['bid']
        return {'results':[{'index':0,'status':'submitted','keywordId':'101'}]}
    async def ads_verify(self,subject,payload):
        return {'results':[{'index':i,'status':'succeeded'} for i,_ in enumerate(payload['changes'])]}


class AdsAutomationIntegrationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'a.db'),Fernet.generate_key())
        self.store.initialize()
        from seller_backend.ads_rules import ads_rule_meta
        ads_rule_meta.create_all(self.store.engine)
        self.store.provision('alice','a');self.store.connect('alice','seller','NA','seller-a','refresh')
        self.store.connect('alice','ads','NA','ads-a','refresh');self.store.bind_ads_profile('alice','NA','123','US','USD','seller-a')
        self.rules=AdsRules(self.store)
        self.rule=AdsRule(region='NA',profile_id='123',currency='USD',keyword_ids=['101'],target_acos='.3',min_clicks=30,min_spend=10,min_bid='.1',max_bid=2,max_step='.1',max_daily_spend=50)
        self.saved=self.rules.save('alice',self.rule);self.gateway=AdsFixture(self.store);self.worker=Worker(self.store,self.gateway)

    def tearDown(self):self.store.engine.dispose();self.tmp.cleanup()

    async def plan(self):
        jobs=self.rules.schedule();self.assertEqual(len(jobs),1)
        result=await self.worker.run(jobs[0]);self.assertEqual(result['status'],'succeeded',result)
        self.assertTrue(result['result']['planned'],result)
        self.assertEqual(self.gateway.writes,[])
        return result['result']['child_job']

    def pending(self):
        with self.store.engine.connect() as db:return db.scalar(select(ads_rules.c.pending_job).where(ads_rules.c.id==self.saved['id']))

    async def test_report_provenance_to_bounded_bid_and_verified_cooldown(self):
        child=await self.plan()
        self.assertEqual(self.gateway.report_requests,['keywords','campaigns'])
        first=await self.worker.run(child);self.assertEqual(first['status'],'submitted',first)
        self.assertEqual(self.gateway.writes,[[{'keywordId':'101','bid':.9}]])
        self.assertEqual(self.pending(),child)
        with self.store.engine.begin() as db:db.execute(update(runtime).where(runtime.c.job_id==child).values(next_at=0))
        second=await self.worker.run(child);self.assertEqual(second['status'],'succeeded',second)
        self.assertIsNone(self.pending())
        self.assertEqual(len(self.gateway.writes),1)

    async def test_ambiguous_write_retains_rule_reservation(self):
        child=await self.plan();self.gateway.error=UncertainWrite('unknown')
        result=await self.worker.run(child);self.assertEqual(result['status'],'needs_reconciliation',result)
        self.assertEqual(self.pending(),child)
        await self.worker.run(child);self.assertEqual(self.gateway.writes,[])

    async def test_definite_throttle_releases_reservation(self):
        child=await self.plan();self.gateway.error=Retryable('known_429')
        result=await self.worker.run(child);self.assertEqual(result['status'],'queued',result)
        self.assertIsNone(self.pending())

    async def test_pause_at_send_blocks_before_reservation(self):
        child=await self.plan();self.gateway.before=lambda:self.store.set_enabled('alice',False)
        result=await self.worker.run(child);self.assertEqual(result['status'],'blocked',result)
        self.assertIsNone(self.pending());self.assertEqual(self.gateway.writes,[])
