import json
import re
from urllib.parse import parse_qs, urlparse
import gzip
import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
from sqlalchemy import update,select
import httpx
from seller_backend.store import Store,runtime,operation_state
from seller_backend.app import Config,build_app
from seller_backend.gateway import Gateway
from seller_backend.worker import Worker
import test_oauth_server as oauth_fixture


class HostedIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_complete_hosted_login_through_integrated_routes(self):
        fixture=oauth_fixture.OAuthTests()
        await fixture.asyncSetUp()
        try:
            cfg=Config(base_url=fixture.config.base_url,issuer=fixture.config.base_url,
                audience=fixture.config.resource,jwks_url='',auth_mode='hosted')
            app=build_app(cfg,fixture.store,auth_provider=fixture.provider)
            inner=app.app.app
            async with inner.router.lifespan_context(inner):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                        base_url=cfg.base_url,follow_redirects=False) as client:
                    authorized=await client.get('/authorize',params={
                        'client_id':fixture.client.client_id,'response_type':'code','scope':'seller.manage',
                        'redirect_uri':str(fixture.client.redirect_uris[0]),'state':'integrated-state',
                        'code_challenge':oauth_fixture.challenge(fixture.verifier),'code_challenge_method':'S256',
                        'resource':fixture.config.resource})
                    self.assertEqual(authorized.status_code,302,authorized.text)
                    login=await client.get(authorized.headers['location'])
                    self.assertEqual(login.status_code,302,login.text)
                    query=parse_qs(urlparse(login.headers['location']).query)
                    fixture.nonce=query['nonce'][0]
                    callback=await client.get('/oauth/oidc/callback',params={
                        'state':query['state'][0],'code':'verified-upstream-code'})
                    self.assertEqual(callback.status_code,200,callback.text)
                    self.assertIn('Connect chatgpt to Amazon Seller?',callback.text)
                    consent=re.search(r'name="consent" value="([^"]+)"',callback.text).group(1)
                    accepted=await client.post('/oauth/consent',data={'consent':consent,'decision':'allow'},
                        headers={'Origin':cfg.base_url})
                    self.assertEqual(accepted.status_code,302,accepted.text)
                    granted=parse_qs(urlparse(accepted.headers['location']).query)
                    self.assertEqual(granted['state'],['integrated-state'])
                    token=await client.post('/token',data={'grant_type':'authorization_code',
                        'client_id':fixture.client.client_id,'code':granted['code'][0],
                        'code_verifier':fixture.verifier,'redirect_uri':str(fixture.client.redirect_uris[0]),
                        'resource':fixture.config.resource})
                    self.assertEqual(token.status_code,200,token.text)
                    headers={'Authorization':'Bearer '+token.json()['access_token'],
                        'Accept':'application/json, text/event-stream'}
                    listed=await client.post('/mcp',headers=headers,
                        json={'jsonrpc':'2.0','id':1,'method':'tools/list'})
                    self.assertEqual(listed.status_code,200,listed.text)
                    self.assertIn('list_connections',{t['name'] for t in listed.json()['result']['tools']})
                    revoked=await client.post('/revoke',data={'client_id':fixture.client.client_id,
                        'token':token.json()['refresh_token']})
                    self.assertEqual(revoked.status_code,200,revoked.text)
                    denied=await client.post('/mcp',headers=headers,
                        json={'jsonrpc':'2.0','id':2,'method':'tools/list'})
                    self.assertEqual(denied.status_code,401,denied.text)
        finally:
            await fixture.asyncTearDown()

    async def test_hosted_opaque_token_reaches_mcp_tools(self):
        fixture=oauth_fixture.OAuthTests()
        await fixture.asyncSetUp()
        try:
            tokens=await fixture.tokens()
            cfg=Config(base_url=fixture.config.base_url,issuer=fixture.config.base_url,audience=fixture.config.resource,jwks_url='',auth_mode='hosted')
            app=build_app(cfg,fixture.store,auth_provider=fixture.provider)
            inner=app.app.app
            async with inner.router.lifespan_context(inner):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=cfg.base_url) as client:
                    response=await client.post('/mcp',headers={'Authorization':'Bearer '+tokens.access_token,'Accept':'application/json, text/event-stream'},json={'jsonrpc':'2.0','id':1,'method':'tools/list'})
                    self.assertEqual(response.status_code,200)
                    names={t['name'] for t in response.json()['result']['tools']}
                    self.assertTrue({'seller_data','update_advertising','bulk_update_listings'}<=names)
        finally:await fixture.asyncTearDown()


