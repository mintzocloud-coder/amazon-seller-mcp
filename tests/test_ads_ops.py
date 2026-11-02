"""Ads business boundaries; transport fixtures never contact Amazon."""
import gzip
import json
import unittest
from datetime import date, datetime, timezone
from types import SimpleNamespace

from seller_backend.ads_ops import AdsOps, AdsLimits, plan_bid_change
from seller_backend.errors import Rejected, UncertainWrite


class Store:
    def __init__(self):
        self.links = [{'provider': 'ads', 'region': 'NA', 'active': True, 'external_id': 'advertiser'}]
    def identity(self, subject):
        if subject != 'alice': raise PermissionError('unknown')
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
        if isinstance(result, Exception): raise result
        return result


class AdsTests(unittest.IsolatedAsyncioTestCase):
    def make(self, responses=(), **kwargs):
        self.store = Store()
        self.gateway = Gateway(responses)
        self.mapping = {'123': {'company': 'company-a', 'region': 'NA', 'currency': 'USD'}}
        self.config = SimpleNamespace(ads_enabled=True, ads_id='ads-client', ads_secret='secret')
        return AdsOps(self.store, self.gateway, self.config,
                      allowed_profiles=lambda subject, region: self.mapping,
                      limits=AdsLimits(max_daily_budget=100, max_bid=3), **kwargs)

    async def test_sp_consent_does_not_grant_ads_or_unmapped_profile(self):
        ops = self.make()
        self.store.links[0]['provider'] = 'seller'
        with self.assertRaises(Rejected): await ops.list_campaigns('alice', 'NA', '123')
        self.assertEqual(self.gateway.calls, [])
        self.store.links[0]['provider'] = 'ads'
        with self.assertRaises(Rejected): await ops.list_campaigns('alice', 'NA', '999')
        self.assertEqual(self.gateway.calls, [])

    async def test_profile_mapping_cannot_cross_company_or_region(self):
        ops = self.make()
        for field, value in [('company', 'company-b'), ('region', 'EU')]:
            previous = self.mapping['123'][field]
            self.mapping['123'][field] = value
            with self.assertRaises(Rejected): await ops.list_campaigns('alice', 'NA', '123')
            self.mapping['123'][field] = previous
        self.assertEqual(self.gateway.calls, [])

    async def test_separate_approval_and_credential_gate(self):
        ops = self.make()
        for field, value in [('ads_enabled', False), ('ads_id', ''), ('ads_secret', '')]:
            previous = getattr(self.config, field)
            setattr(self.config, field, value)
            with self.assertRaises(Rejected): await ops.profiles('alice', 'NA')
            setattr(self.config, field, previous)
        self.assertEqual(self.gateway.calls, [])

    async def test_profiles_only_discloses_backend_mapped_company_profiles(self):
        ops = self.make([[{'profileId': 123, 'countryCode': 'US', 'currencyCode': 'USD'},
                          {'profileId': 999, 'countryCode': 'US', 'currencyCode': 'USD'}]])
        self.assertEqual((await ops.profiles('alice', 'NA'))['profiles'][0]['profileId'], '123')
        self.assertEqual(len((self.gateway.calls)), 1)

    async def test_lists_are_bounded_scoped_and_paginated(self):
        ops = self.make([{'campaigns': [{'campaignId': '10'}], 'nextToken': 'page-two'}])
        result = await ops.list_campaigns('alice', 'NA', '123', campaign_ids=['10'], max_results=50)
        self.assertEqual(result['nextToken'], 'page-two')
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/campaigns/list'))
        self.assertEqual(call[5]['body'], {'maxResults': 50, 'campaignIdFilter': {'include': ['10']}})
        self.assertEqual(call[5]['profile'], '123')
        self.assertEqual(call[5]['media_type'], 'application/vnd.spCampaign.v3+json')
        with self.assertRaises(ValueError): await ops.list_campaigns('alice', 'NA', '123', max_results=101)

    async def test_create_paused_campaign_reports_acceptance_not_completion(self):
        ops = self.make([{'campaigns': {'success': [{'index': 0, 'campaignId': '10'}], 'error': []}}])
        result = await ops.create_campaign('alice', 'NA', '123', name='Launch', daily_budget=25,
                                           targeting_type='MANUAL', start_date='2026-10-24')
        self.assertEqual(result['results'], [{'index': 0, 'entity_id': '10', 'status': 'submitted'}])
        body = self.gateway.calls[0][5]['body']['campaigns'][0]
        self.assertEqual(body['state'], 'PAUSED')
        self.assertEqual(body['budget'], {'budgetType': 'DAILY', 'budget': 25.0})
        self.assertEqual(body['dynamicBidding'], {'strategy': 'MANUAL'})

    async def test_budget_bounds_and_unknown_fields_fail_before_send(self):
        ops = self.make()
        for change in [{'campaignId': '10', 'budget': 101}, {'campaignId': '10', 'budget': float('nan')},
                       {'campaignId': '10', 'budget': True}, {'campaignId': '10', 'state': 'ARCHIVED'},
                       {'campaignId': '10', 'dynamicBidding': {'strategy': 'AUTO_FOR_SALES'}}]:
            with self.assertRaises(ValueError): await ops.update_campaigns('alice', 'NA', '123', [change])
        self.assertEqual(self.gateway.calls, [])

    def test_ads_api_overview_universal_floors(self):
        ops = self.make()
        with self.assertRaises(ValueError):
            ops._changes('campaigns', [{'campaignId': '10', 'budget': 0.99}])
        with self.assertRaises(ValueError):
            ops._changes('keywords', [{'keywordId': '10', 'bid': 0.01}])
        with self.assertRaises(ValueError):
            ops._changes('adGroups', [{'adGroupId': '10', 'defaultBid': 0.01}])
        with self.assertRaises(ValueError):
            ops._changes('targets', [{'targetId': '10', 'bid': 0.01}])
        self.assertEqual(ops._changes('campaigns', [{'campaignId': '10', 'budget': 1.00}])[0]['budget']['budget'], 1.0)
        self.assertEqual(ops._changes('keywords', [{'keywordId': '10', 'bid': 0.02}])[0]['bid'], 0.02)

    async def test_create_campaign_budget_floor_fails_before_send(self):
        ops = self.make()
        with self.assertRaises(ValueError):
            await ops.create_campaign('alice', 'NA', '123', name='Launch', daily_budget=0.50,
                                      targeting_type='MANUAL', start_date='2026-11-01')
        self.assertEqual(self.gateway.calls, [])

    def test_shopper_cohort_bidding_validation(self):
        from seller_backend.ads_ops import _validate_shopper_cohort_bidding
        valid = [{'audienceSegments': [{'audienceId': '407242961697740599', 'audienceSegmentType': 'SPONSORED_ADS_AMC'}],
                  'percentage': 20, 'shopperCohortType': 'AUDIENCE_SEGMENT'}]
        checked = _validate_shopper_cohort_bidding(valid)
        self.assertEqual(checked[0]['percentage'], 20.0)
        self.assertEqual(checked[0]['audienceSegments'][0]['audienceId'], '407242961697740599')
        for bad in [[], [{'audienceSegments': [], 'percentage': 20, 'shopperCohortType': 'AUDIENCE_SEGMENT'}],
                    [{'audienceSegments': [{'audienceId': '1', 'audienceSegmentType': 'OTHER'}], 'percentage': 20, 'shopperCohortType': 'AUDIENCE_SEGMENT'}],
                    [{'audienceSegments': [{'audienceId': '1', 'audienceSegmentType': 'SPONSORED_ADS_AMC'}], 'percentage': 0, 'shopperCohortType': 'AUDIENCE_SEGMENT'}],
                    [{'audienceSegments': [{'audienceId': '1', 'audienceSegmentType': 'SPONSORED_ADS_AMC'}], 'percentage': -5, 'shopperCohortType': 'AUDIENCE_SEGMENT'}],
                    [{'audienceSegments': [{'audienceId': '1', 'audienceSegmentType': 'SPONSORED_ADS_AMC'}], 'percentage': 20, 'shopperCohortType': 'OTHER'}],
                    [{'audienceSegments': [{'audienceId': 'not-a-number', 'audienceSegmentType': 'SPONSORED_ADS_AMC'}], 'percentage': 20, 'shopperCohortType': 'AUDIENCE_SEGMENT'}]]:
            with self.assertRaises(ValueError):
                _validate_shopper_cohort_bidding(bad)

    async def test_create_campaign_with_audience_bid_boost(self):
        ops = self.make([{'campaigns': {'success': [{'index': 0, 'campaignId': '10'}], 'error': []}}])
        boost = {'shopperCohortBidding': [{'audienceSegments': [{'audienceId': '407242961697740599', 'audienceSegmentType': 'SPONSORED_ADS_AMC'}],
                                            'percentage': 20, 'shopperCohortType': 'AUDIENCE_SEGMENT'}]}
        result = await ops.create_campaign('alice', 'NA', '123', name='Launch', daily_budget=25,
                                           targeting_type='MANUAL', start_date='2026-10-24', dynamic_bidding=boost)
        self.assertEqual(result['results'], [{'index': 0, 'entity_id': '10', 'status': 'submitted'}])
        body = self.gateway.calls[0][5]['body']['campaigns'][0]
        self.assertEqual(body['dynamicBidding']['strategy'], 'MANUAL')
        self.assertEqual(body['dynamicBidding']['shopperCohortBidding'][0]['percentage'], 20.0)

    async def test_update_campaign_dynamic_bidding_and_verify(self):
        cohort = [{'audienceSegments': [{'audienceId': '407242961697740599', 'audienceSegmentType': 'SPONSORED_ADS_AMC'}],
                   'percentage': 20.0, 'shopperCohortType': 'AUDIENCE_SEGMENT'}]
        ops = self.make([{'campaigns': {'success': [{'index': 0, 'campaignId': '10'}], 'error': []}},
                         {'campaigns': [{'campaignId': '10', 'state': 'PAUSED',
                                         'dynamicBidding': {'strategy': 'MANUAL', 'shopperCohortBidding': cohort}}]}])
        boost = {'shopperCohortBidding': [{'audienceSegments': [{'audienceId': '407242961697740599', 'audienceSegmentType': 'SPONSORED_ADS_AMC'}],
                                            'percentage': 20, 'shopperCohortType': 'AUDIENCE_SEGMENT'}]}
        result = await ops.update_campaigns('alice', 'NA', '123', [{'campaignId': '10', 'dynamicBidding': boost}])
        self.assertEqual(result['results'][0]['status'], 'submitted')
        body = self.gateway.calls[0][5]['body']['campaigns'][0]
        self.assertEqual(body['dynamicBidding']['shopperCohortBidding'][0]['percentage'], 20.0)
        verified = await ops.verify_updates('alice', 'NA', '123', 'campaigns', [{'campaignId': '10', 'dynamicBidding': boost}])
        self.assertEqual(verified['results'][0]['status'], 'succeeded')

    async def test_audiences_report_uses_bid_boost_segment_shape(self):
        identifier = '6ea6625b-a02b-43f8-973f-7445c22e66e3'
        ops = self.make([{'reportId': identifier}])
        await ops.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-07', report_kind='audiences', today=date(2026, 10, 24))
        configuration = self.gateway.calls[0][5]['body']['configuration']
        self.assertEqual(configuration['reportTypeId'], 'spAudiences')
        self.assertEqual(configuration['groupBy'], ['campaign_bid_boost_segment'])
        self.assertEqual(configuration['timeUnit'], 'SUMMARY')
        self.assertIn('segmentName', configuration['columns'])

    def test_placement_bidding_validation(self):
        from seller_backend.ads_ops import _validate_placement_bidding, _validate_dynamic_bidding
        checked = _validate_placement_bidding([{'percentage': 35, 'placement': 'PLACEMENT_TOP'}])
        self.assertEqual(checked, [{'percentage': 35.0, 'placement': 'PLACEMENT_TOP'}])
        for bad in [[], [{'percentage': 0, 'placement': 'PLACEMENT_TOP'}],
                    [{'percentage': -10, 'placement': 'PLACEMENT_TOP'}],
                    [{'percentage': 35, 'placement': 'placementTop'}],
                    [{'percentage': 35, 'placement': 'PLACEMENT TOP'}],
                    [{'percentage': 35}],
                    [{'placement': 'PLACEMENT_TOP'}]]:
            with self.assertRaises(ValueError):
                _validate_placement_bidding(bad)
        with self.assertRaises(ValueError):
            _validate_dynamic_bidding({})
        with self.assertRaises(ValueError):
            _validate_dynamic_bidding({'strategy': 'MANUAL'})
        mixed = _validate_dynamic_bidding({'shopperCohortBidding': [{'audienceSegments': [{'audienceId': '407242961697740599', 'audienceSegmentType': 'SPONSORED_ADS_AMC'}],
                                                                     'percentage': 20, 'shopperCohortType': 'AUDIENCE_SEGMENT'}],
                                           'placementBidding': [{'percentage': 35, 'placement': 'PLACEMENT_PRODUCT_PAGE'}]})
        self.assertEqual(set(mixed), {'shopperCohortBidding', 'placementBidding'})

    async def test_create_and_update_campaign_with_placement_bidding(self):
        placement = [{'percentage': 35, 'placement': 'PLACEMENT_TOP'}]
        ops = self.make([{'campaigns': {'success': [{'index': 0, 'campaignId': '10'}], 'error': []}},
                         {'campaigns': {'success': [{'index': 0, 'campaignId': '10'}], 'error': []}},
                         {'campaigns': [{'campaignId': '10', 'state': 'PAUSED',
                                         'dynamicBidding': {'strategy': 'MANUAL', 'placementBidding': [{'percentage': 35.0, 'placement': 'PLACEMENT_TOP'}]}}]}])
        result = await ops.create_campaign('alice', 'NA', '123', name='Launch', daily_budget=25,
                                           targeting_type='MANUAL', start_date='2026-10-24',
                                           dynamic_bidding={'placementBidding': placement})
        self.assertEqual(result['results'], [{'index': 0, 'entity_id': '10', 'status': 'submitted'}])
        body = self.gateway.calls[0][5]['body']['campaigns'][0]
        self.assertEqual(body['dynamicBidding']['placementBidding'], [{'percentage': 35.0, 'placement': 'PLACEMENT_TOP'}])
        self.assertEqual(body['dynamicBidding']['strategy'], 'MANUAL')
        result = await ops.update_campaigns('alice', 'NA', '123', [{'campaignId': '10', 'dynamicBidding': {'placementBidding': placement}}])
        self.assertEqual(result['results'][0]['status'], 'submitted')
        body = self.gateway.calls[1][5]['body']['campaigns'][0]
        self.assertEqual(body['dynamicBidding']['placementBidding'][0]['placement'], 'PLACEMENT_TOP')
        verified = await ops.verify_updates('alice', 'NA', '123', 'campaigns', [{'campaignId': '10', 'dynamicBidding': {'placementBidding': placement}}])
        self.assertEqual(verified['results'][0]['status'], 'succeeded')

    async def test_mixed_entity_outcomes_and_omissions_are_not_success(self):
        ops = self.make([{'campaigns': {'success': [{'index': 0, 'campaignId': '10'}],
                                        'error': [{'index': 1, 'campaignId': '11', 'code': 'INVALID_ARGUMENT', 'details': 'provider details'}]}}])
        result = await ops.update_campaigns('alice', 'NA', '123', [
            {'campaignId': '10', 'budget': 30}, {'campaignId': '11', 'state': 'PAUSED'},
            {'campaignId': '12', 'budget': 40}])
        self.assertEqual([row['status'] for row in result['results']], ['submitted', 'rejected', 'needs_reconciliation'])
        self.assertNotIn('provider details', json.dumps(result))
        self.assertEqual(self.gateway.calls[0][5]['body']['campaigns'][0]['budget'], {'budgetType': 'DAILY', 'budget': 30.0})

    async def test_duplicate_or_mismatched_provider_results_are_uncertain(self):
        for success in [[{'index': 0, 'campaignId': 'wrong'}],
                        [{'index': 0, 'campaignId': '10'}, {'index': 0, 'campaignId': '10'}]]:
            ops = self.make([{'campaigns': {'success': success, 'error': []}}])
            with self.assertRaises(UncertainWrite):
                await ops.update_campaigns('alice', 'NA', '123', [{'campaignId': '10', 'state': 'PAUSED'}])

    async def test_ambiguous_write_is_never_repeated(self):
        ops = self.make([UncertainWrite('timeout')])
        with self.assertRaises(UncertainWrite):
            await ops.update_campaigns('alice', 'NA', '123', [{'campaignId': '10', 'budget': 20}])
        self.assertEqual(len(self.gateway.calls), 1)

    async def test_bid_updates_have_entity_specific_payloads_and_caps(self):
        for method, path, key, id_key, value_key, media in [
            ('update_ad_groups', 'adGroups', 'adGroups', 'adGroupId', 'defaultBid', 'spAdGroup'),
            ('update_keywords', 'keywords', 'keywords', 'keywordId', 'bid', 'spKeyword'),
            ('update_targets', 'targets', 'targetingClauses', 'targetId', 'bid', 'spTargetingClause')]:
            ops = self.make([{key: {'success': [{'index': 0, id_key: '10'}], 'error': []}}])
            result = await getattr(ops, method)('alice', 'NA', '123', [{id_key: '10', value_key: 1.25}])
            self.assertEqual(result['results'][0]['status'], 'submitted')
            self.assertEqual(self.gateway.calls[0][4], '/sp/' + path)
            self.assertEqual(self.gateway.calls[0][5]['media_type'], 'application/vnd.' + media + '.v3+json')
            with self.assertRaises(ValueError):
                await getattr(ops, method)('alice', 'NA', '123', [{id_key: '10', value_key: 3.01}])

    async def test_readback_requires_matching_remote_values(self):
        ops = self.make([{'campaigns': [{'campaignId': '10', 'state': 'PAUSED', 'budget': {'budgetType': 'DAILY', 'budget': 30}}]},
                         {'campaigns': [{'campaignId': '10', 'state': 'ENABLED', 'budget': {'budgetType': 'DAILY', 'budget': 30}}]}])
        result = await ops.verify_updates('alice', 'NA', '123', 'campaigns', [{'campaignId': '10', 'state': 'PAUSED', 'budget': 30}])
        self.assertEqual(result['results'][0]['status'], 'succeeded')
        result = await ops.verify_updates('alice', 'NA', '123', 'campaigns', [{'campaignId': '10', 'state': 'PAUSED'}])
        self.assertEqual(result['results'][0]['status'], 'submitted')

    async def test_report_schema_dates_and_status_are_narrow_and_safe(self):
        report_id = '6ea6625b-a02b-43f8-973f-7445c22e66e3'
        ops = self.make([{'reportId': report_id}, {'reportId': report_id, 'status': 'COMPLETED',
                                                  'url': 'https://reports.s3.amazonaws.com/x?secret=yes', 'urlExpiresAt': '2099-01-01T00:00:00Z'}])
        result = await ops.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-07', today=date(2026, 10, 24))
        self.assertEqual(result, {'report_id': report_id, 'status': 'requested'})
        body = self.gateway.calls[0][5]['body']
        self.assertEqual(body['configuration']['reportTypeId'], 'spCampaigns')
        self.assertEqual(body['configuration']['format'], 'GZIP_JSON')
        self.assertEqual(self.gateway.calls[0][5]['media_type'], 'application/vnd.createasyncreportrequest.v3+json')
        self.assertEqual(self.gateway.calls[0][5]['accept_type'], 'application/vnd.createasyncreportresponse.v3+json')
        result = await ops.report_status('alice', 'NA', '123', report_id)
        self.assertEqual(result['download_available'], True)
        self.assertEqual(self.gateway.calls[1][5]['accept_type'], 'application/vnd.getasyncreportresponse.v3+json')
        self.assertNotIn('secret', json.dumps(result))
        with self.assertRaises(ValueError):
            await ops.create_report('alice', 'NA', '123', '2026-01-01', '2026-09-07', today=date(2026, 10, 24))
        with self.assertRaises(ValueError): await ops.report_status('alice', 'NA', '123', '../../foo')

    async def test_keyword_report_uses_verified_targeting_shape_and_preserves_campaign_default(self):
        identifier = '6ea6625b-a02b-43f8-973f-7445c22e66e3'
        ops = self.make([{'reportId': identifier}, {'reportId': identifier}])
        await ops.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-14', report_kind='keywords', today=date(2026, 10, 24))
        configuration = self.gateway.calls[0][5]['body']['configuration']
        self.assertEqual(configuration['reportTypeId'], 'spTargeting')
        self.assertEqual(configuration['groupBy'], ['targeting'])
        self.assertEqual(configuration['filters'], [{'field': 'keywordType', 'values': ['BROAD', 'PHRASE', 'EXACT']}])
        self.assertEqual(configuration['columns'], ['keywordId', 'campaignId', 'adGroupId', 'date', 'cost', 'sales14d',
                                                   'purchases14d', 'clicks', 'impressions', 'campaignBudgetCurrencyCode', 'matchType'])
        await ops.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-14', today=date(2026, 10, 24))
        default = self.gateway.calls[1][5]['body']['configuration']
        self.assertEqual(default['reportTypeId'], 'spCampaigns')
        self.assertIn('campaignBudgetCurrencyCode', default['columns'])
        with self.assertRaises(ValueError):
            await ops.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-14', report_kind='spKeywords', today=date(2026, 10, 24))
        self.assertEqual(len(self.gateway.calls), 2)

    async def test_download_contract_is_provider_sourced_exact_host_and_expiry_bound(self):
        report_id = '6ea6625b-a02b-43f8-973f-7445c22e66e3'
        def response(url, status='COMPLETED', expiry='2099-01-01T00:00:00Z'):
            return {'reportId': report_id, 'status': status, 'url': url, 'urlExpiresAt': expiry}
        ops = self.make([response('https://reports.s3.amazonaws.com/x?signature=secret')], download_hosts={'reports.s3.amazonaws.com'})
        contract = await ops.report_download_contract('alice', 'NA', '123', report_id)
        self.assertEqual(contract.max_compressed_bytes, 10_000_000)
        self.assertNotIn('signature', repr(contract))
        self.assertFalse(contract.follow_redirects)
        for url in ['http://reports.s3.amazonaws.com/x', 'https://reports.s3.amazonaws.com.evil.test/x',
                    'https://127.0.0.1/x', 'https://user@reports.s3.amazonaws.com/x', 'https://reports.s3.amazonaws.com:8443/x',
                    'https://reports.s3.amazonaws.com/x\nsecret', 'https://reports.s3.amazonaws.com/\\evil']:
            ops = self.make([response(url)], download_hosts={'reports.s3.amazonaws.com'})
            with self.assertRaises(Rejected): await ops.report_download_contract('alice', 'NA', '123', report_id)
        ops = self.make([response('https://reports.s3.amazonaws.com/x', expiry='2020-01-01T00:00:00Z')], download_hosts={'reports.s3.amazonaws.com'})
        with self.assertRaises(Rejected): await ops.report_download_contract('alice', 'NA', '123', report_id)

    def test_download_host_configuration_rejects_aliases_and_non_storage_aws_hosts(self):
        for host in ['169.254.169.254', '127.1', '0x7f000001', '0177.0.0.1', 'localhost',
                     'example.com', 'metadata.amazonaws.com', 'ec2.amazonaws.com',
                     'bucket.s3.amazonaws.com.evil.test', '*.s3.amazonaws.com']:
            with self.subTest(host=host), self.assertRaises(ValueError):
                self.make(download_hosts={host})
        self.make(download_hosts={'reports.s3.amazonaws.com', 'reports.s3.eu-west-1.amazonaws.com', 'd123456789.cloudfront.net'})

    def test_download_decode_enforces_gzip_json_and_expansion_limit(self):
        from seller_backend.ads_ops import decode_report
        self.assertEqual(decode_report(gzip.compress(b'[{"clicks":20}]')), [{'clicks': 20}])
        for value in [gzip.compress(b'[{"x":NaN}]'), gzip.compress(b'[{"cost":1e999}]'),
                      gzip.compress(b'[{"nested":{"sales":-1e999}}]'), gzip.compress(b'{"rows":[]}'), b'not-gzip']:
            with self.assertRaises(ValueError): decode_report(value)
        with self.assertRaises(ValueError): decode_report(gzip.compress(b'[' + b' ' * 2000 + b']'), max_uncompressed_bytes=1000)


