"""Sponsored Brands adapter tests; transport fixtures never contact Amazon."""
import unittest
from types import SimpleNamespace

from seller_backend.ads_ops import AdsOps, AdsLimits
from seller_backend.ads_sb_ops import SponsoredBrandsOps
from seller_backend.errors import Rejected, UncertainWrite


class Store:
    def __init__(self):
        self.links = [{'provider': 'ads', 'region': 'NA', 'active': True, 'external_id': 'advertiser'}]

    def identity(self, subject):
        if subject != 'alice':
            raise PermissionError('unknown')
        return {'company': 'company-a', 'admin': False}

    def connections(self, subject):
        self.identity(subject)
        return self.links


class Gateway:
    def __init__(self, responses=()):
        self.responses = list(responses)
        self.calls = []

    async def request(self, subject, provider, region, method, path, **kwargs):
        self.calls.append((subject, provider, region, method, path, kwargs))
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class SbTests(unittest.IsolatedAsyncioTestCase):
    def make(self, responses=()):
        self.store = Store()
        self.gateway = Gateway(responses)
        mapping = {'123': {'company': 'company-a', 'region': 'NA', 'currency': 'USD'}}
        config = SimpleNamespace(ads_enabled=True, ads_id='ads-client', ads_secret='<redacted>')
        sp = AdsOps(self.store, self.gateway, config,
                    allowed_profiles=lambda subject, region: mapping,
                    limits=AdsLimits(max_daily_budget=100, max_bid=3))
        return SponsoredBrandsOps(sp)

    async def test_auth_gate_blocks_unmapped_profile_before_send(self):
        sb = self.make()
        with self.assertRaises(Rejected):
            await sb.list_campaigns('alice', 'NA', '999')
        self.assertEqual(self.gateway.calls, [])

    async def test_list_campaigns_uses_sb_path_and_media_not_sp(self):
        sb = self.make([{'campaigns': [{'campaignId': '10'}], 'nextToken': None}])
        result = await sb.list_campaigns('alice', 'NA', '123', campaign_ids=['10'], states=['PAUSED'])
        self.assertEqual(result['campaigns'][0]['campaignId'], '10')
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sb/v4/campaigns/list'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.sbcampaignresource.v4+json')
        self.assertEqual(call[5]['body']['campaignIdFilter'], {'include': ['10']})
        self.assertEqual(call[5]['body']['stateFilter'], {'include': ['PAUSED']})
        self.assertEqual(call[5]['profile'], '123')
        self.assertFalse(call[4].startswith('/sp/'))

    async def test_create_campaign_validates_before_send_and_allows_enabled(self):
        sb = self.make([{'campaigns': {'success': [{'index': 0, 'campaignId': '77'}], 'error': []}}])
        result = await sb.create_campaigns('alice', 'NA', '123', [
            {'name': 'Brand', 'state': 'ENABLED', 'budget': 0.50, 'budgetType': 'DAILY'}])
        # 0.50 is BELOW the SP 1.00 floor on purpose: SB has no pinned floor,
        # so the adapter must not invent one; Amazon enforces SB limits live.
        self.assertEqual(result['results'][0]['status'], 'submitted')
        body = self.gateway.calls[0][5]['body']['campaigns'][0]
        self.assertEqual(body['state'], 'ENABLED')
        self.assertEqual(body['budget'], 0.50)
        sb2 = self.make()
        with self.assertRaises(ValueError):
            await sb2.create_campaigns('alice', 'NA', '123', [{'name': 'Brand', 'state': 'ENABLED'}])
        with self.assertRaises(ValueError):
            await sb2.create_campaigns('alice', 'NA', '123', [
                {'name': 'Brand', 'state': 'ARCHIVED', 'budget': 5, 'budgetType': 'DAILY'}])
        with self.assertRaises(ValueError):
            await sb2.create_campaigns('alice', 'NA', '123', [
                {'name': 'Brand', 'state': 'PAUSED', 'budget': 5, 'budgetType': 'DAILY', 'surprise': 1}])
        self.assertEqual(self.gateway.calls, [])

    async def test_create_and_update_forward_product_location(self):
        # productLocation is in the pinned SB CreateCampaign + Campaign schemas
        # and in _campaign_item's passthrough loop, but the allowed set used to
        # reject it before the loop ran (dead code). Regression test, 1 Nov 2026.
        sb = self.make([
            {'campaigns': {'success': [{'index': 0, 'campaignId': '77'}], 'error': []}},
            {'campaigns': {'success': [{'index': 0, 'campaignId': '10'}], 'error': []}},
        ])
        await sb.create_campaigns('alice', 'NA', '123', [
            {'name': 'Brand', 'state': 'PAUSED', 'budget': 5, 'budgetType': 'DAILY',
             'productLocation': {'location': 'productDetailPage'}}])
        body = self.gateway.calls[0][5]['body']['campaigns'][0]
        self.assertEqual(body['productLocation'], {'location': 'productDetailPage'})
        await sb.update_campaigns('alice', 'NA', '123', [
            {'campaignId': '10', 'state': 'PAUSED',
             'productLocation': {'location': 'search'}}])
        body = self.gateway.calls[1][5]['body']['campaigns'][0]
        self.assertEqual(body['productLocation'], {'location': 'search'})

    async def test_update_and_delete_bulk_outcomes(self):
        sb = self.make([
            {'campaigns': {'success': [{'index': 0, 'campaignId': '10'}],
                           'error': [{'index': 1, 'code': 'NOPE'}]}},
            {'campaigns': {'success': [{'index': 0, 'campaignId': '10'}], 'error': []}},
        ])
        result = await sb.update_campaigns('alice', 'NA', '123', [
            {'campaignId': '10', 'state': 'PAUSED'}, {'campaignId': '11', 'state': 'PAUSED'}])
        self.assertEqual([row['status'] for row in result['results']], ['submitted', 'rejected'])
        self.assertEqual(result['results'][1]['code'], 'NOPE')
        self.assertEqual(self.gateway.calls[0][3:5], ('PUT', '/sb/v4/campaigns'))
        await sb.delete_campaigns('alice', 'NA', '123', ['10'])
        self.assertEqual(self.gateway.calls[1][3:5], ('POST', '/sb/v4/campaigns/delete'))

    async def test_identity_mismatch_fails_closed(self):
        sb = self.make([{'campaigns': {'success': [{'index': 0, 'campaignId': '99'}], 'error': []}}])
        with self.assertRaises(UncertainWrite):
            await sb.update_campaigns('alice', 'NA', '123', [{'campaignId': '10', 'state': 'PAUSED'}])

    async def test_ad_variant_paths_and_media(self):
        sb = self.make([
            {'ads': {'success': [{'index': 0, 'adId': '5'}], 'error': []}},
            {'ads': {'success': [{'index': 0, 'adId': '6'}], 'error': []}},
        ])
        await sb.create_brand_video_ads('alice', 'NA', '123', [
            {'adGroupId': '2', 'name': 'Vid', 'state': 'PAUSED',
             'creative': {'asset': 'x'}, 'landingPage': {'page': 'y'}}])
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sb/v4/ads/brandVideo'))
        self.assertEqual(self.gateway.calls[0][5]['media_type'], 'application/vnd.sbadresource.v4+json')
        await sb.create_auto_collection_ads('alice', 'NA', '123', [
            {'adGroupId': '2', 'name': 'Coll', 'state': 'PAUSED', 'creative': {'asset': 'x'}}])
        self.assertEqual(self.gateway.calls[1][3:5], ('POST', '/sb/v4/ads/autoCollection'))
        sb2 = self.make()
        with self.assertRaises(ValueError):
            await sb2.create_brand_video_ads('alice', 'NA', '123', [
                {'adGroupId': '2', 'name': 'Vid', 'state': 'PAUSED', 'creative': {}}])
        self.assertEqual(self.gateway.calls, [])

    async def test_creative_version_uses_creative_media(self):
        sb = self.make([{'adId': '5', 'creativeVersion': '3'}])
        result = await sb.create_brand_video_creative('alice', 'NA', '123', '5', {'asset': 'x'})
        self.assertEqual(result['creativeVersion'], '3')
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sb/ads/creatives/brandVideo'))
        self.assertEqual(self.gateway.calls[0][5]['media_type'], 'application/vnd.sbAdCreativeResource.v4+json')

    async def test_budget_and_optimization_rules(self):
        sb = self.make([
            {'responses': [{'code': 'OK', 'ruleId': 'r1'}]},
            {'optimizationRules': {'success': [{'index': 0, 'optimizationRuleId': 'o1'}], 'error': []}},
            {'optimizationRules': [{'optimizationRuleId': 'o1'}], 'nextToken': None},
        ])
        result = await sb.create_budget_rules('alice', 'NA', '123', [{'name': 'Boost', 'ruleType': 'X'}])
        self.assertTrue(result['readback_required'])
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sb/budgetRules'))
        self.assertEqual(self.gateway.calls[0][5]['media_type'], 'application/json')
        await sb.create_optimization_rules('alice', 'NA', '123', [
            {'entityType': 'CAMPAIGN', 'entityId': '10', 'conditions': [{'metric': 'ROAS'}]}])
        self.assertEqual(self.gateway.calls[1][5]['media_type'], 'application/vnd.sbruleoptimization.v4+json')
        listed = await sb.list_optimization_rules('alice', 'NA', '123')
        self.assertEqual(listed['optimizationRules'][0]['optimizationRuleId'], 'o1')
        sb2 = self.make()
        with self.assertRaises(ValueError):
            await sb2.update_budget_rules('alice', 'NA', '123', [{'name': 'NoId'}])
        self.assertEqual(self.gateway.calls, [])

    async def test_migration_job_requires_job_id(self):
        sb = self.make([{'jobId': 'job-1'}])
        result = await sb.create_migration_job('alice', 'NA', '123', ['10', '11'])
        self.assertEqual(result['jobId'], 'job-1')
        self.assertEqual(self.gateway.calls[0][5]['media_type'],
                         'application/vnd.SponsoredBrands.SponsoredBrandsMigrationApi.v4+json')
        sb2 = self.make([{'status': 'ok'}])
        with self.assertRaises(UncertainWrite):
            await sb2.create_migration_job('alice', 'NA', '123', ['10'])

    async def test_sp_routes_unchanged(self):
        sb = self.make([{'campaigns': [{'campaignId': '10'}], 'nextToken': None}])
        await sb._sp.list_campaigns('alice', 'NA', '123', campaign_ids=['10'])
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/campaigns/list'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.spCampaign.v3+json')


