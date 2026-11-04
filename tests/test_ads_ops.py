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


class RoasTests(unittest.TestCase):
    """Suite §3.1: ROAS is app-side arithmetic on summed totals, never an API metric."""

    def test_roas_from_totals(self):
        from seller_backend.ads_ops import calculate_roas
        result = calculate_roas('200', '50', currency='USD', start_date='2026-10-01',
                                end_date='2026-10-14', attribution_window='14d')
        self.assertEqual(result['roas'], '4')
        self.assertEqual(result['sales'], '200')
        self.assertEqual(result['cost'], '50')

    def test_roas_undefined_at_zero_cost_not_zero_or_infinity(self):
        from seller_backend.ads_ops import calculate_roas
        result = calculate_roas('200', '0', currency='USD', start_date='2026-10-01',
                                end_date='2026-10-14', attribution_window='14d')
        self.assertIsNone(result['roas'])
        self.assertEqual(result['reason'], 'undefined_zero_cost')

    def test_roas_zero_sales_is_zero(self):
        from seller_backend.ads_ops import calculate_roas
        result = calculate_roas('0', '50', currency='USD', start_date='2026-10-01',
                                end_date='2026-10-14', attribution_window='14d')
        self.assertEqual(result['roas'], '0')

    def test_roas_rejects_mismatched_inputs(self):
        from seller_backend.ads_ops import calculate_roas
        with self.assertRaises(ValueError):
            calculate_roas('200', '50', currency='usd', start_date='2026-10-01',
                           end_date='2026-10-14', attribution_window='14d')
        with self.assertRaises(ValueError):
            calculate_roas('200', '50', currency='USD', start_date='2026-10-14',
                           end_date='2026-10-01', attribution_window='14d')
        with self.assertRaises(ValueError):
            calculate_roas('200', '50', currency='USD', start_date='2026-10-01',
                           end_date='2026-10-14', attribution_window='90d')
        with self.assertRaises(ValueError):
            calculate_roas('-5', '50', currency='USD', start_date='2026-10-01',
                           end_date='2026-10-14', attribution_window='14d')


