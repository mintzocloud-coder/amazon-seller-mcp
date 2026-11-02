"""Offline security regressions for explicit Ads policies and spend boundaries."""
import json
from pathlib import Path
import unittest

from seller_backend.ads_ops import AdsLimits
from seller_backend.family_policies_ads import POLICIES, validate_ads_mutation


class AdsFamilyPoliciesTests(unittest.TestCase):
    def test_exact_planned_coverage(self):
        plan = json.loads((Path(__file__).resolve().parents[1] /
                           'docs/mapping/IMPLEMENTATION_PLAN.json').read_text())
        expected = {(g['name'], key) for g in plan['groups']
                    if g['name'].startswith('ads_api_') for key in g['operation_keys']}
        self.assertEqual(expected, set(POLICIES))
        self.assertEqual(208, len(POLICIES))

    def test_post_reads_and_deceptive_mutations(self):
        for group, key in [
            ('sponsored_products', 'POST /sp/campaign/recommendations'),
            ('sponsored_products', 'POST /sp/rules/campaignOptimization/state'),
            ('sponsored_products', 'POST /sp/v1/events'),
            ('sponsored_brands', 'POST /sb/v4/legacyCampaigns/migrationJob/status'),
            ('sponsored_display', 'POST /sd/creatives/preview'),
        ]:
            self.assertTrue(POLICIES['ads_api_' + group, key]['read_only'])
        for group, key in [
            ('sponsored_brands', 'POST /sb/rules/optimization'),
            ('sponsored_products', 'POST /sp/targetPromotionGroups/targets'),
            ('sponsored_brands', 'POST /sb/v4/legacyCampaigns/migrationJob'),
            ('profiles', 'PUT /v2/profiles'),
        ]:
            self.assertFalse(POLICIES['ads_api_' + group, key]['read_only'])
            self.assertTrue(POLICIES['ads_api_' + group, key]['spend_mutation'])

    def guard(self, key, body, group='sponsored_products', profile_id=None):
        policy = POLICIES['ads_api_' + group, key]
        return validate_ads_mutation({'operation_key': key}, policy, body,
                                     AdsLimits(max_daily_budget=100, max_bid=3),
                                     profile_id=profile_id)

    def test_capped_updates_and_paused_creation(self):
        self.guard('PUT /sp/campaigns', {'campaigns': [
            {'campaignId': '1', 'budget': {'budgetType': 'DAILY', 'budget': 100}}]})
        self.guard('PUT /sp/keywords', {'keywords': [{'keywordId': '1', 'bid': 3}]})
        self.guard('POST /sp/campaigns', {'campaigns': [
            {'state': 'PAUSED', 'budget': {'budgetType': 'DAILY', 'budget': 50}}]})
        self.guard('POST /sp/productAds', {'productAds': [{'state': 'PAUSED'}]})
        self.guard('POST /sp/campaigns/delete', {'campaignIdFilter': {'include': ['1']}})

    def test_enabled_and_complex_mutations_are_blocked(self):
        cases = [
            ('POST /sp/campaigns', {'campaigns': [{'state': 'ENABLED', 'budget': {'budgetType': 'DAILY', 'budget': 1}}]}),
            ('PUT /sp/campaigns', {'campaigns': [{'campaignId': '1', 'state': 'ENABLED'}]}),
            ('PUT /sp/campaigns', {'campaigns': [{'campaignId': '1', 'dynamicBidding': {'strategy': 'AUTO_FOR_SALES'}}]}),
            ('POST /sp/budgetRules', {'budgetRules': []}),
        ]
        for key, body in cases:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.guard(key, body)

    def test_exact_negative_delete_is_accepted_for_provider_pause_preflight(self):
        self.guard('POST /sp/negativeTargets/delete', {
            'negativeTargetIdFilter': {'include': ['1']}})

    def test_negative_constraint_can_only_be_strengthened(self):
        self.guard('PUT /sp/negativeKeywords', {'negativeKeywords': [{'keywordId': '1', 'state': 'ENABLED'}]})
        with self.assertRaises(ValueError):
            self.guard('PUT /sp/negativeKeywords', {'negativeKeywords': [{'keywordId': '1', 'state': 'PAUSED'}]})
        with self.assertRaises(ValueError):
            self.guard('PUT /sp/negativeTargets', {'negativeTargetingClauses': [
                {'targetId': '1', 'state': 'ENABLED', 'expression': []}]})

    def test_standalone_rule_creation_cannot_associate_campaigns(self):
        rule = {'name': 'test-rule', 'budgetIncreaseBy': {'type': 'PERCENT', 'value': 10}, 'ruleType': 'SCHEDULE'}
        self.guard('POST /sp/budgetRules', {'budgetRulesDetails': [rule]})
        with self.assertRaises(ValueError):
            self.guard('POST /sp/budgetRules', {'budgetRulesDetails': [dict(rule, campaignId='1')]})

    def test_money_cap_boolean_nonfinite_inheritance_and_precision(self):
        for value in [True, float('inf'), float('nan'), 3.01, 0, -1, None, 1.001]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.guard('PUT /sp/keywords', {'keywords': [{'keywordId': '1', 'bid': value}]})
        with self.assertRaises(ValueError):
            self.guard('PUT /sp/campaigns', {'campaigns': [
                {'campaignId': '1', 'budget': {'budgetType': 'DAILY', 'budget': 101}}]})

    def test_profile_bulk_cannot_cross_authorized_profile(self):
        self.guard('PUT /v2/profiles', [{'profileId': 123, 'dailyBudget': 50}], 'profiles', 123)
        for body, profile in [([{'profileId': 123, 'dailyBudget': 50}], None),
                              ([{'profileId': 124, 'dailyBudget': 50}], 123),
                              ([{'profileId': 123, 'dailyBudget': 101}], 123)]:
            with self.assertRaises(ValueError):
                self.guard('PUT /v2/profiles', body, 'profiles', profile)

    def test_sb_budget_type_cannot_be_assumed_daily(self):
        with self.assertRaises(ValueError):
            self.guard('PUT /sb/v4/campaigns', {'campaigns': [
                {'campaignId': '1', 'budget': 10}]}, 'sponsored_brands')
        self.guard('PUT /sb/v4/campaigns', {'campaigns': [
            {'campaignId': '1', 'budget': 10, 'state': 'PAUSED'}]}, 'sponsored_brands')

    def test_batch_and_envelope_guards(self):
        with self.assertRaises(ValueError):
            self.guard('PUT /sp/keywords', {'keywords': [{'keywordId': '1', 'bid': 1}] * 101})
        with self.assertRaises(ValueError):
            self.guard('PUT /sp/keywords', {'keywords': [{'keywordId': '1', 'bid': 1}], 'extra': []})

    def test_only_profile_listing_is_discovery(self):
        discovery = {key for key, policy in POLICIES.items() if policy['authority'] == 'ads_discovery'}
        self.assertEqual({('ads_api_profiles', 'GET /v2/profiles')}, discovery)
        for policy in POLICIES.values():
            self.assertEqual('redacted', policy['response_mode'])
            self.assertEqual((0.1, 1), (policy['rate'], policy['burst']))
            self.assertIn('local_conservative_ceiling', policy['quota_source'])


if __name__ == '__main__':
    unittest.main()