class OptimizationTests(unittest.TestCase):
    def metrics(self, **kw):
        return dict({'start_date': '2026-09-01', 'end_date': '2026-09-14', 'clicks': 100, 'cost': 40, 'sales14d': 100}, **kw)
    def policy(self, **kw):
        return dict({'min_bid': .1, 'max_bid': 2, 'target_acos': .3, 'max_step': .1, 'min_clicks': 30, 'min_spend': 10}, **kw)
    def test_mature_costly_bid_reduction_is_bounded_and_deterministic(self):
        result = plan_bid_change(1, self.metrics(), self.policy(), today=date(2026, 10, 1))
        self.assertEqual(result['proposed_bid'], .9)
        self.assertEqual(result['action'], 'decrease')
        self.assertEqual(plan_bid_change(.1, self.metrics(), self.policy(), today=date(2026, 10, 1))['action'], 'hold')
    def test_immature_sparse_stale_and_invalid_metrics_block_plans(self):
        for metrics in [self.metrics(end_date='2026-09-25'), self.metrics(clicks=2), self.metrics(end_date='2026-06-01', start_date='2026-05-20')]:
            self.assertEqual(plan_bid_change(1, metrics, self.policy(), today=date(2026, 10, 1))['action'], 'hold')
        with self.assertRaises(ValueError): plan_bid_change(1, self.metrics(cost=-1), self.policy())
        with self.assertRaises(ValueError): plan_bid_change(1, self.metrics(), self.policy(max_step=.9))
    def test_profitable_and_zero_sales_have_finite_bounded_outcomes(self):
        self.assertEqual(plan_bid_change(1, self.metrics(cost=10), self.policy(), today=date(2026, 10, 1))['proposed_bid'], 1.1)
        self.assertEqual(plan_bid_change(1, self.metrics(sales14d=0), self.policy(), today=date(2026, 10, 1))['proposed_bid'], .9)


