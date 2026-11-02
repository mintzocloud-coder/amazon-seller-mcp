"""Safe target-promotion writes backed by fresh provider pause evidence."""
from decimal import Decimal, InvalidOperation
import time

from .ads_creative_workflow import entity_id
from .ads_negative_workflow import exact_rows
from .errors import Blocked, Rejected, Retryable

PROMOTION_PREFLIGHT_KEYS = frozenset({
    'POST /sp/targetPromotionGroups',
    'POST /sp/targetPromotionGroups/targets',
})
_V2_GROUP = 'application/vnd.sptargetpromotiongroup.v2+json'
_V2_TARGET = 'application/vnd.sptargetpromotiongrouptarget.v2+json'


def _bid(value, ceiling):
    if isinstance(value, bool):
        raise ValueError('Explicit finite bid required')
    try:
        amount = Decimal(str(value))
        limit = Decimal(str(ceiling))
    except (InvalidOperation, ValueError):
        raise ValueError('Explicit finite bid required') from None
    if not amount.is_finite() or amount <= 0 or amount > limit:
        raise ValueError('Target bid exceeds configured backend ceiling')


def promotion_request(operation, body, content_type, max_bid):
    """Return directly named ad groups or a promotion-group id to resolve."""
    if operation == 'POST /sp/targetPromotionGroups':
        if content_type != _V2_GROUP:
            raise ValueError('Target promotion creation requires the v2 media type')
        if not isinstance(body, dict) or set(body) - {
                'adGroupId', 'adIds', 'existingCampaignDetails', 'targetPromotionGroupName'}:
            raise ValueError('Only existing ad groups may form a target promotion group')
        if 'adGroupId' not in body or 'existingCampaignDetails' not in body or 'targetPromotionGroupName' not in body:
            raise ValueError('Source, existing destinations and group name are required')
        destinations = body['existingCampaignDetails']
        if not isinstance(destinations, list) or not 1 <= len(destinations) <= 2:
            raise ValueError('One or two existing destination ad groups required')
        ids = [entity_id(body['adGroupId'])]
        for item in destinations:
            if not isinstance(item, dict) or set(item) != {'adGroupId'}:
                raise ValueError('Exact existing ad-group references required')
            ids.append(entity_id(item['adGroupId']))
        if len(ids) != len(set(ids)):
            raise ValueError('Source and destination ad groups must be distinct')
        return {'ad_group_ids': ids}
    if operation == 'POST /sp/targetPromotionGroups/targets':
        if content_type != _V2_TARGET:
            raise ValueError('Promotion targets require the v2 media type')
        if not isinstance(body, dict) or set(body) != {'targetPromotionGroupId', 'targets'}:
            raise ValueError('Exact target promotion target envelope required')
        targets = body['targets']
        if not isinstance(targets, list) or not 1 <= len(targets) <= 20:
            raise ValueError('One to twenty promotion targets required')
        for item in targets:
            if not isinstance(item, dict) or len(item) != 1:
                raise ValueError('One exact keyword or product target required per item')
            kind = next(iter(item))
            if kind not in {'keywordTarget', 'productTarget'} or not isinstance(item[kind], dict):
                raise ValueError('Exact keyword or product target required')
            allowed = {'keyword', 'matchType', 'bid'} if kind == 'keywordTarget' else {'target', 'matchType', 'bid'}
            if set(item[kind]) != allowed:
                raise ValueError('Target text, match type and explicit bid required')
            _bid(item[kind]['bid'], max_bid)
        return {'promotion_group_id': entity_id(body['targetPromotionGroupId'])}
    raise ValueError('Unsupported target promotion workflow')


async def verify_promotion_pause(families, subject, request):
    parsed = promotion_request(request['operation'], request.get('body'),
                               request.get('content_type'), families.gateway.ads.limits.max_bid)
    base = {'group': request['group'], 'region': request['region'],
            'profile_id': request['profile_id']}
    ids = parsed.get('ad_group_ids')
    if ids is None:
        promotion_id = parsed['promotion_group_id']
        observed = await families.execute(subject, dict(base,
            operation='POST /sp/targetPromotionGroups/list',
            body={'targetPromotionGroupIdFilter': {'include': [promotion_id]}, 'maxResults': 2},
            content_type=_V2_GROUP))
        rows = observed.get('targetPromotionGroups') if isinstance(observed, dict) else None
        if not isinstance(rows, list) or len(rows) != 1 or observed.get('nextToken'):
            raise Rejected('promotion_group_evidence_incomplete')
        row = rows[0]
        if not isinstance(row, dict) or entity_id(row.get('targetPromotionGroupId')) != promotion_id:
            raise Rejected('promotion_group_evidence_mismatch')
        destinations = row.get('destinationAdGroups')
        if not isinstance(destinations, list) or not destinations:
            raise Rejected('promotion_group_destinations_missing')
        ids = [entity_id(row.get('sourceAdGroupId'))]
        ids.extend(entity_id(item.get('adGroupId')) for item in destinations if isinstance(item, dict))
        if len(ids) != 1 + len(destinations) or len(ids) != len(set(ids)):
            raise Rejected('promotion_group_destinations_invalid')
    observed = await families.execute(subject, dict(base, operation='POST /sp/adGroups/list',
        body={'adGroupIdFilter': {'include': ids}, 'maxResults': 100}))
    rows = exact_rows(observed, 'adGroups', 'adGroupId', ids)
    if any(row.get('state') != 'PAUSED' for row in rows):
        raise Blocked('promotion_change_requires_paused_ad_groups')
    campaigns = sorted({entity_id(row.get('campaignId')) for row in rows})
    observed = await families.execute(subject, dict(base, operation='POST /sp/campaigns/list',
        body={'campaignIdFilter': {'include': campaigns}, 'maxResults': 100}))
    parents = exact_rows(observed, 'campaigns', 'campaignId', campaigns)
    if any(row.get('state') != 'PAUSED' for row in parents):
        raise Blocked('promotion_change_requires_paused_campaigns')
    observed_at = time.monotonic()

    def freshness_guard():
        if time.monotonic() - observed_at > 15:
            raise Retryable('promotion_pause_evidence_expired', delay=1)

    return freshness_guard
