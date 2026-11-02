import asyncio

import pytest

from seller_backend.ads_budget_family_workflow import (
    validate_budget_mutation, verify_budget_parent_pause,
)
from seller_backend.errors import Blocked


def test_pause_only_budget_update():
    assert validate_budget_mutation('PUT /sp/budgetRules', {
        'budgetRulesDetails': [{'ruleId': '12', 'ruleState': 'PAUSED'}]
    }) == []
    with pytest.raises(ValueError, match='only set PAUSED'):
        validate_budget_mutation('PUT /sp/budgetRules', {
            'budgetRulesDetails': [{'ruleId': '12', 'ruleState': 'ACTIVE'}]
        })


def test_exact_bulk_association_and_path_association():
    assert validate_budget_mutation('POST /sp/budgetRulesAssociation', {
        'budgetRulesAssociations': [
            {'budgetRuleId': '7', 'campaignId': '3'},
            {'budgetRuleId': '8', 'campaignId': '3'},
        ]
    }) == ['3']
    assert validate_budget_mutation(
        'POST /sb/campaigns/{campaignId}/budgetRules',
        {'budgetRuleIds': ['7']}, {'campaignId': 3}) == ['3']


class Families:
    def __init__(self, state='PAUSED'):
        self.state = state
        self.requests = []

    async def execute(self, subject, request):
        self.requests.append((subject, request))
        return {'campaigns': [{'campaignId': '3', 'state': self.state}]}


def test_provider_pause_evidence_is_required():
    request = {
        'group': 'ads_api_sponsored_products', 'region': 'NA', 'profile_id': 'p',
        'operation': 'POST /sp/budgetRulesAssociation',
        'body': {'budgetRulesAssociations': [{'budgetRuleId': '7', 'campaignId': '3'}]},
    }
    families = Families()
    guard = asyncio.run(verify_budget_parent_pause(families, 'subject', request))
    assert callable(guard)
    guard()
    assert families.requests[0][1]['operation'] == 'POST /sp/campaigns/list'
    with pytest.raises(Blocked, match='paused_campaign'):
        asyncio.run(verify_budget_parent_pause(Families('ENABLED'), 'subject', request))
