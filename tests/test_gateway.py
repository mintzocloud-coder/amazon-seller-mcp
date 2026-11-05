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


class SpRoutesTests(unittest.TestCase):
    """Suite batch 3: every newer SP adapter path must gateway-route.

    Before _SP_ROUTES existed, batch 2/3 adapter methods passed unit tests
    against mock gateways but would have failed closed in production with
    'Adapter operation not configured'. This test pins the route table
    against the concrete paths those methods send.
    """

    PATHS = [
        ('POST', '/sp/campaigns/delete'), ('POST', '/sp/adGroups'),
        ('POST', '/sp/keywords'), ('POST', '/sp/targets'),
        ('POST', '/sp/productAds'), ('PUT', '/sp/productAds'),
        ('POST', '/sp/productAds/list'), ('POST', '/sp/productAds/delete'),
        ('POST', '/sp/negativeKeywords'), ('PUT', '/sp/negativeKeywords'),
        ('POST', '/sp/negativeKeywords/list'), ('POST', '/sp/negativeKeywords/delete'),
        ('POST', '/sp/negativeTargets'), ('PUT', '/sp/negativeTargets'),
        ('POST', '/sp/negativeTargets/list'), ('POST', '/sp/negativeTargets/delete'),
        ('POST', '/sp/campaignNegativeKeywords'), ('PUT', '/sp/campaignNegativeKeywords'),
        ('POST', '/sp/campaignNegativeKeywords/list'), ('POST', '/sp/campaignNegativeKeywords/delete'),
        ('POST', '/sp/campaignNegativeTargets'), ('PUT', '/sp/campaignNegativeTargets'),
        ('POST', '/sp/campaignNegativeTargets/list'), ('POST', '/sp/campaignNegativeTargets/delete'),
        ('GET', '/sp/budgetRules'), ('POST', '/sp/budgetRules'), ('PUT', '/sp/budgetRules'),
        ('GET', '/sp/budgetRules/r1'), ('GET', '/sp/budgetRules/r1/campaigns'),
        ('POST', '/sp/campaigns/10/budgetRules'), ('GET', '/sp/campaigns/10/budgetRules'),
        ('DELETE', '/sp/campaigns/10/budgetRules/r1'),
        ('POST', '/sp/budgetRulesAssociation'), ('POST', '/sp/budgetRulesAssociation/delete'),
        ('POST', '/sp/rules/campaignOptimization'), ('PUT', '/sp/rules/campaignOptimization'),
        ('GET', '/sp/rules/campaignOptimization/10001'), ('DELETE', '/sp/rules/campaignOptimization/10001'),
        ('POST', '/sp/rules/campaignOptimization/eligibility'), ('POST', '/sp/rules/campaignOptimization/state'),
        ('POST', '/sp/rules/optimization'), ('PUT', '/sp/rules/optimization'),
        ('POST', '/sp/rules/optimization/search'), ('POST', '/sp/campaigns/10/optimizationRules'),
        ('GET', '/sp/campaign/recommendations'), ('POST', '/sp/campaign/recommendations'),
        ('POST', '/sp/targets/keywords/recommendations'), ('POST', '/sp/targets/products/recommendations'),
        ('POST', '/sp/targets/categories/recommendations'), ('POST', '/sp/targets/bid/recommendations'),
        ('POST', '/sp/targetPromotionGroups/recommendations'),
        ('POST', '/sp/targeting/recommendations/keywordGroups'),
        ('GET', '/sp/negativeTargets/brands/recommendations'),
        ('POST', '/sp/global/targets/bid/recommendations'),
        ('POST', '/sp/global/targets/keywords/recommendations/list'),
        ('GET', '/sp/targets/categories'),
        ('GET', '/sp/targets/category/cat-1/refinements'),
        ('POST', '/sp/targets/products/count'),
        ('POST', '/sp/negativeTargets/brands/search'),
        ('POST', '/sp/targetPromotionGroups'),
        ('POST', '/sp/targetPromotionGroups/list'),
        ('POST', '/sp/targetPromotionGroups/targets'),
        ('POST', '/sp/targetPromotionGroups/targets/list'),
        ('POST', '/sp/v1/events'),
        ('POST', '/sp/campaigns/budget/usage'),
        ('POST', '/sp/campaigns/budgetRecommendations'),
        ('POST', '/sp/campaigns/budgetRules/recommendations'),
        ('POST', '/sp/campaigns/initialBudgetRecommendation'),
    ]

    def test_every_new_sp_path_routes(self):
        import re
        from seller_backend.gateway import _SP_ROUTES
        operations = set()
        for method, path in self.PATHS:
            matches = [(op, ro) for (m, pat, op, ro) in _SP_ROUTES
                       if m == method and re.fullmatch(pat, path)]
            self.assertEqual(len(matches), 1, (method, path))
            operations.add(matches[0][0])
        self.assertEqual(len(operations), len(self.PATHS))


class SdReportFetchTests(GatewayTests):
    """Suite D14 remainder: SD v2 worker fetch through the gateway.

    The SD download contract is stubbed (its own validation is covered
    in test_ads_sd_ops); the fetch itself is exercised against a mock
    transport: unauthenticated, redirects off, byte-capped, paged.
    """

    async def test_sd_report_fetch_streams_and_pages(self):
        # MockTransport cannot stream, so the fetch is exercised against a
        # real localhost server (no external network): the production
        # code path streams through a real transport.
        import gzip as gzip_module
        import json as json_module
        import threading
        from datetime import datetime, timedelta, timezone
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from seller_backend.ads_sd_ops import SdReportDownloadContract
        rows = [{'campaignId': '10'}, {'campaignId': '11'}]
        payload = gzip_module.compress(json_module.dumps(rows).encode())

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            gateway = Gateway(self.store, self.config)
            now = datetime.now(timezone.utc)
            location = 'http://127.0.0.1:%d/r.json' % server.server_address[1]

            async def fake_contract(subject, region, profile_id, report_id):
                return SdReportDownloadContract(location=location,
                                                issued_at=now, expires_at=now + timedelta(seconds=30))
            gateway.sd.report_download_contract = fake_contract
            page = await gateway.ads_sd_report_download('alice', 'NA', '123', 'rep-1', offset=0, limit=1)
            self.assertEqual(page['total_rows'], 2)
            self.assertEqual(len(page['rows']), 1)
            self.assertEqual(page['next_offset'], 1)
            page2 = await gateway.ads_sd_report_download('alice', 'NA', '123', 'rep-1', offset=1, limit=1)
            self.assertIsNone(page2['next_offset'])

            async def stale_contract(subject, region, profile_id, report_id):
                return SdReportDownloadContract(location='https://bucket.s3.amazonaws.com/r.json',
                                                issued_at=now - timedelta(seconds=60),
                                                expires_at=now - timedelta(seconds=30))
            gateway.sd.report_download_contract = stale_contract
            with self.assertRaises(Rejected):
                await gateway.ads_sd_report_rows('alice', 'NA', '123', 'rep-1')
        finally:
            server.shutdown()
            server.server_close()
