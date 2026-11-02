"""Provider-backed safety checks for Sponsored Display location expansion."""
import time

from .ads_creative_workflow import entity_id
from .errors import Blocked, Rejected, Retryable


LOCATION_PREFLIGHT_KEYS = frozenset({
    'POST /sd/locations',
    'POST /sd/locations/delete',
    'DELETE /sd/brandSafety/deny',
})


def location_targets(operation, body):
    """Return the explicit resource identifiers from an exact, bounded request."""
    if operation == 'POST /sd/locations':
        if not isinstance(body, list) or not 1 <= len(body) <= 20:
            raise ValueError('One to twenty locations per durable request required')
        groups = []
        for row in body:
            if not isinstance(row, dict) or set(row) != {'adGroupId', 'expression', 'state'}:
                raise ValueError('Exact location creation fields required')
            if row['state'] != 'enabled':
                raise ValueError('Location creation state must be enabled')
            expression = row['expression']
            if not isinstance(expression, list) or len(expression) != 1:
                raise ValueError('Exactly one location expression required')
            clause = expression[0]
            if not isinstance(clause, dict) or set(clause) != {'type', 'value'} or clause['type'] != 'location':
                raise ValueError('Exact location expression required')
            value = clause['value']
            if not isinstance(value, str) or not 1 <= len(value) <= 500:
                raise ValueError('Bounded location identifier required')
            groups.append(entity_id(row['adGroupId']))
        return 'groups', tuple(sorted(set(groups)))

    if operation == 'POST /sd/locations/delete':
        if not isinstance(body, dict) or set(body) != {'locationExpressionIdFilter'}:
            raise ValueError('Exact location deletion filter required')
        predicate = body['locationExpressionIdFilter']
        if not isinstance(predicate, dict) or set(predicate) != {'include'}:
            raise ValueError('Explicit location include IDs required')
        values = predicate['include']
        if not isinstance(values, list) or not 1 <= len(values) <= 20:
            raise ValueError('One to twenty location IDs per durable request required')
        identifiers = tuple(entity_id(value) for value in values)
        if len(identifiers) != len(set(identifiers)):
            raise ValueError('Duplicate location identifier')
        return 'locations', identifiers

    if operation == 'DELETE /sd/brandSafety/deny':
        if body is not None:
            raise ValueError('Brand-safety deny-list deletion accepts no body')
        return 'profile', ()
    raise ValueError('Unsupported location safety workflow')


def _paused_group(response, expected):
    if not isinstance(response, dict) or entity_id(response.get('adGroupId')) != expected:
        raise Rejected('location_parent_evidence_mismatch')
    if response.get('state') != 'paused':
        raise Blocked('location_change_requires_paused_ad_group')


async def verify_location_safety(families, subject, request):
    """Read provider state under the same profile immediately before mutation."""
    operation = request['operation']
    target_kind, identifiers = location_targets(operation, request.get('body'))
    base = {'group': request['group'], 'region': request['region'],
            'profile_id': request['profile_id']}

    if target_kind == 'profile':
        # Removing the profile-wide deny list can widen every enabled campaign.
        # A filtered first row is sufficient evidence that at least one exists;
        # an empty filtered response proves there is no enabled campaign.
        observed = await families.execute(subject, dict(base, operation='GET /sd/campaigns',
            query={'startIndex': 0, 'count': 1, 'stateFilter': 'enabled'}))
        if not isinstance(observed, list):
            raise Rejected('brand_safety_campaign_evidence_invalid')
        if observed:
            raise Blocked('brand_safety_removal_requires_no_enabled_campaigns')
    else:
        groups = identifiers
        if target_kind == 'locations':
            observed = await families.execute(subject, dict(base, operation='GET /sd/locations',
                query={'startIndex': 0, 'count': 1000, 'stateFilter': 'enabled'}))
            if not isinstance(observed, list):
                raise Rejected('location_evidence_invalid')
            requested = set(identifiers)
            found = {}
            for row in observed:
                if not isinstance(row, dict):
                    raise Rejected('location_evidence_invalid')
                identifier = entity_id(row.get('locationExpressionId'))
                if identifier in requested:
                    if identifier in found:
                        raise Rejected('location_evidence_duplicate')
                    found[identifier] = entity_id(row.get('adGroupId'))
            if set(found) != requested:
                raise Rejected('location_parent_evidence_incomplete')
            groups = tuple(sorted(set(found.values())))

        for group in groups:
            observed = await families.execute(subject, dict(base,
                operation='GET /sd/adGroups/{adGroupId}',
                path_parameters={'adGroupId': int(group)}))
            _paused_group(observed, group)

    observed_at = time.monotonic()

    def freshness_guard():
        if time.monotonic() - observed_at > 15:
            raise Retryable('location_safety_evidence_expired', delay=1)

    return freshness_guard
