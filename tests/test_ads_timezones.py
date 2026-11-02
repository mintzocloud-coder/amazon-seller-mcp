import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from cryptography.fernet import Fernet
import httpx
from seller_backend.store import Store
from seller_backend.app import Config
from seller_backend.gateway import Gateway
from seller_backend.errors import Rejected
import test_ads_automation_integration as fixtures


class ProfileTimezoneTests(unittest.IsolatedAsyncioTestCase):
    async def check(self,zone):
        with tempfile.TemporaryDirectory() as d:
            store=Store('sqlite:///'+str(Path(d)/'z.db'),Fernet.generate_key());store.initialize();store.provision('alice','a')
            store.connect('alice','seller','NA','seller-a','refresh');store.connect('alice','ads','NA','ads-a','refresh')
            store.bind_ads_profile('alice','NA','123','US','USD','seller-a')
            def handle(request):
                if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
                return httpx.Response(200,json=[{'profileId':999,'currencyCode':'USD','timezone':'UTC'},
                    {'profileId':123,'currencyCode':'USD','timezone':zone}])
            cfg=Config('https://seller.example','https://id.example','https://seller.example/mcp','https://id.example/jwks',ads_id='id',ads_secret='secret',ads_enabled=True)
            try:return await Gateway(store,cfg,httpx.MockTransport(handle)).ads_profile_timezone('alice','NA','123')
            finally:store.engine.dispose()

    async def test_uses_selected_verified_profile_timezone(self):
        self.assertEqual(await self.check('America/Los_Angeles'),'America/Los_Angeles')

    async def test_unknown_or_missing_timezone_blocks_autonomous_dates(self):
        for zone in [None,'Made/Up','/etc/passwd']:
            with self.assertRaises(Rejected):await self.check(zone)


class LocalDatePlanningTests(unittest.IsolatedAsyncioTestCase):
    setUp=fixtures.AdsAutomationIntegrationTests.setUp
    tearDown=fixtures.AdsAutomationIntegrationTests.tearDown
    plan=fixtures.AdsAutomationIntegrationTests.plan
    async def test_reports_use_profile_local_date_across_utc_midnight(self):
        async def local_zone(*args):return 'America/Los_Angeles'
        self.gateway.ads_profile_timezone=local_zone
        fixed=datetime(2026,10,25,1,tzinfo=timezone.utc)
        class Clock:
            @staticmethod
            def now(zone):return fixed.astimezone(zone)
        with patch('seller_backend.ads_workflow.datetime',Clock):
            await self.plan()
        spend=self.gateway.reports['22222222-2222-2222-2222-222222222222']
        self.assertEqual(spend[1:],('2026-10-24','2026-10-24'))