class EvidenceTests(unittest.TestCase):
    def keyword(self, **changes):
        return dict({'keywordId': '10', 'campaignId': '20', 'adGroupId': '30', 'date': '2026-09-01',
                     'cost': '1.25', 'sales14d': '5.50', 'clicks': 20, 'impressions': 100,
                     'purchases14d': 2, 'campaignBudgetCurrencyCode': 'USD', 'matchType': 'EXACT'}, **changes)

    def normalize(self, rows):
        from seller_backend.ads_ops import normalize_keyword_report
        return normalize_keyword_report(rows, keyword_ids=['10', '11'], currency='USD',
                                        start_date='2026-09-01', end_date='2026-09-14')

    def test_keyword_daily_rows_aggregate_and_absent_ids_get_zero_evidence(self):
        rows = [self.keyword(), self.keyword(date='2026-09-02', cost='2.50', sales14d='10', clicks=30),
                self.keyword(keywordId='99')]
        result = self.normalize(rows)
        self.assertEqual(result, [
            {'keyword_id': '10', 'currency': 'USD', 'start_date': '2026-09-01', 'end_date': '2026-09-14',
             'clicks': 50, 'cost': '3.75', 'sales14d': '15.50'},
            {'keyword_id': '11', 'currency': 'USD', 'start_date': '2026-09-01', 'end_date': '2026-09-14',
             'clicks': 0, 'cost': '0', 'sales14d': '0'}])

    def test_keyword_malformed_foreign_rows_dates_duplicates_and_currency_fail_closed(self):
        for rows in [[self.keyword(), self.keyword()], [self.keyword(date='2026-09-15')],
                     [self.keyword(campaignBudgetCurrencyCode='EUR')], [self.keyword(cost='NaN')],
                     [self.keyword(clicks=True)], [self.keyword(sales14d=-1)],
                     [self.keyword(matchType='TARGETING_EXPRESSION')],
                     [self.keyword(keywordId='99', cost=-1)],
                     [self.keyword(), self.keyword(date='2026-09-02', campaignId='21')],
                     [self.keyword(impressions='100')], [self.keyword(purchases14d=-1)]]:
            with self.subTest(rows=rows), self.assertRaises(ValueError): self.normalize(rows)
        row = self.keyword(); row.pop('keywordId')
        with self.assertRaises(ValueError): self.normalize([row])
        self.assertEqual(self.normalize([])[0]['clicks'], 0)

    def test_campaign_spend_sums_distinct_campaigns_and_preserves_trusted_provenance(self):
        from seller_backend.ads_ops import normalize_campaign_spend
        rows = [{'campaignId': '20', 'date': '2026-10-24', 'cost': '0.10', 'campaignBudgetCurrencyCode': 'USD'},
                {'campaignId': '21', 'date': '2026-10-24', 'cost': '0.20', 'campaignBudgetCurrencyCode': 'USD'}]
        result = normalize_campaign_spend(rows, currency='USD', day='2026-10-24', fetched_at=1792857600)
        self.assertEqual(result, {'cost': '0.30', 'currency': 'USD', 'day': '2026-10-24', 'fetched_at': 1792857600.0})
        self.assertEqual(normalize_campaign_spend([], currency='USD', day='2026-10-24', fetched_at=1792857600)['cost'], '0')
        for bad in [rows + [rows[0]], [dict(rows[0], date='2026-10-23')],
                    [dict(rows[0], cost=float('inf'))], [dict(rows[0], campaignBudgetCurrencyCode='EUR')]]:
            with self.assertRaises(ValueError): normalize_campaign_spend(bad, currency='USD', day='2026-10-24', fetched_at=1792857600)
        with self.assertRaises(ValueError): normalize_campaign_spend(rows, currency='USD', day='2026-10-24', fetched_at=float('nan'))


