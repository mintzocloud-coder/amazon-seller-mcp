import unittest
from unittest.mock import AsyncMock, patch

from seller_backend.ads_optimization_workflow import (
    optimization_targets, verify_optimization_pause,
)
from seller_backend.ads_ops import AdsLimits
from seller_backend.errors import Blocked, Retryable


class OptimizationWorkflowTests(unittest.IsolatedAsyncioTestCase):
    def request(self, operation, body, path=None):
        return {'group': 'ads_api_sponsored_products', 'region': 'NA',
                'profile_id': '7', 'operation': operation, 'body': body,
                'path_parameters': path or {}}

    def test_exact_sp_association(self):
        product, ids = optimization_targets(
            'POST /sp/campaigns/{campaignId}/optimizationRules',
            {'optimizationRuleIds': ['rule-1']}, {'campaignId': '12'})
        self.assertEqual((product, ids), ('sp', ['12']))

    def test_sb_mapping_rejects_non_campaign(self):
        with self.assertRaises(ValueError):
            optimization_targets('POST /sb/rules/optimization/associate', {
                'optimizationRuleAssociations': [{
                    'entityId': '12', 'entityType': 'AD_GROUP',
                    'optimizationRuleId': 'rule-1'}]})

    async def test_sp_pause_is_provider_proven(self):
        families = AsyncMock()
        families.execute.return_value = {
            'campaigns': [{'campaignId': '12', 'state': 'PAUSED'}]}
        guard = await verify_optimization_pause(
            families, 'tenant', self.request(
                'POST /sp/campaigns/{campaignId}/optimizationRules',
                {'optimizationRuleIds': ['rule-1']}, {'campaignId': '12'}))
        guard()
        families.execute.assert_awaited_once()

    async def test_enabled_parent_is_blocked(self):
        families = AsyncMock()
        families.execute.return_value = {
            'campaigns': [{'campaignId': '12', 'state': 'ENABLED'}]}
        with self.assertRaises(Blocked):
            await verify_optimization_pause(
                families, 'tenant', self.request(
                    'POST /sp/campaigns/{campaignId}/optimizationRules',
                    {'optimizationRuleIds': ['rule-1']}, {'campaignId': '12'}))

    def rule_body(self, **overrides):
        body = {'campaignIds': ['12'], 'recurrence': 'DAILY',
                'ruleAction': 'ADOPT', 'ruleType': 'BID',
                'ruleCondition': [{'comparisonOperator': 'LESS_THAN',
                                   'metricName': 'ROAS', 'threshold': 2.5}],
                'ruleName': 'paused-only-test'}
        body.update(overrides)
        return body

    def test_sp_campaign_optimization_rule_conditions(self):
        product, ids = optimization_targets(
            'POST /sp/rules/campaignOptimization', self.rule_body())
        self.assertEqual((product, ids), ('sp', ['12']))
        product, ids = optimization_targets(
            'PUT /sp/rules/campaignOptimization',
            self.rule_body(campaignOptimizationId='rule-9'))
        self.assertEqual((product, ids), ('sp', ['12']))

    def test_sp_campaign_optimization_rule_conditions_rejected(self):
        limits = AdsLimits(max_daily_budget=100, max_bid=3)
        bad = [
            self.rule_body(ruleCondition=[{'comparisonOperator': 'LESS_THAN',
                                           'metricName': 'ACOS', 'threshold': 2.5}]),
            self.rule_body(ruleCondition=[{'comparisonOperator': 'BETWEEN',
                                           'metricName': 'ROAS', 'threshold': 2.5}]),
            self.rule_body(ruleCondition=[]),
            self.rule_body(ruleCondition=[
                {'comparisonOperator': 'LESS_THAN', 'metricName': 'ROAS',
                 'threshold': 2.5}] * 4),
            self.rule_body(ruleCondition=[{'comparisonOperator': 'LESS_THAN',
                                           'metricName': 'ROAS', 'threshold': 0}]),
            self.rule_body(ruleCondition=[{'comparisonOperator': 'LESS_THAN',
                                           'metricName': 'ROAS', 'threshold': 2.5,
                                           'extra': 1}]),
            self.rule_body(ruleCondition=[{'comparisonOperator': 'LESS_THAN',
                                           'metricName': 'AVERAGE_BID',
                                           'threshold': 99}]),
        ]
        for body in bad:
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    optimization_targets(
                        'POST /sp/rules/campaignOptimization', body, None, limits)

    async def test_evidence_expires(self):
        families = AsyncMock()
        families.execute.return_value = {
            'campaigns': [{'campaignId': '12', 'state': 'PAUSED'}]}
        with patch('seller_backend.ads_optimization_workflow.time.monotonic',
                   side_effect=[1, 17]):
            guard = await verify_optimization_pause(
                families, 'tenant', self.request(
                    'POST /sp/campaigns/{campaignId}/optimizationRules',
                    {'optimizationRuleIds': ['rule-1']}, {'campaignId': '12'}))
            with self.assertRaises(Retryable):
                guard()


if __name__ == '__main__':
    unittest.main()
