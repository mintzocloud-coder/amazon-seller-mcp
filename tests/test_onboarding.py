import unittest
import httpx
from urllib.parse import parse_qs
from seller_backend.amazon import Amazon
from sqlalchemy import update
from seller_backend.store import identities
from cryptography.fernet import Fernet
from seller_backend.store import Store
from seller_backend.onboarding import CompanyOnboarding, onboarding_metadata


class OnboardingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = Store('sqlite:///:memory:', Fernet.generate_key())
        self.store.initialize()
        onboarding_metadata.create_all(self.store.engine)
        self.store.provision('operator', 'operator-company', True)
        self.store.provision('alice', 'company-a')
        self.store.provision('bob', 'company-b')
        self.onboarding = CompanyOnboarding(self.store)

    def tearDown(self):
        self.store.engine.dispose()

    def test_missing_binding_and_unknown_identity_fail_closed(self):
        with self.assertRaises(PermissionError):
            self.onboarding.require_seller('alice', 'NA', 'seller-a')
        with self.assertRaises(PermissionError):
            self.onboarding.require_seller('unknown', 'NA', 'seller-a')

    def test_nonoperator_cannot_approve(self):
        with self.assertRaises(PermissionError):
            self.onboarding.approve_seller('alice', 'company-a', 'NA', 'seller-a')

    def test_exact_company_region_seller_required(self):
        self.onboarding.approve_seller('operator', 'company-a', 'NA', 'seller-a')
        self.onboarding.require_seller('alice', 'NA', 'seller-a')
        for args in [('bob', 'NA', 'seller-a'), ('alice', 'EU', 'seller-a'),
                     ('alice', 'NA', 'other')]:
            with self.assertRaises(PermissionError):
                self.onboarding.require_seller(*args)
        self.assertFalse(self.store.identity('alice')['admin'])

    def test_binding_immutable_and_cannot_be_shared(self):
        self.onboarding.approve_seller('operator', 'company-a', 'NA', 'seller-a')
        self.onboarding.approve_seller('operator', 'company-a', 'NA', 'seller-a')
        # Multi-seller (31 Oct 2026): a second seller for the same
        # company+region is a new binding, not a replacement refusal.
        self.onboarding.approve_seller('operator', 'company-a', 'NA', 'other')
        self.onboarding.require_seller('alice', 'NA', 'seller-a')
        self.onboarding.require_seller('alice', 'NA', 'other')
        with self.assertRaises(ValueError):
            self.onboarding.approve_seller('operator', 'company-b', 'NA', 'seller-a')

    def test_each_region_requires_independent_approval(self):
        self.onboarding.approve_seller('operator', 'company-a', 'NA', 'seller-a')
        with self.assertRaises(PermissionError):
            self.onboarding.require_seller('alice', 'EU', 'seller-eu')
        self.onboarding.approve_seller('operator', 'company-a', 'EU', 'seller-eu')
        self.onboarding.require_seller('alice', 'EU', 'seller-eu')

    def test_unknown_company_invalid_region_and_empty_seller_rejected(self):
        with self.assertRaises(LookupError):
            self.onboarding.approve_seller('operator', 'missing', 'NA', 'seller-a')
        for region, seller in [('invalid', 'seller-a'), ('NA', '')]:
            with self.assertRaises(ValueError):
                self.onboarding.approve_seller('operator', 'company-a', region, seller)

    async def test_fresh_token_authorizes_exact_approved_seller_before_connection_storage(self):
        self.onboarding.approve_seller('operator','company-a','NA','seller-a')
        self.store.connect('alice','seller','NA','seller-a','old-refresh')
        seen=[]
        def handle(request):
            seen.append(request)
            if request.url.path=='/auth/o2/token':
                self.assertEqual(parse_qs(request.content.decode())['refresh_token'],['fresh-refresh'])
                return httpx.Response(200,json={'access_token':'fresh-access','expires_in':3600})
            self.assertEqual(request.headers['x-amz-access-token'],'fresh-access')
            if request.url.path=='/sellers/v1/marketplaceParticipations':return httpx.Response(200,json={'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'},'participation':{'isParticipating':True}}]})
            self.assertEqual(request.url.path,'/listings/2021-08-01/items/seller-a')
            self.assertEqual(dict(request.url.params),{'marketplaceIds':'ATVPDKIKX0DER','pageSize':'1','includedData':'summaries'})
            return httpx.Response(200,json={'numberOfResults':0,'items':[]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            await self.onboarding.verify_seller_token('alice','NA','seller-a','fresh-refresh',Amazon(client,'app','secret'))
        self.assertEqual(len(seen),3)
        self.assertEqual(self.store.token('alice','seller','NA'),'old-refresh')

    async def test_substituted_approved_seller_id_cannot_bind_another_sellers_token(self):
        self.onboarding.approve_seller('operator','company-a','NA','seller-a')
        self.store.connect('alice','seller','NA','seller-a','old-refresh')
        def handle(request):
            if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'seller-b-access','expires_in':3600})
            if '/sellers/' in request.url.path:return httpx.Response(200,json={'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'},'participation':{'isParticipating':True}}]})
            return httpx.Response(403,json={'errors':[{'code':'Unauthorized','message':'token-body-secret'}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            with self.assertRaises(PermissionError) as caught:
                await self.onboarding.verify_seller_token('alice','NA','seller-a','seller-b-refresh',Amazon(client,'app','secret'))
        self.assertNotIn('token-body-secret',str(caught.exception));self.assertNotIn('seller-b-refresh',str(caught.exception))
        self.assertEqual(self.store.token('alice','seller','NA'),'old-refresh')

    async def test_unapproved_identity_and_invalid_refresh_do_not_contact_provider(self):
        self.onboarding.approve_seller('operator','company-a','NA','seller-a')
        def handle(request):self.fail('invalid onboarding reached provider')
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            api=Amazon(client,'app','secret')
            for subject,region,seller,refresh in [('bob','NA','seller-a','refresh'),('alice','EU','seller-a','refresh'),('alice','NA','other','refresh'),('alice','NA','seller-a',''),('alice','NA','seller-a','x'*16385)]:
                with self.subTest(subject=subject,region=region,seller=seller):
                    with self.assertRaises((PermissionError,ValueError)):
                        await self.onboarding.verify_seller_token(subject,region,seller,refresh,api)

    async def test_missing_inactive_unknown_or_cross_region_participation_fails_before_probe(self):
        self.onboarding.approve_seller('operator','company-a','NA','seller-a')
        for payload in [{}, {'payload':[]}, {'payload':[{'marketplace':{'id':'A1VC38T7YXB528'},'participation':{'isParticipating':True}}]}, {'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'},'participation':{'isParticipating':False}}]}, {'payload':[{'marketplace':{'id':'unknown'},'participation':{'isParticipating':True}}]}, {'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'},'participation':{'isParticipating':'true'}}]}]:
            def handle(request):
                if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
                if '/sellers/' in request.url.path:return httpx.Response(200,json=payload)
                self.fail('invalid marketplace reached listings probe')
            async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
                with self.subTest(payload=payload),self.assertRaises(PermissionError):
                    await self.onboarding.verify_seller_token('alice','NA','seller-a','refresh',Amazon(client,'app','secret'))

    async def test_probe_redirect_error_invalid_json_and_oversize_fail_closed(self):
        self.onboarding.approve_seller('operator','company-a','NA','seller-a')
        for response in [httpx.Response(302,headers={'Location':'https://attacker.invalid'},json={'numberOfResults':0,'items':[]}),httpx.Response(429,json={}),httpx.Response(500,json={}),httpx.Response(200,content=b'{broken'),httpx.Response(200,content=b'x'*131073),httpx.Response(200,json={}),httpx.Response(200,json={'numberOfResults':True,'items':[]}),httpx.Response(200,json={'numberOfResults':0,'items':[{'sku':'wrong'}]}),httpx.Response(200,json={'numberOfResults':1,'items':[]}),httpx.Response(200,json={'numberOfResults':1,'items':[{'sku':'one'},{'sku':'two'}]})]:
            def handle(request):
                if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
                if '/sellers/' in request.url.path:return httpx.Response(200,json={'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'},'participation':{'isParticipating':True}}]})
                self.assertEqual(request.url.host,'sellingpartnerapi-na.amazon.com')
                return response
            async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
                with self.subTest(status=response.status_code),self.assertRaises(PermissionError):
                    await self.onboarding.verify_seller_token('alice','NA','seller-a','refresh',Amazon(client,'app','secret'))

    async def test_authorization_probe_supports_eu_fe_fixed_hosts_and_nonempty_listings(self):
        for region,market,host in [('EU','A1PA6795UKMFR9','sellingpartnerapi-eu.amazon.com'),('FE','A1VC38T7YXB528','sellingpartnerapi-fe.amazon.com')]:
            self.onboarding.approve_seller('operator','company-a',region,'seller-a')
            def handle(request):
                if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
                self.assertEqual(request.url.host,host)
                if '/sellers/' in request.url.path:return httpx.Response(200,json={'payload':[{'marketplace':{'id':market},'participation':{'isParticipating':True}}]})
                self.assertEqual(request.url.params['marketplaceIds'],market)
                return httpx.Response(200,json={'numberOfResults':5,'items':[{'sku':'known-sku','summaries':[{'marketplaceId':market}]}]})
            async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
                await self.onboarding.verify_seller_token('alice',region,'seller-a','refresh',Amazon(client,'app','secret'))

    async def test_compressed_response_is_rejected_before_decompression(self):
        self.onboarding.approve_seller('operator','company-a','NA','seller-a')
        import gzip,json
        def handle(request):
            if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
            raw=json.dumps({'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'},'participation':{'isParticipating':True}}]}).encode() if '/sellers/' in request.url.path else b'{"numberOfResults":0,"items":[]}'
            return httpx.Response(200,content=gzip.compress(raw),headers={'content-encoding':'gzip'})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            with self.assertRaises(PermissionError):
                await self.onboarding.verify_seller_token('alice','NA','seller-a','refresh',Amazon(client,'app','secret'))

    async def test_subject_revoked_during_probe_fails_recheck(self):
        self.onboarding.approve_seller('operator','company-a','NA','seller-a')
        def handle(request):
            if request.url.path=='/auth/o2/token':return httpx.Response(200,json={'access_token':'access','expires_in':3600})
            if '/sellers/' in request.url.path:return httpx.Response(200,json={'payload':[{'marketplace':{'id':'ATVPDKIKX0DER'},'participation':{'isParticipating':True}}]})
            with self.store.engine.begin() as db:db.execute(update(identities).where(identities.c.subject=='alice').values(company='company-b'))
            return httpx.Response(200,json={'numberOfResults':0,'items':[]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            with self.assertRaises(PermissionError):
                await self.onboarding.verify_seller_token('alice','NA','seller-a','refresh',Amazon(client,'app','secret'))
