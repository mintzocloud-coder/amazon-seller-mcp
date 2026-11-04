"""Seller adapters exercise validation and isolated HTTP download boundaries."""
import gzip
import unittest
import httpx
from seller_backend.errors import Rejected, Retryable
from seller_backend.seller_ops import SellerOperations, operation_descriptor, REPORT_TYPES

MARKET = 'ATVPDKIKX0DER'
BASE = {'region':'NA', 'marketplace_id':MARKET}
REPORT = {'reportId':'123', 'marketplaceIds':[MARKET], 'reportType':'GET_MERCHANT_LISTINGS_ALL_DATA',
          'processingStatus':'DONE', 'reportDocumentId':'amzn1.spdoc.doc-1'}
DOCUMENT = {'reportDocumentId':'amzn1.spdoc.doc-1', 'url':'https://d123.cloudfront.net/content?signature=secret'}

class ResponseStream(httpx.AsyncByteStream):
    def __init__(self, data): self.data = data
    async def __aiter__(self):
        for offset in range(0, len(self.data), 16):
            yield self.data[offset:offset+16]

class GatewayFixture:
    def __init__(self, responses=None): self.responses=list(responses or []);self.calls=[];self.markets=[]
    async def ensure_market(self,subject,region,market):
        self.markets.append((subject,region,market))
        if subject!='alice' or market!=MARKET: raise Rejected('marketplace_not_participating')
    async def request(self,subject,provider,region,method,path,**kwargs):
        self.calls.append((subject,provider,region,method,path,kwargs))
        if subject!='alice': raise Rejected('access_denied')
        return self.responses.pop(0)

