import unittest
import json
import tempfile
import httpx
from dataclasses import replace
from pathlib import Path
from cryptography.fernet import Fernet
from starlette.testclient import TestClient
from seller_backend.app import build_app, Config
from seller_backend.store import Store
from mcp.server.auth.provider import AccessToken


class TestVerifier:
    async def verify_token(self,token):
        if token=='valid-owner':
            return AccessToken(token=token,client_id='test',subject='alice',scopes=['seller.manage'],resource='http://localhost/mcp')
        return None


class ServerTests(unittest.TestCase):
    def test_provider_diagnostics_reach_tools_and_jobs_without_secrets(self):
        self.store.connect('alice','seller','NA','seller-a','refresh')
        request_id='12345678-1234-1234-1234-123456789abc'
        calls=[]
        def handler(req):
            calls.append(req.url.path)
            if req.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'private-access','expires_in':3600})
            if req.url.path=='/sellers/v1/marketplaceParticipations':
                return httpx.Response(200,json={'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'},'participation':{'isParticipating':True}}]})
            return httpx.Response(403,headers={'x-amzn-RequestId':request_id,'private':'private-header'},json={'errors':[{'code':'private-code','message':'private-body'}]})
        config=replace(self.config,seller_id='id',seller_secret='secret')
        headers={'Authorization':'Bearer valid-owner','Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-06-18'}
        with TestClient(build_app(config,self.store,TestVerifier(),httpx.MockTransport(handler)),base_url='http://localhost') as client:
            def call(name,args):
                return client.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':args}}).json()['result']
            with self.assertLogs('seller_backend.app',level='WARNING') as logs:
                direct=call('get_listing',{'region':'NA','marketplace_id':'ATVPDKIKX0DER','sku':'sku'})
            self.assertTrue(direct['isError'])
            self.assertIn('access_denied',str(direct));self.assertIn(request_id,str(direct))
            report=call('request_report',{'region':'NA','marketplace_id':'ATVPDKIKX0DER','report_type':'GET_MERCHANT_LISTINGS_ALL_DATA','idempotency_key':'diagnostics'})
            self.assertIn('provider_diagnostics',str(report));self.assertIn(request_id,str(report))
            job=self.store.jobs('alice')[0]
            self.assertEqual(job['status'],'failed')
            self.assertEqual(json.loads(job['result'])['provider_diagnostics']['http_status'],403)
            before=len(calls)
            local=call('request_report',{'region':'NA','marketplace_id':'ATVPDKIKX0DER','report_type':'private-unknown','idempotency_key':'local'})
            self.assertTrue(local['isError']);self.assertIn('unsupported_report_type',str(local))
            self.assertEqual(len(calls),before);self.assertEqual(len(self.store.jobs('alice')),1)
            for secret in ['private-access','private-header','private-code','private-body','private-unknown']:
                self.assertNotIn(secret,str([direct,report,local,logs.output,job['result']]))

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'app.db'),Fernet.generate_key())
        self.store.initialize();self.store.provision('alice','company-a',True)
        self.config=Config(base_url='http://localhost',issuer='https://identity.example.org',audience='http://localhost/mcp',jwks_url='https://identity.example.org/jwks')

    def tearDown(self):
        self.store.engine.dispose();self.tmp.cleanup()

    def test_health_and_auth_metadata(self):
        with TestClient(build_app(self.config,self.store,TestVerifier()), base_url="http://localhost") as client:
            self.assertEqual(client.get('/health').status_code,200)
            self.assertEqual(client.get('/.well-known/oauth-protected-resource/mcp').status_code,200)
            r=client.post('/mcp',json={'jsonrpc':'2.0','id':1,'method':'tools/list'})
            self.assertEqual(r.status_code,401)

    def test_mcp_initialization_and_tools(self):
        headers={'Authorization':'Bearer valid-owner','Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-06-18'}
        with TestClient(build_app(self.config,self.store,TestVerifier()), base_url="http://localhost") as client:
            r=client.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'test','version':'1'}}})
            self.assertEqual(r.status_code,200)
            r=client.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':2,'method':'tools/list'})
            tools={t['name'] for t in r.json()['result']['tools']}
            self.assertIn('list_connections',tools)
            self.assertIn('admin_status',tools)
            r=client.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'list_connections','arguments':{}}})
            self.assertFalse(r.json()['result'].get('isError',False))

    def test_invalid_callback_does_not_exchange(self):
        with TestClient(build_app(self.config,self.store,TestVerifier()), base_url="http://localhost") as client:
            self.assertEqual(client.get('/oauth/seller/callback?state=bad&selling_partner_id=s&spapi_oauth_code=c').status_code,400)

    def test_private_mode_disables_public_seller_consent(self):
        headers={'Authorization':'Bearer valid-owner','Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-06-18'}
        with TestClient(build_app(self.config,self.store,TestVerifier()), base_url="http://localhost") as client:
            r=client.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'connect_amazon','arguments':{'provider':'seller','region':'NA'}}})
            self.assertTrue(r.json()['result']['isError'])

    def test_authenticated_listing_tool_to_amazon_transport(self):
        self.store.connect('alice','seller','NA','seller-a','refresh')
        discoveries=[]
        def handler(req):
            if req.url.path=='/auth/o2/token': return httpx.Response(200,json={'access_token':'access','expires_in':3600})
            if req.url.path=='/sellers/v1/marketplaceParticipations':
                discoveries.append(req.url.path)
                return httpx.Response(200,json={'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'},'participation':{'isParticipating':True}}]})
            self.assertEqual(req.url.path,'/listings/2021-08-01/items/seller-a/sku1')
            return httpx.Response(200,json={'sku':'sku1','issues':[]})
        config=replace(self.config,seller_id='id',seller_secret='secret')
        headers={'Authorization':'Bearer valid-owner','Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-06-18'}
        with TestClient(build_app(config,self.store,TestVerifier(),httpx.MockTransport(handler)),base_url='http://localhost') as client:
            r=client.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'get_listing','arguments':{'region':'NA','marketplace_id':'ATVPDKIKX0DER','sku':'sku1'}}})
            self.assertFalse(r.json()['result'].get('isError',False))
            self.assertIn('sku1',str(r.json()['result']))
            r=client.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'get_listing','arguments':{'region':'NA','marketplace_id':'ATVPDKIKX0DER','sku':'sku1'}}})
            self.assertFalse(r.json()['result'].get('isError',False))
            self.assertEqual(len(discoveries),1)

    def test_oauth_callback_roundtrip_and_replay(self):
        from seller_backend.onboarding import CompanyOnboarding
        CompanyOnboarding(self.store).approve_seller('alice','company-a','NA','seller-a')
        state=self.store.issue_state('alice','seller','NA')
        def handler(req):
            if req.url.path=='/auth/o2/token':
                return httpx.Response(200,json={'access_token':'access','refresh_token':'new-refresh','expires_in':3600})
            if req.url.path=='/sellers/v1/marketplaceParticipations':
                return httpx.Response(200,json={'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'},'participation':{'isParticipating':True}}]})
            self.assertEqual(req.url.path,'/listings/2021-08-01/items/seller-a')
            return httpx.Response(200,json={'numberOfResults':0,'items':[]})
        config=replace(self.config,seller_public=True,seller_id='id',seller_secret='secret')
        with TestClient(build_app(config,self.store,TestVerifier(),httpx.MockTransport(handler)),base_url='http://localhost') as client:
            url='/oauth/seller/callback?state='+state+'&selling_partner_id=seller-a&spapi_oauth_code=code'
            self.assertEqual(client.get(url).status_code,200)
            self.assertEqual(client.get(url).status_code,400)
        self.assertEqual(self.store.token('alice','seller','NA'),'new-refresh')

    def test_unverified_seller_callback_never_exchanges_or_connects(self):
        state=self.store.issue_state('alice','seller','NA')
        calls=[]
        def handler(req):
            calls.append(req)
            raise AssertionError('Unverified linkage must fail before provider exchange')
        config=replace(self.config,seller_public=True,seller_id='id',seller_secret='secret')
        with TestClient(build_app(config,self.store,TestVerifier(),httpx.MockTransport(handler)),base_url='http://localhost') as client:
            response=client.get('/oauth/seller/callback',params={'state':state,'selling_partner_id':'unverified','spapi_oauth_code':'code'})
            self.assertEqual(response.status_code,400)
        self.assertEqual(calls,[])
        self.assertEqual(self.store.connections('alice'),[])

    def test_approved_seller_id_with_other_seller_token_is_not_stored(self):
        from seller_backend.onboarding import CompanyOnboarding
        CompanyOnboarding(self.store).approve_seller('alice','company-a','NA','seller-a')
        state=self.store.issue_state('alice','seller','NA')
        probes=[]
        def handler(req):
            if req.url.path=='/auth/o2/token':
                return httpx.Response(200,json={'access_token':'seller-b-access','refresh_token':'seller-b-refresh','expires_in':3600})
            if req.url.path=='/sellers/v1/marketplaceParticipations':
                return httpx.Response(200,json={'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'},'participation':{'isParticipating':True}}]})
            probes.append(req.url.path)
            self.assertEqual(req.headers['x-amz-access-token'],'seller-b-access')
            return httpx.Response(403,json={'errors':[{'code':'Unauthorized'}]})
        config=replace(self.config,seller_public=True,seller_id='id',seller_secret='secret')
        with TestClient(build_app(config,self.store,TestVerifier(),httpx.MockTransport(handler)),base_url='http://localhost') as client:
            response=client.get('/oauth/seller/callback',params={'state':state,'selling_partner_id':'seller-a','spapi_oauth_code':'seller-b-code'})
            self.assertEqual(response.status_code,400)
        self.assertEqual(probes,['/listings/2021-08-01/items/seller-a'])
        self.assertEqual(self.store.connections('alice'),[])

    def test_mcp_explicit_patch_executes_once_and_records_history(self):
        self.store.connect('alice','seller','NA','seller-a','refresh')
        patches=[]
        def handle(request):
            if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
            if '/sellers/' in request.url.path:return httpx.Response(200,json={'payload':[{'marketplace':{'id':'US-ID'},'participation':{'isParticipating':True}}]})
            if request.method=='PATCH':patches.append(request);return httpx.Response(200,json={'status':'ACCEPTED','submissionId':'submission'})
            return httpx.Response(200,json={'attributes':{'item_name':[{'value':'Old'}]}})
        config=replace(self.config,seller_id='id',seller_secret='secret')
        headers={'Authorization':'Bearer valid-owner','Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-06-18'}
        arguments={'region':'NA','marketplace_id':'US-ID','sku':'sku1','product_type':'PRODUCT','patches':[{'op':'replace','path':'/attributes/item_name','value':[{'value':'New'}]}],'idempotency_key':'change-one'}
        with TestClient(build_app(config,self.store,TestVerifier(),httpx.MockTransport(handle)),base_url='http://localhost') as client:
            for ident in [1,2]:
                response=client.post('/mcp',headers=headers,json={'jsonrpc':'2.0','id':ident,'method':'tools/call','params':{'name':'patch_listing','arguments':arguments}})
                self.assertFalse(response.json()['result'].get('isError',False))
        self.assertEqual(len(patches),1)
        job=self.store.jobs('alice')[0]
        self.assertEqual(job['status'],'submitted')
        self.assertEqual([e['event'] for e in self.store.history('alice',job['id'])],['before_patch','submitted'])


