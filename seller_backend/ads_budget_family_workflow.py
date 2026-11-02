"""Conservative Ads budget-rule mutations with provider-proven paused parents."""
import time

from .ads_creative_workflow import entity_id
from .ads_negative_workflow import exact_rows
from .errors import Blocked, Rejected, Retryable


BUDGET_PREFLIGHT_KEYS = frozenset({
    'POST /sp/budgetRulesAssociation',
    'POST /sp/campaigns/{campaignId}/budgetRules',
    'POST /sb/campaigns/{campaignId}/budgetRules',
    'POST /sd/campaigns/{campaignId}/budgetRules',
})
BUDGET_PAUSE_ONLY_KEYS = frozenset({
    'PUT /sp/budgetRules', 'PUT /sb/budgetRules', 'PUT /sd/budgetRules',
})
BUDGET_WORKFLOW_KEYS = BUDGET_PREFLIGHT_KEYS | BUDGET_PAUSE_ONLY_KEYS


def _rule_id(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 128:
        raise ValueError('Bounded budget rule identifier required')
    if not value.isascii() or any(not (character.isalnum() or character in '-_') for character in value):
        raise ValueError('Invalid budget rule identifier')
    return value


def _rule_ids(values, maximum=25):
    if not isinstance(values, list) or not 1 <= len(values) <= maximum:
        raise ValueError(f'One to {maximum} budget rule identifiers required')
    result = [_rule_id(value) for value in values]
    if len(result) != len(set(result)):
        raise ValueError('Duplicate budget rule identifier')
    return result


def validate_budget_mutation(operation, body, path_parameters=None):
    """Return affected campaign IDs; an empty list means a pause-only update."""
    if operation in BUDGET_PAUSE_ONLY_KEYS:
        if not isinstance(body, dict) or set(body) != {'budgetRulesDetails'}:
            raise ValueError('Exact budget rule update envelope required')
        rows = body['budgetRulesDetails']
        if not isinstance(rows, list) or not 1 <= len(rows) <= 25:
            raise ValueError('One to twenty-five budget rule updates required')
        identifiers = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != {'ruleId', 'ruleState'}:
                raise ValueError('Budget updates may only pause selected rules')
            identifiers.append(_rule_id(row['ruleId']))
            if row['ruleState'] != 'PAUSED':
                raise ValueError('Budget rule updates may only set PAUSED')
        if len(identifiers) != len(set(identifiers)):
            raise ValueError('Duplicate budget rule identifier')
        return []

    if operation == 'POST /sp/budgetRulesAssociation':
        if not isinstance(body, dict) or set(body) != {'budgetRulesAssociations'}:
            raise ValueError('Exact budget association envelope required')
        rows = body['budgetRulesAssociations']
        if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
            raise ValueError('One to fifty budget associations required')
        campaigns = []
        pairs = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != {'budgetRuleId', 'campaignId'}:
                raise ValueError('Exact budget rule and campaign identifiers required')
            pair = (_rule_id(row['budgetRuleId']), entity_id(row['campaignId']))
            if pair in pairs:
                raise ValueError('Duplicate budget association')
            pairs.add(pair)
            campaigns.append(pair[1])
        return sorted(set(campaigns))

    if operation in BUDGET_PREFLIGHT_KEYS:
        if not isinstance(body, dict) or set(body) != {'budgetRuleIds'}:
            raise ValueError('Exact associated budget rule envelope required')
        _rule_ids(body['budgetRuleIds'])
        parameters = path_parameters or {}
        if set(parameters) != {'campaignId'}:
            raise ValueError('Exact campaign path identifier required')
        return [entity_id(parameters['campaignId'])]

    raise ValueError('Unsupported budget workflow')


async def verify_budget_parent_pause(families, subject, request):
    campaigns = validate_budget_mutation(
        request['operation'], request.get('body'), request.get('path_parameters'))
    if not campaigns:
        return None
    base = {'group': request['group'], 'region': request['region'],
            'profile_id': request['profile_id']}
    operation = request['operation']
    if operation.startswith('POST /sp/'):
        observed = await families.execute(subject, dict(
            base, operation='POST /sp/campaigns/list',
            body={'campaignIdFilter': {'include': campaigns}, 'maxResults': 100}))
        rows = exact_rows(observed, 'campaigns', 'campaignId', campaigns)
        if any(row.get('state') != 'PAUSED' for row in rows):
            raise Blocked('budget_association_requires_paused_campaign')
    elif operation.startswith('POST /sb/'):
        observed = await families.execute(subject, dict(
            base, operation='POST /sb/v4/campaigns/list',
            body={'campaignIdFilter': {'include': campaigns}, 'maxResults': 100}))
        rows = exact_rows(observed, 'campaigns', 'campaignId', campaigns)
        if any(row.get('state') != 'PAUSED' for row in rows):
            raise Blocked('budget_association_requires_paused_campaign')
    else:
        campaign = campaigns[0]
        observed = await families.execute(subject, dict(
            base, operation='GET /sd/campaigns/{campaignId}',
            path_parameters={'campaignId': int(campaign)}))
        if not isinstance(observed, dict) or entity_id(observed.get('campaignId')) != campaign:
            raise Rejected('budget_campaign_evidence_mismatch')
        if observed.get('state') != 'paused':
            raise Blocked('budget_association_requires_paused_campaign')
    observed_at = time.monotonic()

    def freshness_guard():
        if time.monotonic() - observed_at > 15:
            raise Retryable('budget_campaign_pause_evidence_expired', delay=1)

    return freshness_guard