class SpCreateDeleteTests(unittest.IsolatedAsyncioTestCase):
    """Suite batch 2: SP adapter methods for policy-pinned ops (S4/S5/S7/S9).

    All creates force PAUSED (mirroring create_campaign); deletes use the
    pinned POST /sp/campaigns/delete bulk shape. Adapter-only: no MCP tool
    is added by these methods, and nothing here contacts Amazon.
    """

    def make(self, responses=()):
        self.store = Store()
        self.gateway = Gateway(responses)
        mapping = {'123': {'company': 'company-a', 'region': 'NA', 'currency': 'USD'}}
        config = SimpleNamespace(ads_enabled=True, ads_id='ads-client', ads_secret='<redacted>')
        return AdsOps(self.store, self.gateway, config,
                      allowed_profiles=lambda subject, region: mapping,
                      limits=AdsLimits(max_daily_budget=100, max_bid=3))

    async def test_delete_campaigns_uses_pinned_path_and_filter(self):
        ops = self.make([{'campaigns': {'success': [{'index': 0, 'campaignId': '10'}], 'error': []}}])
        result = await ops.delete_campaigns('alice', 'NA', '123', ['10'])
        self.assertEqual(result['results'][0]['status'], 'submitted')
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/campaigns/delete'))
        self.assertEqual(call[5]['body'], {'campaignIdFilter': {'include': ['10']}})
        self.assertEqual(call[5]['media_type'], 'application/vnd.spCampaign.v3+json')

    async def test_delete_campaigns_rejects_duplicates_before_send(self):
        ops = self.make()
        with self.assertRaises(ValueError):
            await ops.delete_campaigns('alice', 'NA', '123', ['10', '10'])
        self.assertEqual(self.gateway.calls, [])

    async def test_create_ad_groups_forces_paused_and_validates_bid(self):
        ops = self.make([{'adGroups': {'success': [{'index': 0, 'adGroupId': '20'}], 'error': []}}])
        result = await ops.create_ad_groups('alice', 'NA', '123', [
            {'campaignId': '10', 'name': 'Group', 'defaultBid': 0.50}])
        self.assertEqual(result['results'][0]['status'], 'submitted')
        body = self.gateway.calls[0][5]['body']['adGroups'][0]
        self.assertEqual(body, {'campaignId': '10', 'name': 'Group', 'defaultBid': 0.5, 'state': 'PAUSED'})
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sp/adGroups'))
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.create_ad_groups('alice', 'NA', '123', [
                {'campaignId': '10', 'name': 'Group', 'defaultBid': 0.50, 'state': 'ENABLED'}])
        with self.assertRaises(ValueError):
            await ops2.create_ad_groups('alice', 'NA', '123', [
                {'campaignId': '10', 'name': 'Group', 'defaultBid': 0.01}])
        self.assertEqual(self.gateway.calls, [])

    async def test_create_keywords_validates_match_type_and_text(self):
        ops = self.make([{'keywords': {'success': [{'index': 0, 'keywordId': '30'}], 'error': []}}])
        result = await ops.create_keywords('alice', 'NA', '123', [
            {'campaignId': '10', 'adGroupId': '20', 'keywordText': 'silk saree', 'matchType': 'PHRASE', 'bid': 0.75}])
        body = self.gateway.calls[0][5]['body']['keywords'][0]
        self.assertEqual(body['state'], 'PAUSED')
        self.assertEqual(body['matchType'], 'PHRASE')
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sp/keywords'))
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.create_keywords('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'keywordText': 'x', 'matchType': 'BROAD_PLUS'}])
        with self.assertRaises(ValueError):
            await ops2.create_keywords('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'keywordText': '  ', 'matchType': 'EXACT'}])
        self.assertEqual(self.gateway.calls, [])

    async def test_create_targets_validates_expression_structure(self):
        ops = self.make([{'targetingClauses': {'success': [{'index': 0, 'targetId': '40'}], 'error': []}}])
        result = await ops.create_targets('alice', 'NA', '123', [
            {'campaignId': '10', 'adGroupId': '20', 'expressionType': 'MANUAL',
             'expression': [{'type': 'ASIN_CATEGORY_SAME_AS', 'value': '123'}]}])
        body = self.gateway.calls[0][5]['body']['targetingClauses'][0]
        self.assertEqual(body['state'], 'PAUSED')
        self.assertEqual(body['expressionType'], 'MANUAL')
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sp/targets'))
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.create_targets('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'expressionType': 'AUTO',
                 'expression': [{'type': 'ASIN_CATEGORY_SAME_AS'}]}])
        with self.assertRaises(ValueError):
            await ops2.create_targets('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'expressionType': 'MANUAL',
                 'expression': [{'value': '123'}]}])
        with self.assertRaises(ValueError):
            await ops2.create_targets('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'expressionType': 'MANUAL', 'expression': []}])
        self.assertEqual(self.gateway.calls, [])


class SpProductAdsTests(SpCreateDeleteTests):
    """Suite batch 3: SP productAds adapter methods (S11, policy-pinned).

    Create forces PAUSED; update accepts adId+state only (no bid key can
    leak through the generic changes path); delete uses the pinned
    adIdFilter bulk shape. Adapter-only, no MCP tool added.
    """

    async def test_create_product_ads_forces_paused_and_validates_product(self):
        ops = self.make([{'productAds': {'success': [{'index': 0, 'adId': '77'}], 'error': []}}])
        result = await ops.create_product_ads('alice', 'NA', '123', [
            {'campaignId': '10', 'adGroupId': '20', 'sku': 'SOFT_SILK'}])
        self.assertEqual(result['results'][0]['status'], 'submitted')
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/productAds'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.spProductAd.v3+json')
        self.assertEqual(call[5]['body'], {'productAds': [
            {'campaignId': '10', 'adGroupId': '20', 'state': 'PAUSED', 'sku': 'SOFT_SILK'}]})

    async def test_create_product_ads_rejects_no_product_state_and_duplicates(self):
        ops = self.make()
        with self.assertRaises(ValueError):
            await ops.create_product_ads('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20'}])
        with self.assertRaises(ValueError):
            await ops.create_product_ads('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'sku': 'A', 'state': 'ENABLED'}])
        with self.assertRaises(ValueError):
            await ops.create_product_ads('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'sku': 'A'},
                {'campaignId': '10', 'adGroupId': '20', 'sku': 'A'}])
        with self.assertRaises(ValueError):
            await ops.create_product_ads('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'sku': 'A',
                 'customText': 'short'}])
        self.assertEqual(self.gateway.calls, [])

    async def test_update_product_ads_rejects_bid_key(self):
        ops = self.make()
        with self.assertRaises(ValueError):
            await ops.update_product_ads('alice', 'NA', '123', [
                {'adId': '77', 'bid': 0.5}])
        self.assertEqual(self.gateway.calls, [])
        ops2 = self.make([{'productAds': {'success': [{'index': 0, 'adId': '77'}], 'error': []}}])
        result = await ops2.update_product_ads('alice', 'NA', '123', [
            {'adId': '77', 'state': 'PAUSED'}])
        self.assertEqual(result['results'][0]['status'], 'submitted')
        self.assertEqual(self.gateway.calls[0][3:5], ('PUT', '/sp/productAds'))
        self.assertEqual(self.gateway.calls[0][5]['body'],
                         {'productAds': [{'adId': '77', 'state': 'PAUSED'}]})

    async def test_list_and_delete_product_ads_use_pinned_shapes(self):
        ops = self.make([{'productAds': [{'adId': '77'}], 'nextToken': None},
                         {'productAds': {'success': [{'index': 0, 'adId': '77'}], 'error': []}}])
        listed = await ops.list_product_ads('alice', 'NA', '123', ad_ids=['77'])
        self.assertEqual(listed['productAds'][0]['adId'], '77')
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sp/productAds/list'))
        self.assertEqual(self.gateway.calls[0][5]['body'],
                         {'maxResults': 100, 'adIdFilter': {'include': ['77']}})
        result = await ops.delete_product_ads('alice', 'NA', '123', ['77'])
        self.assertEqual(result['results'][0]['status'], 'submitted')
        self.assertEqual(self.gateway.calls[1][3:5], ('POST', '/sp/productAds/delete'))
        self.assertEqual(self.gateway.calls[1][5]['body'], {'adIdFilter': {'include': ['77']}})


