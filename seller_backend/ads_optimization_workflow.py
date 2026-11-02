"""Provider-backed pause fence for optimization-rule exposure changes.

Rule association and campaign-bound rule changes are safe only while every
affected campaign/ad group is provider-proven paused.  Caller-supplied state is
never accepted as evidence.

Campaign-optimization rule conditions are additionally bounded here, because
the pinned contract accepts any finite threshold: at most three conditions,
exact fields, contract enums only, a positive finite threshold, and an
AVERAGE_BID threshold capped by the Ads bid ceiling when limits are supplied.
A rule created on a paused campaign stays inert until that campaign is
enabled, and enabling through this backend is itself blocked, so the pause
proof below is the effective-exposure gate for these rules.
"""
import math
import time

from .ads_creative_workflow import entity_id
from .errors import Blocked, Rejected, Retryable


OPTIMIZATION_PREFLIGHT_KEYS = frozenset({
    'POST /sp/campaigns/{campaignId}/optimizationRules',
    'POST /sp/rules/campaignOptimization',
    'PUT /sp/rules/campaignOptimization',
    'DELETE /sp/rules/campaignOptimization/{campaignOptimizationId}',
    'POST /sb/rules/optimization',
    'POST /sb/rules/optimization/associate',
    'POST /sb/rules/optimization/disassociate',
    'POST /sd/adGroups/{adGroupId}/optimizationRules',
    'POST /sd/adGroups/{adGroupId}/optimizationRules/disassociate',
})


def _ids(values, maximum=20):
    if not isinstance(values, list) or not 1 <= len(values) <= maximum:
        raise ValueError('One or more bounded campaign identifiers required')
    result = [entity_id(value) for value in values]
    if len(result) != len(set(result)):
        raise ValueError('Duplicate campaign identifier')
    return result


def optimization_targets(operation, body, path_parameters=None, limits=None):
    """Return ``(product, parent IDs)`` after exact mutation-shape checks."""
    if operation not in OPTIMIZATION_PREFLIGHT_KEYS:
        raise ValueError('Unsupported optimization-rule workflow')
    path_parameters = path_parameters or {}
    if operation == 'POST /sp/campaigns/{campaignId}/optimizationRules':
        if (not isinstance(body, dict) or set(body) != {'optimizationRuleIds'}
                or not isinstance(body['optimizationRuleIds'], list)
                or not 1 <= len(body['optimizationRuleIds']) <= 25
                or any(not isinstance(value, str) or not value or len(value) > 100
                       for value in body['optimizationRuleIds'])):
            raise ValueError('Exact bounded optimization-rule association required')
        return 'sp', [entity_id(path_parameters.get('campaignId'))]
    if operation in {'POST /sp/rules/campaignOptimization',
                     'PUT /sp/rules/campaignOptimization'}:
        required = {'campaignIds', 'recurrence', 'ruleAction', 'ruleType'}
        allowed = required | {'ruleCondition', 'ruleName'}
        if operation.startswith('PUT '):
            required = required | {'campaignOptimizationId'}
            allowed = allowed | {'campaignOptimizationId'}
        if not isinstance(body, dict) or not required <= set(body) or set(body) - allowed:
            raise ValueError('Exact campaign optimization-rule fields required')
        if body['ruleAction'] != 'ADOPT' or body['ruleType'] != 'BID':
            raise ValueError('Only explicit BID adoption rules are supported')
        conditions = body.get('ruleCondition')
        if conditions is not None:
            if not isinstance(conditions, list) or not 1 <= len(conditions) <= 3:
                raise ValueError('One to three rule conditions required')
            for condition in conditions:
                if (not isinstance(condition, dict)
                        or set(condition) != {'comparisonOperator', 'metricName', 'threshold'}):
                    raise ValueError('Exact rule condition fields required')
                if condition['comparisonOperator'] not in {
                        'EQUAL_TO', 'GREATER_THAN', 'GREATER_THAN_OR_EQUAL_TO',
                        'LESS_THAN', 'LESS_THAN_OR_EQUAL_TO'}:
                    raise ValueError('Unsupported rule comparison operator')
                if condition['metricName'] not in {'ROAS', 'AVERAGE_BID'}:
                    raise ValueError('Unsupported rule condition metric')
                threshold = condition['threshold']
                if (isinstance(threshold, bool) or not isinstance(threshold, (int, float))
                        or not math.isfinite(threshold) or threshold <= 0):
                    raise ValueError('Rule threshold must be a positive finite number')
                if condition['metricName'] == 'AVERAGE_BID' and limits is not None:
                    from .ads_ops import _money
                    _money(threshold, limits.max_bid)
        return 'sp', _ids(body['campaignIds'])
    if operation == 'DELETE /sp/rules/campaignOptimization/{campaignOptimizationId}':
        identifier = path_parameters.get('campaignOptimizationId')
        if not isinstance(identifier, str) or not identifier or len(identifier) > 100:
            raise ValueError('Campaign optimization-rule identifier required')
        if body is not None:
            raise ValueError('Campaign optimization-rule deletion accepts no body')
        return 'sp-delete', [identifier]
    if operation == 'POST /sb/rules/optimization':
        if not isinstance(body, dict) or set(body) != {'optimizationRules'}:
            raise ValueError('Exact Sponsored Brands optimization-rule envelope required')
        rows = body['optimizationRules']
        if not isinstance(rows, list) or not 1 <= len(rows) <= 10:
            raise ValueError('One to ten Sponsored Brands optimization rules required')
        campaigns = []
        for row in rows:
            if (not isinstance(row, dict) or set(row) != {'conditions', 'entityId', 'entityType'}
                    or row['entityType'] != 'CAMPAIGN'):
                raise ValueError('Optimization rules must target selected campaigns only')
            campaigns.append(row['entityId'])
        return 'sb', _ids(campaigns, 10)
    if operation.startswith('POST /sb/rules/optimization/'):
        field = ('optimizationRuleAssociations' if operation.endswith('/associate')
                 else 'optimizationRuleDisassociations')
        if not isinstance(body, dict) or set(body) != {field}:
            raise ValueError('Exact Sponsored Brands rule mapping envelope required')
        rows = body[field]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 10:
            raise ValueError('One to ten Sponsored Brands rule mappings required')
        campaigns = []
        for row in rows:
            if (not isinstance(row, dict)
                    or set(row) != {'entityId', 'entityType', 'optimizationRuleId'}
                    or row['entityType'] != 'CAMPAIGN'):
                raise ValueError('Optimization rules may map selected campaigns only')
            campaigns.append(row['entityId'])
        return 'sb', _ids(campaigns, 10)
    if (not isinstance(body, dict) or set(body) != {'optimizationRuleIds'}
            or not isinstance(body['optimizationRuleIds'], list)
            or len(body['optimizationRuleIds']) != 1
            or not isinstance(body['optimizationRuleIds'][0], str)
            or not body['optimizationRuleIds'][0]):
        raise ValueError('Exactly one Sponsored Display optimization rule required')
    return 'sd', [entity_id(path_parameters.get('adGroupId'))]


