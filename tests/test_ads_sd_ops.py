"""Sponsored Display adapter tests; transport fixtures never contact Amazon."""
import json
import unittest
from types import SimpleNamespace

from seller_backend.ads_ops import AdsOps, AdsLimits
from seller_backend.ads_sd_ops import (SponsoredDisplayOps, SdReportDownloadContract,
                                       decode_sd_report, validate_sd_download_location)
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


class SdTests(unittest.IsolatedAsyncioTestCase):
    def make(self, responses=(), download_hosts=()):
        self.store = Store()
        self.gateway = Gateway(responses)
        mapping = {'123': {'company': 'company-a', 'region': 'NA', 'currency': 'USD'}}
        config = SimpleNamespace(ads_enabled=True, ads_id='ads-client', ads_secret='<redacted>')
        sp = AdsOps(self.store, self.gateway, config,
                    allowed_profiles=lambda subject, region: mapping,
                    limits=AdsLimits(max_daily_budget=100, max_bid=3),
                    download_hosts=download_hosts)
        return SponsoredDisplayOps(sp)

    async def test_auth_gate_blocks_unmapped_profile_before_send(self):
        sd = self.make()
        with self.assertRaises(Rejected):
            await sd.list_campaigns('alice', 'NA', '999')
        self.assertEqual(self.gateway.calls, [])

    async def test_get_list_uses_sd_path_json_media_and_comma_filters(self):
        sd = self.make([[{'campaignId': 10}]])
        result = await sd.list_campaigns('alice', 'NA', '123', campaign_ids=[10, 11],
                                         states=['enabled', 'paused'], count=50)
        self.assertEqual(result['campaigns'][0]['campaignId'], 10)
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('GET', '/sd/campaigns'))
        self.assertEqual(call[5]['media_type'], 'application/json')
        self.assertEqual(call[5]['params']['campaignIdFilter'], '10,11')
        self.assertEqual(call[5]['params']['stateFilter'], 'enabled, paused')
        self.assertEqual(call[5]['params']['count'], 50)
        self.assertFalse(call[4].startswith('/sp/'))
        self.assertFalse(call[4].startswith('/sb/'))

    async def test_get_single_and_extended_routing(self):
        sd = self.make([{'campaignId': 10}, {'campaignId': 10, 'extended': True}])
        await sd.get_campaign('alice', 'NA', '123', 10)
        self.assertEqual(self.gateway.calls[0][3:5], ('GET', '/sd/campaigns/10'))
        await sd.get_campaign_extended('alice', 'NA', '123', '10')
        self.assertEqual(self.gateway.calls[1][3:5], ('GET', '/sd/campaigns/extended/10'))

    async def test_bulk_create_uses_bare_array_and_http_code_outcomes(self):
        sd = self.make([[{'code': '200', 'campaignId': 10}, {'code': '400', 'description': 'bad'}]])
        result = await sd.create_campaigns('alice', 'NA', '123', [
            {'name': 'A', 'budget': 5, 'budgetType': 'daily', 'state': 'paused'},
            {'name': 'B', 'budget': 5, 'budgetType': 'daily', 'state': 'paused'}])
        self.assertEqual([row['status'] for row in result['results']], ['submitted', 'rejected'])
        self.assertEqual(self.gateway.calls[0][5]['body'][0]['name'], 'A')
        self.assertIsInstance(self.gateway.calls[0][5]['body'], list)

    async def test_sd_states_are_lowercase_and_dates_are_yyyymmdd(self):
        sd = self.make()
        with self.assertRaises(ValueError):
            await sd.create_campaigns('alice', 'NA', '123', [{'name': 'A', 'state': 'PAUSED'}])
        with self.assertRaises(ValueError):
            await sd.create_campaigns('alice', 'NA', '123', [{'name': 'A', 'startDate': '2026-10-31'}])
        with self.assertRaises(ValueError):
            await sd.create_ad_groups('alice', 'NA', '123', [{'name': 'G', 'state': 'paused'}])
        self.assertEqual(self.gateway.calls, [])

    async def test_update_requires_id_and_length_mismatch_fails_closed(self):
        sd = self.make()
        with self.assertRaises(ValueError):
            await sd.update_campaigns('alice', 'NA', '123', [{'name': 'NoId'}])
        sd2 = self.make([[{'code': '200', 'campaignId': 10}]])
        with self.assertRaises(UncertainWrite):
            await sd2.update_campaigns('alice', 'NA', '123', [
                {'campaignId': 10, 'state': 'paused'}, {'campaignId': 11, 'state': 'paused'}])
        self.assertEqual(len(self.gateway.calls), 1)

    async def test_location_create_state_and_delete_outcomes(self):
        sd = self.make()
        with self.assertRaises(ValueError):
            await sd.create_locations('alice', 'NA', '123', [
                {'adGroupId': 7, 'expression': [{'type': 'location', 'value': 'US'}], 'state': 'paused'}])
        sd2 = self.make([[{'code': 'SUCCESS', 'locationExpressionId': 9},
                          {'code': '400', 'locationExpressionId': 10}]])
        result = await sd2.delete_locations('alice', 'NA', '123', [9, 10])
        self.assertEqual([row['status'] for row in result['results']], ['submitted', 'rejected'])
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sd/locations/delete'))

    async def test_budget_rule_page_size_required_and_optimization_associate_single(self):
        sd = self.make()
        with self.assertRaises(ValueError):
            await sd.list_budget_rules('alice', 'NA', '123', 0)
        with self.assertRaises(ValueError):
            await sd.associate_optimization_rules('alice', 'NA', '123', 7, ['r1', 'r2'])
        sd2 = self.make([[{'code': '200', 'ruleId': 'r1'}]])
        await sd2.associate_optimization_rules('alice', 'NA', '123', 7, ['r1'])
        self.assertEqual(self.gateway.calls[0][3:5], ('POST', '/sd/adGroups/7/optimizationRules'))
        self.assertEqual(self.gateway.calls[0][5]['body'], {'optimizationRuleIds': ['r1']})

    async def test_report_status_strips_urls_and_download_is_contract_only(self):
        sd = self.make([{'reportId': 'abc', 'status': 'COMPLETED', 'downloadUrl': 'https://example.invalid/x'}])
        result = await sd.report_status('alice', 'NA', '123', 'abc')
        self.assertEqual(result, {'reportId': 'abc', 'status': 'COMPLETED'})
        self.assertEqual(self.gateway.calls[0][3:5], ('GET', '/v2/reports/abc'))
        # Download exists only as a worker-only contract, never as a download
        # method returning bytes or a URL to a caller.
        self.assertTrue(hasattr(sd, 'report_download_contract'))
        self.assertFalse(hasattr(sd, 'report_download'))
        self.assertFalse(hasattr(sd, 'download_report'))

    async def test_recommendation_and_forecast_media(self):
        sd = self.make([{'recommendations': {}}, {'campaigns': []}])
        await sd.targets_recommendations('alice', 'NA', '123',
                                         {'tactic': 'T00020', 'products': [{'asin': 'B01'}], 'typeFilter': ['PRODUCT']})
        self.assertEqual(self.gateway.calls[0][5]['media_type'],
                         'application/vnd.sdtargetingrecommendations.v3.5+json')
        await sd.forecasts('alice', 'NA', '123', {'campaign': {'startDate': '20260101'}})
        self.assertEqual(self.gateway.calls[1][5]['media_type'], 'application/vnd.sdforecasts.v3.1+json')

    async def test_audience_expression_passes_through_targets_unchanged(self):
        """Suite batch 3 D15: no SD audiences-taxonomy endpoint exists.

        The pinned SD model has no /sd/audiences path; audience targeting
        is an expression vocabulary inside SD targets (tactic T00030:
        views/purchases/audience(audienceSameAs=...)). The adapter passes
        such expressions through unchanged — provider-validated — and
        targets_recommendations (v3.5) is the wired audience-
        recommendation surface. Nothing here invents a taxonomy path.
        """
        sd = self.make([[{'code': '200', 'targetId': 10}]])
        expression = [{'type': 'audience', 'value': [{'type': 'audienceSameAs', 'value': ['12345']}]}]
        result = await sd.create_targets('alice', 'NA', '123',
                                         [{'adGroupId': 10, 'expressionType': 'MANUAL',
                                           'expression': expression, 'state': 'paused', 'bid': 1.0}])
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sd/targets'))
        self.assertEqual(call[5]['body'][0]['expression'], expression)
        self.assertEqual(result['results'][0]['status'], 'submitted')
        self.assertEqual(result['results'][0]['entity_id'], 10)

    async def test_sp_routes_unchanged(self):
        sd = self.make([{'campaigns': [{'campaignId': '10'}], 'nextToken': None}])
        await sd._sp.list_campaigns('alice', 'NA', '123', campaign_ids=['10'])
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('POST', '/sp/campaigns/list'))
        self.assertEqual(call[5]['media_type'], 'application/vnd.spCampaign.v3+json')


