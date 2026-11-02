"""Removing a negative constraint requires a provider-proven paused parent."""
import time

from .ads_creative_workflow import entity_id
from .errors import Blocked, Rejected, Retryable

NEGATIVE_PREFLIGHT_KEYS = frozenset({
    'POST /sp/campaignNegativeKeywords/delete',
    'POST /sp/campaignNegativeTargets/delete',
    'POST /sp/negativeKeywords/delete',
    'POST /sp/negativeTargets/delete',
    'DELETE /sd/negativeTargets/{negativeTargetId}',
})
_SP = {
    'POST /sp/campaignNegativeKeywords/delete': ('campaignNegativeKeywords', 'campaignNegativeKeywordIdFilter', 'campaignNegativeKeywords', 'keywordId'),
    'POST /sp/campaignNegativeTargets/delete': ('campaignNegativeTargets', 'campaignNegativeTargetIdFilter', 'campaignNegativeTargetingClauses', 'targetId'),
    'POST /sp/negativeKeywords/delete': ('negativeKeywords', 'negativeKeywordIdFilter', 'negativeKeywords', 'keywordId'),
    'POST /sp/negativeTargets/delete': ('negativeTargets', 'negativeTargetIdFilter', 'negativeTargetingClauses', 'targetId'),
}


def negative_ids(operation, body):
    if operation == 'DELETE /sd/negativeTargets/{negativeTargetId}':
        if body is not None:raise ValueError('No body accepted for negative-target deletion')
        return []
    if operation not in _SP:raise ValueError('Unknown negative-target deletion')
    field = _SP[operation][1]
    if not isinstance(body, dict) or set(body) != {field}:
        raise ValueError('Exact negative-target deletion filter required')
    predicate = body[field]
    if not isinstance(predicate, dict) or set(predicate) != {'include'}:
        raise ValueError('Explicit include IDs required; broad exclusion filters are forbidden')
    values = predicate['include']
    if not isinstance(values, list) or not 1 <= len(values) <= 20:
        raise ValueError('One to twenty negative-target IDs required')
    ids = [entity_id(v) for v in values]
    if len(ids) != len(set(ids)):raise ValueError('Duplicate negative-target ID')
    return ids


def exact_rows(response, field, id_field, ids):
    rows = response.get(field) if isinstance(response, dict) else None
    if not isinstance(rows, list) or len(rows) != len(ids) or response.get('nextToken'):
        raise Rejected('negative_parent_evidence_incomplete')
    found = {}
    for row in rows:
        if not isinstance(row, dict):raise Rejected('negative_parent_evidence_invalid')
        identifier = entity_id(row.get(id_field))
        if identifier not in ids or identifier in found:
            raise Rejected('negative_parent_evidence_mismatch')
        found[identifier] = row
    if set(found) != set(ids):raise Rejected('negative_parent_evidence_incomplete')
    return list(found.values())


async def verify_negative_parent_pause(families, subject, request):
    operation = request['operation']
    ids = negative_ids(operation, request.get('body'))
    base = {'group': request['group'], 'region': request['region'], 'profile_id': request['profile_id']}
    if operation in _SP:
        resource, filter_name, result_field, id_field = _SP[operation]
        observed = await families.execute(subject, dict(base,
            operation='POST /sp/' + resource + '/list', body={filter_name: {'include': ids}, 'maxResults': 100}))
        rows = exact_rows(observed, result_field, id_field, ids)
        # Campaign pause is sufficient for both campaign-level and ad-group-level
        # constraints, and one scoped list avoids per-item quota/lease expansion.
        campaigns = sorted({entity_id(row.get('campaignId')) for row in rows})
        observed = await families.execute(subject, dict(base, operation='POST /sp/campaigns/list',
            body={'campaignIdFilter': {'include': campaigns}, 'maxResults': 100}))
        parents = exact_rows(observed, 'campaigns', 'campaignId', campaigns)
        if any(parent.get('state') != 'PAUSED' for parent in parents):
            raise Blocked('negative_removal_requires_paused_campaign')
    else:
        identifier = entity_id(request.get('path_parameters', {}).get('negativeTargetId'))
        observed = await families.execute(subject, dict(base,
            operation='GET /sd/negativeTargets/{negativeTargetId}', path_parameters={'negativeTargetId': int(identifier)}))
        if not isinstance(observed, dict) or entity_id(observed.get('targetId')) != identifier:
            raise Rejected('negative_target_evidence_mismatch')
        group = entity_id(observed.get('adGroupId'))
        parent = await families.execute(subject, dict(base, operation='GET /sd/adGroups/{adGroupId}',
                                                     path_parameters={'adGroupId': int(group)}))
        if not isinstance(parent, dict) or entity_id(parent.get('adGroupId')) != group:
            raise Rejected('negative_parent_evidence_mismatch')
        if parent.get('state') != 'paused':
            raise Blocked('negative_removal_requires_paused_ad_group')
    observed_at = time.monotonic()

    def freshness_guard():
        if time.monotonic() - observed_at > 15:
            raise Retryable('negative_parent_pause_evidence_expired', delay=1)

    return freshness_guard