class Stream(httpx.AsyncByteStream):
    def __init__(self,data):self.data=data
    async def __aiter__(self):yield self.data


class FeedWorkerIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_feed_upload_submit_and_verified_readback(self):
        with tempfile.TemporaryDirectory() as directory:
            store=Store('sqlite:///'+str(Path(directory)/'f.db'),Fernet.generate_key());store.initialize();store.provision('alice','a')
            store.connect('alice','seller','NA','seller-a','refresh');store.cache_marketplaces('alice','NA',['US-ID'])
            cfg=Config('https://seller.example','https://id.example','https://seller.example/mcp','https://id.example/jwks',seller_id='id',seller_secret='secret')
            signed='https://bucket.s3.amazonaws.com/file?X-Amz-Signature=signature'
            report={'header':{'sellerId':'seller-a','version':'2.0','feedId':'feed1'},'issues':[],
                'summary':{'errors':0,'warnings':0,'messagesProcessed':1,'messagesAccepted':1,'messagesInvalid':0}}
            sent=[]
            def handle(request):
                path=request.url.path
                if path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
                if request.url.host=='bucket.s3.amazonaws.com':
                    self.assertNotIn('x-amz-access-token',request.headers);self.assertNotIn('authorization',request.headers)
                    if request.method=='PUT':sent.append('upload');return httpx.Response(200)
                    return httpx.Response(200,stream=Stream(gzip.compress(json.dumps(report).encode())))
                if request.method=='PATCH':self.assertEqual(request.url.params['mode'],'VALIDATION_PREVIEW');return httpx.Response(200,json={'status':'VALID','issues':[]})
                if path=='/feeds/2021-06-30/documents':return httpx.Response(200,json={'feedDocumentId':'doc1','url':signed})
                if path=='/feeds/2021-06-30/feeds':sent.append('submit');return httpx.Response(200,json={'feedId':'feed1'})
                if path=='/feeds/2021-06-30/feeds/feed1':return httpx.Response(200,json={'feedId':'feed1','feedType':'JSON_LISTINGS_FEED','marketplaceIds':['US-ID'],'processingStatus':'DONE','resultFeedDocumentId':'result1'})
                if path=='/feeds/2021-06-30/documents/result1':return httpx.Response(200,json={'feedDocumentId':'result1','url':signed,'compressionAlgorithm':'GZIP'})
                return httpx.Response(200,json={'attributes':{'item_name':[{'value':'New','marketplace_id':'US-ID'}]}})
            gateway=Gateway(store,cfg,httpx.MockTransport(handle));worker=Worker(store,gateway)
            payload={'region':'NA','marketplace_id':'US-ID','messages':[{'messageId':1,'sku':'sku1','operationType':'PATCH','productType':'PRODUCT','patches':[{'op':'replace','path':'/attributes/item_name','value':[{'value':'New','marketplace_id':'US-ID'}]}]}]}
            job=store.enqueue('alice','bulk_feed',payload,'feed-job')
            first=await worker.run(job);self.assertEqual(first['status'],'submitted')
            with store.engine.connect() as db:self.assertNotIn('signature',db.scalar(select(operation_state.c.secret)))
            with store.engine.begin() as db:db.execute(update(runtime).where(runtime.c.job_id==job).values(next_at=0))
            second=await worker.run(job);self.assertEqual(second['status'],'succeeded')
            self.assertEqual(sent,['upload','submit'])
            self.assertEqual(second['result']['verified_count'],1)
            store.engine.dispose()