class PortfolioTests(unittest.IsolatedAsyncioTestCase):
    def make(self, responses=()):
        store = Store()
        gateway = Gateway(responses)
        mapping = {'123': {'company': 'company-a', 'region': 'NA', 'currency': 'USD'}}
        config = SimpleNamespace(ads_enabled=True, ads_id='ads-client', ads_secret='secret')
        return AdsOps(store, gateway, config,
                      allowed_profiles=lambda subject, region: mapping), gateway

    def test_portfolio_budget_validation(self):
        from seller_backend.ads_ops import _validate_portfolios
        good = [{'name': 'Launch', 'state': 'ENABLED',
                 'budget': {'amount': 50, 'currencyCode': 'USD', 'policy': 'DATE_RANGE',
                            'startDate': '2026-11-01', 'endDate': '2026-11-30'}}]
        self.assertEqual(_validate_portfolios(good)[0]['budget']['amount'], 50.0)
        self.assertEqual(_validate_portfolios([{'name': 'Open', 'budget': {'policy': 'NO_CAP'}}])[0]['budget'],
                         {'policy': 'NO_CAP'})
        self.assertEqual(_validate_portfolios([{'name': 'Monthly', 'budget': {'amount': 10, 'currencyCode': 'USD',
                                                                            'policy': 'monthlyRecurring'}}])[0]['budget']['policy'],
                         'monthlyRecurring')
        for bad in [[{'name': 'X', 'budget': {'amount': 50, 'currencyCode': 'USD', 'policy': 'DATE_RANGE',
                                              'startDate': '2026-11-01'}}],
                    [{'name': 'X', 'budget': {'amount': 50, 'currencyCode': 'USD', 'policy': 'WEEKLY'}}],
                    [{'name': 'X', 'budget': {'amount': 0, 'currencyCode': 'USD', 'policy': 'NO_CAP'}}],
                    [{'name': 'X', 'budget': {'amount': True, 'currencyCode': 'USD', 'policy': 'NO_CAP'}}],
                    [{'name': 'X', 'budget': {'amount': 50, 'currencyCode': 'usd', 'policy': 'NO_CAP'}}],
                    [{'name': 'X', 'budget': {'amount': 50, 'currencyCode': 'USD', 'policy': 'DATE_RANGE',
                                              'startDate': '2026-13-01', 'endDate': '2026-11-30'}}],
                    [{'budget': {'policy': 'NO_CAP'}}],
                    [{'name': 'X', 'state': 'ARCHIVED'}],
                    [{'name': 'X', 'campaignId': '10'}],
                    []]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _validate_portfolios(bad)

    def test_portfolio_update_validation(self):
        from seller_backend.ads_ops import _validate_portfolios
        good = [{'portfolioId': '77', 'budgetControls': {'campaignUnspentBudgetSharing': {'featureState': 'DISABLED'}}}]
        self.assertEqual(_validate_portfolios(good, for_update=True)[0]['portfolioId'], '77')
        for bad in [[{'name': 'X'}],
                    [{'portfolioId': '77'}],
                    [{'portfolioId': '77', 'budgetControls': {'campaignUnspentBudgetSharing': {'featureState': 'MAYBE'}}}] ,
                    [{'portfolioId': '77', 'budgetControls': {'other': {}}}]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _validate_portfolios(bad, for_update=True)

    async def test_create_portfolios_body_and_outcomes(self):
        ops, gateway = self.make([{'portfolios': {'success': [{'index': 0, 'portfolioId': '77'}], 'error': []}}])
        result = await ops.create_portfolios('alice', 'NA', '123', [{'name': 'Launch', 'budget': {'policy': 'NO_CAP'}}])
        self.assertEqual(result['results'], [{'index': 0, 'entity_id': '77', 'status': 'submitted'}])
        call = gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/portfolios'))
        self.assertEqual(call[5]['body'], {'portfolios': [{'name': 'Launch', 'budget': {'policy': 'NO_CAP'}}]})

    async def test_list_portfolios_filter_and_accept(self):
        ops, gateway = self.make([{'portfolios': [{'portfolioId': '77', 'name': 'Launch', 'state': 'ENABLED'}],
                                   'totalResults': 1}])
        result = await ops.list_portfolios('alice', 'NA', '123', portfolio_ids=['77'])
        self.assertEqual(result['totalResults'], 1)
        call = gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/portfolios/list'))
        self.assertEqual(call[5]['body'], {'portfolioIdFilter': {'include': ['77']}})
        self.assertEqual(call[5]['accept_type'], 'application/vnd.spPortfolio.v3+json')
        with self.assertRaises(ValueError):
            await ops.list_portfolios('alice', 'NA', '123', portfolio_ids=['77', '77'])

    async def test_portfolio_budget_usage_body_and_accept(self):
        ops, gateway = self.make([{'success': [{'index': 0, 'portfolioId': '77', 'budget': 10.0,
                                                'budgetUsagePercent': 0.0,
                                                'usageUpdatedTimestamp': '2024-08-20T19:39:44Z'}], 'error': []}])
        result = await ops.portfolio_budget_usage('alice', 'NA', '123', ['77'])
        self.assertEqual(result['usage'][0]['portfolioId'], '77')
        self.assertEqual(result['usage'][0]['budgetUsagePercent'], 0.0)
        call = gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/portfolios/budget/usage'))
        self.assertEqual(call[5]['body'], {'portfolioIds': ['77']})
        self.assertEqual(call[5]['accept_type'], 'application/vnd.portfoliobudgetusage.v1+json')

    async def test_update_portfolios_body_and_identity_mismatch(self):
        ops, gateway = self.make([{'portfolios': {'success': [{'index': 0, 'portfolioId': '77',
                                                               'portfolio': {'portfolioId': '77'}}], 'error': []}}])
        result = await ops.update_portfolios('alice', 'NA', '123',
                                             [{'portfolioId': '77', 'state': 'PAUSED',
                                               'budgetControls': {'campaignUnspentBudgetSharing': {'featureState': 'DISABLED'}}}])
        self.assertEqual(result['results'][0]['status'], 'submitted')
        call = gateway.calls[0]
        self.assertEqual(call[3:5], ('PUT', '/portfolios'))
        ops2, _ = self.make([{'portfolios': {'success': [{'index': 0, 'portfolioId': '88'}], 'error': []}}])
        with self.assertRaises(UncertainWrite):
            await ops2.update_portfolios('alice', 'NA', '123', [{'portfolioId': '77', 'state': 'PAUSED'}])
