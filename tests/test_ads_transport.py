import unittest
import httpx
from seller_backend.amazon import Amazon
from seller_backend.errors import Retryable


class AdsMediaTests(unittest.IsolatedAsyncioTestCase):
    async def test_request_schema_and_response_schema_are_independent(self):
        seen=[]
        def handle(request):
            if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
            seen.append(request)
            return httpx.Response(200,json={'reportId':'report-one'})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            api=Amazon(client,'sp-id','sp-secret','ad-id','ad-secret')
            await api.call('ads','NA','refresh','POST','/reporting/reports',body={},profile='123',
                media_type='application/vnd.createasyncreportrequest.v3+json',
                accept_type='application/vnd.createasyncreportresponse.v3+json')
        self.assertEqual(seen[0].headers['content-type'],'application/vnd.createasyncreportrequest.v3+json')
        self.assertEqual(seen[0].headers['accept'],'application/vnd.createasyncreportresponse.v3+json')
        self.assertEqual(seen[0].headers['amazon-advertising-api-scope'],'123')

    async def test_response_media_header_injection_never_sent(self):
        calls=[]
        def handle(request):
            calls.append(request)
            return httpx.Response(200,json={'access_token':'access','expires_in':3600})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            api=Amazon(client,'id','secret','ad-id','ad-secret')
            with self.assertRaises(ValueError):
                await api.call('ads','NA','refresh','GET','/v2/profiles',accept_type='text/plain\r\nx: y')
        self.assertFalse(any(r.url.path=='/v2/profiles' for r in calls))

    async def test_throttle_honors_retry_after_header(self):
        def handle(request):
            if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
            return httpx.Response(429,headers={'Retry-After':'120'},json={})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            api=Amazon(client,'sp-id','sp-secret','ad-id','ad-secret')
            with self.assertRaises(Retryable) as caught:
                await api.call('ads','NA','refresh','GET','/v2/profiles')
        self.assertEqual(caught.exception.delay,120)

    async def test_throttle_without_retry_after_defaults_to_five_seconds(self):
        def handle(request):
            if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
            return httpx.Response(429,headers={'Retry-After':'not-a-number'},json={})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            api=Amazon(client,'sp-id','sp-secret','ad-id','ad-secret')
            with self.assertRaises(Retryable) as caught:
                await api.call('ads','NA','refresh','GET','/v2/profiles')
        self.assertEqual(caught.exception.delay,5)
