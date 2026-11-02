import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.fernet import Fernet
from sqlalchemy import update
import httpx
from seller_backend.store import Store,runtime
from seller_backend.app import Config
from seller_backend.gateway import Gateway
from seller_backend.worker import Worker,fingerprint


class AdsWorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_budget_update_is_scoped_and_read_back_once(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store('sqlite:///'+str(Path(d)/'a.db'),Fernet.generate_key());store.initialize();store.provision('alice','a')
            store.connect('alice','seller','NA','seller-a','seller-refresh');store.connect('alice','ads','NA','company:a','ads-refresh')
            store.bind_ads_profile('alice','NA','123','US-ID','USD','seller-a')
            current={'campaignId':'1','state':'PAUSED','budget':{'budgetType':'DAILY','budget':10}}
            updates=[]
            def handle(request):
                if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
                self.assertEqual(request.headers['Amazon-Advertising-API-Scope'],'123')
                if request.url.path.endswith('/list'):return httpx.Response(200,json={'campaigns':[dict(current)]})
                updates.append(request);body=json.loads(request.content);current['budget']=body['campaigns'][0]['budget']
                return httpx.Response(200,json={'campaigns':{'success':[{'index':0,'campaignId':'1'}],'error':[]}})
            cfg=Config('https://seller.example','https://id.example','https://seller.example/mcp','https://id.example/jwks',ads_id='ads-id',ads_secret='ads-secret',ads_enabled=True)
            gateway=Gateway(store,cfg,httpx.MockTransport(handle));worker=Worker(store,gateway)
            payload={'region':'NA','profile_id':'123','entity':'campaigns','changes':[{'campaignId':'1','budget':20}],'expected':fingerprint([current])}
            job=store.enqueue('alice','ads_update',payload,'budget-one')
            self.assertEqual((await worker.run(job))['status'],'submitted')
            with store.engine.begin() as db:db.execute(update(runtime).where(runtime.c.job_id==job).values(next_at=0))
            clock=time.time()+2
            with patch('time.time',return_value=clock):self.assertEqual((await worker.run(job))['status'],'succeeded')
            self.assertEqual(len(updates),1)
            self.assertEqual(current['budget']['budget'],20)
            store.engine.dispose()

    async def test_portfolio_create_is_submitted_then_verified(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store('sqlite:///'+str(Path(d)/'a.db'),Fernet.generate_key());store.initialize();store.provision('alice','a')
            store.connect('alice','seller','NA','seller-a','seller-refresh');store.connect('alice','ads','NA','company:a','ads-refresh')
            store.bind_ads_profile('alice','NA','123','US-ID','USD','seller-a')
            created=[]
            def handle(request):
                if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
                self.assertEqual(request.headers['Amazon-Advertising-API-Scope'],'123')
                if request.url.path=='/portfolios':
                    created.append(request)
                    return httpx.Response(200,json={'portfolios':{'success':[{'index':0,'portfolioId':'77'}],'error':[]}})
                if request.url.path=='/portfolios/list':
                    return httpx.Response(200,json={'portfolios':[{'portfolioId':'77','name':'Launch','state':'ENABLED'}],'totalResults':1})
                raise AssertionError(request.url.path)
            cfg=Config('https://seller.example','https://id.example','https://seller.example/mcp','https://id.example/jwks',ads_id='ads-id',ads_secret='secret',ads_enabled=True)
            gateway=Gateway(store,cfg,httpx.MockTransport(handle));worker=Worker(store,gateway)
            payload={'region':'NA','profile_id':'123','portfolios':[{'name':'Launch','budget':{'policy':'NO_CAP'}}]}
            job=store.enqueue('alice','ads_portfolio_create',payload,'portfolio-one')
            self.assertEqual((await worker.run(job))['status'],'submitted')
            with store.engine.begin() as db:db.execute(update(runtime).where(runtime.c.job_id==job).values(next_at=0))
            clock=time.time()+2
            with patch('time.time',return_value=clock):self.assertEqual((await worker.run(job))['status'],'succeeded')
            self.assertEqual(len(created),1)
            store.engine.dispose()
