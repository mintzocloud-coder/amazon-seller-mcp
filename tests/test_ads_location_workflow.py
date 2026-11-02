"""Authored safety-boundary tests; no live provider calls."""
import unittest
from unittest.mock import patch

from seller_backend.ads_location_workflow import location_targets, verify_location_safety
from seller_backend.errors import Blocked, Rejected, Retryable


class Reader:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    async def execute(self, subject, request):
        self.calls.append((subject, request))
        return next(self.responses)


class LocationSafetyTests(unittest.IsolatedAsyncioTestCase):
    def request(self, operation, body=None):
        return {'group': 'ads_api_sponsored_display', 'region': 'NA', 'profile_id': '22',
                'operation': operation, 'body': body}

    async def test_create_requires_provider_proven_paused_groups(self):
        body = [{'adGroupId': 41, 'expression': [{'type': 'location', 'value': 'geo'}],
                 'state': 'enabled'}]
        reader = Reader([{'adGroupId': 41, 'state': 'paused'}])
        guard = await verify_location_safety(reader, 'alice', self.request('POST /sd/locations', body))
        guard()
        self.assertEqual(reader.calls[0][1]['path_parameters'], {'adGroupId': 41})
        self.assertEqual(reader.calls[0][1]['profile_id'], '22')

    async def test_create_rejects_active_or_mismatched_parent(self):
        body = [{'adGroupId': 41, 'expression': [{'type': 'location', 'value': 'geo'}],
                 'state': 'enabled'}]
        for response in ({'adGroupId': 41, 'state': 'enabled'},
                         {'adGroupId': 99, 'state': 'paused'}):
            with self.subTest(response=response), self.assertRaises((Blocked, Rejected)):
                await verify_location_safety(Reader([response]), 'alice',
                                             self.request('POST /sd/locations', body))

    async def test_delete_resolves_each_location_to_paused_parent(self):
        body = {'locationExpressionIdFilter': {'include': [7, 8]}}
        reader = Reader([[{'locationExpressionId': 7, 'adGroupId': 41},
                          {'locationExpressionId': 8, 'adGroupId': 41}],
                         {'adGroupId': 41, 'state': 'paused'}])
        guard = await verify_location_safety(reader, 'alice',
            self.request('POST /sd/locations/delete', body))
        guard()
        self.assertEqual(reader.calls[0][1]['query']['count'], 1000)
        self.assertEqual(len(reader.calls), 2)

    async def test_delete_fails_closed_when_location_is_missing(self):
        body = {'locationExpressionIdFilter': {'include': [7, 8]}}
        with self.assertRaises(Rejected):
            await verify_location_safety(Reader([[{'locationExpressionId': 7, 'adGroupId': 41}]]),
                'alice', self.request('POST /sd/locations/delete', body))

    async def test_deny_list_delete_requires_no_enabled_campaign(self):
        request = self.request('DELETE /sd/brandSafety/deny')
        guard = await verify_location_safety(Reader([[]]), 'alice', request)
        guard()
        with self.assertRaises(Blocked):
            await verify_location_safety(Reader([[{'campaignId': 1, 'state': 'enabled'}]]),
                                         'alice', request)

    async def test_evidence_expiry_prevents_send(self):
        request = self.request('DELETE /sd/brandSafety/deny')
        with patch('seller_backend.ads_location_workflow.time.monotonic', return_value=100):
            guard = await verify_location_safety(Reader([[]]), 'alice', request)
        with patch('seller_backend.ads_location_workflow.time.monotonic', return_value=116):
            with self.assertRaises(Retryable):
                guard()

    def test_exact_bounded_payloads_only(self):
        with self.assertRaises(ValueError):
            location_targets('POST /sd/locations', [{'adGroupId': 1, 'expression': [],
                                                      'state': 'enabled'}])
        with self.assertRaises(ValueError):
            location_targets('POST /sd/locations/delete',
                             {'locationExpressionIdFilter': {'exclude': [1]}})
        with self.assertRaises(ValueError):
            location_targets('DELETE /sd/brandSafety/deny', {})