def _exact_campaigns(response, ids):
    rows = response.get('campaigns') if isinstance(response, dict) else None
    if not isinstance(rows, list) or len(rows) != len(ids) or response.get('nextToken'):
        raise Rejected('optimization_parent_evidence_incomplete')
    found = {}
    for row in rows:
        if not isinstance(row, dict):
            raise Rejected('optimization_parent_evidence_invalid')
        identifier = entity_id(row.get('campaignId'))
        if identifier not in ids or identifier in found:
            raise Rejected('optimization_parent_evidence_mismatch')
        found[identifier] = row
    if set(found) != set(ids):
        raise Rejected('optimization_parent_evidence_incomplete')
    return list(found.values())


async def verify_optimization_pause(families, subject, request):
    operation = request['operation']
    product, ids = optimization_targets(operation, request.get('body'),
                                        request.get('path_parameters'))
    base = {'group': request['group'], 'region': request['region'],
            'profile_id': request['profile_id']}
    if product == 'sp-delete':
        observed = await families.execute(subject, dict(
            base, operation='GET /sp/rules/campaignOptimization/{campaignOptimizationId}',
            path_parameters={'campaignOptimizationId': ids[0]}))
        if not isinstance(observed, dict):
            raise Rejected('optimization_rule_evidence_unavailable')
        ids = _ids(observed.get('campaignIds'))
        product = 'sp'
    if product == 'sp':
        observed = await families.execute(subject, dict(
            base, operation='POST /sp/campaigns/list',
            body={'campaignIdFilter': {'include': ids}, 'maxResults': 100}))
        rows = _exact_campaigns(observed, ids)
        if any(row.get('state') != 'PAUSED' for row in rows):
            raise Blocked('optimization_change_requires_paused_campaign')
    elif product == 'sb':
        observed = await families.execute(subject, dict(
            base, operation='POST /sb/v4/campaigns/list',
            body={'campaignIdFilter': {'include': ids}, 'maxResults': 100}))
        rows = _exact_campaigns(observed, ids)
        if any(row.get('state') != 'PAUSED' for row in rows):
            raise Blocked('optimization_change_requires_paused_campaign')
    else:
        observed = await families.execute(subject, dict(
            base, operation='GET /sd/adGroups/{adGroupId}',
            path_parameters={'adGroupId': int(ids[0])}))
        if (not isinstance(observed, dict)
                or entity_id(observed.get('adGroupId')) != ids[0]):
            raise Rejected('optimization_parent_evidence_mismatch')
        if observed.get('state') != 'paused':
            raise Blocked('optimization_change_requires_paused_ad_group')
    observed_at = time.monotonic()

    def freshness_guard():
        if time.monotonic() - observed_at > 15:
            raise Retryable('optimization_parent_pause_evidence_expired', delay=1)

    return freshness_guard
