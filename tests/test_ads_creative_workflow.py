"""Authored preflight boundary tests. No live provider calls."""
import unittest
from unittest.mock import patch

from seller_backend.ads_creative_workflow import creative_targets, verify_creative_pause
from seller_backend.errors import Blocked, Rejected, Retryable


class Reader:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    async def execute(self, subject, request):
        self.calls.append((subject, request))
        return next(self.responses)


class CreativePauseTests(unittest.IsolatedAsyncioTestCase):
    def sb(self):
        return {'group': 'ads_api_sponsored_brands', 'region': 'NA', 'profile_id': '11',
                'operation': 'POST /sb/ads/creatives/video',
                'body': {'adId': '12', 'creative': {'video': 'asset'}}}

    async def test_paused_ad_is_read_under_original_profile(self):
        reader = Reader([{'ads': [{'adId': '12', 'state': 'PAUSED'}]}])
        guard = await verify_creative_pause(reader, 'alice', self.sb())
        guard()
        who, request = reader.calls[0]
        self.assertEqual(who, 'alice')
        self.assertEqual(request['profile_id'], '11')
        self.assertEqual(request['region'], 'NA')
        self.assertEqual(request['body']['adIdFilter'], {'include': ['12']})

    async def test_enabled_missing_duplicate_or_wrong_ad_blocks(self):
        for response in [{'ads': []}, {'ads': [{'adId': '12', 'state': 'ENABLED'}]},
                         {'ads': [{'adId': '99', 'state': 'PAUSED'}]},
                         {'ads': [{'adId': '12', 'state': 'PAUSED'}], 'nextToken': 'more'},
                         {'ads': [{'adId': '12', 'state': 'PAUSED'}] * 2}]:
            with self.subTest(response=response), self.assertRaises((Blocked, Rejected)):
                await verify_creative_pause(Reader([response]), 'alice', self.sb())

    async def test_evidence_expiry_prevents_send(self):
        with patch('seller_backend.ads_creative_workflow.time.monotonic', return_value=100):
            guard = await verify_creative_pause(Reader([{'ads': [{'adId': '12', 'state': 'PAUSED'}]}]), 'alice', self.sb())
        with patch('seller_backend.ads_creative_workflow.time.monotonic', return_value=116):
            with self.assertRaises(Retryable):guard()

    async def test_sd_update_proves_creative_parent_then_paused_group(self):
        request = {'group': 'ads_api_sponsored_display', 'region': 'EU', 'profile_id': '22',
                   'operation': 'PUT /sd/creatives', 'body': [{'creativeId': 31, 'properties': {}}]}
        reader = Reader([[{'creativeId': 31, 'adGroupId': 41}], {'adGroupId': 41, 'state': 'paused'}])
        guard = await verify_creative_pause(reader, 'alice', request)
        guard()
        self.assertEqual(reader.calls[1][1]['path_parameters'], {'adGroupId': 41})
        self.assertTrue(all(call[1]['profile_id'] == '22' and call[1]['region'] == 'EU' for call in reader.calls))

    async def test_sd_wrong_parent_or_active_parent_blocks(self):
        request = {'group': 'ads_api_sponsored_display', 'region': 'NA', 'profile_id': '22',
                   'operation': 'POST /sd/creatives', 'body': [{'adGroupId': 41, 'properties': {}}]}
        for response in [{'adGroupId': 99, 'state': 'paused'}, {'adGroupId': 41, 'state': 'enabled'}]:
            with self.subTest(response=response), self.assertRaises((Blocked, Rejected)):
                await verify_creative_pause(Reader([response]), 'alice', request)

    def test_caller_cannot_supply_pause_evidence_or_parent_rebinding(self):
        with self.assertRaises(ValueError):
            creative_targets('POST /sb/ads/creatives/video', dict(self.sb()['body'], state='PAUSED'))
        with self.assertRaises(ValueError):
            creative_targets('PUT /sd/creatives', [{'creativeId': 31, 'adGroupId': 99, 'properties': {}}])