class ConsentToTranslateTests(unittest.IsolatedAsyncioTestCase):
    """Suite §3.1 (B7): consentToTranslate is boolean-validated on every SB creative path."""

    def make(self, responses=()):
        self.store = Store()
        self.gateway = Gateway(responses)
        mapping = {'123': {'company': 'company-a', 'region': 'NA', 'currency': 'USD'}}
        config = SimpleNamespace(ads_enabled=True, ads_id='ads-client', ads_secret='<redacted>')
        sp = AdsOps(self.store, self.gateway, config,
                    allowed_profiles=lambda subject, region: mapping,
                    limits=AdsLimits(max_daily_budget=100, max_bid=3))
        return SponsoredBrandsOps(sp)

    async def test_consent_true_passes_through_on_ad_create(self):
        sb = self.make([{'ads': {'success': [{'index': 0, 'adId': '5'}], 'error': []}}])
        await sb.create_brand_video_ads('alice', 'NA', '123', [
            {'adGroupId': '2', 'name': 'Vid', 'state': 'PAUSED',
             'creative': {'headline': 'Hi', 'consentToTranslate': True},
             'landingPage': {'page': 'y'}}])
        body = self.gateway.calls[0][5]['body']['ads'][0]
        self.assertIs(body['creative']['consentToTranslate'], True)

    async def test_consent_non_bool_rejected_before_send(self):
        sb = self.make()
        with self.assertRaises(ValueError):
            await sb.create_brand_video_ads('alice', 'NA', '123', [
                {'adGroupId': '2', 'name': 'Vid', 'state': 'PAUSED',
                 'creative': {'headline': 'Hi', 'consentToTranslate': 'yes'},
                 'landingPage': {'page': 'y'}}])
        self.assertEqual(self.gateway.calls, [])

    async def test_consent_validated_on_creative_update_and_version(self):
        sb = self.make([{'creatives': {'success': [{'index': 0, 'adId': '5'}], 'error': []}},
                        {'adId': '5', 'creativeVersion': '2'}])
        await sb.update_auto_collection_creatives('alice', 'NA', '123', [
            {'adId': '5', 'creative': {'headline': 'Hi', 'consentToTranslate': False}}])
        self.assertIs(self.gateway.calls[0][5]['body']['ads'][0]['creative']['consentToTranslate'], False)
        await sb.create_brand_video_creative('alice', 'NA', '123', '5',
                                             {'headline': 'Hi', 'consentToTranslate': True})
        self.assertIs(self.gateway.calls[1][5]['body']['creative']['consentToTranslate'], True)
        sb2 = self.make()
        with self.assertRaises(ValueError):
            await sb2.update_auto_collection_creatives('alice', 'NA', '123', [
                {'adId': '5', 'creative': {'consentToTranslate': 1}}])
        # make() rebinds self.gateway to sb2's gateway, so this is sb2's call log.
        self.assertEqual(self.gateway.calls, [])


