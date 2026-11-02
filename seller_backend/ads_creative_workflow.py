"""Provider-backed pause checks for creative changes; no caller-supplied proof."""
import time

from .errors import Blocked, Rejected, Retryable

CREATIVE_PREFLIGHT_KEYS = frozenset({
    'POST /sb/ads/creatives/autoCollection',
    'POST /sb/ads/creatives/manualCollection',
    'POST /sb/ads/creatives/brandVideo',
    'POST /sb/ads/creatives/video',
    'POST /sb/ads/creatives/storeSpotlight',
    'POST /sd/creatives',
    'PUT /sd/creatives',
})


def entity_id(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError('Integral Ads resource identifier required')
    text = str(value)
    if not text.isascii() or not text.isdecimal() or not 1 <= len(text) <= 30:
        raise ValueError('Numeric Ads resource identifier required')
    return text


def creative_targets(operation, body):
    """Validate exact envelopes and prevent moving a creative to another parent."""
    if operation not in CREATIVE_PREFLIGHT_KEYS:
        raise ValueError('Unsupported creative workflow')
    if '/sb/' in operation:
        if operation.endswith(('/autoCollection', '/manualCollection')):
            if not isinstance(body, dict) or set(body) != {'ads'}:
                raise ValueError('Exact Ads creative envelope required')
            rows = body['ads']
        else:
            rows = [body]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 10:
            raise ValueError('One to ten Sponsored Brands creative updates required')
        for row in rows:
            if not isinstance(row, dict) or set(row) != {'adId', 'creative'}:
                raise ValueError('Creative updates may change only the selected ad creative')
        ids = [entity_id(row['adId']) for row in rows]
    else:
        # One group per write keeps independent evidence fresh within the lease
        # and avoids pretending that a partial multi-group lookup is complete.
        if not isinstance(body, list) or len(body) != 1:
            raise ValueError('One Sponsored Display creative per durable request required')
        row = body[0]
        identifier = 'adGroupId' if operation.startswith('POST ') else 'creativeId'
        allowed = {identifier, 'creativeType', 'properties'}
        if operation.startswith('POST '):allowed.add('consentToTranslate')
        if not isinstance(row, dict) or set(row) - allowed or identifier not in row:
            raise ValueError('Exact Sponsored Display creative fields required')
        ids = [entity_id(row[identifier])]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate creative identifier')
    return ids


async def verify_creative_pause(families, subject, request):
    """Read resource state under the same region/profile immediately before write."""
    operation = request['operation']
    ids = creative_targets(operation, request['body'])
    base = {'group': request['group'], 'region': request['region'],
            'profile_id': request['profile_id']}
    if '/sb/' in operation:
        observed = await families.execute(subject, dict(base,
            operation='POST /sb/v4/ads/list', body={'adIdFilter': {'include': ids}, 'maxResults': 100}))
        rows = observed.get('ads') if isinstance(observed, dict) else None
        if not isinstance(rows, list) or len(rows) != len(ids) or observed.get('nextToken'):
            raise Rejected('creative_pause_evidence_incomplete')
        found = set()
        for row in rows:
            if not isinstance(row, dict) or row.get('state') != 'PAUSED':
                raise Blocked('creative_change_requires_paused_ad')
            identifier = entity_id(row.get('adId'))
            if identifier in found or identifier not in ids:
                raise Rejected('creative_pause_resource_mismatch')
            found.add(identifier)
        if found != set(ids):raise Rejected('creative_pause_evidence_incomplete')
    else:
        group_id = ids[0]
        if operation.startswith('PUT '):
            observed = await families.execute(subject, dict(base,
                operation='GET /sd/creatives', query={'creativeIdFilter': ids[0], 'startIndex': 0, 'count': 2}))
            if (not isinstance(observed, list) or len(observed) != 1 or not isinstance(observed[0], dict)
                    or entity_id(observed[0].get('creativeId')) != ids[0]):
                raise Rejected('creative_parent_evidence_unavailable')
            group_id = entity_id(observed[0].get('adGroupId'))
        observed = await families.execute(subject, dict(base,
            operation='GET /sd/adGroups/{adGroupId}', path_parameters={'adGroupId': int(group_id)}))
        if not isinstance(observed, dict) or entity_id(observed.get('adGroupId')) != group_id:
            raise Rejected('creative_group_evidence_mismatch')
        if observed.get('state') != 'paused':
            raise Blocked('creative_change_requires_paused_ad_group')
    # This is a fresh observation, not a lock on changes made in Amazon's UI.
    # Fail before sending if local waits/token refresh make that observation old.
    observed_at = time.monotonic()

    def freshness_guard():
        if time.monotonic() - observed_at > 15:
            raise Retryable('creative_pause_evidence_expired', delay=1)

    return freshness_guard
