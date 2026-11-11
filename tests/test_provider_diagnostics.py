import unittest
import httpx
from seller_backend.amazon import Amazon
from seller_backend.errors import Rejected
from seller_backend.app import _validate_report_request


class NoRead(httpx.AsyncByteStream):
    async def __aiter__(self):
        raise AssertionError('Error body must never be read')
        yield b''


class ProviderDiagnosticsTests(unittest.IsolatedAsyncioTestCase):
    async def rejection(self, request_id, status=403):
        def handler(request):
            if request.url.path == '/auth/o2/token':
                return httpx.Response(200, json={'access_token':'private-token','expires_in':3600})
            return httpx.Response(status, headers={'x-amzn-RequestId':request_id,'secret':'private-header'}, stream=NoRead())
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(Rejected) as caught:
                await Amazon(client,'id','secret').call('seller','NA','private-refresh','POST','/reports/2021-06-30/reports')
        return caught.exception

    async def test_forbidden_has_only_allowlisted_diagnostics(self):
        request_id='12345678-1234-1234-1234-123456789abc'
        error=await self.rejection(request_id)
        self.assertEqual(str(error),'amazon_http_403')
        self.assertEqual(error.diagnostics,{'http_status':403,'provider_error_classification':'access_denied','amazon_request_id':request_id})

    async def test_untrusted_request_ids_are_omitted(self):
        for value in ['private-token','https://secret.example','x'*1000,'12345678-1234-1234-1234-123456789abc,private']:
            error=await self.rejection(value)
            self.assertNotIn('amazon_request_id',error.diagnostics)
            self.assertNotIn(value,str(error.diagnostics))

    async def test_other_rejections_do_not_claim_access_denied(self):
        error=await self.rejection('',400)
        self.assertEqual(error.diagnostics['provider_error_classification'],'request_rejected')

    def test_local_guard_is_distinct(self):
        from seller_backend.errors import UnsupportedReportType
        with self.assertRaises(UnsupportedReportType):
            _validate_report_request('private-unknown-type','NA')