class SdDownloadContractTests(SdTests):
    S3_HOST = 'amazon-advertising-reports-us-east-1.s3.amazonaws.com'
    S3_URL = 'https://amazon-advertising-reports-us-east-1.s3.amazonaws.com/reports/abc.json.gz?X-Amz-Signature=abc'

    async def test_contract_captures_307_location_without_exposing_it(self):
        sd = self.make([{'status_code': 307, 'location': self.S3_URL}],
                       download_hosts=[self.S3_HOST])
        contract = await sd.report_download_contract('alice', 'NA', '123', 'abc')
        self.assertIsInstance(contract, SdReportDownloadContract)
        self.assertEqual(contract.location, self.S3_URL)
        self.assertEqual((contract.expires_at - contract.issued_at).total_seconds(), 30)
        self.assertFalse(contract.follow_redirects)
        self.assertFalse(contract.send_authorization)
        self.assertTrue(contract.is_fresh())
        # The bearer location never appears in the contract repr.
        self.assertNotIn('s3.amazonaws.com', repr(contract))
        call = self.gateway.calls[0]
        self.assertEqual(call[3:5], ('GET', '/v2/reports/abc/download'))
        self.assertTrue(call[5]['capture_redirect'])

    async def test_contract_rejects_non_307_and_bad_locations(self):
        cases = [
            ({'status_code': 200, 'location': self.S3_URL}, [self.S3_HOST]),
            ({'status_code': 307}, [self.S3_HOST]),
            ({'status_code': 307, 'location': 'https://example.invalid/x'}, [self.S3_HOST]),
            ({'status_code': 307, 'location': self.S3_URL}, []),
            ({'status_code': 307, 'location': 'https://d111111abcdef8.cloudfront.net/x'},
             ['d111111abcdef8.cloudfront.net']),
            ({'status_code': 307, 'location': self.S3_URL.replace('https', 'http')}, [self.S3_HOST]),
            ({'status_code': 307, 'location': self.S3_URL + '#frag'}, [self.S3_HOST]),
            ({'status_code': 307, 'location': self.S3_URL.replace('s3.amazonaws.com',
                                                                  'user@s3.amazonaws.com')},
             [self.S3_HOST]),
        ]
        for response, hosts in cases:
            sd = self.make([response], download_hosts=hosts)
            with self.assertRaises(Rejected):
                await sd.report_download_contract('alice', 'NA', '123', 'abc')

    async def test_location_validator_rejects_malformed_values(self):
        hosts = frozenset([self.S3_HOST])
        for bad in ['', 'https://' + self.S3_HOST + '/a b', 'https://' + self.S3_HOST + '/a\\b',
                    'https://' + self.S3_HOST + ':443/x', 'https://' + self.S3_HOST,
                    'x' * 16385]:
            with self.assertRaises(Rejected):
                validate_sd_download_location(bad, hosts)
        self.assertEqual(validate_sd_download_location(self.S3_URL, hosts), self.S3_URL)


class SdDecodeTests(unittest.TestCase):
    """Suite D14 remainder: SD v2 report decoding (gateway fetch input).

    The pinned SD model states no v2 file encoding, so both sponsored-
    ads encodings are accepted under the same caps; anything else fails
    closed. Pure function tests — no gateway, no Amazon.
    """

    def test_gzip_and_plain_json_decode(self):
        import gzip as gzip_module
        rows = [{'campaignId': '10', 'impressions': 5}]
        gzipped = gzip_module.compress(json.dumps(rows).encode())
        self.assertEqual(decode_sd_report(gzipped), rows)
        self.assertEqual(decode_sd_report(json.dumps(rows).encode()), rows)

    def test_decode_rejects_non_rows_and_nonfinite(self):
        with self.assertRaises(ValueError):
            decode_sd_report(json.dumps({'not': 'a list'}).encode())
        with self.assertRaises(ValueError):
            decode_sd_report(b'[NaN]')
        with self.assertRaises(ValueError):
            decode_sd_report(b'not json at all')
        with self.assertRaises(ValueError):
            decode_sd_report(b'', max_bytes=10)