class SellerOperationTests(unittest.IsolatedAsyncioTestCase):
    async def test_orders_current_path_and_filters(self):
        gateway=GatewayFixture([{'orders':[]}]);ops=SellerOperations(gateway)
        await ops.search_orders('alice',{**BASE,'created_after':'2026-01-01T00:00:00Z','statuses':['UNSHIPPED'],'page_size':20})
        self.assertEqual(gateway.calls[0][4],'/orders/2026-01-01/orders')
        self.assertEqual(gateway.calls[0][5]['params'],{'marketplaceIds':MARKET,'createdAfter':'2026-01-01T00:00:00Z','fulfillmentStatuses':'UNSHIPPED','maxResultsPerPage':20})
        self.assertEqual(gateway.markets,[('alice','NA',MARKET)])

    async def test_orders_invalid_and_pii_filters_fail_before_send(self):
        bad=[{}, {'created_after':'bad'}, {'created_after':'2026-01-01T00:00:00Z','updated_after':'2026-01-01T00:00:00Z'},
             {'created_after':'2026-01-01T00:00:00Z','statuses':['Unshipped']},
             {'created_after':'2026-01-01T00:00:00Z','included_data':['BUYER']},
             {'created_after':'2026-01-01T00:00:00Z','page_size':True},
             {'created_after':'2026-01-01T00:00:00Z','created_before':'2025-01-01T00:00:00Z'},
             {'created_after':'2026-01-01T00:00:00Z','company_id':'other'}]
        for extra in bad:
            gateway=GatewayFixture()
            with self.subTest(extra=extra),self.assertRaises(ValueError): await SellerOperations(gateway).search_orders('alice',{**BASE,**extra})
            self.assertEqual(gateway.calls,[])

    async def test_order_response_market_is_checked(self):
        gateway=GatewayFixture([{'order':{'orderId':'123-1234567-1234567','salesChannel':{'marketplaceId':'OTHER'}}}])
        with self.assertRaises(Rejected):await SellerOperations(gateway).get_order('alice',{**BASE,'order_id':'123-1234567-1234567'})

    async def test_order_search_response_market_is_checked(self):
        gateway=GatewayFixture([{'orders':[{'salesChannel':{'marketplaceId':'OTHER'}}]}])
        with self.assertRaises(Rejected):await SellerOperations(gateway).search_orders('alice',{**BASE,'created_after':'2026-01-01T00:00:00Z'})

    async def test_tenant_check_precedes_api(self):
        gateway=GatewayFixture()
        with self.assertRaises(Rejected):await SellerOperations(gateway).get_catalog_item('bob',{**BASE,'asin':'B012345678'})
        self.assertEqual(gateway.calls,[])

    async def test_catalog_search_current_schema(self):
        gateway=GatewayFixture([{'items':[]}])
        await SellerOperations(gateway).search_catalog('alice',{**BASE,'keywords':['coffee maker'],'included_data':['summaries','images'],'page_size':20})
        self.assertEqual(gateway.calls[0][4],'/catalog/2022-04-01/items')
        self.assertEqual(gateway.calls[0][5]['params']['keywords'],'coffee maker')
        self.assertEqual(gateway.calls[0][5]['params']['includedData'],'summaries,images')

    async def test_catalog_rejects_mutually_exclusive_and_seller_id(self):
        for extra in [{'keywords':['coffee'],'identifiers':['123'],'identifier_type':'UPC'},
                      {'identifiers':['123']},{'identifiers':['sku'],'identifier_type':'SKU'},
                      {'keywords':['coffee'],'seller_id':'OTHER'}, {'keywords':['coffee'],'page_size':21},
                      {'keywords':['coffee'],'included_data':['vendorDetails']}]:
            gateway=GatewayFixture()
            with self.subTest(extra=extra),self.assertRaises(ValueError):await SellerOperations(gateway).search_catalog('alice',{**BASE,**extra})
            self.assertEqual(gateway.calls,[])

    async def test_item_offers_and_fee_estimate(self):
        gateway=GatewayFixture([{},{}]);ops=SellerOperations(gateway)
        await ops.get_item_offers('alice',{**BASE,'asin':'B012345678','condition':'Used','customer_type':'Business'})
        self.assertEqual(gateway.calls[0][5]['params'],{'MarketplaceId':MARKET,'ItemCondition':'Used','CustomerType':'Business'})
        await ops.estimate_fees('alice',{**BASE,'asin':'B012345678','currency':'USD','price':'20.50','shipping':'1.25','amazon_fulfilled':True,'identifier':'fee-1'})
        body=gateway.calls[1][5]['body']['FeesEstimateRequest']
        self.assertEqual(body['PriceToEstimateFees']['ListingPrice'],{'CurrencyCode':'USD','Amount':20.5})
        self.assertEqual(body['Identifier'],'fee-1')
        self.assertEqual(gateway.calls[1][3],'POST')

    async def test_fee_amount_validation(self):
        for amount in ['NaN','Infinity','-1','1e100',True,None]:
            gateway=GatewayFixture()
            with self.subTest(amount=amount),self.assertRaises(ValueError): await SellerOperations(gateway).estimate_fees('alice',{**BASE,'asin':'B012345678','price':amount,'currency':'USD','identifier':'fee-1','amazon_fulfilled':True})
            self.assertEqual(gateway.calls,[])

    async def test_report_listing_filters_and_pagination(self):
        gateway=GatewayFixture([{'reports':[REPORT]}, {'reports':[REPORT]}]);ops=SellerOperations(gateway)
        await ops.list_reports('alice',{**BASE,'report_types':[REPORT['reportType']],'page_size':25})
        self.assertEqual(gateway.calls[0][5]['params'],{'marketplaceIds':MARKET,'reportTypes':REPORT['reportType'],'pageSize':25})
        await ops.list_reports('alice',{**BASE,'next_token':'opaque'})
        self.assertEqual(gateway.calls[1][5]['params'],{'nextToken':'opaque'})
        with self.assertRaises(ValueError):await ops.list_reports('alice',{**BASE,'next_token':'x','report_types':[REPORT['reportType']]})

    async def test_report_document_binds_type_and_document_to_own_report(self):
        gateway=GatewayFixture([REPORT,DOCUMENT]);result=await SellerOperations(gateway).get_report_document('alice',{**BASE,'report_id':'123'})
        self.assertNotIn('url',result)
        self.assertEqual(result['report_document_id'],DOCUMENT['reportDocumentId'])
        self.assertEqual(gateway.calls[1][4],'/reports/2021-06-30/documents/amzn1.spdoc.doc-1')
        self.assertEqual(gateway.calls[1][5]['params'],{'enableContentEncodingUrlHeader':'false'})

    async def test_restricted_document_fail_closed_without_hook(self):
        restricted={**REPORT,'reportType':'GET_FLAT_FILE_ORDER_REPORT_DATA_SHIPPING'}
        gateway=GatewayFixture([restricted])
        with self.assertRaises(Rejected):await SellerOperations(gateway).get_report_document('alice',{**BASE,'report_id':'123'})
        self.assertEqual(len(gateway.calls),1)

    async def test_restricted_document_uses_specific_path_hook(self):
        class RestrictedGateway(GatewayFixture):
            async def request_restricted(self,subject,region,method,path,**kwargs):
                self.restricted=(subject,region,method,path,kwargs); return DOCUMENT
        gateway=RestrictedGateway([{**REPORT,'reportType':'GET_FLAT_FILE_ORDER_REPORT_DATA_SHIPPING'}])
        await SellerOperations(gateway).get_report_document('alice',{**BASE,'report_id':'123'})
        self.assertEqual(gateway.restricted[3],'/reports/2021-06-30/documents/amzn1.spdoc.doc-1')
        self.assertEqual(len(gateway.calls),1)

    async def test_report_invalid_metadata_never_fetches_document(self):
        for report in [{**REPORT,'marketplaceIds':['OTHER']},{**REPORT,'reportType':'UNKNOWN'},
                       {**REPORT,'processingStatus':'IN_PROGRESS'},{**REPORT,'reportId':'another'}]:
            gateway=GatewayFixture([report])
            with self.subTest(report=report),self.assertRaises(Rejected):await SellerOperations(gateway).get_report_document('alice',{**BASE,'report_id':'123'})
            self.assertEqual(len(gateway.calls),1)

    async def test_download_plain_and_gzip_are_bounded_and_have_no_credentials(self):
        for compressed in (False,True):
            document={**DOCUMENT,**({'compressionAlgorithm':'GZIP'} if compressed else {})};seen=[]
            def handle(req):
                seen.append(req)
                return httpx.Response(200,headers={'content-type':'text/tab-separated-values; charset=utf-8'},stream=ResponseStream(gzip.compress(b'sku\tqty\na\t1\n') if compressed else b'sku\tqty\na\t1\n'))
            gateway=GatewayFixture([REPORT,document]);ops=SellerOperations(gateway,download_hosts=['d123.cloudfront.net'],transport=httpx.MockTransport(handle))
            result=await ops.download_report('alice',{**BASE,'report_id':'123'})
            self.assertEqual(result['content'],'sku\tqty\na\t1\n')
            self.assertNotIn('url',result)
            for header in ['authorization','x-amz-access-token','cookie']:self.assertNotIn(header,seen[0].headers)

    async def test_download_rejects_ssrf_urls(self):
        for url in ['http://d123.cloudfront.net/a','https://127.0.0.1/a','https://d123.cloudfront.net.evil/a',
                    'https://user:pass@d123.cloudfront.net/a','https://d123.cloudfront.net:8443/a',
                    'https://d123.cloudfront.net/a#fragment','https://d123.cloudfront.net./a']:
            gateway=GatewayFixture([REPORT,{**DOCUMENT,'url':url}]);seen=[]
            ops=SellerOperations(gateway,download_hosts=['d123.cloudfront.net'],transport=httpx.MockTransport(lambda r:seen.append(r)))
            with self.subTest(url=url),self.assertRaises(Rejected):await ops.download_report('alice',{**BASE,'report_id':'123'})
            self.assertEqual(seen,[])

    async def test_download_requires_configured_exact_host(self):
        gateway=GatewayFixture([REPORT,DOCUMENT])
        with self.assertRaises(Rejected):await SellerOperations(gateway).download_report('alice',{**BASE,'report_id':'123'})

    async def test_download_rejects_redirect_and_does_not_follow(self):
        seen=[]
        def handle(req):seen.append(req);return httpx.Response(302,headers={'location':'http://127.0.0.1/private'})
        gateway=GatewayFixture([REPORT,DOCUMENT]);ops=SellerOperations(gateway,download_hosts=['d123.cloudfront.net'],transport=httpx.MockTransport(handle))
        with self.assertRaises(Rejected):await ops.download_report('alice',{**BASE,'report_id':'123'})
        self.assertEqual(len(seen),1)

    async def test_download_rejects_compression_bomb_and_truncation(self):
        for content in [gzip.compress(b'A'*10000),gzip.compress(b'abc')[:-3],gzip.compress(b'abc')+gzip.compress(b'def')]:
            gateway=GatewayFixture([REPORT,{**DOCUMENT,'compressionAlgorithm':'GZIP'}]);ops=SellerOperations(gateway,download_hosts=['d123.cloudfront.net'],max_decoded_bytes=100,transport=httpx.MockTransport(lambda r:httpx.Response(200,stream=ResponseStream(content))))
            with self.subTest(size=len(content)),self.assertRaises(Rejected):await ops.download_report('alice',{**BASE,'report_id':'123'})

    async def test_download_rejects_wire_limit_and_bad_content_encoding(self):
        for headers,content in [({'content-length':'1000'},b'a'),({},b'A'*101),({'content-encoding':'br'},b'abc')]:
            gateway=GatewayFixture([REPORT,DOCUMENT]);ops=SellerOperations(gateway,download_hosts=['d123.cloudfront.net'],max_wire_bytes=100,transport=httpx.MockTransport(lambda r:httpx.Response(200,headers=headers,stream=ResponseStream(content))))
            with self.subTest(headers=headers),self.assertRaises(Rejected):await ops.download_report('alice',{**BASE,'report_id':'123'})

    async def test_download_transport_error_does_not_leak_presigned_url(self):
        def handle(req):raise httpx.ConnectError('secret signed URL '+str(req.url))
        gateway=GatewayFixture([REPORT,DOCUMENT]);ops=SellerOperations(gateway,download_hosts=['d123.cloudfront.net'],transport=httpx.MockTransport(handle))
        with self.assertRaises(Retryable) as caught:await ops.download_report('alice',{**BASE,'report_id':'123'})
        self.assertNotIn('secret',str(caught.exception))

    def test_quota_descriptors_are_exact_and_default_unknown_to_none(self):
        self.assertEqual(operation_descriptor('GET','/orders/2026-01-01/orders')['rate'],.0056)
        self.assertEqual(operation_descriptor('GET','/reports/2021-06-30/reports')['rate'],.0222)
        self.assertEqual(operation_descriptor('GET','/reports/2021-06-30/documents/doc')['rate'],.0167)
        self.assertIsNone(operation_descriptor('DELETE','/orders/2026-01-01/orders'))
        self.assertIsNone(operation_descriptor('GET','/orders/v0/orders'))
        self.assertIsNone(operation_descriptor('GET','https://evil/orders/2026-01-01/orders'))
        self.assertTrue(REPORT_TYPES['GET_FLAT_FILE_ORDER_REPORT_DATA_SHIPPING']['restricted'])
        self.assertFalse(REPORT_TYPES['GET_MERCHANT_LISTINGS_ALL_DATA']['restricted'])
        # Analyzer-supported types must pass the download gate in every
        # region, or analyze calls fail with report_type_unsupported before
        # any download (repro 31 Oct: 6 rejections on the FBA returns type).
        from seller_backend.seller_ops import _report_type
        for name in ('GET_FBA_FULFILLMENT_CUSTOMER_RETURNS_DATA', 'GET_SALES_AND_TRAFFIC_REPORT'):
            for region in ('NA', 'EU', 'FE'):
                entry = _report_type(name, region)
        # Wave 1 report-type role read (4 Nov 2026): roles from the
        # official Performance Reports page; any-of semantics, neither
        # role configured for SEEANS today, so live calls 403 with
        # cause — but the types must pass the gate, not fail as
        # unsupported before any download.
        self.assertEqual(REPORT_TYPES['GET_SELLER_FEEDBACK_DATA']['roles'],
                         ('Selling Partner Insights', 'Amazon Fulfillment'))
        self.assertEqual(REPORT_TYPES['GET_V2_SELLER_PERFORMANCE_REPORT']['roles'],
                         ('Selling Partner Insights',))
        for name in ('GET_SELLER_FEEDBACK_DATA', 'GET_V2_SELLER_PERFORMANCE_REPORT'):
            self.assertFalse(REPORT_TYPES[name]['restricted'])
            for region in ('NA', 'EU', 'FE'):
                _report_type(name, region)
                self.assertFalse(entry['restricted'])
                self.assertEqual(('NA', 'EU', 'FE'), entry['regions'])

    async def test_download_total_deadline_stops_slow_stream(self):
        import asyncio
        class SlowStream(httpx.AsyncByteStream):
            async def __aiter__(self):
                for _ in range(10):
                    await asyncio.sleep(.01)
                    yield b'a'
        gateway=GatewayFixture([REPORT,DOCUMENT])
        ops=SellerOperations(gateway,download_hosts=['d123.cloudfront.net'],download_timeout_seconds=.025,
                             transport=httpx.MockTransport(lambda r:httpx.Response(200,stream=SlowStream())))
        with self.assertRaises(Retryable) as caught:
            await ops.download_report('alice',{**BASE,'report_id':'123'})
        self.assertEqual(str(caught.exception),'report_download_transport')

    def test_download_config_rejects_numeric_aliases_and_untrusted_dns(self):
        for host in ['127.1','0x7f.0.0.1','127.0.0.1','example.com','reports.internal','d123.cloudfront.net.evil',
                     's3.amazonaws.com.evil','example.amazonaws.com','D123.cloudfront.net','*.cloudfront.net']:
            with self.subTest(host=host),self.assertRaises(ValueError):
                SellerOperations(None,download_hosts=[host])
        for host in ['d123.cloudfront.net','s3.amazonaws.com','tortuga-prod-na.s3-external-1.amazonaws.com',
                     'report-bucket.s3.us-east-1.amazonaws.com','report-bucket.s3-eu-west-1.amazonaws.com']:
            self.assertEqual(SellerOperations(None,download_hosts=[host])._download_url('https://'+host+'/a'),'https://'+host+'/a')

    def test_download_rejection_names_hostname_only(self):
        ops = SellerOperations(None,download_hosts=['s3.amazonaws.com'])
        with self.assertRaises(Rejected) as caught:
            ops._download_url('https://report-bucket.s3.us-east-1.amazonaws.com/a?X-Amz-Signature=abc')
        self.assertEqual(str(caught.exception),'report_download_destination_rejected-report-bucket-s3-us-east-1-amazonaws-com')

    async def test_malformed_enum_values_are_clean_validation_errors(self):
        cases=[('get_catalog_item',{'region':{},'marketplace_id':MARKET,'asin':'B012345678'}),
               ('get_item_offers',{**BASE,'asin':'B012345678','condition':[]}),
               ('get_item_offers',{**BASE,'asin':'B012345678','customer_type':{}}),
               ('search_catalog',{**BASE,'identifiers':['123'],'identifier_type':[]})]
        for method,payload in cases:
            gateway=GatewayFixture()
            with self.subTest(method=method,payload=payload),self.assertRaises(ValueError):
                await getattr(SellerOperations(gateway),method)('alice',payload)
            self.assertEqual(gateway.calls,[])

    async def test_malformed_provider_records_fail_closed(self):
        for value in [None,[],42]:
            gateway=GatewayFixture([{'order':value}])
            with self.subTest(kind='order',value=value),self.assertRaises(Rejected):
                await SellerOperations(gateway).get_order('alice',{**BASE,'order_id':'123-1234567-1234567'})
            gateway=GatewayFixture([{**REPORT,'marketplaceIds':value}])
            with self.subTest(kind='report',value=value),self.assertRaises(Rejected):
                await SellerOperations(gateway).get_report('alice',{**BASE,'report_id':'123'})