class SbVideoOnlyTests(SbTests):
    """Suite B6: SB video-only campaign/ad shape, pinned in the v4 schema.

    Video-only = campaign goal BRAND_IMPRESSION_SHARE + costType VCPM
    with a 'video' variant ad, whose CreateVideoAd schema carries no
    products field at all. Adapter-only, mock gateway.
    """

    async def test_video_variant_ad_carries_no_products_field(self):
        # CreateVideoAd's required set is adGroupId/creative/name/state;
        # the schema has no products field, so a 0-product video ad is
        # the variant's normal shape, not a special case.
        sb = self.make([{'ads': {'success': [{'index': 0, 'adId': '5'}], 'error': []}}])
        await sb.create_video_ads('alice', 'NA', '123', [
            {'adGroupId': '2', 'name': 'Vid', 'state': 'PAUSED',
             'creative': {'video': {'assetId': 'v1'}}}])
        body = self.gateway.calls[0][5]['body']['ads'][0]
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sb/v4/ads/video'))
        self.assertNotIn('products', body)
        self.assertNotIn('landingPage', body)

    async def test_video_only_goal_and_vcpm_pass_and_enums_checked(self):
        sb = self.make([{'campaigns': {'success': [{'index': 0, 'campaignId': '77'}], 'error': []}}])
        await sb.create_campaigns('alice', 'NA', '123',
                                  [{'name': 'Video only', 'state': 'PAUSED', 'budget': 5, 'budgetType': 'DAILY',
                                    'goal': 'BRAND_IMPRESSION_SHARE', 'costType': 'VCPM'}])
        body = self.gateway.calls[0][5]['body']['campaigns'][0]
        self.assertEqual(body['goal'], 'BRAND_IMPRESSION_SHARE')
        self.assertEqual(body['costType'], 'VCPM')
        sb2 = self.make()
        with self.assertRaises(ValueError):
            await sb2.create_campaigns('alice', 'NA', '123',
                                       [{'name': 'Bad', 'state': 'PAUSED', 'budget': 5, 'budgetType': 'DAILY',
                                         'goal': 'GROW_EVERYTHING'}])
        with self.assertRaises(ValueError):
            await sb2.create_campaigns('alice', 'NA', '123',
                                       [{'name': 'Bad', 'state': 'PAUSED', 'budget': 5, 'budgetType': 'DAILY',
                                         'costType': 'CPM'}])
        self.assertEqual(self.gateway.calls, [])
