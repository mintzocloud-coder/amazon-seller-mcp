"""Profile-scoped Sponsored Products adapter; no credentials or profile grants from callers.

Gateway owns fixed regional destinations, OAuth and quotas. Mutations run once and
return per-item acceptance; durable orchestration and later read-back belong to
the worker. A POST /list is read-only, but this module never retries it either.
"""
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP, localcontext
import gzip
import io
import json
import math
import re
from urllib.parse import urlsplit
from uuid import UUID

from .errors import Rejected, UncertainWrite


# Local ceilings are deliberately lower than provider bulk limits. They are not
# claims about Amazon's account-specific bid limits or service quota entitlement.
@dataclass(frozen=True)
class AdsLimits:
    max_daily_budget: object = 1000
    max_bid: object = 10
    max_batch: int = 100

    def __post_init__(self):
        _money(self.max_daily_budget, Decimal('1000000'))
        _money(self.max_bid, Decimal('10000'))
        if type(self.max_batch) is not int or not 1 <= self.max_batch <= 100:
            raise ValueError('Ads batch limit must be 1 to 100')


@dataclass(frozen=True)
class ReportDownloadContract:
    # Signed URLs are bearer secrets and intentionally absent from repr/status.
    url: str = field(repr=False)
    expires_at: datetime
    max_compressed_bytes: int = 10_000_000
    max_uncompressed_bytes: int = 50_000_000
    follow_redirects: bool = False
    send_authorization: bool = False
    format: str = 'GZIP_JSON'


ENTITIES = {
    'campaigns': ('campaigns', 'campaignId', 'spCampaign', 'campaignIdFilter'),
    'adGroups': ('adGroups', 'adGroupId', 'spAdGroup', 'adGroupIdFilter'),
    'keywords': ('keywords', 'keywordId', 'spKeyword', 'keywordIdFilter'),
    'targets': ('targetingClauses', 'targetId', 'spTargetingClause', 'targetIdFilter'),
}
# Exact campaign-create key contract enforced by create_advertising_campaign.
# State is never accepted here: the backend always creates campaigns PAUSED,
# so a caller-supplied 'state' (or any other key) fails validation instead
# of being silently ignored. This set is the single source of truth for the
# tool schema description and the validation below.
CREATE_CAMPAIGN_KEYS = {'name', 'daily_budget', 'targeting_type', 'start_date'}
CREATE_CAMPAIGN_OPTIONAL_KEYS = {'dynamic_bidding'}


def validate_create_campaign_keys(campaign):
    """Fail closed unless campaign carries exactly the documented keys."""
    if not isinstance(campaign, dict) or not CREATE_CAMPAIGN_KEYS <= set(campaign) <= CREATE_CAMPAIGN_KEYS | CREATE_CAMPAIGN_OPTIONAL_KEYS:
        raise ValueError('Campaign fields required')
REPORT_MEDIA = 'application/vnd.createasyncreportrequest.v3+json'
REPORT_CREATE_ACCEPT = 'application/vnd.createasyncreportresponse.v3+json'
REPORT_GET_ACCEPT = 'application/vnd.getasyncreportresponse.v3+json'
REPORT_COLUMNS = ['date', 'campaignId', 'campaignName', 'impressions', 'clicks', 'cost', 'purchases14d', 'sales14d', 'campaignBudgetCurrencyCode']
KEYWORD_REPORT_COLUMNS = ['keywordId', 'campaignId', 'adGroupId', 'date', 'cost', 'sales14d',
                          'purchases14d', 'clicks', 'impressions', 'campaignBudgetCurrencyCode', 'matchType']

# Sponsored Products portfolio API (per the Ads guides bundle: POST
# /portfolios, POST /portfolios/list, POST /portfolios/budget/usage,
# PUT /portfolios). Policy tokens are exactly as the guide spells them:
# DATE_RANGE in the create sample, NO_CAP in the budget-policy prose,
# monthlyRecurring in the same prose (casing asymmetry is the doc's).
PORTFOLIO_LIST_ACCEPT = 'application/vnd.spPortfolio.v3+json'
PORTFOLIO_USAGE_ACCEPT = 'application/vnd.portfoliobudgetusage.v1+json'
PORTFOLIO_POLICIES = {'DATE_RANGE', 'NO_CAP', 'monthlyRecurring'}
PORTFOLIO_STATES = {'ENABLED', 'PAUSED'}


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError('Finite decimal required')
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError('Finite decimal required') from exc
    if not result.is_finite():
        raise ValueError('Finite decimal required')
    return result


def _money(value, maximum, minimum=Decimal('.01')):
    result = _number(value)
    if not minimum <= result <= _number(maximum) or result != result.quantize(Decimal('.01')):
        raise ValueError('Amount outside configured limits or precision')
    return float(result)


def _id(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)) or not re.fullmatch(r'[0-9]{1,30}', str(value)):
        raise ValueError('Numeric Amazon identifier required')
    return str(value)