class SpNegativeTests(SpCreateDeleteTests):
    """Suite batch 3: SP negative families (S12, policy-pinned).

    Four CRUD families — negativeKeywords, negativeTargets,
    campaignNegativeKeywords, campaignNegativeTargets — each with
    create (PAUSED-forced), update (id+state only), list and delete.
    Adapter-only, no MCP tool added.
    """

    async def test_create_negative_keywords_forces_paused(self):
        ops = self.make([{'negativeKeywords': {'success': [{'index': 0, 'keywordId': '55'}], 'error': []}}])
        result = await ops.create_negative_keywords('alice', 'NA', '123', [
            {'campaignId': '10', 'adGroupId': '20', 'keywordText': 'cheap', 'matchType': 'NEGATIVE_PHRASE'}])
        self.assertEqual(result['results'][0]['status'], 'submitted')
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/negativeKeywords'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.spNegativeKeyword.v3+json')
        self.assertEqual(call[5]['body'], {'negativeKeywords': [
            {'campaignId': '10', 'adGroupId': '20', 'keywordText': 'cheap',
             'matchType': 'NEGATIVE_PHRASE', 'state': 'PAUSED'}]})

    async def test_create_negative_keywords_rejects_bad_values(self):
        ops = self.make()
        with self.assertRaises(ValueError):
            await ops.create_negative_keywords('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'keywordText': 'cheap', 'matchType': 'BROAD'}])
        with self.assertRaises(ValueError):
            await ops.create_negative_keywords('alice', 'NA', '123', [
                {'campaignId': '10', 'keywordText': 'cheap', 'matchType': 'NEGATIVE_EXACT'}])
        with self.assertRaises(ValueError):
            await ops.create_negative_keywords('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'keywordText': 'cheap',
                 'matchType': 'NEGATIVE_EXACT', 'state': 'ENABLED'}])
        self.assertEqual(self.gateway.calls, [])

    async def test_negative_keyword_list_update_delete_shapes(self):
        ops = self.make([
            {'negativeKeywords': [{'keywordId': '55'}], 'nextToken': None},
            {'negativeKeywords': {'success': [{'index': 0, 'keywordId': '55'}], 'error': []}},
            {'negativeKeywords': {'success': [{'index': 0, 'keywordId': '55'}], 'error': []}}])
        listed = await ops.list_negative_keywords('alice', 'NA', '123', keyword_ids=['55'])
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sp/negativeKeywords/list'))
        self.assertEqual(self.gateway.calls[0][5]['body'],
                         {'maxResults': 100, 'negativeKeywordIdFilter': {'include': ['55']}})
        updated = await ops.update_negative_keywords('alice', 'NA', '123', [
            {'keywordId': '55', 'state': 'PAUSED'}])
        self.assertEqual(self.gateway.calls[1][3:5], ('PUT', '/sp/negativeKeywords'))
        self.assertEqual(updated['results'][0]['status'], 'submitted')
        with self.assertRaises(ValueError):
            await ops.update_negative_keywords('alice', 'NA', '123', [
                {'keywordId': '55', 'bid': 0.5}])
        deleted = await ops.delete_negative_keywords('alice', 'NA', '123', ['55'])
        self.assertEqual(self.gateway.calls[2][3:5], ('POST', '/sp/negativeKeywords/delete'))
        self.assertEqual(self.gateway.calls[2][5]['body'],
                         {'negativeKeywordIdFilter': {'include': ['55']}})
        self.assertEqual(deleted['results'][0]['status'], 'submitted')

    async def test_campaign_negative_keyword_has_no_ad_group(self):
        ops = self.make([{'campaignNegativeKeywords': {'success': [{'index': 0, 'keywordId': '56'}], 'error': []}}])
        await ops.create_campaign_negative_keywords('alice', 'NA', '123', [
            {'campaignId': '10', 'keywordText': 'free', 'matchType': 'NEGATIVE_BROAD'}])
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/campaignNegativeKeywords'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.spCampaignNegativeKeyword.v3+json')
        self.assertNotIn('adGroupId', call[5]['body']['campaignNegativeKeywords'][0])
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.create_campaign_negative_keywords('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'keywordText': 'free', 'matchType': 'NEGATIVE_BROAD'}])
        self.assertEqual(self.gateway.calls, [])

    async def test_negative_targets_structural_expression_and_filters(self):
        expr = [{'type': 'asin', 'value': 'B012345678'}]
        ops = self.make([
            {'negativeTargetingClauses': {'success': [{'index': 0, 'targetId': '66'}], 'error': []}},
            {'campaignNegativeTargetingClauses': {'success': [{'index': 0, 'targetId': '67'}], 'error': []}}])
        await ops.create_negative_targets('alice', 'NA', '123', [
            {'campaignId': '10', 'adGroupId': '20', 'expression': expr}])
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/negativeTargets'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.spNegativeTargetingClause.v3+json')
        self.assertEqual(call[5]['body']['negativeTargetingClauses'][0]['state'], 'PAUSED')
        await ops.create_campaign_negative_targets('alice', 'NA', '123', [
            {'campaignId': '10', 'expression': expr}])
        call = self.gateway.calls[1]
        self.assertEqual(call[3:5], ('POST', '/sp/campaignNegativeTargets'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.spCampaignNegativeTargetingClause.v3+json')
        self.assertNotIn('adGroupId', call[5]['body']['campaignNegativeTargetingClauses'][0])
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.create_negative_targets('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'expression': [{'value': 'B01'}]}])
        with self.assertRaises(ValueError):
            await ops2.create_negative_targets('alice', 'NA', '123', [
                {'campaignId': '10', 'adGroupId': '20', 'expression': []}])
        self.assertEqual(self.gateway.calls, [])

    async def test_negative_target_delete_filter_keys(self):
        ops = self.make([
            {'negativeTargetingClauses': {'success': [{'index': 0, 'targetId': '66'}], 'error': []}},
            {'campaignNegativeTargetingClauses': {'success': [{'index': 0, 'targetId': '67'}], 'error': []}}])
        await ops.delete_negative_targets('alice', 'NA', '123', ['66'])
        self.assertEqual(self.gateway.calls[0][5]['body'],
                         {'negativeTargetIdFilter': {'include': ['66']}})
        await ops.delete_campaign_negative_targets('alice', 'NA', '123', ['67'])
        self.assertEqual(self.gateway.calls[1][5]['body'],
                         {'campaignNegativeTargetIdFilter': {'include': ['67']}})


class SpBudgetRulesTests(SpCreateDeleteTests):
    """Suite batch 3: SP budget rules + associations (S13, policy-pinned).

    Budget rules use plain application/json, not versioned media. Rule
    bodies are bounded passthrough with pinned name/ruleType/state checks
    only; nested shapes are provider-validated. Single-associate responses
    are returned verbatim (provider codes, no submitted/rejected claim);
    bulk association maps success/error lists with fail-closed leftovers.
    Adapter-only, spend mutations, no MCP tool added.
    """

    async def test_create_budget_rules_validates_pinned_fields(self):
        ops = self.make([{'responses': [{'ruleId': 'r1', 'code': 'SUCCESS'}]}])
        result = await ops.create_budget_rules('alice', 'NA', '123', [
            {'name': 'Weekend boost', 'ruleType': 'SCHEDULE'}])
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/budgetRules'))
        self.assertEqual(call[5]['media_type'], 'application/json')
        self.assertEqual(result['responses'][0]['code'], 'SUCCESS')
        self.assertTrue(result['readback_required'])
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.create_budget_rules('alice', 'NA', '123', [
                {'name': 'x', 'ruleType': 'DAILY'}])
        with self.assertRaises(ValueError):
            await ops2.create_budget_rules('alice', 'NA', '123', [
                {'name': 'x' * 356, 'ruleType': 'SCHEDULE'}])
        self.assertEqual(self.gateway.calls, [])

    async def test_update_budget_rules_requires_rule_id_and_state(self):
        ops = self.make([{'responses': [{'ruleId': 'r1', 'code': 'SUCCESS'}]}])
        await ops.update_budget_rules('alice', 'NA', '123', [
            {'ruleId': 'r1', 'ruleState': 'PAUSED'}])
        self.assertEqual(self.gateway.calls[0][3:5], ('PUT', '/sp/budgetRules'))
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.update_budget_rules('alice', 'NA', '123', [
                {'ruleDetails': {'name': 'x'}}])
        with self.assertRaises(ValueError):
            await ops2.update_budget_rules('alice', 'NA', '123', [
                {'ruleId': 'r1', 'ruleState': 'ENABLED'}])
        self.assertEqual(self.gateway.calls, [])

    async def test_budget_rule_reads_use_pinned_paths(self):
        ops = self.make([
            {'budgetRulesForAdvertiserResponse': [{'ruleId': 'r1'}], 'nextToken': 't'},
            {'budgetRule': {'ruleId': 'r1'}},
            {'campaigns': []},
            {'associatedRules': []}])
        listed = await ops.list_budget_rules('alice', 'NA', '123', page_size=30)
        self.assertEqual(self.gateway.calls[0][3:5], ('GET', '/sp/budgetRules'))
        self.assertEqual(self.gateway.calls[0][5]['params'], {'pageSize': 30})
        self.assertEqual(listed['budgetRules'][0]['ruleId'], 'r1')
        await ops.get_budget_rule('alice', 'NA', '123', 'r1')
        self.assertEqual(self.gateway.calls[1][3:5], ('GET', '/sp/budgetRules/r1'))
        await ops.list_budget_rule_campaigns('alice', 'NA', '123', 'r1')
        self.assertEqual(self.gateway.calls[2][3:5], ('GET', '/sp/budgetRules/r1/campaigns'))
        await ops.list_campaign_budget_rules('alice', 'NA', '123', '10')
        self.assertEqual(self.gateway.calls[3][3:5], ('GET', '/sp/campaigns/10/budgetRules'))

    async def test_single_associate_and_disassociate_shapes(self):
        ops = self.make([
            {'responses': [{'ruleId': 'r1', 'code': 'SUCCESS'}]},
            {'code': 'SUCCESS'}])
        result = await ops.associate_budget_rules('alice', 'NA', '123', '10', ['r1', 'r2'])
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sp/campaigns/10/budgetRules'))
        self.assertEqual(self.gateway.calls[0][5]['body'], {'budgetRuleIds': ['r1', 'r2']})
        self.assertTrue(result['readback_required'])
        await ops.disassociate_budget_rule('alice', 'NA', '123', '10', 'r1')
        self.assertEqual(self.gateway.calls[1][3:5], ('DELETE', '/sp/campaigns/10/budgetRules/r1'))

    async def test_bulk_associate_maps_lists_and_leaves_unknown_pending(self):
        ops = self.make([{'budgetRulesAssociations': {
            'successList': [{'index': 0, 'campaignId': '10', 'ruleId': 'r1', 'code': 'SUCCESS'}],
            'errorList': [{'index': 1, 'campaignId': '11', 'ruleId': 'r2', 'code': 'NOT_FOUND'}]}}])
        result = await ops.bulk_associate_budget_rules('alice', 'NA', '123', [
            {'budgetRuleId': 'r1', 'campaignId': '10'},
            {'budgetRuleId': 'r2', 'campaignId': '11'},
            {'budgetRuleId': 'r3', 'campaignId': '12'}])
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/budgetRulesAssociation'))
        self.assertEqual([row['status'] for row in result['results']],
                         ['submitted', 'rejected', 'needs_reconciliation'])
        self.assertEqual(result['results'][1]['code'], 'NOT_FOUND')
        self.assertTrue(result['readback_required'])
        ops2 = self.make([{'budgetRulesDisAssociations': {'successList': [], 'errorList': []}}])
        result2 = await ops2.bulk_disassociate_budget_rules('alice', 'NA', '123', [
            {'budgetRuleId': 'r1', 'campaignId': '10'}])
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sp/budgetRulesAssociation/delete'))
        self.assertEqual(result2['results'][0]['status'], 'needs_reconciliation')


class SpOptimizationTests(SpCreateDeleteTests):
    """Suite batch 3: SP optimisation rules (S19 campaignOptimization + S20 v1).

    S19 is a single rule object with pinned enums; S20 v1 create takes
    exactly 1 rule, update 1-25 with ids, search by filters, associate by
    campaign. Adapter-only, spend mutations, no MCP tool added; v2 media
    is deliberately not wired.
    """

    S19_RULE = {'campaignIds': ['10'], 'recurrence': 'DAILY', 'ruleAction': 'ADOPT',
                'ruleType': 'BID', 'ruleName': 'ROAS4',
                'ruleCondition': [{'comparisonOperator': 'GREATER_THAN', 'metricName': 'ROAS',
                                   'threshold': 4}]}

    async def test_s19_create_validates_pinned_enums(self):
        ops = self.make([{'campaignOptimizationId': '10001'}])
        result = await ops.create_campaign_optimization_rule('alice', 'NA', '123', dict(self.S19_RULE))
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/rules/campaignOptimization'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.optimizationrules.v1+json')
        self.assertEqual(result['campaignOptimizationId'], '10001')
        ops2 = self.make()
        bad = dict(self.S19_RULE)
        for key, value in (('recurrence', 'WEEKLY'), ('ruleAction', 'PAUSE'),
                           ('ruleType', 'BUDGET')):
            bad2 = dict(bad)
            bad2[key] = value
            with self.assertRaises(ValueError):
                await ops2.create_campaign_optimization_rule('alice', 'NA', '123', bad2)
        bad3 = dict(bad)
        bad3['ruleCondition'] = [{'comparisonOperator': 'EQUALS', 'metricName': 'ROAS', 'threshold': 4}]
        with self.assertRaises(ValueError):
            await ops2.create_campaign_optimization_rule('alice', 'NA', '123', bad3)
        bad4 = dict(bad)
        bad4['ruleCondition'] = [{'comparisonOperator': 'GREATER_THAN', 'metricName': 'CLICKS',
                                 'threshold': 4}]
        with self.assertRaises(ValueError):
            await ops2.create_campaign_optimization_rule('alice', 'NA', '123', bad4)
        bad5 = dict(bad)
        bad5['ruleCondition'] = [{'comparisonOperator': 'GREATER_THAN', 'metricName': 'ROAS',
                                 'threshold': 4}] * 4
        with self.assertRaises(ValueError):
            await ops2.create_campaign_optimization_rule('alice', 'NA', '123', bad5)
        with self.assertRaises(ValueError):
            await ops2.update_campaign_optimization_rule('alice', 'NA', '123', dict(bad))
        self.assertEqual(self.gateway.calls, [])

    async def test_s19_get_delete_eligibility_state_paths(self):
        ops = self.make([{'campaignOptimizationId': '10001'}, {'deleted': True},
                         {'eligible': []}, {'states': []}])
        await ops.get_campaign_optimization_rule('alice', 'NA', '123', '10001')
        self.assertEqual(self.gateway.calls[0][3:5], ('GET', '/sp/rules/campaignOptimization/10001'))
        await ops.delete_campaign_optimization_rule('alice', 'NA', '123', '10001')
        self.assertEqual(self.gateway.calls[1][3:5], ('DELETE', '/sp/rules/campaignOptimization/10001'))
        await ops.campaign_optimization_eligibility('alice', 'NA', '123', ['10', '11'],
                                                    require_performance_metrics=False)
        self.assertEqual(self.gateway.calls[2][3:5], ('POST', '/sp/rules/campaignOptimization/eligibility'))
        self.assertEqual(self.gateway.calls[2][5]['body'],
                         {'campaignIds': ['10', '11'], 'requirePerformanceMetrics': False})
        await ops.campaign_optimization_state('alice', 'NA', '123', ['10'])
        self.assertEqual(self.gateway.calls[3][3:5], ('POST', '/sp/rules/campaignOptimization/state'))

    async def test_s20_v1_create_takes_exactly_one_rule(self):
        ops = self.make([{'code': 'SUCCESS', 'responses': [{'code': 'SUCCESS'}]}])
        result = await ops.create_optimization_rules('alice', 'NA', '123', [
            {'ruleName': 'weekend', 'ruleCategory': 'BID'}])
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/rules/optimization'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.spoptimizationrules.v1+json')
        self.assertTrue(result['readback_required'])
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.create_optimization_rules('alice', 'NA', '123', [])
        with self.assertRaises(ValueError):
            await ops2.create_optimization_rules('alice', 'NA', '123', [{}, {}])
        with self.assertRaises(ValueError):
            await ops2.update_optimization_rules('alice', 'NA', '123', [
                {'ruleName': 'weekend'}])
        self.assertEqual(self.gateway.calls, [])

    async def test_s20_search_and_associate_shapes(self):
        ops = self.make([
            {'optimizationRules': [], 'nextToken': None},
            {'code': 'SUCCESS', 'responses': [{'code': 'SUCCESS', 'optimizationRuleId': 'r1'}]}])
        await ops.search_optimization_rules('alice', 'NA', '123',
                                            campaign_filter={'campaignId': {'values': ['10']}},
                                            page_size=25)
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/rules/optimization/search'))
        self.assertEqual(call[5]['body']['campaignFilter'], {'campaignId': {'values': ['10']}})
        result = await ops.associate_optimization_rules('alice', 'NA', '123', '10', ['r1'])
        self.assertEqual(self.gateway.calls[1][3:5], ('POST', '/sp/campaigns/10/optimizationRules'))
        self.assertEqual(self.gateway.calls[1][5]['body'], {'optimizationRuleIds': ['r1']})
        self.assertEqual(result['responses'][0]['optimizationRuleId'], 'r1')


class SpRecommendationTests(SpCreateDeleteTests):
    """Suite batch 3: SP recommendations (S22, all reads).

    Campaign recommendations (GET v1 + POST v2), targets recommendations
    (keywords/products/categories/bid), promotion-group and keyword-group
    recommendations, negative-brand recommendations, and global
    recommendations (AccountId header required). Adapter-only, no MCP tool
    added; v3-era campaign recommendations stay v3 per the migration guide.
    """

    async def test_campaign_recommendations_get_and_post_v2(self):
        ops = self.make([
            {'recommendations': [], 'nextToken': None},
            {'recommendations': [], 'nextToken': None}])
        await ops.get_campaign_recommendations('alice', 'NA', '123', campaign_ids=['10', '11'])
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('GET', '/sp/campaign/recommendations'))
        self.assertEqual(call[5]['params'], {'campaignIds': '10,11'})
        self.assertEqual(call[5]['accept_type'],
                         'application/vnd.spgetcampaignrecommendationsresponse.v1+json')
        await ops.fetch_campaign_recommendations('alice', 'NA', '123', [
            {'campaignId': '10', 'recommendationType': 'BID'}], max_results=5)
        call = self.gateway.calls[1]
        self.assertEqual(call[3:5], ('POST', '/sp/campaign/recommendations'))
        self.assertEqual(call[5]['media_type'],
                         'application/vnd.spgetcampaignrecommendationsrequest.v2+json')
        self.assertEqual(call[5]['body']['maxResults'], 5)
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.fetch_campaign_recommendations('alice', 'NA', '123', [
                {'campaignId': '10', 'recommendationType': 'BID'}], max_results=6)
        self.assertEqual(self.gateway.calls, [])

    async def test_versioned_targets_recommendations(self):
        ops = self.make([{'recommendations': []}, {'recommendations': []}])
        await ops.keyword_recommendations('alice', 'NA', '123', {
            'recommendationType': 'KEYWORDS_FOR_ASINS', 'asins': ['B012345678']}, version='v5')
        call = self.gateway.calls[0]
        self.assertEqual(call[5]['media_type'], 'application/vnd.spkeywordsrecommendation.v5+json')
        await ops.bid_recommendations('alice', 'NA', '123', {
            'recommendationType': 'BIDS_FOR_NEW_AD_GROUP', 'asins': ['B012345678']}, version='v4')
        self.assertEqual(self.gateway.calls[1][5]['media_type'],
                         'application/vnd.spthemebasedbidrecommendation.v4+json')
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.keyword_recommendations('alice', 'NA', '123', {
                'recommendationType': 'WRONG', 'asins': []})
        with self.assertRaises(ValueError):
            await ops2.bid_recommendations('alice', 'NA', '123', {
                'recommendationType': 'BIDS_FOR_NEW_AD_GROUP'}, version='v6')
        self.assertEqual(self.gateway.calls, [])

    async def test_product_category_and_group_recommendations(self):
        ops = self.make([{'recommendations': []}, {'recommendations': []},
                         {'recommendations': []}, {'recommendations': []}])
        await ops.product_recommendations('alice', 'NA', '123', {
            'adAsins': ['B012345678'], 'count': 5}, response='themes')
        self.assertEqual(self.gateway.calls[0][5]['accept_type'],
                         'application/vnd.spproductrecommendationresponse.themes.v3+json')
        await ops.category_recommendations('alice', 'NA', '123', {
            'asins': ['B012345678'], 'includeAncestor': True}, locale='en_US')
        self.assertEqual(self.gateway.calls[1][5]['params'], {'locale': 'en_US'})
        await ops.target_promotion_group_recommendations('alice', 'NA', '123', {
            'campaignIdFilter': {'include': ['10']}, 'maxResults': 100})
        self.assertEqual(self.gateway.calls[2][5]['body']['maxResults'], 100)
        await ops.keyword_group_recommendations('alice', 'NA', '123', {
            'asins': ['B012345678'], 'countryCode': 'US'}, locale='en_US')
        self.assertEqual(self.gateway.calls[3][5]['request_headers'], {'locale': 'en_US'})
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.product_recommendations('alice', 'NA', '123', {
                'adAsins': ['SHORT']})
        with self.assertRaises(ValueError):
            await ops2.keyword_group_recommendations('alice', 'NA', '123', {
                'asins': ['x' * 33]})
        self.assertEqual(self.gateway.calls, [])

    async def test_brand_and_global_recommendations(self):
        ops = self.make([{'brands': []}, {'recommendations': []}, {'recommendations': []}])
        await ops.negative_brand_recommendations('alice', 'NA', '123')
        self.assertEqual(self.gateway.calls[0][3:5],
                         ('GET', '/sp/negativeTargets/brands/recommendations'))
        await ops.global_bid_recommendations('alice', 'NA', '123', {
            'recommendationType': 'BIDS_FOR_EXISTING_AD_GROUP'}, account_id='acc-1')
        self.assertEqual(self.gateway.calls[1][5]['request_headers'],
                         {'Amazon-Ads-AccountId': 'acc-1'})
        await ops.global_keyword_recommendations('alice', 'NA', '123', {
            'recommendationType': 'KEYWORDS_FOR_ADGROUP'}, account_id='acc-1')
        self.assertEqual(self.gateway.calls[2][3:5],
                         ('POST', '/sp/global/targets/keywords/recommendations/list'))
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.global_bid_recommendations('alice', 'NA', '123', {
                'recommendationType': 'BIDS_FOR_EXISTING_AD_GROUP'}, account_id='')
        self.assertEqual(self.gateway.calls, [])


