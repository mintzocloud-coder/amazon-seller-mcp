"""Sponsored Brands adapter; separate from the Sponsored Products adapter.

Own entity path (/sb/...) and own media types (sbcampaignresource,
sbadgroupresource, sbadresource, sbAdCreativeResource, sbruleoptimization and
the sb* recommendation/insight/forecast/budget-usage types). It never routes
through /sp/ and never uses SP media types, SP floors, or SP ceilings.

Transport and authorization are delegated to the shared AdsOps instance
(profile ownership, ads approval gate, before-send fence, 429 handling in the
transport layer) so the SB adapter cannot diverge from the SP adapter's
authorization checks. Money validation deliberately claims NO SB floor or
ceiling: the pinned SB OpenAPI schemas state no universal budget/bid floor,
and the SB costType notes point to per-marketplace limits Amazon enforces.
Local bounds here are only spec batch sizes (campaigns/adGroups/ads 10,
budgetRules 25, forecasts 1 campaign), spec string lengths, and JSON size.
Provider validation enforces everything else; acceptance is never completion
(the SP adapter's _outcomes convention is mirrored for bulk endpoints).
"""
import json
import re
from datetime import date

from .errors import Rejected, UncertainWrite

CAMPAIGN_MEDIA = 'application/vnd.sbcampaignresource.v4+json'
ADGROUP_MEDIA = 'application/vnd.sbadgroupresource.v4+json'
AD_MEDIA = 'application/vnd.sbadresource.v4+json'
CREATIVE_MEDIA = 'application/vnd.sbAdCreativeResource.v4+json'
RULE_MEDIA = 'application/vnd.sbruleoptimization.v4+json'
OPT_REC_MEDIA = 'application/vnd.sboptimizationrecommendationresource.v4+json'
BUDGET_REC_MEDIA = 'application/vnd.sbbudgetrecommendation.v4+json'
TARGETING_MEDIA = 'application/vnd.sbtargeting.v4+json'
INSIGHTS_MEDIA = 'application/vnd.sbinsights.v4+json'
BUDGET_USAGE_MEDIA = 'application/vnd.sbcampaignbudgetusage.v1+json'
FORECAST_MEDIA = 'application/vnd.sbforecasting.v4+json'
MIGRATION_MEDIA = 'application/vnd.SponsoredBrands.SponsoredBrandsMigrationApi.v4+json'
AD_MIGRATION_MEDIA = 'application/vnd.sbAdMigration.v4+json'
JSON_MEDIA = 'application/json'

CREATE_STATES = {'ENABLED', 'PAUSED'}
FILTER_STATES = {'ENABLED', 'PAUSED', 'ARCHIVED'}
BUDGET_TYPES = {'DAILY', 'LIFETIME'}
AD_VARIANTS = {'autoCollection', 'manualCollection', 'brandVideo', 'video', 'storeSpotlight'}
CREATIVE_VARIANTS = {'brandVideo', 'video', 'storeSpotlight'}
CREATIVE_TYPES = {'PRODUCT_COLLECTION', 'STORE_SPOTLIGHT', 'VIDEO', 'BRAND_VIDEO'}
MAX_JSON_CHARS = 100000