class SellerGatewayIntegrationTests(unittest.IsolatedAsyncioTestCase):
    """Actual credential resolution, quota adapters and Amazon HTTP transport."""
    def setUp(self):
        import tempfile
        from pathlib import Path
        from cryptography.fernet import Fernet
        from seller_backend.store import Store
        from seller_backend.app import Config
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'seller.db'),Fernet.generate_key())
        self.store.initialize()
        for subject,company in [('alice','company-a'),('bob','company-b')]:
            self.store.provision(subject,company)
            self.store.connect(subject,'seller','NA','seller-'+subject,'refresh-'+subject)
            self.store.cache_marketplaces(subject,'NA',[MARKET])
        self.config=Config('http://localhost','https://issuer.example.org','http://localhost/mcp','https://issuer.example.org/keys',seller_id='id',seller_secret='secret',report_download_hosts=('d123.cloudfront.net',))

    def tearDown(self):
        self.store.engine.dispose();self.tmp.cleanup()

    async def test_specific_rdt_resource_and_no_auth_on_download(self):
        import json
        from urllib.parse import parse_qs
        from seller_backend.gateway import Gateway
        calls=[]
        def handle(request):
            calls.append(request)
            if request.url.path=='/auth/o2/token':
                refresh=parse_qs(request.content.decode())['refresh_token'][0]
                return httpx.Response(200,json={'access_token':'access-'+refresh.removeprefix('refresh-'),'expires_in':3600})
            if request.url.path=='/tokens/2021-03-01/restrictedDataToken':
                self.assertEqual(request.headers['x-amz-access-token'],'access-alice')
                self.assertEqual(json.loads(request.content),{'restrictedResources':[{'method':'GET','path':'/reports/2021-06-30/documents/amzn1.spdoc.doc-1'}]})
                return httpx.Response(200,json={'restrictedDataToken':'rdt-alice','expiresIn':3600})
            if request.url.path=='/reports/2021-06-30/reports/123':
                return httpx.Response(200,json={**REPORT,'reportType':'GET_FLAT_FILE_ORDER_REPORT_DATA_SHIPPING'})
            if request.url.path=='/reports/2021-06-30/documents/amzn1.spdoc.doc-1':
                self.assertEqual(request.headers['x-amz-access-token'],'rdt-alice')
                return httpx.Response(200,json=DOCUMENT)
            if request.url.host=='d123.cloudfront.net':
                for name in ['authorization','x-amz-access-token','cookie']:
                    self.assertNotIn(name,request.headers)
                return httpx.Response(200,stream=ResponseStream(b'order-id\n123\n'))
            self.fail('Unexpected HTTP destination')
        gateway=Gateway(self.store,self.config,httpx.MockTransport(handle))
        result=await gateway.seller.download_report('alice',{**BASE,'report_id':'123'})
        self.assertEqual(result['content'],'order-id\n123\n')
        self.assertEqual(sum(r.url.path=='/tokens/2021-03-01/restrictedDataToken' for r in calls),1)
        self.assertNotIn('url',result)

    async def test_other_company_report_id_uses_own_credential_and_fails(self):
        from urllib.parse import parse_qs
        from seller_backend.gateway import Gateway
        report_tokens=[]
        def handle(request):
            if request.url.path=='/auth/o2/token':
                refresh=parse_qs(request.content.decode())['refresh_token'][0]
                return httpx.Response(200,json={'access_token':'access-'+refresh.removeprefix('refresh-'),'expires_in':3600})
            report_tokens.append(request.headers['x-amz-access-token'])
            return httpx.Response(403,json={'errors':[{'code':'Unauthorized'}]})
        gateway=Gateway(self.store,self.config,httpx.MockTransport(handle))
        with self.assertRaises(Rejected):
            await gateway.seller.download_report('bob',{**BASE,'report_id':'123'})
        self.assertEqual(report_tokens,['access-bob'])