class SpTargetingDiscoveryTests(SpCreateDeleteTests):
    """Suite batch 3 S23: SP targeting discovery + promotion groups.

    Adapter-only, mock gateway: no MCP tool is added, nothing contacts
    Amazon. Promotion-group creates default to v2 media because the
    promotion preflight workflow requires v2 for those writes.
    """

    async def test_category_discovery_reads(self):
        ops = self.make([{'categories': []}, {'refinements': []}, {'counts': []}, {'brands': []}])
        await ops.list_targetable_categories('alice', 'NA', '123', locale='en_US')
        self.assertEqual(self.gateway.calls[0][3:5], ('GET', '/sp/targets/categories'))
        self.assertEqual(self.gateway.calls[0][5]['params'], {'locale': 'en_US'})
        await ops.get_category_refinements('alice', 'NA', '123', 'cat-1')
        self.assertEqual(self.gateway.calls[1][3:5],
                         ('GET', '/sp/targets/category/cat-1/refinements'))
        await ops.get_targetable_asin_counts('alice', 'NA', '123', {'category': 'cat-1', 'isPrimeShipping': True})
        self.assertEqual(self.gateway.calls[2][3:5], ('POST', '/sp/targets/products/count'))
        self.assertEqual(self.gateway.calls[2][5]['body'], {'category': 'cat-1', 'isPrimeShipping': True})
        await ops.search_brands('alice', 'NA', '123', 'nike')
        self.assertEqual(self.gateway.calls[3][3:5], ('POST', '/sp/negativeTargets/brands/search'))
        self.assertEqual(self.gateway.calls[3][5]['body'], {'keyword': 'nike'})
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.get_category_refinements('alice', 'NA', '123', 'bad/id')
        with self.assertRaises(ValueError):
            await ops2.get_targetable_asin_counts('alice', 'NA', '123', {'isPrimeShipping': True})
        with self.assertRaises(ValueError):
            await ops2.get_targetable_asin_counts('alice', 'NA', '123', {'category': 'cat-1', 'isPrimeShipping': 'yes'})
        self.assertEqual(self.gateway.calls, [])

    async def test_rule_events_post_read(self):
        ops = self.make([{'events': [], 'groupedEvents': []}])
        result = await ops.list_rule_events('alice', 'NA', '123')
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/v1/events'))
        self.assertEqual(call[5]['body'], {})
        self.assertEqual(call[5]['media_type'], 'application/json')
        self.assertEqual(result['events'], [])

    async def test_promotion_group_v2_create_and_lists(self):
        ops = self.make([{'targetPromotionGroup': {}}, {'targetPromotionGroups': []},
                         {'success': [{'targetPromotionGroupId': '10'}], 'errors': []},
                         {'targets': []}])
        body = {'adGroupId': '10', 'existingCampaignDetails': [{'adGroupId': '11'}],
                'targetPromotionGroupName': 'promo-1'}
        await ops.create_target_promotion_group('alice', 'NA', '123', body)
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/targetPromotionGroups'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.sptargetpromotiongroup.v2+json')
        await ops.list_target_promotion_groups('alice', 'NA', '123',
                                               {'sourceAdGroupIdFilter': {'include': ['10']}, 'maxResults': 50})
        self.assertEqual(self.gateway.calls[1][3:5], ('POST', '/sp/targetPromotionGroups/list'))
        result = await ops.create_target_promotion_group_targets('alice', 'NA', '123',
                                                                 {'targetPromotionGroupId': '10',
                                                                  'targets': [{'keywordTarget': {'keyword': 'shoes', 'matchType': 'BROAD', 'bid': 1.0}}]})
        call = self.gateway.calls[2]
        self.assertEqual(call[3:5], ('POST', '/sp/targetPromotionGroups/targets'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.sptargetpromotiongrouptarget.v2+json')
        self.assertTrue(result['readback_required'])
        await ops.list_target_promotion_group_targets('alice', 'NA', '123',
                                                      {'targetPromotionGroupIdFilter': {'include': ['10']}})
        self.assertEqual(self.gateway.calls[3][3:5], ('POST', '/sp/targetPromotionGroups/targets/list'))
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.create_target_promotion_group('alice', 'NA', '123',
                                                     {'adGroupId': '10', 'existingCampaignDetails': [{'adGroupId': '10'}],
                                                      'targetPromotionGroupName': 'dup'})
        with self.assertRaises(ValueError):
            await ops2.create_target_promotion_group_targets('alice', 'NA', '123',
                                                             {'targetPromotionGroupId': '10',
                                                              'targets': [{'keywordTarget': {'keyword': 'shoes', 'matchType': 'BROAD', 'bid': 99}}]})
        with self.assertRaises(ValueError):
            await ops2.list_target_promotion_groups('alice', 'NA', '123',
                                                    {'destinationAdGroupIdFilter': {'include': ['10']}}, version='v1')
        self.assertEqual(self.gateway.calls, [])


class SpProfileBudgetTests(SpCreateDeleteTests):
    """Suite batch 3 S26: profile daily-budget update (PUT /v2/profiles).

    Adapter-only, mock gateway. The policy guard is the test: the body
    carries exactly the authorized profile, and the spend guard caps
    dailyBudget at the configured maximum.
    """

    async def test_update_profile_budget_sends_authorized_profile_only(self):
        ops = self.make([ [{'profileId': 123, 'code': 'SUCCESS', 'details': ''}] ])
        result = await ops.update_profile_budget('alice', 'NA', '123', 25.00)
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('PUT', '/v2/profiles'))
        self.assertEqual(call[5]['body'], [{'profileId': 123, 'dailyBudget': 25.0}])
        self.assertTrue(result['readback_required'])
        self.assertEqual(result['profiles'][0]['profileId'], 123)
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.update_profile_budget('alice', 'NA', '123', 101.00)
        with self.assertRaises(ValueError):
            await ops2.update_profile_budget('alice', 'NA', '123', 0)
        with self.assertRaises(Rejected):
            await ops2.update_profile_budget('alice', 'NA', '999', 25.00)
        self.assertEqual(self.gateway.calls, [])


class SpBudgetRecommendationsTests(SpCreateDeleteTests):
    """Suite S14: SP budget usage + budget recommendations (POST reads).

    Adapter-only, mock gateway. Recommendations are advice, never an
    applied budget change; a -1 initial dailyBudget is returned
    verbatim, never replaced with a guess.
    """

    async def test_budget_usage_and_recommendations(self):
        ops = self.make([{'success': [], 'error': []}, {'budgetRecommendationsSuccessResults': []},
                         {'recommendedBudgetRuleEvents': []}, {'dailyBudget': -1}])
        await ops.campaign_budget_usage('alice', 'NA', '123', ['10'])
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sp/campaigns/budget/usage'))
        self.assertEqual(self.gateway.calls[0][5]['media_type'], 'application/vnd.spcampaignbudgetusage.v1+json')
        await ops.campaign_budget_recommendations('alice', 'NA', '123', ['10', '11'])
        self.assertEqual(self.gateway.calls[1][3:5], ('POST', '/sp/campaigns/budgetRecommendations'))
        self.assertEqual(self.gateway.calls[1][5]['body'], {'campaignIds': ['10', '11']})
        await ops.budget_rule_recommendations('alice', 'NA', '123', '10')
        self.assertEqual(self.gateway.calls[2][3:5], ('POST', '/sp/campaigns/budgetRules/recommendations'))
        self.assertEqual(self.gateway.calls[2][5]['body'],
                         {'recommendationType': 'EVENTS_FOR_EXISTING_CAMPAIGN', 'campaignId': '10'})
        result = await ops.initial_budget_recommendation('alice', 'NA', '123',
                                                         {'adGroups': [{'asins': ['B012345678'], 'targetingExpressions': [{}]}],
                                                          'bidding': {'strategy': 'LEGACY_FOR_SALES'}, 'targetingType': 'auto'})
        self.assertEqual(self.gateway.calls[3][3:5], ('POST', '/sp/campaigns/initialBudgetRecommendation'))
        self.assertEqual(self.gateway.calls[3][5]['media_type'], 'application/vnd.spinitialbudgetrecommendation.v3.4+json')
        self.assertEqual(result['dailyBudget'], -1)
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.campaign_budget_usage('alice', 'NA', '123', [])
        with self.assertRaises(ValueError):
            await ops2.initial_budget_recommendation('alice', 'NA', '123',
                                                     {'adGroups': [{'asins': ['SHORT'], 'targetingExpressions': [{}]}],
                                                      'bidding': {}, 'targetingType': 'AUTO'})
        self.assertEqual(self.gateway.calls, [])


class SbReportingTests(AdsTests):
    """Suite B5: SB reporting kinds on the shared Reporting v3 adapter.

    Adapter-only, mock gateway. SB report configurations come from the
    local contract mapping (docs/mapping/ads_contract_review.json); the
    pinned Reporting spec leaves reportTypeId/columns as free strings,
    so the provider arbitrates the vocabulary at request time.
    """

    async def test_sb_report_kinds_use_brands_product_and_video_columns(self):
        identifier = '6ea6625b-a02b-43f8-973f-7445c22e66e3'
        ops = self.make([{'reportId': identifier}, {'reportId': identifier}, {'reportId': identifier}])
        await ops.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-07',
                                report_kind='sb_campaigns', today=date(2026, 10, 24))
        configuration = self.gateway.calls[0][5]['body']['configuration']
        self.assertEqual(configuration['adProduct'], 'SPONSORED_BRANDS')
        self.assertEqual(configuration['reportTypeId'], 'sbCampaigns')
        self.assertEqual(configuration['groupBy'], ['campaign'])
        self.assertIn('video5SecondViews', configuration['columns'])
        self.assertIn('videoUnmutes', configuration['columns'])
        await ops.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-07',
                                report_kind='sb_ad_groups', today=date(2026, 10, 24))
        configuration = self.gateway.calls[1][5]['body']['configuration']
        self.assertEqual(configuration['reportTypeId'], 'sbAdGroup')
        self.assertEqual(configuration['groupBy'], ['adGroup'])
        await ops.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-07',
                                report_kind='sb_ads', today=date(2026, 10, 24))
        configuration = self.gateway.calls[2][5]['body']['configuration']
        self.assertEqual(configuration['reportTypeId'], 'sbAds')
        self.assertEqual(configuration['groupBy'], ['ads'])
        ops2 = self.make()
        with self.assertRaises(ValueError):
            await ops2.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-07',
                                     report_kind='sbVideos', today=date(2026, 10, 24))
        self.assertEqual(self.gateway.calls, [])