def _sb_id(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 100 or any(ord(c) < 32 for c in value):
        raise ValueError('SB identifier required (nonempty string, max 100 chars)')
    return value


def _name(value, maximum):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum or any(ord(c) < 32 for c in value):
        raise ValueError('SB name required, maximum %d characters' % maximum)
    return value.strip()


def _iso_date(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError('ISO date required')
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError('ISO date required') from exc
    return value


def _positive_money(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError('Positive SB amount required')
    try:
        amount = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('Positive SB amount required') from exc
    if amount <= 0 or amount != amount or amount in (float('inf'), float('-inf')):
        raise ValueError('Positive SB amount required')
    return amount


def _bounded_json(value):
    if len(json.dumps(value, allow_nan=False)) > MAX_JSON_CHARS:
        raise ValueError('SB payload exceeds local JSON bound')
    return value


def _bounded_dict(value):
    if not isinstance(value, dict) or not value:
        raise ValueError('Nonempty SB object required')
    return _bounded_json(value)


def _validated_creative(value):
    """Validate an SB creative dict, including consentToTranslate.

    Pinned SB model (sponsored-brands_4-0_openapi.json): when
    consentToTranslate is true and the headline and/or video are not in the
    marketplace's default language, Amazon attempts to translate them to
    that language; if it cannot translate them, the ad is rejected by
    moderation. Supported translations are English to German, French,
    Italian, Spanish, Japanese and Dutch. The field is boolean-only here:
    any other type is rejected before send, and absence changes nothing.
    """
    creative = _bounded_dict(value)
    if 'consentToTranslate' in creative and type(creative['consentToTranslate']) is not bool:
        raise ValueError('SB consentToTranslate must be a boolean')
    return creative


def _bounded_list(value, minimum, maximum):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError('SB list of %d to %d items required' % (minimum, maximum))
    return value


def _id_filter(ids):
    _bounded_list(ids, 1, 100)
    checked = [_sb_id(value) for value in ids]
    if len(set(checked)) != len(checked):
        raise ValueError('Duplicate SB filter IDs')
    return checked


def _filter_body(*, campaign_ids=None, ad_group_ids=None, ad_ids=None, portfolio_ids=None,
                 states=None, goal_types=None, creative_types=None, ad_states=None,
                 migration_statuses=None):
    body = {}
    if campaign_ids is not None:
        body['campaignIdFilter'] = {'include': _id_filter(campaign_ids)}
    if ad_group_ids is not None:
        body['adGroupIdFilter'] = {'include': _id_filter(ad_group_ids)}
    if ad_ids is not None:
        body['adIdFilter'] = {'include': _id_filter(ad_ids)}
    if portfolio_ids is not None:
        body['portfolioIdFilter'] = {'include': _id_filter(portfolio_ids)}
    if states is not None:
        _bounded_list(states, 1, 10)
        if any(state not in FILTER_STATES for state in states):
            raise ValueError('SB filter states are ENABLED, PAUSED and ARCHIVED')
        body['stateFilter'] = {'include': list(states)}
    if ad_states is not None:
        _bounded_list(ad_states, 1, 10)
        if any(state not in FILTER_STATES for state in ad_states):
            raise ValueError('SB ad filter states are ENABLED, PAUSED and ARCHIVED')
        body['adStateFilter'] = {'include': list(ad_states)}
    if goal_types is not None:
        _bounded_list(goal_types, 1, 10)
        body['goalTypeFilter'] = {'include': [_sb_id(value) for value in goal_types]}
    if creative_types is not None:
        _bounded_list(creative_types, 1, 10)
        if any(value not in CREATIVE_TYPES for value in creative_types):
            raise ValueError('SB creative types are PRODUCT_COLLECTION, STORE_SPOTLIGHT, VIDEO and BRAND_VIDEO')
        body['creativeTypeFilter'] = list(creative_types)
    if migration_statuses is not None:
        _bounded_list(migration_statuses, 1, 10)
        body['migrationStatusFilter'] = {'include': [_sb_id(value) for value in migration_statuses]}
    return body


def _page(max_results=100, next_token=None):
    if type(max_results) is not int or not 1 <= max_results <= 100:
        raise ValueError('SB page size must be 1 to 100')
    if next_token is not None and (not isinstance(next_token, str) or not 1 <= len(next_token) <= 4096):
        raise ValueError('Bounded SB pagination token required')
    return max_results, next_token


def _object(data):
    if not isinstance(data, dict):
        raise Rejected('invalid_sb_response')
    return data


class SponsoredBrandsOps:
    """SB adapter. Constructed with the shared AdsOps instance (gateway.sb)."""

    def __init__(self, sp):
        self._sp = sp

    async def _request(self, subject, region, profile_id, method, path, *, body=None,
                       media_type=None, accept_type=None, params=None, before_send=None):
        return await self._sp._request(subject, region, profile_id, method, path, body=body,
                                       media_type=media_type, accept_type=accept_type,
                                       params=params, before_send=before_send)

    # -- shared response parsing -------------------------------------------------
    def _bulk_outcomes(self, data, key, id_key, items, *, creating=False):
        if not isinstance(data, dict) or not isinstance(data.get(key), dict):
            raise UncertainWrite('invalid_sb_mutation_response')
        container = data[key]
        results = [{'index': index, 'entity_id': None, 'status': 'needs_reconciliation'}
                   for index in range(len(items))]
        seen = set()
        for category in ('success', 'error'):
            entries = container.get(category, [])
            if not isinstance(entries, list) or len(entries) > len(items):
                raise UncertainWrite('invalid_sb_mutation_response')
            for item in entries:
                if not isinstance(item, dict):
                    raise UncertainWrite('invalid_sb_mutation_response')
                index = item.get('index')
                if type(index) is not int or not 0 <= index < len(items) or index in seen:
                    raise UncertainWrite('invalid_sb_result_index')
                seen.add(index)
                identifier = item.get(id_key)
                if identifier is not None:
                    try:
                        identifier = _sb_id(identifier)
                    except ValueError as exc:
                        raise UncertainWrite('invalid_sb_result_identity') from exc
                    if not creating and identifier != items[index].get(id_key):
                        raise UncertainWrite('sb_result_identity_mismatch')
                if category == 'success' and identifier is None:
                    continue
                results[index]['entity_id'] = identifier
                results[index]['status'] = 'submitted' if category == 'success' else 'rejected'
                if category == 'error':
                    code = item.get('code', 'PROVIDER_REJECTED')
                    results[index]['code'] = code if isinstance(code, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', code) else 'PROVIDER_REJECTED'
        return {'results': results, 'readback_required': any(row['status'] != 'rejected' for row in results)}

    def _list(self, data, key, max_results):
        if not isinstance(data, dict) or not isinstance(data.get(key), list) or len(data[key]) > max_results:
            raise Rejected('invalid_sb_list_response')
        token = data.get('nextToken')
        if token is not None and (not isinstance(token, str) or len(token) > 4096):
            raise Rejected('invalid_sb_page_token')
        result = {key: data[key], 'nextToken': token}
        for total_key in ('totalCount', 'totalResults'):
            if isinstance(data.get(total_key), (int, float)):
                result[total_key] = data[total_key]
        return result

    def _rule_responses(self, data):
        data = _object(data)
        if not isinstance(data.get('responses'), list):
            raise UncertainWrite('invalid_sb_budget_rule_response')
        # BudgetRuleResponse codes are enumerated provider codes, not HTTP
        # codes, so no submitted/rejected mapping is claimed here; the caller
        # must read back. Returning the provider rows verbatim is honest.
        return {'responses': data['responses'], 'readback_required': True}

    async def _list_call(self, subject, region, profile_id, path, media, key, body, max_results, next_token):
        max_results, next_token = _page(max_results, next_token)
        body = dict(body)
        body['maxResults'] = max_results
        if next_token is not None:
            body['nextToken'] = next_token
        data = await self._request(subject, region, profile_id, 'POST', path, body=body, media_type=media)
        return self._list(data, key, max_results)

    # -- campaigns ----------------------------------------------------------------
    async def list_campaigns(self, subject, region, profile_id, *, campaign_ids=None, portfolio_ids=None,
                             states=None, goal_types=None, max_results=100, next_token=None):
        body = _filter_body(campaign_ids=campaign_ids, portfolio_ids=portfolio_ids, states=states,
                            goal_types=goal_types)
        return await self._list_call(subject, region, profile_id, '/sb/v4/campaigns/list',
                                     CAMPAIGN_MEDIA, 'campaigns', body, max_results, next_token)

    def _campaign_item(self, item, *, for_update):
        if not isinstance(item, dict):
            raise ValueError('SB campaign object required')
        allowed = {'portfolioId', 'bidding', 'endDate', 'name', 'state', 'startDate', 'budget', 'tags',
                   'productLocation'}
        if for_update:
            allowed |= {'campaignId'}
            if 'campaignId' not in item:
                raise ValueError('SB campaign update requires campaignId')
        else:
            allowed |= {'budgetType', 'brandEntityId', 'goal', 'costType', 'smartDefault',
                        'siteRestrictions', 'targetedPGDealId'}
            for field in ('budget', 'budgetType', 'name', 'state'):
                if field not in item:
                    raise ValueError('SB campaign create requires budget, budgetType, name and state')
        if set(item) - allowed:
            raise ValueError('Unsupported SB campaign fields')
        out = {}
        if 'campaignId' in item:
            out['campaignId'] = _sb_id(item['campaignId'])
        if 'name' in item:
            out['name'] = _name(item['name'], 128)
        if 'state' in item:
            if item['state'] not in CREATE_STATES:
                raise ValueError('SB campaign states are ENABLED and PAUSED')
            out['state'] = item['state']
        if 'budget' in item:
            out['budget'] = _positive_money(item['budget'])
        if 'budgetType' in item:
            if item['budgetType'] not in BUDGET_TYPES:
                raise ValueError('SB budget types are DAILY and LIFETIME')
            out['budgetType'] = item['budgetType']
        for field in ('startDate', 'endDate'):
            if field in item:
                out[field] = _iso_date(item[field])
        # B6: video-only campaign shape, pinned in the v4 CreateCampaign
        # schema. goal BRAND_IMPRESSION_SHARE grows brand impression share
        # on top-of-search placement; costType VCPM bills per 1000 viewable
        # impressions; PAGE_VISIT/CPC are the defaults. The video-only ad
        # itself is the 'video' variant (CreateVideoAd has no products
        # field at all — 0-product is its normal shape, not an exception).
        # IE caveat (pinned schema note, NOT locally enforceable — the
        # adapter's profile mapping carries no country): goal-based
        # campaigns are unsupported in IE, where goal and costType must
        # both be omitted or the provider returns
        # GOAL_BASED_CAMPAIGNS_DISABLED.
        if 'goal' in item and item['goal'] not in {'BRAND_IMPRESSION_SHARE', 'PAGE_VISIT'}:
            raise ValueError('SB campaign goal must be BRAND_IMPRESSION_SHARE or PAGE_VISIT')
        if 'costType' in item and item['costType'] not in {'CPC', 'VCPM', 'FIXED_PRICE'}:
            raise ValueError('SB campaign costType must be CPC, VCPM or FIXED_PRICE')
        for field in ('portfolioId', 'brandEntityId', 'goal', 'costType', 'targetedPGDealId'):
            if field in item:
                out[field] = _sb_id(item[field])
        for field in ('bidding', 'productLocation', 'tags', 'smartDefault', 'siteRestrictions'):
            if field in item:
                out[field] = _bounded_json(item[field])
        return out

    async def create_campaigns(self, subject, region, profile_id, campaigns, before_send=None):
        items = [self._campaign_item(item, for_update=False) for item in _bounded_list(campaigns, 1, 10)]
        data = await self._request(subject, region, profile_id, 'POST', '/sb/v4/campaigns',
                                   body={'campaigns': items}, media_type=CAMPAIGN_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'campaigns', 'campaignId', items, creating=True)

    async def update_campaigns(self, subject, region, profile_id, campaigns, before_send=None):
        items = [self._campaign_item(item, for_update=True) for item in _bounded_list(campaigns, 1, 10)]
        data = await self._request(subject, region, profile_id, 'PUT', '/sb/v4/campaigns',
                                   body={'campaigns': items}, media_type=CAMPAIGN_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'campaigns', 'campaignId', items)

    async def delete_campaigns(self, subject, region, profile_id, campaign_ids, before_send=None):
        body = {'campaignIdFilter': {'include': _id_filter(campaign_ids)}}
        data = await self._request(subject, region, profile_id, 'POST', '/sb/v4/campaigns/delete',
                                   body=body, media_type=CAMPAIGN_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'campaigns', 'campaignId',
                                   [{'campaignId': value} for value in body['campaignIdFilter']['include']])

    # -- ad groups ----------------------------------------------------------------
    async def list_ad_groups(self, subject, region, profile_id, *, campaign_ids=None, ad_group_ids=None,
                             states=None, max_results=100, next_token=None):
        body = _filter_body(campaign_ids=campaign_ids, ad_group_ids=ad_group_ids, states=states)
        return await self._list_call(subject, region, profile_id, '/sb/v4/adGroups/list',
                                     ADGROUP_MEDIA, 'adGroups', body, max_results, next_token)

    def _ad_group_item(self, item, *, for_update):
        if not isinstance(item, dict):
            raise ValueError('SB ad group object required')
        allowed = {'name', 'state'}
        if for_update:
            allowed |= {'adGroupId'}
            if 'adGroupId' not in item:
                raise ValueError('SB ad group update requires adGroupId')
        else:
            allowed |= {'campaignId'}
            for field in ('campaignId', 'name', 'state'):
                if field not in item:
                    raise ValueError('SB ad group create requires campaignId, name and state')
        if set(item) - allowed:
            raise ValueError('Unsupported SB ad group fields')
        out = {}
        if 'campaignId' in item:
            out['campaignId'] = _sb_id(item['campaignId'])
        if 'adGroupId' in item:
            out['adGroupId'] = _sb_id(item['adGroupId'])
        if 'name' in item:
            out['name'] = _name(item['name'], 255)
        if 'state' in item:
            if item['state'] not in CREATE_STATES:
                raise ValueError('SB ad group states are ENABLED and PAUSED')
            out['state'] = item['state']
        return out

    async def create_ad_groups(self, subject, region, profile_id, ad_groups, before_send=None):
        items = [self._ad_group_item(item, for_update=False) for item in _bounded_list(ad_groups, 1, 10)]
        data = await self._request(subject, region, profile_id, 'POST', '/sb/v4/adGroups',
                                   body={'adGroups': items}, media_type=ADGROUP_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'adGroups', 'adGroupId', items, creating=True)

    async def update_ad_groups(self, subject, region, profile_id, ad_groups, before_send=None):
        items = [self._ad_group_item(item, for_update=True) for item in _bounded_list(ad_groups, 1, 10)]
        data = await self._request(subject, region, profile_id, 'PUT', '/sb/v4/adGroups',
                                   body={'adGroups': items}, media_type=ADGROUP_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'adGroups', 'adGroupId', items)

    async def delete_ad_groups(self, subject, region, profile_id, ad_group_ids, before_send=None):
        body = {'adGroupIdFilter': {'include': _id_filter(ad_group_ids)}}
        data = await self._request(subject, region, profile_id, 'POST', '/sb/v4/adGroups/delete',
                                   body=body, media_type=ADGROUP_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'adGroups', 'adGroupId',
                                   [{'adGroupId': value} for value in body['adGroupIdFilter']['include']])

    # -- ads ----------------------------------------------------------------------
    async def list_ads(self, subject, region, profile_id, *, campaign_ids=None, ad_group_ids=None,
                       ad_ids=None, states=None, max_results=100, next_token=None):
        body = _filter_body(campaign_ids=campaign_ids, ad_group_ids=ad_group_ids, ad_ids=ad_ids, states=states)
        return await self._list_call(subject, region, profile_id, '/sb/v4/ads/list',
                                     AD_MEDIA, 'ads', body, max_results, next_token)

    def _ad_item(self, item, variant):
        if not isinstance(item, dict):
            raise ValueError('SB ad object required')
        required = {'adGroupId', 'creative', 'name', 'state'}
        if variant in ('brandVideo', 'storeSpotlight'):
            required |= {'landingPage'}
        if not required <= set(item):
            raise ValueError('SB %s ad requires %s' % (variant, ', '.join(sorted(required))))
        if set(item) - required:
            raise ValueError('Unsupported SB ad fields')
        out = {'adGroupId': _sb_id(item['adGroupId']), 'name': _name(item['name'], 255),
               'creative': _validated_creative(item['creative'])}
        if item['state'] not in CREATE_STATES:
            raise ValueError('SB ad states are ENABLED and PAUSED')
        out['state'] = item['state']
        if 'landingPage' in item:
            out['landingPage'] = _bounded_dict(item['landingPage'])
        return out

    async def _create_ads(self, subject, region, profile_id, variant, ads, before_send=None):
        items = [self._ad_item(item, variant) for item in _bounded_list(ads, 1, 10)]
        data = await self._request(subject, region, profile_id, 'POST', '/sb/v4/ads/' + variant,
                                   body={'ads': items}, media_type=AD_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'ads', 'adId', items, creating=True)

    async def create_auto_collection_ads(self, subject, region, profile_id, ads, before_send=None):
        return await self._create_ads(subject, region, profile_id, 'autoCollection', ads, before_send)

    async def create_manual_collection_ads(self, subject, region, profile_id, ads, before_send=None):
        return await self._create_ads(subject, region, profile_id, 'manualCollection', ads, before_send)

    async def create_brand_video_ads(self, subject, region, profile_id, ads, before_send=None):
        return await self._create_ads(subject, region, profile_id, 'brandVideo', ads, before_send)

    async def create_video_ads(self, subject, region, profile_id, ads, before_send=None):
        return await self._create_ads(subject, region, profile_id, 'video', ads, before_send)

    async def create_store_spotlight_ads(self, subject, region, profile_id, ads, before_send=None):
        return await self._create_ads(subject, region, profile_id, 'storeSpotlight', ads, before_send)

    async def update_ads(self, subject, region, profile_id, ads, before_send=None):
        items = []
        for item in _bounded_list(ads, 1, 10):
            if not isinstance(item, dict) or 'adId' not in item or set(item) - {'adId', 'name', 'state'}:
                raise ValueError('SB ad update requires adId plus name and/or state')
            out = {'adId': _sb_id(item['adId'])}
            if 'name' in item:
                out['name'] = _name(item['name'], 255)
            if 'state' in item:
                if item['state'] not in CREATE_STATES:
                    raise ValueError('SB ad states are ENABLED and PAUSED')
                out['state'] = item['state']
            items.append(out)
        data = await self._request(subject, region, profile_id, 'PUT', '/sb/v4/ads',
                                   body={'ads': items}, media_type=AD_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'ads', 'adId', items)

    async def delete_ads(self, subject, region, profile_id, ad_ids, before_send=None):
        body = {'adIdFilter': {'include': _id_filter(ad_ids)}}
        data = await self._request(subject, region, profile_id, 'POST', '/sb/v4/ads/delete',
                                   body=body, media_type=AD_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'ads', 'adId',
                                   [{'adId': value} for value in body['adIdFilter']['include']])

    # -- ad creatives ---------------------------------------------------------------
    async def _update_creatives(self, subject, region, profile_id, variant, ads, before_send=None):
        items = []
        for item in _bounded_list(ads, 1, 10):
            if not isinstance(item, dict) or set(item) != {'adId', 'creative'}:
                raise ValueError('SB creative update requires adId and creative')
            items.append({'adId': _sb_id(item['adId']), 'creative': _validated_creative(item['creative'])})
        data = await self._request(subject, region, profile_id, 'POST', '/sb/ads/creatives/' + variant,
                                   body={'ads': items}, media_type=AD_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'creatives', 'adId', items)

    async def update_auto_collection_creatives(self, subject, region, profile_id, ads, before_send=None):
        return await self._update_creatives(subject, region, profile_id, 'autoCollection', ads, before_send)

    async def update_manual_collection_creatives(self, subject, region, profile_id, ads, before_send=None):
        return await self._update_creatives(subject, region, profile_id, 'manualCollection', ads, before_send)

    async def _create_creative_version(self, subject, region, profile_id, variant, ad_id, creative, before_send=None):
        body = {'adId': _sb_id(ad_id), 'creative': _validated_creative(creative)}
        data = await self._request(subject, region, profile_id, 'POST', '/sb/ads/creatives/' + variant,
                                   body=body, media_type=CREATIVE_MEDIA, before_send=before_send)
        data = _object(data)
        if 'adId' not in data:
            raise UncertainWrite('invalid_sb_creative_response')
        return data

    async def create_brand_video_creative(self, subject, region, profile_id, ad_id, creative, before_send=None):
        return await self._create_creative_version(subject, region, profile_id, 'brandVideo', ad_id, creative, before_send)

    async def create_video_creative(self, subject, region, profile_id, ad_id, creative, before_send=None):
        return await self._create_creative_version(subject, region, profile_id, 'video', ad_id, creative, before_send)

    async def create_store_spotlight_creative(self, subject, region, profile_id, ad_id, creative, before_send=None):
        return await self._create_creative_version(subject, region, profile_id, 'storeSpotlight', ad_id, creative, before_send)

    async def list_ad_creatives(self, subject, region, profile_id, ad_id, *, creative_types=None, next_token=None):
        body = {'adId': _sb_id(ad_id)}
        if creative_types is not None:
            body['creativeTypeFilter'] = _filter_body(creative_types=creative_types)['creativeTypeFilter']
        if next_token is not None:
            _, body['nextToken'] = _page(100, next_token)
        data = await self._request(subject, region, profile_id, 'POST', '/sb/ads/creatives/list',
                                   body=body, media_type=CREATIVE_MEDIA)
        if not isinstance(data, dict) or not isinstance(data.get('creatives'), list):
            raise Rejected('invalid_sb_creative_list_response')
        result = {'creatives': data['creatives'], 'nextToken': data.get('nextToken')}
        if isinstance(data.get('totalResults'), (int, float)):
            result['totalResults'] = data['totalResults']
        return result

    # -- recommendations, targeting, insights ---------------------------------------
    async def brand_recommendations(self, subject, region, profile_id, *, next_token=None):
        params = {}
        if next_token is not None:
            _, params['nextToken'] = _page(100, next_token)
        data = await self._request(subject, region, profile_id, 'GET',
                                   '/sb/negativeTargets/brands/recommendations',
                                   media_type=TARGETING_MEDIA, params=params or None)
        return _object(data)

    async def optimization_recommendations(self, subject, region, profile_id, landing_pages):
        pages = [_bounded_dict(page) for page in _bounded_list(landing_pages, 1, 10)]
        body = {'costControlMetric': 'COST_PER_CLICK', 'landingPages': pages}
        data = await self._request(subject, region, profile_id, 'POST', '/sb/recommendations/optimization',
                                   body=body, media_type=OPT_REC_MEDIA)
        return _object(data)

    async def creative_headline_recommendations(self, subject, region, profile_id, *, asins=None, store_pages=None,
                                                max_suggestions=None):
        body = {}
        if asins is not None:
            body['asins'] = [_sb_id(value) for value in _bounded_list(asins, 1, 3)]
        if store_pages is not None:
            body['storePages'] = [_bounded_dict(page) for page in _bounded_list(store_pages, 1, 3)]
        if not body:
            raise ValueError('SB headline recommendations require asins or storePages')
        if max_suggestions is not None:
            if type(max_suggestions) is not int or max_suggestions < 1:
                raise ValueError('SB max suggestions must be a positive integer')
            body['maxNumSuggestions'] = max_suggestions
        data = await self._request(subject, region, profile_id, 'POST', '/sb/recommendations/creative/headline',
                                   body=body, media_type=JSON_MEDIA)
        return _object(data)

    async def budget_recommendations(self, subject, region, profile_id, campaign_ids):
        body = {'campaignIds': _id_filter(campaign_ids)}
        data = await self._request(subject, region, profile_id, 'POST', '/sb/campaigns/budgetRecommendations',
                                   body=body, media_type=BUDGET_REC_MEDIA)
        return _object(data)

    async def target_categories(self, subject, region, profile_id, *, locale=None, supply_source=None,
                                include_only_root=None, parent_category_id=None, next_token=None):
        params = {}
        if locale is not None:
            params['locale'] = _sb_id(locale)
        if supply_source is not None:
            params['supplySource'] = _sb_id(supply_source)
        if include_only_root is not None:
            if not isinstance(include_only_root, bool):
                raise ValueError('SB includeOnlyRootCategories must be boolean')
            params['includeOnlyRootCategories'] = 'true' if include_only_root else 'false'
        if parent_category_id is not None:
            params['parentCategoryRefinementId'] = _sb_id(parent_category_id)
        if next_token is not None:
            _, params['nextToken'] = _page(100, next_token)
        data = await self._request(subject, region, profile_id, 'GET', '/sb/targets/categories',
                                   media_type=TARGETING_MEDIA, params=params or None)
        return _object(data)

    async def target_products_count(self, subject, region, profile_id, criteria):
        if not isinstance(criteria, dict) or not criteria or set(criteria) - {'ageRanges', 'brands', 'genres',
                                                                             'isPrimeShipping', 'ratingRange',
                                                                             'category', 'priceRange'}:
            raise ValueError('SB product count criteria use only the pinned refinement fields')
        for key in ('ageRanges', 'brands', 'genres'):
            if key in criteria:
                _bounded_list(criteria[key], 1, 100)
        if 'isPrimeShipping' in criteria and not isinstance(criteria['isPrimeShipping'], bool):
            raise ValueError('SB isPrimeShipping must be boolean')
        body = _bounded_json(criteria)
        data = await self._request(subject, region, profile_id, 'POST', '/sb/targets/products/count',
                                   body=body, media_type=TARGETING_MEDIA)
        return _object(data)

    async def category_refinements(self, subject, region, profile_id, category_refinement_id, *, locale=None, next_token=None):
        path = '/sb/targets/categories/' + _sb_id(category_refinement_id) + '/refinements'
        params = {}
        if locale is not None:
            params['locale'] = _sb_id(locale)
        if next_token is not None:
            _, params['nextToken'] = _page(100, next_token)
        data = await self._request(subject, region, profile_id, 'GET', path,
                                   media_type=TARGETING_MEDIA, params=params or None)
        return _object(data)

    async def campaign_insights(self, subject, region, profile_id, ad_groups):
        items = []
        for item in _bounded_list(ad_groups, 0, 100):
            if not isinstance(item, dict) or 'adFormat' not in item or set(item) - {'adFormat', 'keywords'}:
                raise ValueError('SB insight ad groups require adFormat plus optional keywords')
            out = {'adFormat': _sb_id(item['adFormat'])}
            if 'keywords' in item:
                out['keywords'] = [_bounded_dict(keyword) for keyword in _bounded_list(item['keywords'], 0, 800)]
            items.append(out)
        data = await self._request(subject, region, profile_id, 'POST', '/sb/campaigns/insights',
                                   body={'adGroups': items}, media_type=INSIGHTS_MEDIA)
        return _object(data)

    # -- budget rules -----------------------------------------------------------------
    def _budget_rule_details(self, items, *, for_update):
        checked = []
        for item in _bounded_list(items, 1, 25):
            if not isinstance(item, dict) or not item:
                raise ValueError('SB budget rule object required')
            if for_update and 'ruleId' not in item:
                raise ValueError('SB budget rule update requires ruleId')
            out = dict(item)
            if 'ruleId' in out:
                out['ruleId'] = _sb_id(out['ruleId'])
            checked.append(_bounded_json(out))
        return checked

    async def create_budget_rules(self, subject, region, profile_id, rules, before_send=None):
        body = {'budgetRulesDetails': self._budget_rule_details(rules, for_update=False)}
        data = await self._request(subject, region, profile_id, 'POST', '/sb/budgetRules',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        return self._rule_responses(data)

    async def update_budget_rules(self, subject, region, profile_id, rules, before_send=None):
        body = {'budgetRulesDetails': self._budget_rule_details(rules, for_update=True)}
        data = await self._request(subject, region, profile_id, 'PUT', '/sb/budgetRules',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        return self._rule_responses(data)

    async def list_budget_rules(self, subject, region, profile_id, *, next_token=None, page_size=None):
        params = {}
        if next_token is not None:
            _, params['nextToken'] = _page(100, next_token)
        if page_size is not None:
            if type(page_size) is not int or page_size < 1:
                raise ValueError('SB budget rule page size must be a positive integer')
            params['pageSize'] = page_size
        data = await self._request(subject, region, profile_id, 'GET', '/sb/budgetRules',
                                   media_type=JSON_MEDIA, params=params or None)
        return _object(data)

    async def get_budget_rule(self, subject, region, profile_id, budget_rule_id):
        data = await self._request(subject, region, profile_id, 'GET', '/sb/budgetRules/' + _sb_id(budget_rule_id),
                                   media_type=JSON_MEDIA)
        return _object(data)

    async def associate_budget_rules(self, subject, region, profile_id, campaign_id, budget_rule_ids, before_send=None):
        body = {'budgetRuleIds': [_sb_id(value) for value in _bounded_list(budget_rule_ids, 1, 25)]}
        data = await self._request(subject, region, profile_id, 'POST',
                                   '/sb/campaigns/' + _sb_id(campaign_id) + '/budgetRules',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        return self._rule_responses(data)

    async def list_campaign_budget_rules(self, subject, region, profile_id, campaign_id):
        data = await self._request(subject, region, profile_id, 'GET',
                                   '/sb/campaigns/' + _sb_id(campaign_id) + '/budgetRules', media_type=JSON_MEDIA)
        return _object(data)

    async def list_budget_rule_campaigns(self, subject, region, profile_id, budget_rule_id, *, next_token=None, page_size=None):
        params = {}
        if next_token is not None:
            _, params['nextToken'] = _page(100, next_token)
        if page_size is not None:
            if type(page_size) is not int or page_size < 1:
                raise ValueError('SB budget rule page size must be a positive integer')
            params['pageSize'] = page_size
        data = await self._request(subject, region, profile_id, 'GET',
                                   '/sb/budgetRules/' + _sb_id(budget_rule_id) + '/campaigns',
                                   media_type=JSON_MEDIA, params=params or None)
        return _object(data)

    async def disassociate_budget_rule(self, subject, region, profile_id, campaign_id, budget_rule_id, before_send=None):
        data = await self._request(subject, region, profile_id, 'DELETE',
                                   '/sb/campaigns/' + _sb_id(campaign_id) + '/budgetRules/' + _sb_id(budget_rule_id),
                                   media_type=JSON_MEDIA, before_send=before_send)
        return _object(data)

    async def campaign_budget_usage(self, subject, region, profile_id, campaign_ids):
        body = {'campaignIds': _id_filter(campaign_ids)}
        data = await self._request(subject, region, profile_id, 'POST', '/sb/campaigns/budget/usage',
                                   body=body, media_type=BUDGET_USAGE_MEDIA)
        return _object(data)

    # -- forecasts ----------------------------------------------------------------------
    async def forecasts(self, subject, region, profile_id, campaigns):
        items = [_bounded_dict(item) for item in _bounded_list(campaigns, 1, 1)]
        data = await self._request(subject, region, profile_id, 'POST', '/sb/forecasts',
                                   body={'campaigns': items}, media_type=FORECAST_MEDIA)
        return _object(data)

    # -- optimization rules ---------------------------------------------------------------
    def _optimization_rule_items(self, items, *, for_update):
        checked = []
        for item in _bounded_list(items, 1, 10):
            if not isinstance(item, dict):
                raise ValueError('SB optimization rule object required')
            if for_update:
                if 'optimizationRuleId' not in item:
                    raise ValueError('SB optimization rule update requires optimizationRuleId')
                allowed = {'optimizationRuleId', 'conditions'}
            else:
                if not {'entityType', 'entityId', 'conditions'} <= set(item):
                    raise ValueError('SB optimization rule create requires entityType, entityId and conditions')
                allowed = {'entityType', 'entityId', 'conditions'}
            if set(item) - allowed:
                raise ValueError('Unsupported SB optimization rule fields')
            out = dict(item)
            if 'conditions' in out:
                out['conditions'] = [_bounded_dict(cond) for cond in _bounded_list(out['conditions'], 1, 1)]
            checked.append(out)
        return checked

    async def create_optimization_rules(self, subject, region, profile_id, rules, before_send=None):
        body = {'optimizationRules': self._optimization_rule_items(rules, for_update=False)}
        data = await self._request(subject, region, profile_id, 'POST', '/sb/rules/optimization',
                                   body=body, media_type=RULE_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'optimizationRules', 'optimizationRuleId', body['optimizationRules'], creating=True)

    async def update_optimization_rules(self, subject, region, profile_id, rules, before_send=None):
        body = {'optimizationRules': self._optimization_rule_items(rules, for_update=True)}
        data = await self._request(subject, region, profile_id, 'PUT', '/sb/rules/optimization',
                                   body=body, media_type=RULE_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'optimizationRules', 'optimizationRuleId', body['optimizationRules'])

    def _rule_associations(self, items):
        checked = []
        for item in _bounded_list(items, 1, 10):
            if not isinstance(item, dict) or set(item) != {'entityType', 'entityId', 'optimizationRuleId'}:
                raise ValueError('SB optimization rule association requires entityType, entityId and optimizationRuleId')
            checked.append({'entityType': _sb_id(item['entityType']), 'entityId': _sb_id(item['entityId']),
                            'optimizationRuleId': _sb_id(item['optimizationRuleId'])})
        return checked

    async def associate_optimization_rules(self, subject, region, profile_id, associations, before_send=None):
        body = {'optimizationRuleAssociations': self._rule_associations(associations)}
        data = await self._request(subject, region, profile_id, 'POST', '/sb/rules/optimization/associate',
                                   body=body, media_type=RULE_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'optimizationRuleAssociations', 'optimizationRuleId',
                                   body['optimizationRuleAssociations'], creating=True)

    async def list_optimization_rules(self, subject, region, profile_id, *, entity_filter=None,
                                      rule_ids=None, max_results=100, next_token=None):
        body = {}
        if entity_filter is not None:
            body['entityFilter'] = _bounded_dict(entity_filter)
        if rule_ids is not None:
            body['optimizationRuleIdFilter'] = {'include': _id_filter(rule_ids)}
        return await self._list_call(subject, region, profile_id, '/sb/rules/optimization/list',
                                     RULE_MEDIA, 'optimizationRules', body, max_results, next_token)

    async def disassociate_optimization_rules(self, subject, region, profile_id, associations, before_send=None):
        body = {'optimizationRuleDisassociations': self._rule_associations(associations)}
        data = await self._request(subject, region, profile_id, 'POST', '/sb/rules/optimization/disassociate',
                                   body=body, media_type=RULE_MEDIA, before_send=before_send)
        return self._bulk_outcomes(data, 'optimizationRuleDisassociations', 'optimizationRuleId',
                                   body['optimizationRuleDisassociations'], creating=True)

    # -- legacy migration -------------------------------------------------------------------
    async def create_migration_job(self, subject, region, profile_id, campaign_ids, *, staged=None,
                                   new_campaign_state=None, before_send=None):
        body = {'campaignIds': [_sb_id(value) for value in _bounded_list(campaign_ids, 0, 1000)]}
        if staged is not None:
            if not isinstance(staged, bool):
                raise ValueError('SB staged migration flag must be boolean')
            body['isStagedMigration'] = staged
        if new_campaign_state is not None:
            body['newCampaignState'] = _sb_id(new_campaign_state)
        data = await self._request(subject, region, profile_id, 'POST', '/sb/v4/legacyCampaigns/migrationJob',
                                   body=body, media_type=MIGRATION_MEDIA, before_send=before_send)
        data = _object(data)
        if 'jobId' not in data:
            raise UncertainWrite('invalid_sb_migration_job_response')
        return data

    async def migration_job_results(self, subject, region, profile_id, job_id, *, next_token=None):
        body = {'jobId': _sb_id(job_id)}
        if next_token is not None:
            _, body['nextToken'] = _page(100, next_token)
        data = await self._request(subject, region, profile_id, 'POST', '/sb/v4/legacyCampaigns/migrationJob/results',
                                   body=body, media_type=MIGRATION_MEDIA)
        return _object(data)

    async def migration_job_status(self, subject, region, profile_id, job_id):
        data = await self._request(subject, region, profile_id, 'POST', '/sb/v4/legacyCampaigns/migrationJob/status',
                                   body={'jobId': _sb_id(job_id)}, media_type=MIGRATION_MEDIA)
        return _object(data)

    async def overall_migration_results(self, subject, region, profile_id, *, next_token=None):
        body = {}
        if next_token is not None:
            _, body['nextToken'] = _page(100, next_token)
        data = await self._request(subject, region, profile_id, 'POST',
                                   '/sb/v4/legacyCampaigns/overallMigrationResults',
                                   body=body, media_type=MIGRATION_MEDIA)
        return _object(data)

    async def list_migrations(self, subject, region, profile_id, *, campaign_ids=None, ad_group_ids=None,
                              ad_ids=None, ad_states=None, migration_statuses=None, max_results=100, next_token=None):
        body = _filter_body(campaign_ids=campaign_ids, ad_group_ids=ad_group_ids, ad_ids=ad_ids,
                            ad_states=ad_states, migration_statuses=migration_statuses)
        max_results, next_token = _page(max_results, next_token)
        body['maxResults'] = max_results
        if next_token is not None:
            body['nextToken'] = next_token
        data = await self._request(subject, region, profile_id, 'POST', '/sb/v4/migrations/list',
                                   body=body, media_type=AD_MIGRATION_MEDIA)
        return _object(data)