def _date(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError('ISO date required')
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError('ISO date required') from exc


def _report_id(value):
    if not isinstance(value, str):
        raise ValueError('Report UUID required')
    try:
        parsed = UUID(value)
    except (ValueError, AttributeError) as exc:
        raise ValueError('Report UUID required') from exc
    if str(parsed) != value.lower():
        raise ValueError('Canonical report UUID required')
    return str(parsed)


def _media(entity):
    return 'application/vnd.' + ENTITIES[entity][2] + '.v3+json'


def _portfolio_budget(budget):
    if not isinstance(budget, dict) or set(budget) - {'amount', 'currencyCode', 'policy', 'startDate', 'endDate'}:
        raise ValueError('Unsupported portfolio budget fields')
    if 'policy' not in budget:
        raise ValueError('Portfolio budget requires a policy')
    if budget['policy'] not in PORTFOLIO_POLICIES:
        raise ValueError('Unsupported portfolio budget policy')
    item = {'policy': budget['policy']}
    # NO_CAP carries no cap, so amount/currency are optional there; the
    # DATE_RANGE sample carries all three, and monthlyRecurring renews a
    # stated amount, so both require amount and currencyCode.
    if budget['policy'] != 'NO_CAP':
        if 'amount' not in budget or 'currencyCode' not in budget:
            raise ValueError('Portfolio budget requires amount and currencyCode')
    if 'amount' in budget:
        amount = _number(budget['amount'])
        if amount <= 0:
            raise ValueError('Portfolio budget amount must be positive')
        item['amount'] = float(amount)
    if 'currencyCode' in budget:
        if not isinstance(budget['currencyCode'], str) or not re.fullmatch(r'[A-Z]{3}', budget['currencyCode']):
            raise ValueError('Portfolio currencyCode must be a 3-letter code')
        item['currencyCode'] = budget['currencyCode']
    if budget['policy'] == 'DATE_RANGE':
        if 'startDate' not in budget or 'endDate' not in budget:
            raise ValueError('DATE_RANGE portfolio budget requires startDate and endDate')
    for key in ('startDate', 'endDate'):
        if key in budget:
            _date(budget[key])
            item[key] = budget[key]
    return item


def _validate_portfolios(portfolios, *, for_update=False):
    if not isinstance(portfolios, list) or not 1 <= len(portfolios) <= 100:
        raise ValueError('1 to 100 portfolios required')
    allowed = {'portfolioId', 'name', 'state', 'budget', 'budgetControls'} if for_update else {'name', 'state', 'budget'}
    result = []
    for row in portfolios:
        if not isinstance(row, dict) or set(row) - allowed:
            raise ValueError('Unsupported portfolio fields')
        item = {}
        if for_update:
            if 'portfolioId' not in row:
                raise ValueError('Portfolio update requires portfolioId')
            item['portfolioId'] = _id(row['portfolioId'])
        if 'name' in row:
            if not isinstance(row['name'], str) or not row['name'].strip():
                raise ValueError('Portfolio name required')
            item['name'] = row['name'].strip()
        if 'state' in row:
            if row['state'] not in PORTFOLIO_STATES:
                raise ValueError('Supported portfolio states are ENABLED and PAUSED')
            item['state'] = row['state']
        if 'budget' in row:
            item['budget'] = _portfolio_budget(row['budget'])
        if 'budgetControls' in row:
            controls = row['budgetControls']
            if (not isinstance(controls, dict) or set(controls) != {'campaignUnspentBudgetSharing'}
                    or not isinstance(controls['campaignUnspentBudgetSharing'], dict)
                    or set(controls['campaignUnspentBudgetSharing']) != {'featureState'}
                    or controls['campaignUnspentBudgetSharing']['featureState'] not in {'ENABLED', 'DISABLED'}):
                raise ValueError('Unsupported portfolio budgetControls')
            item['budgetControls'] = controls
        if for_update and len(item) < 2:
            raise ValueError('Portfolio update requires a field to change')
        if not for_update and 'name' not in item:
            raise ValueError('Portfolio create requires a name')
        result.append(item)
    return result


def _portfolio_outcomes(data, portfolios, *, creating):
    if not isinstance(data, dict) or not isinstance(data.get('portfolios'), dict):
        raise UncertainWrite('invalid_ads_portfolio_response')
    container = data['portfolios']
    results = [{'index': index, 'entity_id': None, 'status': 'needs_reconciliation'}
               for index in range(len(portfolios))]
    seen = set()
    for category in ('success', 'error'):
        entries = container.get(category, [])
        if not isinstance(entries, list) or len(entries) > len(portfolios):
            raise UncertainWrite('invalid_ads_portfolio_response')
        for item in entries:
            if not isinstance(item, dict):
                raise UncertainWrite('invalid_ads_portfolio_response')
            index = item.get('index')
            if type(index) is not int or not 0 <= index < len(portfolios) or index in seen:
                raise UncertainWrite('invalid_ads_portfolio_result_index')
            seen.add(index)
            identifier = item.get('portfolioId')
            if category == 'success':
                if identifier is None:
                    raise UncertainWrite('invalid_ads_portfolio_result_identity')
                try:
                    identifier = _id(identifier)
                except ValueError as exc:
                    raise UncertainWrite('invalid_ads_portfolio_result_identity') from exc
                if not creating and identifier != portfolios[index]['portfolioId']:
                    raise UncertainWrite('ads_portfolio_result_identity_mismatch')
                results[index]['entity_id'] = identifier
                results[index]['status'] = 'submitted'
            else:
                results[index]['status'] = 'rejected'
                code = item.get('code', 'PROVIDER_REJECTED')
                results[index]['code'] = code if isinstance(code, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', code) else 'PROVIDER_REJECTED'
    return {'results': results, 'readback_required': any(row['status'] != 'rejected' for row in results)}


def _validate_placement_bidding(value):
    """Placement bid boosts (SP API example + no-code bulksheets entity).

    Entries are {percentage, placement}. Placement must use the API-style
    PLACEMENT_* shape (the Knowledge Hub SP example shows
    PLACEMENT_PRODUCT_PAGE; the bulksheets doc shows the same concept as
    placementTop / PLACEMENT TOP). No percentage cap is claimed — Amazon
    enforces its own and per-item rejection reports it.
    """
    if not isinstance(value, list) or not 1 <= len(value) <= 100:
        raise ValueError('Bounded nonempty placement bidding required')
    result = []
    for entry in value:
        if not isinstance(entry, dict) or set(entry) != {'percentage', 'placement'}:
            raise ValueError('Placement bid entry requires percentage and placement')
        percentage = _number(entry['percentage'])
        if not percentage.is_finite() or percentage <= 0:
            raise ValueError('Placement bid percentage must be positive')
        placement = entry['placement']
        if not isinstance(placement, str) or not re.fullmatch(r'PLACEMENT_[A-Z_]+', placement):
            raise ValueError('Placement must be an API-style PLACEMENT_* value')
        result.append({'percentage': float(percentage), 'placement': placement})
    return result


def _validate_dynamic_bidding(value):
    """Campaign dynamic bidding: audience boosts and/or placement boosts."""
    if not isinstance(value, dict) or not value or set(value) - {'shopperCohortBidding', 'placementBidding'}:
        raise ValueError('Campaign dynamic bidding supports shopperCohortBidding and placementBidding only')
    result = {}
    if 'shopperCohortBidding' in value:
        result['shopperCohortBidding'] = _validate_shopper_cohort_bidding(value['shopperCohortBidding'])
    if 'placementBidding' in value:
        result['placementBidding'] = _validate_placement_bidding(value['placementBidding'])
    return result


def _validate_shopper_cohort_bidding(value):
    """SP audience bid boosting (Knowledge Hub bid-boosting guide).
    Only the documented shape is accepted: AUDIENCE_SEGMENT cohorts of
    SPONSORED_ADS_AMC segments with a positive boost percentage. No upper
    percentage bound is claimed — the doc shows 20 (SP) without stating a
    cap, so Amazon enforces its own and per-item rejection reports it.
    """
    if not isinstance(value, list) or not 1 <= len(value) <= 100:
        raise ValueError('Bounded nonempty shopper cohort bidding required')
    result = []
    for entry in value:
        if not isinstance(entry, dict) or set(entry) != {'audienceSegments', 'percentage', 'shopperCohortType'}:
            raise ValueError('Shopper cohort entry requires audienceSegments, percentage and shopperCohortType')
        if entry['shopperCohortType'] != 'AUDIENCE_SEGMENT':
            raise ValueError('Supported shopper cohort type is AUDIENCE_SEGMENT')
        percentage = _number(entry['percentage'])
        if not percentage.is_finite() or percentage <= 0:
            raise ValueError('Bid boost percentage must be positive')
        segments = entry['audienceSegments']
        if not isinstance(segments, list) or not 1 <= len(segments) <= 100:
            raise ValueError('Bounded nonempty audience segments required')
        checked = []
        for segment in segments:
            if not isinstance(segment, dict) or set(segment) != {'audienceId', 'audienceSegmentType'}:
                raise ValueError('Audience segment requires audienceId and audienceSegmentType')
            if segment['audienceSegmentType'] != 'SPONSORED_ADS_AMC':
                raise ValueError('Supported audience segment type is SPONSORED_ADS_AMC')
            checked.append({'audienceId': _id(segment['audienceId']), 'audienceSegmentType': 'SPONSORED_ADS_AMC'})
        result.append({'audienceSegments': checked, 'percentage': float(percentage), 'shopperCohortType': 'AUDIENCE_SEGMENT'})
    return result


class AdsOps:
    def __init__(self, store, gateway, config, *, allowed_profiles=None, limits=None, download_hosts=()):
        self.store = store
        self.gateway = gateway
        self.config = config
        self.allowed_profiles = allowed_profiles or (lambda subject, region: {})
        self.limits = limits or AdsLimits()
        if not isinstance(download_hosts, (list, tuple, set, frozenset)) or len(download_hosts) > 100:
            raise ValueError('Bounded exact download host sequence required')
        self.download_hosts = frozenset(self._download_host(host) for host in download_hosts)

    @staticmethod
    def _download_host(host):
        if not isinstance(host, str) or len(host) > 253 or '..' in host:
            raise ValueError('Exact lowercase AWS storage hostname required')
        cloudfront = r'[a-z0-9][a-z0-9-]{0,62}\.cloudfront\.net'
        s3 = r'(?:[a-z0-9][a-z0-9.-]{0,61}\.)?s3(?:[.-](?:[a-z]{2}(?:-gov)?-[a-z]+-\d|external-1))?\.amazonaws\.com'
        if not (re.fullmatch(cloudfront, host) or re.fullmatch(s3, host)):
            raise ValueError('Exact AWS S3 or CloudFront report hostname required')
        return host

    def _authorized(self, subject, region, profile_id=None):
        if region not in {'NA', 'EU', 'FE'}:
            raise ValueError('Unknown Ads region')
        c = self.config
        if not getattr(c, 'ads_enabled', False) or not getattr(c, 'ads_id', '') or not getattr(c, 'ads_secret', ''):
            raise Rejected('ads_approval_or_configuration_pending')
        who = self.store.identity(subject)
        if not any(row['provider'] == 'ads' and row['region'] == region and row['active']
                   for row in self.store.connections(subject)):
            raise Rejected('ads_connection_required')
        mapping = self.allowed_profiles(subject, region)
        if not isinstance(mapping, dict):
            raise Rejected('ads_profile_ownership_unverified')
        verified = {}
        for key, metadata in mapping.items():
            if not isinstance(metadata, dict):
                continue
            if metadata.get('company') != who['company'] or metadata.get('region') != region:
                continue
            try:
                identifier = _id(key)
            except ValueError:
                continue
            if not re.fullmatch(r'[A-Z]{3}', metadata.get('currency', '')):
                continue
            verified[identifier] = metadata
        if profile_id is None:
            return verified
        identifier = _id(profile_id)
        if identifier not in verified:
            raise Rejected('ads_profile_ownership_unverified')
        return verified[identifier]

    async def _request(self, subject, region, profile_id, method, path, *, body=None, media_type='application/json', accept_type=None, before_send=None, params=None):
        self._authorized(subject, region, profile_id)
        def check():
            self._authorized(subject, region, profile_id)
            if before_send is not None:
                before_send()
        kwargs = {'media_type': media_type, 'before_send': check}
        if accept_type is not None:
            kwargs['accept_type'] = accept_type
        if params is not None:
            kwargs['params'] = params
        if profile_id is not None:
            kwargs['profile'] = _id(profile_id)
        if body is not None:
            kwargs['body'] = body
        return await self.gateway.request(subject, 'ads', region, method, path, **kwargs)

    async def profiles(self, subject, region):
        allowed = self._authorized(subject, region)
        data = await self._request(subject, region, None, 'GET', '/v2/profiles')
        if not isinstance(data, list):
            raise Rejected('invalid_ads_profile_response')
        profiles = []
        for item in data[:10000]:
            if not isinstance(item, dict):
                continue
            try:
                identifier = _id(item.get('profileId'))
            except ValueError:
                continue
            if identifier in allowed and item.get('currencyCode') == allowed[identifier]['currency']:
                # AccountInfo can contain advertiser details outside the selected company.
                profiles.append({'profileId': identifier, 'countryCode': item.get('countryCode'),
                                 'currencyCode': item['currencyCode']})
        return {'profiles': profiles, 'ownership_verified': True}

    async def _list(self, subject, region, profile_id, entity, *, ids=None, max_results=100, next_token=None):
        if type(max_results) is not int or not 1 <= max_results <= 100:
            raise ValueError('Page size must be 1 to 100')
        body = {'maxResults': max_results}
        if ids is not None:
            if not isinstance(ids, list) or not 1 <= len(ids) <= 100:
                raise ValueError('1 to 100 entity IDs required')
            identifiers = [_id(value) for value in ids]
            if len(set(identifiers)) != len(identifiers):
                raise ValueError('Duplicate entity IDs')
            body[ENTITIES[entity][3]] = {'include': identifiers}
        if next_token is not None:
            if not isinstance(next_token, str) or not 1 <= len(next_token) <= 4096:
                raise ValueError('Bounded pagination token required')
            body['nextToken'] = next_token
        data = await self._request(subject, region, profile_id, 'POST', '/sp/' + entity + '/list',
                                   body=body, media_type=_media(entity))
        key = ENTITIES[entity][0]
        if not isinstance(data, dict) or not isinstance(data.get(key), list) or len(data[key]) > max_results:
            raise Rejected('invalid_ads_list_response')
        token = data.get('nextToken')
        if token is not None and (not isinstance(token, str) or len(token) > 4096):
            raise Rejected('invalid_ads_page_token')
        return {key: data[key], 'nextToken': token}

    async def list_campaigns(self, subject, region, profile_id, *, campaign_ids=None, max_results=100, next_token=None):
        return await self._list(subject, region, profile_id, 'campaigns', ids=campaign_ids, max_results=max_results, next_token=next_token)

    async def list_ad_groups(self, subject, region, profile_id, *, ad_group_ids=None, max_results=100, next_token=None):
        return await self._list(subject, region, profile_id, 'adGroups', ids=ad_group_ids, max_results=max_results, next_token=next_token)

    async def list_keywords(self, subject, region, profile_id, *, keyword_ids=None, max_results=100, next_token=None):
        return await self._list(subject, region, profile_id, 'keywords', ids=keyword_ids, max_results=max_results, next_token=next_token)

    async def list_targets(self, subject, region, profile_id, *, target_ids=None, max_results=100, next_token=None):
        return await self._list(subject, region, profile_id, 'targets', ids=target_ids, max_results=max_results, next_token=next_token)

    async def create_portfolios(self, subject, region, profile_id, portfolios, before_send=None):
        validated = _validate_portfolios(portfolios)
        data = await self._request(subject, region, profile_id, 'POST', '/portfolios',
                                   body={'portfolios': validated}, before_send=before_send)
        return _portfolio_outcomes(data, validated, creating=True)

    async def list_portfolios(self, subject, region, profile_id, portfolio_ids=None):
        body = {}
        if portfolio_ids is not None:
            if not isinstance(portfolio_ids, list) or not 1 <= len(portfolio_ids) <= 100:
                raise ValueError('1 to 100 portfolio IDs required')
            identifiers = [_id(value) for value in portfolio_ids]
            if len(set(identifiers)) != len(identifiers):
                raise ValueError('Duplicate portfolio IDs')
            body = {'portfolioIdFilter': {'include': identifiers}}
        data = await self._request(subject, region, profile_id, 'POST', '/portfolios/list',
                                   body=body, accept_type=PORTFOLIO_LIST_ACCEPT)
        if not isinstance(data, dict) or not isinstance(data.get('portfolios'), list):
            raise Rejected('invalid_ads_portfolio_list_response')
        return {'portfolios': data['portfolios'], 'totalResults': data.get('totalResults')}

    async def portfolio_budget_usage(self, subject, region, profile_id, portfolio_ids):
        if not isinstance(portfolio_ids, list) or not 1 <= len(portfolio_ids) <= 100:
            raise ValueError('1 to 100 portfolio IDs required')
        identifiers = [_id(value) for value in portfolio_ids]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError('Duplicate portfolio IDs')
        data = await self._request(subject, region, profile_id, 'POST', '/portfolios/budget/usage',
                                   body={'portfolioIds': identifiers}, accept_type=PORTFOLIO_USAGE_ACCEPT)
        if not isinstance(data, dict) or not isinstance(data.get('success'), list):
            raise Rejected('invalid_ads_portfolio_usage_response')
        rows = []
        for item in data['success']:
            if not isinstance(item, dict):
                raise Rejected('invalid_ads_portfolio_usage_response')
            try:
                identifier = _id(item.get('portfolioId'))
                budget = _number(item.get('budget'))
                percent = _number(item.get('budgetUsagePercent'))
            except (ValueError, TypeError) as exc:
                raise Rejected('invalid_ads_portfolio_usage_response') from exc
            rows.append({'index': item.get('index'), 'portfolioId': identifier, 'budget': float(budget),
                         'budgetUsagePercent': float(percent),
                         'usageUpdatedTimestamp': item.get('usageUpdatedTimestamp')})
        errors = data.get('error', [])
        if not isinstance(errors, list):
            raise Rejected('invalid_ads_portfolio_usage_response')
        return {'usage': rows, 'errors': errors}

    async def update_portfolios(self, subject, region, profile_id, portfolios, before_send=None):
        validated = _validate_portfolios(portfolios, for_update=True)
        data = await self._request(subject, region, profile_id, 'PUT', '/portfolios',
                                   body={'portfolios': validated}, before_send=before_send)
        return _portfolio_outcomes(data, validated, creating=False)

    def _changes(self, entity, changes):
        if not isinstance(changes, list) or not 1 <= len(changes) <= self.limits.max_batch:
            raise ValueError('Bounded nonempty Ads changes required')
        id_key = ENTITIES[entity][1]
        monetary = 'budget' if entity == 'campaigns' else ('defaultBid' if entity == 'adGroups' else 'bid')
        allowed = {id_key, monetary, 'state'} | ({'dynamicBidding'} if entity == 'campaigns' else set())
        result = []
        seen = set()
        for change in changes:
            if not isinstance(change, dict) or set(change) - allowed or len(change) < 2:
                raise ValueError('Unsupported Ads update fields')
            identifier = _id(change.get(id_key))
            if identifier in seen:
                raise ValueError('Duplicate entity mutation')
            seen.add(identifier)
            item = {id_key: identifier}
            if 'state' in change:
                if change['state'] not in {'ENABLED', 'PAUSED'}:
                    raise ValueError('Supported mutable states are ENABLED and PAUSED')
                item['state'] = change['state']
            if 'dynamicBidding' in change:
                item['dynamicBidding'] = _validate_dynamic_bidding(change['dynamicBidding'])
            if monetary in change:
                # Amazon Ads API overview: SP daily budgets start at 1.00 and SP
                # bids at 0.02 in every marketplace, so these universal floors
                # reject only values Amazon would reject everywhere. The local
                # ceilings above stay deliberately stricter than Amazon's.
                floor = Decimal('1') if entity == 'campaigns' else Decimal('0.02')
                amount = _money(change[monetary], self.limits.max_daily_budget if entity == 'campaigns' else self.limits.max_bid, floor)
                item[monetary] = {'budgetType': 'DAILY', 'budget': amount} if entity == 'campaigns' else amount
            result.append(item)
        return result

    def _outcomes(self, entity, data, changes, *, creating=False):
        key, id_key, _, _ = ENTITIES[entity]
        if not isinstance(data, dict) or not isinstance(data.get(key), dict):
            raise UncertainWrite('invalid_ads_mutation_response')
        container = data[key]
        results = [{'index': index, 'entity_id': change.get(id_key), 'status': 'needs_reconciliation'}
                   for index, change in enumerate(changes)]
        seen = set()
        for category in ('success', 'error'):
            entries = container.get(category, [])
            if not isinstance(entries, list) or len(entries) > len(changes):
                raise UncertainWrite('invalid_ads_mutation_response')
            for item in entries:
                if not isinstance(item, dict):
                    raise UncertainWrite('invalid_ads_mutation_response')
                index = item.get('index')
                if type(index) is not int or not 0 <= index < len(changes) or index in seen:
                    raise UncertainWrite('invalid_ads_result_index')
                seen.add(index)
                identifier = item.get(id_key)
                if identifier is not None:
                    try:
                        identifier = _id(identifier)
                    except ValueError as exc:
                        raise UncertainWrite('invalid_ads_result_identity') from exc
                    if not creating and identifier != changes[index][id_key]:
                        raise UncertainWrite('ads_result_identity_mismatch')
                if category == 'success' and identifier is None:
                    continue
                results[index]['entity_id'] = identifier or changes[index].get(id_key)
                results[index]['status'] = 'submitted' if category == 'success' else 'rejected'
                if category == 'error':
                    code = item.get('code', 'PROVIDER_REJECTED')
                    results[index]['code'] = code if isinstance(code, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', code) else 'PROVIDER_REJECTED'
        return {'results': results, 'readback_required': any(row['status'] != 'rejected' for row in results)}

    async def create_campaign(self, subject, region, profile_id, *, name, daily_budget, targeting_type, start_date, dynamic_bidding=None, before_send=None):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 128 or any(ord(c) < 32 for c in name):
            raise ValueError('Campaign name required, maximum 128 characters')
        if targeting_type not in {'AUTO', 'MANUAL'}:
            raise ValueError('Targeting type must be AUTO or MANUAL')
        _date(start_date)
        bidding = {'strategy': 'MANUAL'}
        if dynamic_bidding is not None:
            bidding.update(_validate_dynamic_bidding(dynamic_bidding))
        item = {'name': name.strip(), 'targetingType': targeting_type, 'state': 'PAUSED',
                'startDate': start_date, 'budget': {'budgetType': 'DAILY', 'budget': _money(daily_budget, self.limits.max_daily_budget, Decimal('1'))},
                'dynamicBidding': bidding}
        data = await self._request(subject, region, profile_id, 'POST', '/sp/campaigns',
                                   body={'campaigns': [item]}, media_type=_media('campaigns'), before_send=before_send)
        return self._outcomes('campaigns', data, [item], creating=True)

    async def _update(self, subject, region, profile_id, entity, changes, before_send=None):
        validated = self._changes(entity, changes)
        data = await self._request(subject, region, profile_id, 'PUT', '/sp/' + entity,
                                   body={ENTITIES[entity][0]: validated}, media_type=_media(entity), before_send=before_send)
        return self._outcomes(entity, data, validated)

    async def update_campaigns(self, subject, region, profile_id, changes, before_send=None):
        return await self._update(subject, region, profile_id, 'campaigns', changes, before_send)

    async def update_ad_groups(self, subject, region, profile_id, changes, before_send=None):
        return await self._update(subject, region, profile_id, 'adGroups', changes, before_send)

    async def update_keywords(self, subject, region, profile_id, changes, before_send=None):
        return await self._update(subject, region, profile_id, 'keywords', changes, before_send)

    async def update_targets(self, subject, region, profile_id, changes, before_send=None):
        return await self._update(subject, region, profile_id, 'targets', changes, before_send)

    async def verify_updates(self, subject, region, profile_id, entity, changes):
        if entity not in ENTITIES:
            raise ValueError('Unsupported Ads entity')
        expected = self._changes(entity, changes)
        key, id_key, _, _ = ENTITIES[entity]
        data = await self._list(subject, region, profile_id, entity, ids=[item[id_key] for item in expected])
        by_id = {}
        for item in data[key]:
            if not isinstance(item, dict):
                raise Rejected('invalid_ads_readback')
            identifier = _id(item.get(id_key))
            if identifier in by_id:
                raise Rejected('duplicate_ads_readback_identity')
            by_id[identifier] = item
        results = []
        for index, item in enumerate(expected):
            observed = by_id.get(item[id_key], {})
            # Provider numbers may be decimal strings; compare Decimal for money.
            matches = bool(observed)
            for field_name, value in item.items():
                actual = observed.get(field_name)
                if field_name == 'dynamicBidding':
                    # Verify only what an update changes: the cohort list and
                    # the placement list. Amazon's stored object also carries
                    # strategy and other bidding fields from creation, which
                    # are not ours to match.
                    try:
                        actual_bidding = actual or {}
                        matches = matches and json.dumps(actual_bidding.get('shopperCohortBidding'), sort_keys=True) == json.dumps(value.get('shopperCohortBidding'), sort_keys=True)
                        matches = matches and json.dumps(actual_bidding.get('placementBidding'), sort_keys=True) == json.dumps(value.get('placementBidding'), sort_keys=True)
                    except (TypeError, ValueError):
                        matches = False
                    continue
                if field_name == 'budget':
                    matches = matches and isinstance(actual, dict) and actual.get('budgetType') == 'DAILY'
                    actual = actual.get('budget') if isinstance(actual, dict) else None
                    value = value['budget']
                if field_name in {'budget', 'bid', 'defaultBid'}:
                    try:
                        matches = matches and _number(actual) == _number(value)
                    except ValueError:
                        matches = False
                else:
                    matches = matches and str(actual) == str(value)
            results.append({'index': index, 'entity_id': item[id_key], 'status': 'succeeded' if matches else 'submitted'})
        return {'results': results, 'readback_required': any(row['status'] != 'succeeded' for row in results)}

    async def create_report(self, subject, region, profile_id, start_date, end_date, *, report_kind='campaigns', today=None, before_send=None):
        today = today or datetime.now(timezone.utc).date()
        start, end = _date(start_date), _date(end_date)
        if start > end or (end - start).days >= 31 or end > today or (today - start).days > 95:
            raise ValueError('Report range must be at most 31 days within 95-day retention')
        if report_kind not in ('campaigns', 'keywords', 'audiences'):
            raise ValueError('Supported report kinds are campaigns, keywords and audiences')
        configuration = {'adProduct': 'SPONSORED_PRODUCTS', 'groupBy': ['campaign'],
                         'columns': REPORT_COLUMNS[:], 'reportTypeId': 'spCampaigns',
                         'timeUnit': 'DAILY', 'format': 'GZIP_JSON'}
        if report_kind == 'audiences':
            # spAudiences (bid-boost segment report) per the Knowledge Hub
            # bid-boosting guide; SUMMARY matches the guide's example.
            configuration.update(groupBy=['campaign_bid_boost_segment'],
                                 columns=['startDate', 'endDate', 'campaignId', 'campaignName', 'segmentName',
                                          'impressions', 'cost', 'campaignStatus', 'campaignBudgetAmount',
                                          'spend', 'sales7d', 'costPerClick', 'clickThroughRate', 'clicks'],
                                 reportTypeId='spAudiences', timeUnit='SUMMARY')
        if report_kind == 'keywords':
            # spKeywords was a closed-beta variant. The current public v3
            # keyword contract is spTargeting with an explicit manual filter.
            configuration.update(groupBy=['targeting'], columns=KEYWORD_REPORT_COLUMNS[:],
                                 reportTypeId='spTargeting',
                                 filters=[{'field': 'keywordType', 'values': ['BROAD', 'PHRASE', 'EXACT']}])
        body = {'startDate': start_date, 'endDate': end_date, 'configuration': configuration}
        data = await self._request(subject, region, profile_id, 'POST', '/reporting/reports',
                                   body=body, media_type=REPORT_MEDIA, accept_type=REPORT_CREATE_ACCEPT, before_send=before_send)
        try:
            identifier = _report_id(data.get('reportId'))
        except (ValueError, AttributeError) as exc:
            raise UncertainWrite('invalid_ads_report_creation_response') from exc
        return {'report_id': identifier, 'status': 'requested'}

    async def _report(self, subject, region, profile_id, report_id):
        identifier = _report_id(report_id)
        data = await self._request(subject, region, profile_id, 'GET', '/reporting/reports/' + identifier,
                                   accept_type=REPORT_GET_ACCEPT)
        if not isinstance(data, dict) or data.get('reportId') != identifier or data.get('status') not in {'PENDING', 'PROCESSING', 'COMPLETED', 'FAILED'}:
            raise Rejected('invalid_ads_report_status')
        return data

    async def report_status(self, subject, region, profile_id, report_id):
        data = await self._report(subject, region, profile_id, report_id)
        return {'report_id': report_id, 'status': data['status'],
                'download_available': data['status'] == 'COMPLETED' and bool(data.get('url'))}

    async def report_download_contract(self, subject, region, profile_id, report_id):
        """Worker-only contract. Never expose URL in an MCP result or log.

        Consumer MUST stream with the byte caps, no auth/cookies, redirects off,
        trust_env=False and a bounded timeout; decode_report enforces expansion.
        Exact allowed S3 hosts are operator configuration, never tool arguments.
        """
        data = await self._report(subject, region, profile_id, report_id)
        if data['status'] != 'COMPLETED':
            raise Rejected('ads_report_not_ready')
        url = data.get('url', '')
        if not isinstance(url, str) or len(url) > 16384 or any(ord(char) < 33 or ord(char) == 127 for char in url) or '\\' in url:
            raise Rejected('invalid_ads_report_location')
        try:
            parts = urlsplit(url)
            valid = (parts.scheme == 'https' and parts.hostname in self.download_hosts and not parts.username
                     and not parts.password and parts.port is None and parts.netloc == parts.hostname
                     and not parts.fragment and bool(parts.path))
            expiry = datetime.fromisoformat(data['urlExpiresAt'].replace('Z', '+00:00'))
            valid = valid and expiry.tzinfo is not None and expiry > datetime.now(timezone.utc)
        except (ValueError, TypeError, KeyError, AttributeError):
            valid = False
        if not valid:
            raise Rejected('invalid_or_expired_ads_report_location')
        return ReportDownloadContract(url=url, expires_at=expiry)


def decode_report(compressed, *, max_compressed_bytes=10_000_000, max_uncompressed_bytes=50_000_000, max_rows=100000):
    """Decode bounded GZIP_JSON report bytes after a safe worker-only download."""
    if not isinstance(compressed, bytes) or len(compressed) > max_compressed_bytes:
        raise ValueError('Report compressed size exceeded')
    if not 1 <= max_compressed_bytes <= 10_000_000 or not 1 <= max_uncompressed_bytes <= 50_000_000 or not 1 <= max_rows <= 100000:
        raise ValueError('Report decoding limits exceeded')
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
            raw = stream.read(max_uncompressed_bytes + 1)
        if len(raw) > max_uncompressed_bytes:
            raise ValueError('Report expansion limit exceeded')
        def reject_constant(value):
            raise ValueError('Nonfinite report value')
        def finite_float(value):
            parsed = float(value)
            if not math.isfinite(parsed):
                raise ValueError('Nonfinite report value')
            return parsed
        data = json.loads(raw, parse_constant=reject_constant, parse_float=finite_float)
    except (OSError, EOFError, UnicodeError, RecursionError) as exc:
        raise ValueError('Invalid GZIP_JSON report') from exc
    if not isinstance(data, list) or len(data) > max_rows or any(not isinstance(row, dict) for row in data):
        raise ValueError('Bounded report row array required')
    return data


def _evidence_currency(currency):
    if not isinstance(currency, str) or not re.fullmatch(r'[A-Z]{3}', currency):
        raise ValueError('Verified profile currency required')


def _evidence_rows(rows):
    if not isinstance(rows, list) or len(rows) > 100000 or any(not isinstance(row, dict) for row in rows):
        raise ValueError('Bounded complete report row array required')


def _evidence_money(value):
    amount = _number(value)
    # Local resource bounds, not provider denomination rules. Twelve fractional
    # places retain sub-cent reporting without unbounded Decimal exponents.
    if amount < 0 or amount > Decimal('1000000000000000') or amount.as_tuple().exponent < -12:
        raise ValueError('Report monetary evidence outside local bounds')
    return amount


def _evidence_count(value):
    if type(value) is not int or not 0 <= value <= 1000000000:
        raise ValueError('Bounded nonnegative report count required')
    return value


def normalize_keyword_report(rows, *, keyword_ids, currency, start_date, end_date):
    """Aggregate a complete, trusted DAILY keyword report, never caller metrics.

    The worker must establish COMPLETED status, report ID, exact request window,
    fresh generation/download time, authorized profile/region and configured
    currency before invoking this pure function. All profile-wide rows are
    validated before selecting the configured subset. Missing keyword-days mean
    no reported activity; no minimum-evidence decision is made here.
    """
    _evidence_rows(rows)
    _evidence_currency(currency)
    start, end = _date(start_date), _date(end_date)
    if start > end or (end - start).days >= 31:
        raise ValueError('Exact report window of 1 to 31 days required')
    if not isinstance(keyword_ids, (list, tuple, set, frozenset)) or not 1 <= len(keyword_ids) <= 100:
        raise ValueError('Bounded configured keyword subset required')
    selected = [_id(identifier) for identifier in keyword_ids]
    if len(set(selected)) != len(selected):
        raise ValueError('Unique configured keyword IDs required')
    aggregates = {identifier: {'clicks': 0, 'cost': Decimal(0), 'sales14d': Decimal(0)} for identifier in selected}
    seen, parents = set(), {}
    required = set(KEYWORD_REPORT_COLUMNS)
    with localcontext() as context:
        context.prec = 50
        for row in rows:
            if not required <= set(row):
                raise ValueError('Complete keyword-report columns required')
            identifier, campaign, group = _id(row['keywordId']), _id(row['campaignId']), _id(row['adGroupId'])
            observed = _date(row['date'])
            if not start <= observed <= end or row['campaignBudgetCurrencyCode'] != currency:
                raise ValueError('Report date or profile currency mismatch')
            match_type = row['matchType']
            if match_type not in ('BROAD', 'PHRASE', 'EXACT'):
                raise ValueError('Manual keyword evidence required')
            parent = (campaign, group, match_type)
            if identifier in parents and parents[identifier] != parent:
                raise ValueError('Keyword report parent identity changed')
            parents[identifier] = parent
            record = (identifier, observed)
            if record in seen:
                raise ValueError('Duplicate keyword and date report row')
            seen.add(record)
            clicks = _evidence_count(row['clicks'])
            _evidence_count(row['impressions'])
            _evidence_count(row['purchases14d'])
            cost, sales = _evidence_money(row['cost']), _evidence_money(row['sales14d'])
            if identifier in aggregates:
                total = aggregates[identifier]
                total['clicks'] = _evidence_count(total['clicks'] + clicks)
                total['cost'] = _evidence_money(total['cost'] + cost)
                total['sales14d'] = _evidence_money(total['sales14d'] + sales)
    return [{'keyword_id': identifier, 'currency': currency, 'start_date': start_date, 'end_date': end_date,
             'clicks': aggregates[identifier]['clicks'], 'cost': str(aggregates[identifier]['cost']),
             'sales14d': str(aggregates[identifier]['sales14d'])} for identifier in sorted(aggregates)]


def normalize_campaign_spend(rows, *, currency, day, fetched_at):
    """Observed report spend, not a real-time auction spend guarantee.

    Call only for a fully downloaded, completed report of this exact trusted
    profile/day. The worker must check freshness and profile/report provenance.
    Empty completed reports yield observed zero; duplicate campaign-days fail.
    """
    _evidence_rows(rows)
    _evidence_currency(currency)
    observed_day = _date(day)
    if isinstance(fetched_at, bool) or not isinstance(fetched_at, (int, float)) or not math.isfinite(fetched_at) or fetched_at < 0:
        raise ValueError('Finite trusted report fetch timestamp required')
    total, seen = Decimal(0), set()
    with localcontext() as context:
        context.prec = 50
        for row in rows:
            if not {'campaignId', 'date', 'cost', 'campaignBudgetCurrencyCode'} <= set(row):
                raise ValueError('Complete campaign spend columns required')
            identifier = _id(row['campaignId'])
            if _date(row['date']) != observed_day or row['campaignBudgetCurrencyCode'] != currency:
                raise ValueError('Report day or profile currency mismatch')
            if identifier in seen:
                raise ValueError('Duplicate campaign and day report row')
            seen.add(identifier)
            total = _evidence_money(total + _evidence_money(row['cost']))
    return {'cost': str(total), 'currency': currency, 'day': day, 'fetched_at': float(fetched_at)}


def plan_bid_change(current_bid, metrics, policy, *, today=None):
    """Pure recommendation. Never sends writes, accepts no secrets.

    Uses only closed, >=14-day-mature metrics, 7+ observed days, a 10% ACOS
    deadband and explicit spend/click/bid/step limits. Report provenance and
    cooldown persistence are worker requirements before autonomous execution.
    """
    today = today or datetime.now(timezone.utc).date()
    start, end = _date(metrics['start_date']), _date(metrics['end_date'])
    current = _number(current_bid)
    minimum, maximum = _number(policy['min_bid']), _number(policy['max_bid'])
    target, step = _number(policy['target_acos']), _number(policy['max_step'])
    min_clicks, min_spend = policy['min_clicks'], _number(policy['min_spend'])
    clicks, cost, sales = metrics['clicks'], _number(metrics['cost']), _number(metrics['sales14d'])
    if not Decimal('.01') <= minimum <= current <= maximum <= Decimal('10000') or not 0 < target <= 1 or not 0 < step <= Decimal('.2'):
        raise ValueError('Invalid bounded optimization policy')
    if type(min_clicks) is not int or not 20 <= min_clicks <= 1000000 or not 0 < min_spend <= 1000000:
        raise ValueError('Meaningful optimization evidence limits required')
    if type(clicks) is not int or clicks < 0 or cost < 0 or sales < 0 or start > end:
        raise ValueError('Invalid optimization metrics')
    hold = {'action': 'hold', 'proposed_bid': float(current)}
    age = (today - end).days
    if age < 14 or age > 60 or (end - start).days < 6 or (end - start).days > 30 or clicks < min_clicks or cost < min_spend:
        return dict(hold, reason='insufficient_mature_evidence')
    ratio = cost / sales if sales > 0 else None
    if ratio is None or ratio > target * Decimal('1.1'):
        proposed = max(minimum, current * (1 - step))
        proposed = proposed.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
        action = 'decrease'
    elif ratio < target * Decimal('.9'):
        proposed = min(maximum, current * (1 + step))
        proposed = proposed.quantize(Decimal('.01'), rounding=ROUND_DOWN)
        action = 'increase'
    else:
        return dict(hold, reason='within_acos_deadband')
    # Quantization must never expand the configured fractional step.
    if proposed == current or abs(proposed - current) > current * step or not minimum <= proposed <= maximum:
        return dict(hold, reason='bid_boundary_or_precision')
    return {'action': action, 'proposed_bid': float(proposed), 'reason': 'mature_acos_rule'}