class SdReportingTests(AdsTests):
    """Suite D14 remainder (modern path): SD Reporting v3 kinds.

    Adapter-only, mock gateway. Column sets verbatim from the local
    contract mapping; the SD sets carry complete/quartile/unmute video
    columns but no 5-second views — that absence is pinned, not filled.
    """

    async def test_sd_report_kinds_use_display_product(self):
        identifier = '6ea6625b-a02b-43f8-973f-7445c22e66e3'
        ops = self.make([{'reportId': identifier}, {'reportId': identifier}, {'reportId': identifier}])
        await ops.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-07',
                                report_kind='sd_campaigns', today=date(2026, 10, 24))
        configuration = self.gateway.calls[0][5]['body']['configuration']
        self.assertEqual(configuration['adProduct'], 'SPONSORED_DISPLAY')
        self.assertEqual(configuration['reportTypeId'], 'sdCampaigns')
        self.assertEqual(configuration['groupBy'], ['campaign'])
        self.assertIn('videoCompleteViews', configuration['columns'])
        self.assertNotIn('video5SecondViews', configuration['columns'])
        await ops.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-07',
                                report_kind='sd_ad_groups', today=date(2026, 10, 24))
        configuration = self.gateway.calls[1][5]['body']['configuration']
        self.assertEqual(configuration['reportTypeId'], 'sdAdGroup')
        self.assertEqual(configuration['groupBy'], ['adGroup'])
        await ops.create_report('alice', 'NA', '123', '2026-09-01', '2026-09-07',
                                report_kind='sd_targets', today=date(2026, 10, 24))
        configuration = self.gateway.calls[2][5]['body']['configuration']
        self.assertEqual(configuration['reportTypeId'], 'sdTargeting')
        self.assertEqual(configuration['groupBy'], ['targeting'])
        self.assertIn('targetingExpression', configuration['columns'])