class DownloadPreviewTests(unittest.TestCase):
    def test_small_content_returned_whole_under_preview_key(self):
        from seller_backend.app import _shape_download_result
        result = {'report_id': '1', 'byte_count': 5, 'content': 'a\tb\n'}
        shaped = _shape_download_result(result)
        self.assertEqual(shaped['content_preview'], 'a\tb\n')
        self.assertFalse(shaped['content_truncated'])
        self.assertNotIn('content', shaped)
        self.assertEqual(shaped['byte_count'], 5)

    def test_large_content_preview_cut_at_line_boundary(self):
        from seller_backend.app import _shape_download_result
        body = ('x' * 100 + '\n') * 100
        shaped = _shape_download_result({'report_id': '1', 'byte_count': len(body), 'content': body})
        self.assertTrue(shaped['content_truncated'])
        self.assertLessEqual(len(shaped['content_preview']), 4000)
        self.assertFalse(shaped['content_preview'].endswith('\n'))
        self.assertTrue(body.startswith(shaped['content_preview']))
        self.assertNotIn('content', shaped)
        self.assertEqual(shaped['byte_count'], len(body))

    def test_large_content_without_newlines_hard_cut(self):
        from seller_backend.app import _shape_download_result
        body = 'z' * 5000
        shaped = _shape_download_result({'report_id': '1', 'byte_count': 5000, 'content': body})
        self.assertTrue(shaped['content_truncated'])
        self.assertEqual(len(shaped['content_preview']), 4000)
        self.assertNotIn('content', shaped)

    def test_non_dict_or_missing_content_passes_through(self):
        from seller_backend.app import _shape_download_result
        self.assertEqual(_shape_download_result(None), None)
        self.assertEqual(_shape_download_result({'report_id': '1'}), {'report_id': '1'})


class ReportRequestValidationTests(unittest.TestCase):
    def test_known_listing_type_in_supported_region(self):
        from seller_backend.app import _validate_report_request
        _validate_report_request('GET_FLAT_FILE_OPEN_LISTINGS_DATA', 'NA')

    def test_known_analysis_type(self):
        from seller_backend.app import _validate_report_request
        _validate_report_request('GET_SALES_AND_TRAFFIC_REPORT', 'NA')

    def test_unknown_type_rejected(self):
        from seller_backend.app import _validate_report_request
        with self.assertRaises(ValueError):
            _validate_report_request('NOT_A_REPORT', 'NA')

    def test_known_type_in_unsupported_region_rejected(self):
        from seller_backend.app import _validate_report_request
        with self.assertRaises(ValueError):
            _validate_report_request('GET_FLAT_FILE_ORDER_REPORT_DATA_TAX', 'EU')

    def test_non_string_rejected(self):
        from seller_backend.app import _validate_report_request
        with self.assertRaises(ValueError):
            _validate_report_request(None, 'NA')
