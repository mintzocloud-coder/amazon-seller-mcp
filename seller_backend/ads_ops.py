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

# Adapter-only entity spec, deliberately NOT in ENTITIES: ENTITIES is the
# MCP-exposed set guarded by test_entity_enum_matches_backend_exactly, and
# productAds updates are not an MCP tool. The adapter methods resolve
# through _entity_spec so list/update/outcomes still share one code path.
PRODUCT_ADS_ENTITY = ('productAds', 'adId', 'spProductAd', 'adIdFilter')

# SP negative families (Suite S12), also adapter-only and NOT in ENTITIES:
# (path base, response container, media suffix, id key, delete filter key).
# Brands recommendations/search under /sp/negativeTargets are reads and
# belong to targeting discovery (S23), not to these CRUD families.
NEGATIVE_SPECS = {
    'negativeKeywords': ('/sp/negativeKeywords', 'negativeKeywords', 'spNegativeKeyword',
                         'keywordId', 'negativeKeywordIdFilter'),
    'negativeTargets': ('/sp/negativeTargets', 'negativeTargetingClauses', 'spNegativeTargetingClause',
                        'targetId', 'negativeTargetIdFilter'),
    'campaignNegativeKeywords': ('/sp/campaignNegativeKeywords', 'campaignNegativeKeywords',
                                 'spCampaignNegativeKeyword', 'keywordId',
                                 'campaignNegativeKeywordIdFilter'),
    'campaignNegativeTargets': ('/sp/campaignNegativeTargets', 'campaignNegativeTargetingClauses',
                                'spCampaignNegativeTargetingClause', 'targetId',
                                'campaignNegativeTargetIdFilter'),
}


def _entity_spec(entity):
    if entity == 'productAds':
        return PRODUCT_ADS_ENTITY
    return ENTITIES[entity]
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
JSON_MEDIA = 'application/json'
REPORT_CREATE_ACCEPT = 'application/vnd.createasyncreportresponse.v3+json'
REPORT_GET_ACCEPT = 'application/vnd.getasyncreportresponse.v3+json'
REPORT_COLUMNS = ['date', 'campaignId', 'campaignName', 'impressions', 'clicks', 'cost', 'purchases14d', 'sales14d', 'campaignBudgetCurrencyCode']
SB_CAMPAIGN_REPORT_COLUMNS = ['addToCart', 'addToCartClicks', 'addToCartRate', 'brandedSearches',
    'brandedSearchesClicks', 'campaignBudgetAmount', 'campaignBudgetCurrencyCode', 'campaignBudgetType',
    'campaignId', 'campaignName', 'campaignRuleBasedBudgetAmount', 'campaignStatus', 'clicks', 'cost',
    'costType', 'date', 'detailPageViews', 'detailPageViewsClicks', 'eCPAddToCart', 'endDate', 'impressions',
    'newToBrandDetailPageViewRate', 'newToBrandDetailPageViews', 'newToBrandDetailPageViewsClicks',
    'newToBrandECPDetailPageView', 'newToBrandPurchases', 'newToBrandPurchasesClicks',
    'newToBrandPurchasesPercentage', 'newToBrandPurchasesRate', 'newToBrandSales', 'newToBrandSalesClicks',
    'newToBrandSalesPercentage', 'newToBrandUnitsSold', 'newToBrandUnitsSoldClicks',
    'newToBrandUnitsSoldPercentage', 'purchases', 'purchasesClicks', 'purchasesPromoted', 'sales', 'salesClicks',
    'salesPromoted', 'startDate', 'topOfSearchImpressionShare', 'unitsSold', 'unitsSoldClicks',
    'video5SecondViewRate', 'video5SecondViews', 'videoCompleteViews', 'videoFirstQuartileViews',
    'videoMidpointViews', 'videoThirdQuartileViews', 'videoUnmutes', 'viewClickThroughRate', 'viewabilityRate',
    'viewableImpressions']
SB_ADGROUP_REPORT_COLUMNS = ['adGroupId', 'adGroupName', 'adStatus', 'addToCart', 'addToCartClicks',
    'addToCartRate', 'brandedSearches', 'brandedSearchesClicks', 'campaignBudgetAmount',
    'campaignBudgetCurrencyCode', 'campaignBudgetType', 'campaignId', 'campaignName', 'campaignStatus',
    'clicks', 'cost', 'costType', 'date', 'detailPageViews', 'detailPageViewsClicks', 'eCPAddToCart', 'endDate',
    'impressions', 'newToBrandDetailPageViewRate', 'newToBrandDetailPageViews',
    'newToBrandDetailPageViewsClicks', 'newToBrandECPDetailPageView', 'newToBrandPurchases',
    'newToBrandPurchasesClicks', 'newToBrandPurchasesPercentage', 'newToBrandPurchasesRate', 'newToBrandSales',
    'newToBrandSalesClicks', 'newToBrandSalesPercentage', 'newToBrandUnitsSold', 'newToBrandUnitsSoldClicks',
    'newToBrandUnitsSoldPercentage', 'purchases', 'purchasesClicks', 'purchasesPromoted', 'sales', 'salesClicks',
    'salesPromoted', 'startDate', 'unitsSold', 'unitsSoldClicks', 'video5SecondViewRate', 'video5SecondViews',
    'videoCompleteViews', 'videoFirstQuartileViews', 'videoMidpointViews', 'videoThirdQuartileViews',
    'videoUnmutes', 'viewClickThroughRate', 'viewabilityRate', 'viewableImpressions']
SB_AD_REPORT_COLUMNS = ['adGroupId', 'adGroupName', 'adId', 'addToCart', 'addToCartClicks', 'addToCartRate',
    'brandedSearches', 'brandedSearchesClicks', 'campaignBudgetAmount', 'campaignBudgetCurrencyCode',
    'campaignBudgetType', 'campaignId', 'campaignName', 'campaignStatus', 'clicks', 'cost', 'costType', 'date',
    'detailPageViews', 'detailPageViewsClicks', 'eCPAddToCart', 'endDate', 'impressions',
    'newToBrandDetailPageViewRate', 'newToBrandDetailPageViews', 'newToBrandDetailPageViewsClicks',
    'newToBrandECPDetailPageView', 'newToBrandPurchases', 'newToBrandPurchasesClicks',
    'newToBrandPurchasesPercentage', 'newToBrandPurchasesRate', 'newToBrandSales', 'newToBrandSalesClicks',
    'newToBrandSalesPercentage', 'newToBrandUnitsSold', 'newToBrandUnitsSoldClicks',
    'newToBrandUnitsSoldPercentage', 'purchases', 'purchasesClicks', 'purchasesPromoted', 'sales', 'salesClicks',
    'salesPromoted', 'startDate', 'unitsSold', 'unitsSoldClicks', 'video5SecondViewRate', 'video5SecondViews',
    'videoCompleteViews', 'videoFirstQuartileViews', 'videoMidpointViews', 'videoThirdQuartileViews',
    'videoUnmutes', 'viewClickThroughRate', 'viewabilityRate', 'viewableImpressions']
SD_CAMPAIGN_REPORT_COLUMNS = ["addToCart", "addToCartClicks", "addToCartRate", "addToCartViews", "brandedSearchRate",
"brandedSearches", "brandedSearchesClicks", "brandedSearchesViews", "campaignBudgetAmount",
"campaignBudgetCurrencyCode", "campaignId", "campaignName", "campaignStatus", "clicks", "cost",
"costType", "cumulativeReach", "date", "detailPageViews", "detailPageViewsClicks", "eCPAddToCart",
"eCPBrandSearch", "impressions", "impressionsFrequencyAverage", "impressionsViews",
"newToBrandDetailPageViewClicks", "newToBrandDetailPageViewRate", "newToBrandDetailPageViewViews",
"newToBrandDetailPageViews", "newToBrandECPDetailPageView", "newToBrandPurchases",
"newToBrandPurchasesClicks", "newToBrandSales", "newToBrandSalesClicks", "newToBrandUnitsSold",
"newToBrandUnitsSoldClicks", "purchases", "purchasesClicks", "purchasesPromotedClicks", "sales",
"salesClicks", "salesPromotedClicks", "unitsSold", "unitsSoldClicks", "videoCompleteViews",
"videoFirstQuartileViews", "videoMidpointViews", "videoThirdQuartileViews", "videoUnmutes",
"viewClickThroughRate", "viewabilityRate"]
SD_ADGROUP_REPORT_COLUMNS = ["adGroupId", "adGroupName", "addToCart", "addToCartClicks", "addToCartRate", "addToCartViews",
"bidOptimization", "brandedSearchRate", "brandedSearches", "brandedSearchesClicks",
"brandedSearchesViews", "campaignBudgetCurrencyCode", "campaignId", "campaignName", "clicks",
"cost", "cumulativeReach", "date", "detailPageViews", "detailPageViewsClicks", "eCPAddToCart",
"eCPBrandSearch", "impressions", "impressionsFrequencyAverage", "impressionsViews",
"newToBrandDetailPageViewClicks", "newToBrandDetailPageViewRate", "newToBrandDetailPageViewViews",
"newToBrandDetailPageViews", "newToBrandECPDetailPageView", "newToBrandPurchases",
"newToBrandPurchasesClicks", "newToBrandSales", "newToBrandSalesClicks", "newToBrandUnitsSold",
"newToBrandUnitsSoldClicks", "purchases", "purchasesClicks", "purchasesPromotedClicks", "sales",
"salesClicks", "salesPromotedClicks", "unitsSold", "unitsSoldClicks", "videoCompleteViews",
"videoFirstQuartileViews", "videoMidpointViews", "videoThirdQuartileViews", "videoUnmutes",
"viewClickThroughRate", "viewabilityRate"]
SD_TARGETING_REPORT_COLUMNS = ["adGroupId", "adGroupName", "adKeywordStatus", "addToCart", "addToCartClicks", "addToCartRate",
"addToCartViews", "brandedSearchRate", "brandedSearches", "brandedSearchesClicks",
"brandedSearchesViews", "campaignBudgetCurrencyCode", "campaignId", "campaignName", "clicks",
"cost", "date", "detailPageViews", "detailPageViewsClicks", "eCPAddToCart", "eCPBrandSearch",
"impressions", "impressionsViews", "newToBrandDetailPageViewClicks", "newToBrandDetailPageViewRate",
"newToBrandDetailPageViewViews", "newToBrandDetailPageViews", "newToBrandECPDetailPageView",
"newToBrandPurchases", "newToBrandPurchasesClicks", "newToBrandSales", "newToBrandSalesClicks",
"newToBrandUnitsSold", "newToBrandUnitsSoldClicks", "purchases", "purchasesClicks",
"purchasesPromotedClicks", "sales", "salesClicks", "salesPromotedClicks", "targetingExpression",
"targetingId", "targetingText", "unitsSold", "unitsSoldClicks", "videoCompleteViews",
"videoFirstQuartileViews", "videoMidpointViews", "videoThirdQuartileViews", "videoUnmutes",
"viewClickThroughRate", "viewabilityRate"]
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
    return 'application/vnd.' + _entity_spec(entity)[2] + '.v3+json'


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

    async def _request(self, subject, region, profile_id, method, path, *, body=None, media_type='application/json', accept_type=None, before_send=None, params=None, capture_redirect=False, headers=None):
        self._authorized(subject, region, profile_id)
        def check():
            self._authorized(subject, region, profile_id)
            if before_send is not None:
                before_send()
        kwargs = {'media_type': media_type, 'before_send': check}
        if capture_redirect:
            kwargs['capture_redirect'] = True
        if headers is not None:
            # Extra headers for endpoints that require them (e.g. the global
            # recommendations AccountId header). Reserved names are rejected
            # again by the transport; this adapter never sends auth headers.
            if not isinstance(headers, dict) or not headers or any(
                    not isinstance(k, str) or not isinstance(v, str) or len(k) > 200
                    or len(v) > 8192 or any(ord(c) < 32 or ord(c) == 127 for c in k + v)
                    for k, v in headers.items()):
                raise ValueError('Invalid additional request headers')
            kwargs['request_headers'] = headers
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

    async def update_profile_budget(self, subject, region, profile_id, daily_budget, *, before_send=None):
        """Update the SP daily budget for one profile (Suite S26, spend mutation).

        Verified against the pinned profiles spec: PUT /v2/profiles with
        an array of Profile; response is an array of ProfileResponse
        {profileId, code, details}. The policy guard is enforced here:
        the body carries exactly one item whose profileId equals the
        authorized profile — no other profile can be budgeted through
        this method. dailyBudget is seller-SP-only per the pinned spec
        (not supported for vendor accounts) and passes the configured
        spend guard (max_daily_budget, cent precision). Response codes
        are provider-defined and not pinned in the model, so the response
        is returned verbatim with readback_required — no success claim
        is made from acceptance. The gateway's /v2/profiles branch is
        method-agnostic, so this PUT already routes (read_only=False).
        """
        identifier = _id(profile_id)
        amount = _money(daily_budget, self.limits.max_daily_budget)
        body = [{'profileId': int(identifier), 'dailyBudget': amount}]
        data = await self._request(subject, region, profile_id, 'PUT', '/v2/profiles',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        if not isinstance(data, list):
            raise Rejected('invalid_ads_profile_update_response')
        return {'profiles': data, 'readback_required': True}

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
            body[_entity_spec(entity)[3]] = {'include': identifiers}
        if next_token is not None:
            if not isinstance(next_token, str) or not 1 <= len(next_token) <= 4096:
                raise ValueError('Bounded pagination token required')
            body['nextToken'] = next_token
        data = await self._request(subject, region, profile_id, 'POST', '/sp/' + entity + '/list',
                                   body=body, media_type=_media(entity))
        key = _entity_spec(entity)[0]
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
        if entity == 'productAds':
            # Pinned update schema allows ONLY {adId, state}: no bid, no
            # budget, no dynamic bidding. Routing productAds through the
            # generic branch would attach a 'bid' key Amazon would reject.
            result, seen = [], set()
            for change in changes:
                if not isinstance(change, dict) or set(change) - {'adId', 'state'} or len(change) < 2:
                    raise ValueError('Product ad update requires adId plus state')
                identifier = _id(change.get('adId'))
                if identifier in seen:
                    raise ValueError('Duplicate entity mutation')
                seen.add(identifier)
                if change['state'] not in {'ENABLED', 'PAUSED'}:
                    raise ValueError('Supported mutable states are ENABLED and PAUSED')
                result.append({'adId': identifier, 'state': change['state']})
            return result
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

    def _outcomes(self, entity, data, changes, *, creating=False, spec=None):
        key, id_key = spec if spec is not None else _entity_spec(entity)[:2]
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

    async def delete_campaigns(self, subject, region, profile_id, campaign_ids, before_send=None):
        """Delete SP campaigns (Suite S4: policy-pinned, previously no adapter method).

        Verified against the pinned SP model (SponsoredProducts_prod_3p.json):
        POST /sp/campaigns/delete, body {'campaignIdFilter': {'include': [...]}},
        207 response {'campaigns': {success, error}} — the same bulk container
        shape _outcomes already handles for campaign mutations. Deletion is
        irreversible; callers must confirm the ids before invoking, and the
        result still requires readback (a 'submitted' row is not proof the
        campaign is gone — list it back).
        """
        if not isinstance(campaign_ids, list) or not 1 <= len(campaign_ids) <= self.limits.max_batch:
            raise ValueError('Bounded nonempty campaign id list required')
        ids = [_id(value) for value in campaign_ids]
        if len(set(ids)) != len(ids):
            raise ValueError('Duplicate campaign deletion')
        data = await self._request(subject, region, profile_id, 'POST', '/sp/campaigns/delete',
                                   body={'campaignIdFilter': {'include': ids}}, media_type=_media('campaigns'),
                                   before_send=before_send)
        return self._outcomes('campaigns', data, [{'campaignId': value} for value in ids])

    def _create_name(self, value):
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 128 or any(ord(c) < 32 for c in value):
            raise ValueError('Name required, maximum 128 characters')
        return value.strip()

    async def create_ad_groups(self, subject, region, profile_id, ad_groups, before_send=None):
        """Create SP ad groups (Suite S5: policy-pinned, previously no adapter method).

        Verified against the pinned SP model: POST /sp/adGroups, body
        {'adGroups': [{campaignId, defaultBid, name, state}]}. State discipline
        mirrors create_campaign: creates are always PAUSED and a
        caller-supplied 'state' key is rejected instead of silently ignored;
        enabling is a separate update step. defaultBid follows the universal
        SP floor (0.02) and the configured bid ceiling.
        """
        if not isinstance(ad_groups, list) or not 1 <= len(ad_groups) <= self.limits.max_batch:
            raise ValueError('Bounded nonempty ad group list required')
        validated, seen = [], set()
        for item in ad_groups:
            if not isinstance(item, dict) or set(item) != {'campaignId', 'name', 'defaultBid'}:
                raise ValueError('Ad group create requires campaignId, name, defaultBid; state is always PAUSED')
            out = {'campaignId': _id(item['campaignId']), 'name': self._create_name(item['name']),
                   'defaultBid': _money(item['defaultBid'], self.limits.max_bid, Decimal('0.02')),
                   'state': 'PAUSED'}
            key = (out['campaignId'], out['name'])
            if key in seen:
                raise ValueError('Duplicate ad group creation in batch')
            seen.add(key)
            validated.append(out)
        data = await self._request(subject, region, profile_id, 'POST', '/sp/adGroups',
                                   body={'adGroups': validated}, media_type=_media('adGroups'),
                                   before_send=before_send)
        return self._outcomes('adGroups', data, validated, creating=True)

    async def create_keywords(self, subject, region, profile_id, keywords, before_send=None):
        """Create SP keywords (Suite S7: policy-pinned, previously no adapter method).

        Verified against the pinned SP model: POST /sp/keywords, body
        {'keywords': [{adGroupId, campaignId, keywordText, matchType, state}]}
        plus optional nullable bid. matchType is one of BROAD/EXACT/PHRASE.
        State is always PAUSED (see create_ad_groups); bid, when present,
        follows the universal SP floor (0.02) and the configured ceiling.
        keywordText uses a local 1–255 bound (not an Amazon limit claim).
        """
        if not isinstance(keywords, list) or not 1 <= len(keywords) <= self.limits.max_batch:
            raise ValueError('Bounded nonempty keyword list required')
        validated, seen = [], set()
        for item in keywords:
            if not isinstance(item, dict) or not {'campaignId', 'adGroupId', 'keywordText', 'matchType'} <= set(item) <= {'campaignId', 'adGroupId', 'keywordText', 'matchType', 'bid'}:
                raise ValueError('Keyword create requires campaignId, adGroupId, keywordText, matchType, optional bid; state is always PAUSED')
            text = item['keywordText']
            if not isinstance(text, str) or not 1 <= len(text.strip()) <= 255:
                raise ValueError('Keyword text required, maximum 255 characters')
            if item['matchType'] not in {'BROAD', 'EXACT', 'PHRASE'}:
                raise ValueError('Keyword matchType must be BROAD, EXACT or PHRASE')
            out = {'campaignId': _id(item['campaignId']), 'adGroupId': _id(item['adGroupId']),
                   'keywordText': text.strip(), 'matchType': item['matchType'], 'state': 'PAUSED'}
            if 'bid' in item and item['bid'] is not None:
                out['bid'] = _money(item['bid'], self.limits.max_bid, Decimal('0.02'))
            key = (out['adGroupId'], out['keywordText'], out['matchType'])
            if key in seen:
                raise ValueError('Duplicate keyword creation in batch')
            seen.add(key)
            validated.append(out)
        data = await self._request(subject, region, profile_id, 'POST', '/sp/keywords',
                                   body={'keywords': validated}, media_type=_media('keywords'),
                                   before_send=before_send)
        return self._outcomes('keywords', data, validated, creating=True)

    async def create_targets(self, subject, region, profile_id, targets, before_send=None):
        """Create SP targets (Suite S9: policy-pinned, previously no adapter method).

        Verified against the pinned SP model: POST /sp/targets, body
        {'targetingClauses': [{adGroupId, campaignId, expression,
        expressionType, state}]} plus optional nullable bid. expressionType
        is MANUAL (the only value in the pinned model). Expression items
        are validated structurally only — each must be a dict with a
        nonempty string 'type' and an optional string 'value'; the full
        predicate vocabulary is Amazon-side and is not re-implemented
        here. State is always PAUSED (see create_ad_groups).
        """
        if not isinstance(targets, list) or not 1 <= len(targets) <= self.limits.max_batch:
            raise ValueError('Bounded nonempty target list required')
        validated, seen = [], set()
        for item in targets:
            if not isinstance(item, dict) or not {'campaignId', 'adGroupId', 'expression', 'expressionType'} <= set(item) <= {'campaignId', 'adGroupId', 'expression', 'expressionType', 'bid'}:
                raise ValueError('Target create requires campaignId, adGroupId, expression, expressionType, optional bid; state is always PAUSED')
            if item['expressionType'] != 'MANUAL':
                raise ValueError('Target expressionType must be MANUAL')
            expression = item['expression']
            if not isinstance(expression, list) or not expression:
                raise ValueError('Target expression list required')
            checked_expression = []
            for predicate in expression:
                if not isinstance(predicate, dict) or set(predicate) - {'type', 'value'} or not isinstance(predicate.get('type'), str) or not predicate['type'].strip():
                    raise ValueError('Target expression predicates require a nonempty string type')
                if 'value' in predicate and not isinstance(predicate['value'], str):
                    raise ValueError('Target expression value must be a string')
                checked_expression.append({'type': predicate['type'].strip()} | ({'value': predicate['value']} if 'value' in predicate else {}))
            out = {'campaignId': _id(item['campaignId']), 'adGroupId': _id(item['adGroupId']),
                   'expression': checked_expression, 'expressionType': 'MANUAL', 'state': 'PAUSED'}
            if 'bid' in item and item['bid'] is not None:
                out['bid'] = _money(item['bid'], self.limits.max_bid, Decimal('0.02'))
            key = (out['adGroupId'], json.dumps(checked_expression, sort_keys=True))
            if key in seen:
                raise ValueError('Duplicate target creation in batch')
            seen.add(key)
            validated.append(out)
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targets',
                                   body={'targetingClauses': validated}, media_type=_media('targets'),
                                   before_send=before_send)
        return self._outcomes('targets', data, validated, creating=True)

    async def _update(self, subject, region, profile_id, entity, changes, before_send=None):
        validated = self._changes(entity, changes)
        data = await self._request(subject, region, profile_id, 'PUT', '/sp/' + entity,
                                   body={_entity_spec(entity)[0]: validated}, media_type=_media(entity), before_send=before_send)
        return self._outcomes(entity, data, validated)

    async def update_campaigns(self, subject, region, profile_id, changes, before_send=None):
        return await self._update(subject, region, profile_id, 'campaigns', changes, before_send)

    async def update_ad_groups(self, subject, region, profile_id, changes, before_send=None):
        return await self._update(subject, region, profile_id, 'adGroups', changes, before_send)

    async def update_keywords(self, subject, region, profile_id, changes, before_send=None):
        return await self._update(subject, region, profile_id, 'keywords', changes, before_send)

    async def update_targets(self, subject, region, profile_id, changes, before_send=None):
        return await self._update(subject, region, profile_id, 'targets', changes, before_send)

    async def list_product_ads(self, subject, region, profile_id, *, ad_ids=None, max_results=100, next_token=None):
        return await self._list(subject, region, profile_id, 'productAds', ids=ad_ids, max_results=max_results, next_token=next_token)

    async def create_product_ads(self, subject, region, profile_id, product_ads, before_send=None):
        """Create SP product ads (Suite S11: policy-pinned, previously no adapter method).

        Verified against the pinned SP model: POST /sp/productAds, body
        {'productAds': [{campaignId, adGroupId, state}]} plus seller sku
        and/or vendor asin, optional customText and globalStoreSetting.
        State is always PAUSED (see create_ad_groups); a caller-supplied
        'state' key is rejected. sku is seller-only and asin vendor-only
        per the pinned schema — at least one must be present (a product ad
        with neither identifies no product; this is a local guard against
        a certainly-rejected call, not an Amazon rule). customText follows
        the pinned schema exactly (50–150 chars, no leading lowercase,
        no '<', '>' or '^') and is defined only for KDP authors and book
        vendors in the US marketplace. sku/asin length bounds are local,
        not Amazon limits. globalStoreSetting shape is provider-validated.
        """
        if not isinstance(product_ads, list) or not 1 <= len(product_ads) <= self.limits.max_batch:
            raise ValueError('Bounded nonempty product ad list required')
        validated, seen = [], set()
        for item in product_ads:
            if not isinstance(item, dict) or not {'campaignId', 'adGroupId'} <= set(item) <= {'campaignId', 'adGroupId', 'sku', 'asin', 'customText', 'globalStoreSetting'}:
                raise ValueError('Product ad create requires campaignId, adGroupId, plus sku and/or asin; state is always PAUSED')
            if 'sku' not in item and 'asin' not in item:
                raise ValueError('Product ad create requires sku or asin')
            out = {'campaignId': _id(item['campaignId']), 'adGroupId': _id(item['adGroupId']), 'state': 'PAUSED'}
            if 'sku' in item:
                sku = item['sku']
                if not isinstance(sku, str) or not 1 <= len(sku.strip()) <= 255:
                    raise ValueError('Product ad sku required, maximum 255 characters')
                out['sku'] = sku.strip()
            if 'asin' in item:
                asin = item['asin']
                if not isinstance(asin, str) or not 1 <= len(asin.strip()) <= 50:
                    raise ValueError('Product ad asin required, maximum 50 characters')
                out['asin'] = asin.strip()
            if 'customText' in item:
                text = item['customText']
                if (not isinstance(text, str) or not 50 <= len(text) <= 150
                        or not re.fullmatch(r'[^a-z<>^][^<>^]+', text)):
                    raise ValueError('Product ad customText must be 50-150 characters, no leading lowercase, no < > ^')
                out['customText'] = text
            if 'globalStoreSetting' in item:
                setting = item['globalStoreSetting']
                if not isinstance(setting, dict) or len(json.dumps(setting)) > 10000:
                    raise ValueError('Product ad globalStoreSetting must be a bounded object')
                out['globalStoreSetting'] = setting
            key = (out['adGroupId'], out.get('sku'), out.get('asin'))
            if key in seen:
                raise ValueError('Duplicate product ad creation in batch')
            seen.add(key)
            validated.append(out)
        data = await self._request(subject, region, profile_id, 'POST', '/sp/productAds',
                                   body={'productAds': validated}, media_type=_media('productAds'),
                                   before_send=before_send)
        return self._outcomes('productAds', data, validated, creating=True)

    async def update_product_ads(self, subject, region, profile_id, changes, before_send=None):
        return await self._update(subject, region, profile_id, 'productAds', changes, before_send)

    async def delete_product_ads(self, subject, region, profile_id, ad_ids, before_send=None):
        """Delete SP product ads (Suite S11: policy-pinned, previously no adapter method).

        Verified against the pinned SP model: POST /sp/productAds/delete,
        body {'adIdFilter': {'include': [...]}}, 207 response
        {'productAds': {success, error}} handled by _outcomes. Deletion is
        irreversible; callers must confirm the ids before invoking, and the
        result still requires readback (see delete_campaigns).
        """
        if not isinstance(ad_ids, list) or not 1 <= len(ad_ids) <= self.limits.max_batch:
            raise ValueError('Bounded nonempty product ad id list required')
        ids = [_id(value) for value in ad_ids]
        if len(set(ids)) != len(ids):
            raise ValueError('Duplicate product ad deletion')
        data = await self._request(subject, region, profile_id, 'POST', '/sp/productAds/delete',
                                   body={'adIdFilter': {'include': ids}}, media_type=_media('productAds'),
                                   before_send=before_send)
        return self._outcomes('productAds', data, [{'adId': value} for value in ids])

    # -- SP negatives (Suite S12) ---------------------------------------------------
    def _negative_spec(self, family):
        try:
            return NEGATIVE_SPECS[family]
        except KeyError as exc:
            raise ValueError('Unknown SP negative family') from exc

    def _negative_media(self, family):
        return 'application/vnd.' + self._negative_spec(family)[2] + '.v3+json'

    async def _negative_list(self, subject, region, profile_id, family, *, ids=None, max_results=100, next_token=None):
        path, container, _, _, id_filter = self._negative_spec(family)
        if type(max_results) is not int or not 1 <= max_results <= 100:
            raise ValueError('Page size must be 1 to 100')
        body = {'maxResults': max_results}
        if ids is not None:
            if not isinstance(ids, list) or not 1 <= len(ids) <= 100:
                raise ValueError('1 to 100 entity IDs required')
            identifiers = [_id(value) for value in ids]
            if len(set(identifiers)) != len(identifiers):
                raise ValueError('Duplicate entity IDs')
            body[id_filter] = {'include': identifiers}
        if next_token is not None:
            if not isinstance(next_token, str) or not 1 <= len(next_token) <= 4096:
                raise ValueError('Bounded pagination token required')
            body['nextToken'] = next_token
        data = await self._request(subject, region, profile_id, 'POST', path + '/list',
                                   body=body, media_type=self._negative_media(family))
        if not isinstance(data, dict) or not isinstance(data.get(container), list) or len(data[container]) > max_results:
            raise Rejected('invalid_ads_list_response')
        token = data.get('nextToken')
        if token is not None and (not isinstance(token, str) or len(token) > 4096):
            raise Rejected('invalid_ads_page_token')
        return {container: data[container], 'nextToken': token}

    async def _negative_create(self, subject, region, profile_id, family, validated, before_send=None):
        path, container, _, id_key, _ = self._negative_spec(family)
        data = await self._request(subject, region, profile_id, 'POST', path,
                                   body={container: validated}, media_type=self._negative_media(family),
                                   before_send=before_send)
        return self._outcomes(family, data, validated, creating=True, spec=(container, id_key))

    async def _negative_update(self, subject, region, profile_id, family, changes, before_send=None):
        path, container, _, id_key, _ = self._negative_spec(family)
        if not isinstance(changes, list) or not 1 <= len(changes) <= self.limits.max_batch:
            raise ValueError('Bounded nonempty Ads changes required')
        validated, seen = [], set()
        for change in changes:
            if not isinstance(change, dict) or set(change) - {id_key, 'state'} or len(change) < 2:
                raise ValueError('Negative update requires id plus state')
            identifier = _id(change.get(id_key))
            if identifier in seen:
                raise ValueError('Duplicate entity mutation')
            seen.add(identifier)
            if change['state'] not in {'ENABLED', 'PAUSED'}:
                raise ValueError('Supported mutable states are ENABLED and PAUSED')
            validated.append({id_key: identifier, 'state': change['state']})
        data = await self._request(subject, region, profile_id, 'PUT', path,
                                   body={container: validated}, media_type=self._negative_media(family),
                                   before_send=before_send)
        return self._outcomes(family, data, validated, spec=(container, id_key))

    async def _negative_delete(self, subject, region, profile_id, family, ids, before_send=None):
        path, container, _, id_key, id_filter = self._negative_spec(family)
        if not isinstance(ids, list) or not 1 <= len(ids) <= self.limits.max_batch:
            raise ValueError('Bounded nonempty id list required')
        identifiers = [_id(value) for value in ids]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError('Duplicate entity deletion')
        data = await self._request(subject, region, profile_id, 'POST', path + '/delete',
                                   body={id_filter: {'include': identifiers}},
                                   media_type=self._negative_media(family), before_send=before_send)
        return self._outcomes(family, data, [{id_key: value} for value in identifiers],
                              spec=(container, id_key))

    def _negative_keyword_items(self, items, *, campaign_level):
        """Validate negative keyword creates. Creates are always PAUSED.

        Pinned create schema requires campaignId, adGroupId (ad-group level
        only), keywordText, matchType, state; nativeLanguageKeyword and
        nativeLanguageLocale are optional and provider-validated. matchType
        is NEGATIVE_BROAD / NEGATIVE_EXACT / NEGATIVE_PHRASE (pinned enum;
        the list-filter enum adds OTHER, which is not a create value).
        keywordText uses the same local 1–255 bound as positive keywords.
        """
        if not isinstance(items, list) or not 1 <= len(items) <= self.limits.max_batch:
            raise ValueError('Bounded nonempty negative keyword list required')
        validated, seen = [], set()
        for item in items:
            allowed = {'campaignId', 'keywordText', 'matchType', 'nativeLanguageKeyword', 'nativeLanguageLocale'}
            if not campaign_level:
                allowed.add('adGroupId')
            if not isinstance(item, dict) or not {'campaignId', 'keywordText', 'matchType'} <= set(item) <= allowed:
                raise ValueError('Negative keyword create requires campaignId, keywordText, matchType; state is always PAUSED')
            if not campaign_level and 'adGroupId' not in item:
                raise ValueError('Ad-group negative keyword create requires adGroupId')
            text = item['keywordText']
            if not isinstance(text, str) or not 1 <= len(text.strip()) <= 255:
                raise ValueError('Keyword text required, maximum 255 characters')
            if item['matchType'] not in {'NEGATIVE_BROAD', 'NEGATIVE_EXACT', 'NEGATIVE_PHRASE'}:
                raise ValueError('Negative matchType must be NEGATIVE_BROAD, NEGATIVE_EXACT or NEGATIVE_PHRASE')
            out = {'campaignId': _id(item['campaignId']), 'keywordText': text.strip(),
                   'matchType': item['matchType'], 'state': 'PAUSED'}
            if not campaign_level:
                out['adGroupId'] = _id(item['adGroupId'])
            for key in ('nativeLanguageKeyword', 'nativeLanguageLocale'):
                if key in item:
                    value = item[key]
                    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 255:
                        raise ValueError('Native language fields must be nonempty strings')
                    out[key] = value.strip()
            key = (out['campaignId'], out.get('adGroupId'), out['keywordText'], out['matchType'])
            if key in seen:
                raise ValueError('Duplicate negative keyword creation in batch')
            seen.add(key)
            validated.append(out)
        return validated

    def _negative_target_items(self, items, *, campaign_level):
        """Validate negative target creates. Expressions are structural only.

        Same rule as positive targets (create_targets): each predicate is a
        dict with a nonempty string 'type' and an optional string 'value';
        the full predicate vocabulary is Amazon-side and is not
        re-implemented here. Campaign-level negative targets are only
        available for AUTO campaigns per the pinned schema — the provider
        validates campaign type. Creates are always PAUSED.
        """
        if not isinstance(items, list) or not 1 <= len(items) <= self.limits.max_batch:
            raise ValueError('Bounded nonempty negative target list required')
        validated, seen = [], set()
        for item in items:
            allowed = {'campaignId', 'expression'}
            if not campaign_level:
                allowed.add('adGroupId')
            if not isinstance(item, dict) or not allowed <= set(item) <= allowed:
                raise ValueError('Negative target create requires campaignId, expression'
                                 + (', adGroupId' if not campaign_level else '') + '; state is always PAUSED')
            if not campaign_level and 'adGroupId' not in item:
                raise ValueError('Ad-group negative target create requires adGroupId')
            expression = item['expression']
            if not isinstance(expression, list) or not expression:
                raise ValueError('Target expression list required')
            checked_expression = []
            for predicate in expression:
                if not isinstance(predicate, dict) or set(predicate) - {'type', 'value'} or not isinstance(predicate.get('type'), str) or not predicate['type'].strip():
                    raise ValueError('Target expression predicates require a nonempty string type')
                if 'value' in predicate and not isinstance(predicate['value'], str):
                    raise ValueError('Target expression value must be a string')
                checked_expression.append({'type': predicate['type'].strip()} | ({'value': predicate['value']} if 'value' in predicate else {}))
            out = {'campaignId': _id(item['campaignId']), 'expression': checked_expression, 'state': 'PAUSED'}
            if not campaign_level:
                out['adGroupId'] = _id(item['adGroupId'])
            key = (out['campaignId'], out.get('adGroupId'), json.dumps(checked_expression, sort_keys=True))
            if key in seen:
                raise ValueError('Duplicate negative target creation in batch')
            seen.add(key)
            validated.append(out)
        return validated

    async def create_negative_keywords(self, subject, region, profile_id, keywords, before_send=None):
        """Create SP ad-group negative keywords (Suite S12, policy-pinned).

        Verified against the pinned SP model: POST /sp/negativeKeywords,
        body {'negativeKeywords': [{campaignId, adGroupId, keywordText,
        matchType, state}]}. State always PAUSED; caller-supplied state is
        rejected by the key-set check (it is not in the allowed set).
        """
        return await self._negative_create(subject, region, profile_id, 'negativeKeywords',
                                           self._negative_keyword_items(keywords, campaign_level=False),
                                           before_send)

    async def update_negative_keywords(self, subject, region, profile_id, changes, before_send=None):
        return await self._negative_update(subject, region, profile_id, 'negativeKeywords', changes, before_send)

    async def list_negative_keywords(self, subject, region, profile_id, *, keyword_ids=None, max_results=100, next_token=None):
        return await self._negative_list(subject, region, profile_id, 'negativeKeywords', ids=keyword_ids, max_results=max_results, next_token=next_token)

    async def delete_negative_keywords(self, subject, region, profile_id, keyword_ids, before_send=None):
        """Delete SP ad-group negative keywords (Suite S12, policy-pinned).

        Verified against the pinned SP model: POST /sp/negativeKeywords/delete,
        body {'negativeKeywordIdFilter': {'include': [...]}}. Deletion is
        irreversible; result still requires readback (see delete_campaigns).
        """
        return await self._negative_delete(subject, region, profile_id, 'negativeKeywords', keyword_ids, before_send)

    async def create_negative_targets(self, subject, region, profile_id, targets, before_send=None):
        """Create SP ad-group negative targets (Suite S12, policy-pinned).

        Verified against the pinned SP model: POST /sp/negativeTargets,
        body {'negativeTargetingClauses': [{campaignId, adGroupId,
        expression, state}]}. State always PAUSED.
        """
        return await self._negative_create(subject, region, profile_id, 'negativeTargets',
                                           self._negative_target_items(targets, campaign_level=False),
                                           before_send)

    async def update_negative_targets(self, subject, region, profile_id, changes, before_send=None):
        return await self._negative_update(subject, region, profile_id, 'negativeTargets', changes, before_send)

    async def list_negative_targets(self, subject, region, profile_id, *, target_ids=None, max_results=100, next_token=None):
        return await self._negative_list(subject, region, profile_id, 'negativeTargets', ids=target_ids, max_results=max_results, next_token=next_token)

    async def delete_negative_targets(self, subject, region, profile_id, target_ids, before_send=None):
        """Delete SP ad-group negative targets (Suite S12, policy-pinned).

        Verified against the pinned SP model: POST /sp/negativeTargets/delete,
        body {'negativeTargetIdFilter': {'include': [...]}}. Deletion is
        irreversible; result still requires readback.
        """
        return await self._negative_delete(subject, region, profile_id, 'negativeTargets', target_ids, before_send)

    async def create_campaign_negative_keywords(self, subject, region, profile_id, keywords, before_send=None):
        """Create SP campaign negative keywords (Suite S12, policy-pinned).

        Verified against the pinned SP model: POST /sp/campaignNegativeKeywords,
        body {'campaignNegativeKeywords': [{campaignId, keywordText,
        matchType, state}]}. No adGroupId at campaign level. State always PAUSED.
        """
        return await self._negative_create(subject, region, profile_id, 'campaignNegativeKeywords',
                                           self._negative_keyword_items(keywords, campaign_level=True),
                                           before_send)

    async def update_campaign_negative_keywords(self, subject, region, profile_id, changes, before_send=None):
        return await self._negative_update(subject, region, profile_id, 'campaignNegativeKeywords', changes, before_send)

    async def list_campaign_negative_keywords(self, subject, region, profile_id, *, keyword_ids=None, max_results=100, next_token=None):
        return await self._negative_list(subject, region, profile_id, 'campaignNegativeKeywords', ids=keyword_ids, max_results=max_results, next_token=next_token)

    async def delete_campaign_negative_keywords(self, subject, region, profile_id, keyword_ids, before_send=None):
        """Delete SP campaign negative keywords (Suite S12, policy-pinned).

        Verified against the pinned SP model: POST /sp/campaignNegativeKeywords/delete,
        body {'campaignNegativeKeywordIdFilter': {'include': [...]}}. Deletion
        is irreversible; result still requires readback.
        """
        return await self._negative_delete(subject, region, profile_id, 'campaignNegativeKeywords', keyword_ids, before_send)

    async def create_campaign_negative_targets(self, subject, region, profile_id, targets, before_send=None):
        """Create SP campaign negative targets (Suite S12, policy-pinned).

        Verified against the pinned SP model: POST /sp/campaignNegativeTargets,
        body {'campaignNegativeTargetingClauses': [{campaignId, expression,
        state}]}. Campaign negative targets are only available for AUTO
        campaigns per the pinned schema; the provider validates campaign
        type. State always PAUSED.
        """
        return await self._negative_create(subject, region, profile_id, 'campaignNegativeTargets',
                                           self._negative_target_items(targets, campaign_level=True),
                                           before_send)

    async def update_campaign_negative_targets(self, subject, region, profile_id, changes, before_send=None):
        return await self._negative_update(subject, region, profile_id, 'campaignNegativeTargets', changes, before_send)

    async def list_campaign_negative_targets(self, subject, region, profile_id, *, target_ids=None, max_results=100, next_token=None):
        return await self._negative_list(subject, region, profile_id, 'campaignNegativeTargets', ids=target_ids, max_results=max_results, next_token=next_token)

    async def delete_campaign_negative_targets(self, subject, region, profile_id, target_ids, before_send=None):
        """Delete SP campaign negative targets (Suite S12, policy-pinned).

        Verified against the pinned SP model: POST /sp/campaignNegativeTargets/delete,
        body {'campaignNegativeTargetIdFilter': {'include': [...]}}. Deletion
        is irreversible; result still requires readback.
        """
        return await self._negative_delete(subject, region, profile_id, 'campaignNegativeTargets', target_ids, before_send)

    # -- SP budget rules (Suite S13) ----------------------------------------------------
    def _sp_rule_id(self, value):
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 100 or any(ord(c) < 32 for c in value):
            raise ValueError('Budget rule id required, maximum 100 characters')
        return value.strip()

    def _sp_budget_rule_details(self, items, *, for_update):
        """Validate SP budget rule bodies. Bounded passthrough, like SB.

        Pinned caps enforced locally: at most 25 rules per call; rule name
        at most 355 characters (pinned maxLength); ruleType, when present,
        PERFORMANCE or SCHEDULE (pinned enum); update ruleState, when
        present, ACTIVE or PAUSED (pinned `state` enum). Nested duration /
        recurrence / performance-condition / budget-increase shapes are
        provider-validated — this adapter does not re-implement them.
        Each rule body is bounded to 100,000 JSON characters (local bound,
        matching the SB adapter). Update items require ruleId.
        """
        if not isinstance(items, list) or not 1 <= len(items) <= 25:
            raise ValueError('1 to 25 budget rules required')
        checked = []
        for item in items:
            if not isinstance(item, dict) or not item:
                raise ValueError('Budget rule object required')
            if for_update and 'ruleId' not in item:
                raise ValueError('Budget rule update requires ruleId')
            out = dict(item)
            if 'ruleId' in out:
                out['ruleId'] = self._sp_rule_id(out['ruleId'])
            details = out.get('ruleDetails', out) if for_update else out
            if not isinstance(details, dict):
                raise ValueError('Budget rule details must be an object')
            if 'name' in details:
                name = details['name']
                if not isinstance(name, str) or not 1 <= len(name) <= 355:
                    raise ValueError('Budget rule name required, maximum 355 characters')
            if 'ruleType' in details and details['ruleType'] not in {'PERFORMANCE', 'SCHEDULE'}:
                raise ValueError('Budget rule ruleType must be PERFORMANCE or SCHEDULE')
            if for_update and 'ruleState' in out and out['ruleState'] not in {'ACTIVE', 'PAUSED'}:
                raise ValueError('Budget rule ruleState must be ACTIVE or PAUSED')
            if len(json.dumps(out)) > 100000:
                raise ValueError('Budget rule body exceeds local JSON bound')
            checked.append(out)
        return checked

    def _sp_rule_responses(self, data):
        """Return provider budget-rule rows verbatim (SB honesty rule).

        BudgetRuleResponse codes are enumerated provider codes, not HTTP
        codes, so no submitted/rejected mapping is claimed here; the caller
        must read back. Returning the provider rows verbatim is honest.
        """
        if not isinstance(data, dict) or not isinstance(data.get('responses'), list):
            raise UncertainWrite('invalid_sp_budget_rule_response')
        return {'responses': data['responses'], 'readback_required': True}

    async def create_budget_rules(self, subject, region, profile_id, rules, before_send=None):
        """Create SP budget rules (Suite S13, policy-pinned, spend mutation).

        Verified against the pinned SP model: POST /sp/budgetRules with
        plain application/json (not a versioned media type), body
        {'budgetRulesDetails': [...]}, 207 response {'responses': [...]}.
        Rules do not change spend by themselves; they change campaign
        budgets when their conditions fire, so creation still counts as a
        spend mutation and needs the usual per-action approval live.
        """
        body = {'budgetRulesDetails': self._sp_budget_rule_details(rules, for_update=False)}
        data = await self._request(subject, region, profile_id, 'POST', '/sp/budgetRules',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        return self._sp_rule_responses(data)

    async def update_budget_rules(self, subject, region, profile_id, rules, before_send=None):
        """Update SP budget rules (Suite S13, policy-pinned, spend mutation).

        Verified against the pinned SP model: PUT /sp/budgetRules, body
        {'budgetRulesDetails': [...]} with SPBudgetRule items (ruleId
        required, optional ruleDetails/ruleState).
        """
        body = {'budgetRulesDetails': self._sp_budget_rule_details(rules, for_update=True)}
        data = await self._request(subject, region, profile_id, 'PUT', '/sp/budgetRules',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        return self._sp_rule_responses(data)

    async def list_budget_rules(self, subject, region, profile_id, *, next_token=None, page_size=None):
        """List SP budget rules for the advertiser (Suite S13, read).

        Verified against the pinned SP model: GET /sp/budgetRules with
        nextToken/pageSize query params (pageSize is spec-required; when
        omitted it is left to the provider, mirroring the SB adapter).
        Response {'budgetRulesForAdvertiserResponse': [...], 'nextToken'}.
        """
        params = {}
        if next_token is not None:
            if not isinstance(next_token, str) or not 1 <= len(next_token) <= 4096:
                raise ValueError('Bounded pagination token required')
            params['nextToken'] = next_token
        if page_size is not None:
            if type(page_size) is not int or page_size < 1:
                raise ValueError('Budget rule page size must be a positive integer')
            params['pageSize'] = page_size
        data = await self._request(subject, region, profile_id, 'GET', '/sp/budgetRules',
                                   media_type=JSON_MEDIA, params=params or None)
        if not isinstance(data, dict) or not isinstance(data.get('budgetRulesForAdvertiserResponse'), list):
            raise Rejected('invalid_sp_budget_rule_list_response')
        return {'budgetRules': data['budgetRulesForAdvertiserResponse'], 'nextToken': data.get('nextToken')}

    async def get_budget_rule(self, subject, region, profile_id, budget_rule_id):
        """Get one SP budget rule by id (Suite S13, read)."""
        data = await self._request(subject, region, profile_id, 'GET',
                                   '/sp/budgetRules/' + self._sp_rule_id(budget_rule_id),
                                   media_type=JSON_MEDIA)
        if not isinstance(data, dict):
            raise Rejected('invalid_sp_budget_rule_response')
        return data

    async def list_budget_rule_campaigns(self, subject, region, profile_id, budget_rule_id):
        """List campaigns associated with an SP budget rule (Suite S13, read)."""
        data = await self._request(subject, region, profile_id, 'GET',
                                   '/sp/budgetRules/' + self._sp_rule_id(budget_rule_id) + '/campaigns',
                                   media_type=JSON_MEDIA)
        if not isinstance(data, dict):
            raise Rejected('invalid_sp_budget_rule_response')
        return data

    async def associate_budget_rules(self, subject, region, profile_id, campaign_id, budget_rule_ids, before_send=None):
        """Associate SP budget rules with one campaign (Suite S13, spend mutation).

        Verified against the pinned SP model: POST
        /sp/campaigns/{campaignId}/budgetRules, body {'budgetRuleIds': [...]},
        at most 25 ids, 207 response {'responses': [...]} returned verbatim.
        """
        if not isinstance(budget_rule_ids, list) or not 1 <= len(budget_rule_ids) <= 25:
            raise ValueError('1 to 25 budget rule ids required')
        body = {'budgetRuleIds': [self._sp_rule_id(value) for value in budget_rule_ids]}
        if len(set(body['budgetRuleIds'])) != len(body['budgetRuleIds']):
            raise ValueError('Duplicate budget rule association')
        data = await self._request(subject, region, profile_id, 'POST',
                                   '/sp/campaigns/' + _id(campaign_id) + '/budgetRules',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        return self._sp_rule_responses(data)

    async def list_campaign_budget_rules(self, subject, region, profile_id, campaign_id):
        """List SP budget rules associated with a campaign (Suite S13, read)."""
        data = await self._request(subject, region, profile_id, 'GET',
                                   '/sp/campaigns/' + _id(campaign_id) + '/budgetRules',
                                   media_type=JSON_MEDIA)
        if not isinstance(data, dict):
            raise Rejected('invalid_sp_budget_rule_response')
        return data

    async def disassociate_budget_rule(self, subject, region, profile_id, campaign_id, budget_rule_id, before_send=None):
        """Disassociate one SP budget rule from a campaign (Suite S13).

        Verified against the pinned SP model: DELETE
        /sp/campaigns/{campaignId}/budgetRules/{budgetRuleId}. Dissociation
        stops future rule-driven budget changes for that campaign; it does
        not revert budgets the rule already changed.
        """
        data = await self._request(subject, region, profile_id, 'DELETE',
                                   '/sp/campaigns/' + _id(campaign_id) + '/budgetRules/' + self._sp_rule_id(budget_rule_id),
                                   media_type=JSON_MEDIA, before_send=before_send)
        if not isinstance(data, dict):
            raise Rejected('invalid_sp_budget_rule_response')
        return data

    def _bulk_budget_rule_relations(self, relations):
        if not isinstance(relations, list) or not 1 <= len(relations) <= 50:
            raise ValueError('1 to 50 budget rule relations required')
        validated, seen = [], set()
        for item in relations:
            if not isinstance(item, dict) or set(item) != {'budgetRuleId', 'campaignId'}:
                raise ValueError('Budget rule relation requires budgetRuleId and campaignId')
            out = {'budgetRuleId': self._sp_rule_id(item['budgetRuleId']),
                   'campaignId': _id(item['campaignId'])}
            key = (out['budgetRuleId'], out['campaignId'])
            if key in seen:
                raise ValueError('Duplicate budget rule relation in batch')
            seen.add(key)
            validated.append(out)
        return validated

    def _bulk_relation_outcomes(self, container, data, relations):
        """Map bulk association success/error lists onto request rows.

        An index in neither list stays needs_reconciliation (fail-closed,
        mirroring _outcomes); a success row without identifiers is not
        claimed as verified — readback is still required.
        """
        if not isinstance(data, dict) or not isinstance(data.get(container), dict):
            raise UncertainWrite('invalid_sp_budget_rule_response')
        inner = data[container]
        results = [{'index': index, 'budgetRuleId': item['budgetRuleId'],
                    'campaignId': item['campaignId'], 'status': 'needs_reconciliation'}
                   for index, item in enumerate(relations)]
        seen = set()
        for category, status in (('successList', 'submitted'), ('errorList', 'rejected')):
            entries = inner.get(category, [])
            if not isinstance(entries, list) or len(entries) > len(relations):
                raise UncertainWrite('invalid_sp_budget_rule_response')
            for item in entries:
                if not isinstance(item, dict):
                    raise UncertainWrite('invalid_sp_budget_rule_response')
                index = item.get('index')
                if type(index) is not int or not 0 <= index < len(relations) or index in seen:
                    raise UncertainWrite('invalid_sp_budget_rule_result_index')
                seen.add(index)
                results[index]['status'] = status
                if status == 'rejected':
                    code = item.get('code', 'PROVIDER_REJECTED')
                    results[index]['code'] = code if isinstance(code, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', code) else 'PROVIDER_REJECTED'
        return {'results': results, 'readback_required': any(row['status'] != 'rejected' for row in results)}

    async def bulk_associate_budget_rules(self, subject, region, profile_id, relations, before_send=None):
        """Bulk-associate SP budget rules with campaigns (Suite S13, spend mutation).

        Verified against the pinned SP model: POST /sp/budgetRulesAssociation,
        body {'budgetRulesAssociations': [{budgetRuleId, campaignId}]},
        at most 50, 207 response {'budgetRulesAssociations':
        {successList, errorList}}.
        """
        validated = self._bulk_budget_rule_relations(relations)
        data = await self._request(subject, region, profile_id, 'POST', '/sp/budgetRulesAssociation',
                                   body={'budgetRulesAssociations': validated},
                                   media_type=JSON_MEDIA, before_send=before_send)
        return self._bulk_relation_outcomes('budgetRulesAssociations', data, validated)

    async def bulk_disassociate_budget_rules(self, subject, region, profile_id, relations, before_send=None):
        """Bulk-disassociate SP budget rules from campaigns (Suite S13).

        Verified against the pinned SP model: POST
        /sp/budgetRulesAssociation/delete, body {'budgetRulesDisAssociations':
        [{budgetRuleId, campaignId}]}, at most 50, same response shape as
        bulk association.
        """
        validated = self._bulk_budget_rule_relations(relations)
        data = await self._request(subject, region, profile_id, 'POST', '/sp/budgetRulesAssociation/delete',
                                   body={'budgetRulesDisAssociations': validated},
                                   media_type=JSON_MEDIA, before_send=before_send)
        return self._bulk_relation_outcomes('budgetRulesDisAssociations', data, validated)

    # -- SP optimisation rules (Suite S19/S20) ------------------------------------------
    def _campaign_optimization_rule(self, rule, *, for_update):
        """Validate one S19 campaign-optimization rule object.

        Pinned create schema requires campaignIds, recurrence, ruleAction,
        ruleType; update adds campaignOptimizationId. Pinned enums enforced:
        recurrence DAILY only, ruleAction ADOPT only, ruleType BID/KEYWORD/
        PRODUCT (schema note: only BID supported as of now), condition
        operators EQUAL_TO/GREATER_THAN/GREATER_THAN_OR_EQUAL_TO/LESS_THAN/
        LESS_THAN_OR_EQUAL_TO, condition metrics AVERAGE_BID/ROAS (schema
        note: ROAS is the only supported metric). Conditions, when present,
        are at most 3 (pinned maxItems). campaignIds at most 20 (create)
        and rule id at most 355 characters (pinned maxLength).
        """
        if not isinstance(rule, dict) or not rule:
            raise ValueError('Campaign optimization rule object required')
        required = {'campaignIds', 'recurrence', 'ruleAction', 'ruleType'}
        if for_update:
            required.add('campaignOptimizationId')
        if not required <= set(rule) <= {'campaignIds', 'campaignOptimizationId', 'recurrence',
                                         'ruleAction', 'ruleCondition', 'ruleName', 'ruleType'}:
            raise ValueError('Campaign optimization rule requires campaignIds, recurrence, ruleAction, ruleType'
                             + (', campaignOptimizationId' if for_update else ''))
        campaign_ids = rule['campaignIds']
        if not isinstance(campaign_ids, list) or not 1 <= len(campaign_ids) <= 20:
            raise ValueError('1 to 20 campaign ids required')
        out = {'campaignIds': [_id(value) for value in campaign_ids]}
        if len(set(out['campaignIds'])) != len(out['campaignIds']):
            raise ValueError('Duplicate campaign ids')
        if rule['recurrence'] != 'DAILY':
            raise ValueError('Campaign optimization recurrence must be DAILY')
        out['recurrence'] = 'DAILY'
        if rule['ruleAction'] != 'ADOPT':
            raise ValueError('Campaign optimization ruleAction must be ADOPT')
        out['ruleAction'] = 'ADOPT'
        if rule['ruleType'] not in {'BID', 'KEYWORD', 'PRODUCT'}:
            raise ValueError('Campaign optimization ruleType must be BID, KEYWORD or PRODUCT')
        out['ruleType'] = rule['ruleType']
        if for_update:
            rule_id = rule['campaignOptimizationId']
            if not isinstance(rule_id, str) or not 1 <= len(rule_id.strip()) <= 355 or any(ord(c) < 32 for c in rule_id):
                raise ValueError('Campaign optimization id required, maximum 355 characters')
            out['campaignOptimizationId'] = rule_id.strip()
        if 'ruleName' in rule:
            name = rule['ruleName']
            if not isinstance(name, str) or not name.strip() or any(ord(c) < 32 for c in name):
                raise ValueError('Campaign optimization rule name must be a nonempty string')
            out['ruleName'] = name.strip()
        if 'ruleCondition' in rule:
            conditions = rule['ruleCondition']
            if not isinstance(conditions, list) or not 1 <= len(conditions) <= 3:
                raise ValueError('1 to 3 rule conditions required')
            checked = []
            for condition in conditions:
                if not isinstance(condition, dict) or set(condition) != {'comparisonOperator', 'metricName', 'threshold'}:
                    raise ValueError('Rule condition requires comparisonOperator, metricName, threshold')
                if condition['comparisonOperator'] not in {'EQUAL_TO', 'GREATER_THAN', 'GREATER_THAN_OR_EQUAL_TO',
                                                           'LESS_THAN', 'LESS_THAN_OR_EQUAL_TO'}:
                    raise ValueError('Rule condition comparisonOperator is not a pinned value')
                if condition['metricName'] not in {'AVERAGE_BID', 'ROAS'}:
                    raise ValueError('Rule condition metricName must be AVERAGE_BID or ROAS')
                threshold = condition['threshold']
                if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or threshold != threshold or threshold in (float('inf'), float('-inf')):
                    raise ValueError('Rule condition threshold must be a finite number')
                checked.append({'comparisonOperator': condition['comparisonOperator'],
                                'metricName': condition['metricName'], 'threshold': threshold})
            out['ruleCondition'] = checked
        if len(json.dumps(out)) > 100000:
            raise ValueError('Campaign optimization rule exceeds local JSON bound')
        return out

    def _optimization_object(self, data):
        if not isinstance(data, dict):
            raise Rejected('invalid_sp_optimization_response')
        return data

    async def create_campaign_optimization_rule(self, subject, region, profile_id, rule, before_send=None):
        """Create one SP campaign-optimization rule (Suite S19, spend mutation).

        Verified against the pinned SP model: POST /sp/rules/campaignOptimization
        with media application/vnd.optimizationrules.v1+json, single rule
        object body (not an array), 200 response. A rule that fires changes
        bids, so creation is a spend mutation needing per-action approval live.
        """
        body = self._campaign_optimization_rule(rule, for_update=False)
        data = await self._request(subject, region, profile_id, 'POST', '/sp/rules/campaignOptimization',
                                   body=body, media_type='application/vnd.optimizationrules.v1+json',
                                   before_send=before_send)
        return self._optimization_object(data)

    async def update_campaign_optimization_rule(self, subject, region, profile_id, rule, before_send=None):
        """Update one SP campaign-optimization rule (Suite S19, spend mutation).

        Verified against the pinned SP model: PUT /sp/rules/campaignOptimization,
        same media and shape as create plus campaignOptimizationId.
        """
        body = self._campaign_optimization_rule(rule, for_update=True)
        data = await self._request(subject, region, profile_id, 'PUT', '/sp/rules/campaignOptimization',
                                   body=body, media_type='application/vnd.optimizationrules.v1+json',
                                   before_send=before_send)
        return self._optimization_object(data)

    async def get_campaign_optimization_rule(self, subject, region, profile_id, rule_id):
        """Get one SP campaign-optimization rule by id (Suite S19, read)."""
        if not isinstance(rule_id, str) or not 1 <= len(rule_id.strip()) <= 355 or any(ord(c) < 32 for c in rule_id):
            raise ValueError('Campaign optimization id required, maximum 355 characters')
        data = await self._request(subject, region, profile_id, 'GET',
                                   '/sp/rules/campaignOptimization/' + rule_id.strip(),
                                   media_type='application/vnd.optimizationrules.v1+json')
        return self._optimization_object(data)

    async def delete_campaign_optimization_rule(self, subject, region, profile_id, rule_id, before_send=None):
        """Delete one SP campaign-optimization rule (Suite S19, spend mutation).

        Verified against the pinned SP model: DELETE
        /sp/rules/campaignOptimization/{campaignOptimizationId}. Deletion is
        irreversible; result still requires readback.
        """
        if not isinstance(rule_id, str) or not 1 <= len(rule_id.strip()) <= 355 or any(ord(c) < 32 for c in rule_id):
            raise ValueError('Campaign optimization id required, maximum 355 characters')
        data = await self._request(subject, region, profile_id, 'DELETE',
                                   '/sp/rules/campaignOptimization/' + rule_id.strip(),
                                   media_type='application/vnd.optimizationrules.v1+json',
                                   before_send=before_send)
        return self._optimization_object(data)

    def _campaign_id_list(self, campaign_ids, maximum):
        if not isinstance(campaign_ids, list) or not 1 <= len(campaign_ids) <= maximum:
            raise ValueError('Bounded nonempty campaign id list required')
        identifiers = [_id(value) for value in campaign_ids]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError('Duplicate campaign ids')
        return identifiers

    async def campaign_optimization_eligibility(self, subject, region, profile_id, campaign_ids, *, require_performance_metrics=None, before_send=None):
        """Check S19 eligibility for campaigns (Suite S19, read).

        Verified against the pinned SP model: POST
        /sp/rules/campaignOptimization/eligibility, body {campaignIds}
        at most 100, optional requirePerformanceMetrics boolean.
        """
        body = {'campaignIds': self._campaign_id_list(campaign_ids, 100)}
        if require_performance_metrics is not None:
            if not isinstance(require_performance_metrics, bool):
                raise ValueError('requirePerformanceMetrics must be a boolean')
            body['requirePerformanceMetrics'] = require_performance_metrics
        data = await self._request(subject, region, profile_id, 'POST',
                                   '/sp/rules/campaignOptimization/eligibility',
                                   body=body, media_type='application/vnd.optimizationrules.v1+json',
                                   before_send=before_send)
        return self._optimization_object(data)

    async def campaign_optimization_state(self, subject, region, profile_id, campaign_ids, before_send=None):
        """Get S19 rule state for campaigns (Suite S19, read).

        Verified against the pinned SP model: POST
        /sp/rules/campaignOptimization/state, body {campaignIds} at most
        100. The pinned policy notes a recommended refresh of once a day.
        """
        body = {'campaignIds': self._campaign_id_list(campaign_ids, 100)}
        data = await self._request(subject, region, profile_id, 'POST',
                                   '/sp/rules/campaignOptimization/state',
                                   body=body, media_type='application/vnd.optimizationrules.v1+json',
                                   before_send=before_send)
        return self._optimization_object(data)

    # -- S20: optimisation rules family 2 (v1 media only; v2 not wired) -----------
    def _optimization_rules_v1(self, rules, *, for_update):
        """Validate S20 v1 optimisation rule bodies. Bounded passthrough.

        Pinned v1 caps: create takes exactly 1 rule (maxItems 1 — callers
        expecting bulk must call repeatedly or use v2, which is not wired
        here); update takes 1–25 rules each requiring optimizationRuleId.
        Rule bodies are provider-validated beyond the id requirement and
        the local 100,000-character JSON bound. v2 (1–300 rules, budget
        rules excluded) is a separate versioned variant, not a patch on v1.
        """
        if not isinstance(rules, list):
            raise ValueError('Optimisation rule list required')
        if for_update:
            if not 1 <= len(rules) <= 25:
                raise ValueError('1 to 25 optimisation rules required for update')
        elif len(rules) != 1:
            raise ValueError('v1 optimisation rule create takes exactly 1 rule')
        checked = []
        for item in rules:
            if not isinstance(item, dict) or not item:
                raise ValueError('Optimisation rule object required')
            out = dict(item)
            if for_update:
                rule_id = out.get('optimizationRuleId')
                if not isinstance(rule_id, str) or not rule_id.strip() or len(rule_id.strip()) > 100 or any(ord(c) < 32 for c in rule_id):
                    raise ValueError('Optimisation rule update requires optimizationRuleId')
                out['optimizationRuleId'] = rule_id.strip()
            if len(json.dumps(out)) > 100000:
                raise ValueError('Optimisation rule exceeds local JSON bound')
            checked.append(out)
        return checked

    def _optimization_v1_responses(self, data):
        """Return S20 v1 code+responses verbatim (provider codes, no mapping)."""
        if not isinstance(data, dict) or not isinstance(data.get('responses'), list):
            raise UncertainWrite('invalid_sp_optimization_response')
        return {'code': data.get('code'), 'responses': data['responses'], 'readback_required': True}

    async def create_optimization_rules(self, subject, region, profile_id, rules, before_send=None):
        """Create SP optimisation rules, v1 (Suite S20, spend mutation).

        Verified against the pinned SP model: POST /sp/rules/optimization
        with media application/vnd.spoptimizationrules.v1+json, body
        {'optimizationRules': [...]} of exactly 1 rule, 207 response
        {code, responses}. Rules that fire change bids/budgets/targeting,
        so creation is a spend mutation needing per-action approval live.
        """
        body = {'optimizationRules': self._optimization_rules_v1(rules, for_update=False)}
        data = await self._request(subject, region, profile_id, 'POST', '/sp/rules/optimization',
                                   body=body, media_type='application/vnd.spoptimizationrules.v1+json',
                                   before_send=before_send)
        return self._optimization_v1_responses(data)

    async def update_optimization_rules(self, subject, region, profile_id, rules, before_send=None):
        """Update SP optimisation rules, v1 (Suite S20, spend mutation).

        Verified against the pinned SP model: PUT /sp/rules/optimization,
        same v1 media, body {'optimizationRules': [...]} of 1–25 rules
        each carrying optimizationRuleId.
        """
        body = {'optimizationRules': self._optimization_rules_v1(rules, for_update=True)}
        data = await self._request(subject, region, profile_id, 'PUT', '/sp/rules/optimization',
                                   body=body, media_type='application/vnd.spoptimizationrules.v1+json',
                                   before_send=before_send)
        return self._optimization_v1_responses(data)

    async def search_optimization_rules(self, subject, region, profile_id, *, campaign_filter=None, rule_filter=None, next_token=None, page_size=None):
        """Search SP optimisation rules, v1 (Suite S20, read).

        Verified against the pinned SP model: POST /sp/rules/optimization/search,
        v1 media, optional campaignFilter / optimizationRuleFilter objects
        (the campaign filter returns associated Bid and Targeting rules only,
        never budget rules, per its pinned description), nextToken, pageSize.
        """
        body = {}
        for key, value in (('campaignFilter', campaign_filter), ('optimizationRuleFilter', rule_filter)):
            if value is not None:
                if not isinstance(value, dict) or not value:
                    raise ValueError('Optimisation rule filter must be a nonempty object')
                body[key] = value
        if next_token is not None:
            if not isinstance(next_token, str) or not 1 <= len(next_token) <= 4096:
                raise ValueError('Bounded pagination token required')
            body['nextToken'] = next_token
        if page_size is not None:
            if isinstance(page_size, bool) or not isinstance(page_size, (int, float)) or page_size <= 0:
                raise ValueError('Optimisation rule page size must be a positive number')
            body['pageSize'] = page_size
        data = await self._request(subject, region, profile_id, 'POST', '/sp/rules/optimization/search',
                                   body=body, media_type='application/vnd.spoptimizationrules.v1+json')
        if not isinstance(data, dict):
            raise Rejected('invalid_sp_optimization_response')
        return data

    async def associate_optimization_rules(self, subject, region, profile_id, campaign_id, rule_ids, before_send=None):
        """Associate S20 optimisation rules with a campaign (Suite S20, spend mutation).

        Verified against the pinned SP model: POST
        /sp/campaigns/{campaignId}/optimizationRules, v1 media, body
        {'optimizationRuleIds': [...]} at most 25 (the request description
        also caps associations at 100 rules per campaign overall).
        """
        if not isinstance(rule_ids, list) or not 1 <= len(rule_ids) <= 25:
            raise ValueError('1 to 25 optimisation rule ids required')
        identifiers = []
        for value in rule_ids:
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > 100 or any(ord(c) < 32 for c in value):
                raise ValueError('Optimisation rule id required, maximum 100 characters')
            identifiers.append(value.strip())
        if len(set(identifiers)) != len(identifiers):
            raise ValueError('Duplicate optimisation rule association')
        data = await self._request(subject, region, profile_id, 'POST',
                                   '/sp/campaigns/' + _id(campaign_id) + '/optimizationRules',
                                   body={'optimizationRuleIds': identifiers},
                                   media_type='application/vnd.spoptimizationrules.v1+json',
                                   before_send=before_send)
        return self._optimization_v1_responses(data)

    # -- SP recommendations (Suite S22, all reads) --------------------------------------
    def _recommendation_object(self, data):
        if not isinstance(data, dict):
            raise Rejected('invalid_sp_recommendation_response')
        return data

    def _recommendation_request(self, request, *, discriminator_values=None):
        """Validate a recommendation request body. Bounded passthrough.

        Discriminated endpoints (keywords/bid/global) get their pinned
        recommendationType values checked; the oneOf variant shapes are
        provider-validated. Every body is bounded to 100,000 JSON
        characters (local bound). These are reads: no spend changes.
        """
        if not isinstance(request, dict) or not request:
            raise ValueError('Recommendation request object required')
        if discriminator_values is not None and request.get('recommendationType') not in discriminator_values:
            raise ValueError('Recommendation recommendationType is not a pinned value')
        if len(json.dumps(request)) > 100000:
            raise ValueError('Recommendation request exceeds local JSON bound')
        return request

    def _recommendation_id_filter(self, value):
        if not isinstance(value, dict) or set(value) != {'include'} or not isinstance(value['include'], list) or not 1 <= len(value['include']) <= 100:
            raise ValueError('Recommendation filter requires include with 1 to 100 ids')
        return {'include': [_id(item) for item in value['include']]}

    async def get_campaign_recommendations(self, subject, region, profile_id, *, campaign_ids=None, next_token=None, max_results=None):
        """GET SP campaign recommendations (Suite S22, read, v1 response media).

        Verified against the pinned SP model: GET /sp/campaign/recommendations
        with campaignIds/nextToken/maxResults query params. Migration-guide
        note carried from the matrix: campaign recommendations are NOT
        migrable to Unified — keep using v3-era campaign recommendations.
        """
        params = {}
        if campaign_ids is not None:
            if not isinstance(campaign_ids, list) or not 1 <= len(campaign_ids) <= 100:
                raise ValueError('1 to 100 campaign ids required')
            identifiers = [_id(value) for value in campaign_ids]
            if len(set(identifiers)) != len(identifiers):
                raise ValueError('Duplicate campaign ids')
            params['campaignIds'] = ','.join(identifiers)
        if next_token is not None:
            if not isinstance(next_token, str) or not 1 <= len(next_token) <= 4096:
                raise ValueError('Bounded pagination token required')
            params['nextToken'] = next_token
        if max_results is not None:
            if type(max_results) is not int or not 1 <= max_results <= 100:
                raise ValueError('Max results must be 1 to 100')
            params['maxResults'] = max_results
        data = await self._request(subject, region, profile_id, 'GET', '/sp/campaign/recommendations',
                                   media_type=JSON_MEDIA, params=params or None,
                                   accept_type='application/vnd.spgetcampaignrecommendationsresponse.v1+json')
        return self._recommendation_object(data)

    async def fetch_campaign_recommendations(self, subject, region, profile_id, campaigns, *, max_results=None, next_token=None):
        """POST SP campaign recommendations, v2 (Suite S22, read).

        Verified against the pinned SP model: POST /sp/campaign/recommendations
        with request media ...request.v2+json, body {campaigns: [{campaignId,
        recommendationType}]} of 1–10 campaigns, maxResults 1–5 (pinned
        maximum), optional nextToken. recommendationType values are
        provider-validated (the RecommendationType enum was not pinned in
        the local read); campaignId is validated.
        """
        if not isinstance(campaigns, list) or not 1 <= len(campaigns) <= 10:
            raise ValueError('1 to 10 campaigns required')
        validated = []
        for item in campaigns:
            if not isinstance(item, dict) or set(item) - {'campaignId', 'recommendationType'} or 'campaignId' not in item or 'recommendationType' not in item:
                raise ValueError('Campaign recommendation requires campaignId and recommendationType')
            if not isinstance(item['recommendationType'], str) or not item['recommendationType'].strip():
                raise ValueError('Campaign recommendationType must be a nonempty string')
            validated.append({'campaignId': _id(item['campaignId']),
                              'recommendationType': item['recommendationType'].strip()})
        body = {'campaigns': validated}
        if max_results is not None:
            if type(max_results) is not int or not 1 <= max_results <= 5:
                raise ValueError('Max results must be 1 to 5')
            body['maxResults'] = max_results
        if next_token is not None:
            if not isinstance(next_token, str) or not 1 <= len(next_token) <= 4096:
                raise ValueError('Bounded pagination token required')
            body['nextToken'] = next_token
        data = await self._request(subject, region, profile_id, 'POST', '/sp/campaign/recommendations',
                                   body=body,
                                   media_type='application/vnd.spgetcampaignrecommendationsrequest.v2+json',
                                   accept_type='application/vnd.spgetcampaignrecommendationsresponse.v2+json')
        return self._recommendation_object(data)

    async def keyword_recommendations(self, subject, region, profile_id, request, *, version='v3'):
        """SP keyword recommendations (Suite S22, read).

        Verified against the pinned SP model: POST
        /sp/targets/keywords/recommendations with versioned media v3/v4/v5;
        the request is discriminated on recommendationType
        (KEYWORDS_FOR_ADGROUP / KEYWORDS_FOR_ASINS), which is checked; the
        oneOf variant shapes are provider-validated.
        """
        if version not in {'v3', 'v4', 'v5'}:
            raise ValueError('Keyword recommendation version must be v3, v4 or v5')
        body = self._recommendation_request(request, discriminator_values={'KEYWORDS_FOR_ADGROUP', 'KEYWORDS_FOR_ASINS'})
        media = 'application/vnd.spkeywordsrecommendation.%s+json' % version
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targets/keywords/recommendations',
                                   body=body, media_type=media, accept_type=media)
        return self._recommendation_object(data)

    async def product_recommendations(self, subject, region, profile_id, request, *, response='asins'):
        """SP product recommendations (Suite S22, read).

        Verified against the pinned SP model: POST
        /sp/targets/products/recommendations with request media
        ...spproductrecommendation.v3+json. adAsins items are pinned to
        exactly 10 characters and are validated; count, when present, is a
        positive integer. The response media (asins vs themes) is selected
        by the caller: 'asins' (default) or 'themes'.
        """
        if response not in {'asins', 'themes'}:
            raise ValueError("Product recommendation response must be 'asins' or 'themes'")
        if not isinstance(request, dict) or not request:
            raise ValueError('Recommendation request object required')
        if 'adAsins' in request:
            asins = request['adAsins']
            if not isinstance(asins, list) or not asins or any(not isinstance(a, str) or len(a) != 10 for a in asins):
                raise ValueError('Product recommendation adAsins must be 10-character strings')
        if 'count' in request and (type(request['count']) is not int or request['count'] < 1):
            raise ValueError('Product recommendation count must be a positive integer')
        if len(json.dumps(request)) > 100000:
            raise ValueError('Recommendation request exceeds local JSON bound')
        accept = 'application/vnd.spproductrecommendationresponse.%s.v3+json' % response
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targets/products/recommendations',
                                   body=request, media_type='application/vnd.spproductrecommendation.v3+json',
                                   accept_type=accept)
        return self._recommendation_object(data)

    async def category_recommendations(self, subject, region, profile_id, request, *, locale=None):
        """SP category recommendations (Suite S22, read).

        Verified against the pinned SP model: POST
        /sp/targets/categories/recommendations with request media
        ...spproducttargeting.v3+json. asins is a list of at most 10,000
        (pinned maxItems); includeAncestor, when present, is a boolean;
        locale, when given, goes as a query param (the pinned spec's
        locale query). The response version (v3/v4/v5) is provider-selected;
        no Accept override is set.
        """
        if not isinstance(request, dict) or not request:
            raise ValueError('Recommendation request object required')
        if 'asins' in request:
            asins = request['asins']
            if not isinstance(asins, list) or not 1 <= len(asins) <= 10000 or any(not isinstance(a, str) or not a for a in asins):
                raise ValueError('Category recommendation asins must be 1 to 10000 nonempty strings')
        if 'includeAncestor' in request and not isinstance(request['includeAncestor'], bool):
            raise ValueError('Category recommendation includeAncestor must be a boolean')
        if len(json.dumps(request)) > 100000:
            raise ValueError('Recommendation request exceeds local JSON bound')
        params = None
        if locale is not None:
            if not isinstance(locale, str) or not locale.strip() or len(locale.strip()) > 50:
                raise ValueError('Category recommendation locale must be a nonempty string')
            params = {'locale': locale.strip()}
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targets/categories/recommendations',
                                   body=request, media_type='application/vnd.spproducttargeting.v3+json',
                                   params=params)
        return self._recommendation_object(data)

    async def bid_recommendations(self, subject, region, profile_id, request, *, version='v3'):
        """SP theme-based bid recommendations (Suite S22, read).

        Verified against the pinned SP model: POST
        /sp/targets/bid/recommendations with versioned media v3/v4/v5;
        recommendationType is discriminated (BIDS_FOR_EXISTING_AD_GROUP /
        BIDS_FOR_NEW_AD_GROUP) and checked; variant shapes are
        provider-validated.
        """
        if version not in {'v3', 'v4', 'v5'}:
            raise ValueError('Bid recommendation version must be v3, v4 or v5')
        body = self._recommendation_request(request, discriminator_values={'BIDS_FOR_EXISTING_AD_GROUP', 'BIDS_FOR_NEW_AD_GROUP'})
        media = 'application/vnd.spthemebasedbidrecommendation.%s+json' % version
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targets/bid/recommendations',
                                   body=body, media_type=media, accept_type=media)
        return self._recommendation_object(data)

    async def target_promotion_group_recommendations(self, subject, region, profile_id, request):
        """SP target promotion group recommendations (Suite S22, read).

        Verified against the pinned SP model: POST
        /sp/targetPromotionGroups/recommendations with v1 media. Filter
        objects, when present, carry include lists of validated ids;
        maxResults is pinned 1–1000; nextToken is bounded.
        """
        if not isinstance(request, dict):
            raise ValueError('Recommendation request object required')
        body = {}
        for key in ('adGroupIdFilter', 'campaignIdFilter', 'adIdFilter'):
            if key in request:
                body[key] = self._recommendation_id_filter(request[key])
        if set(request) - {'adGroupIdFilter', 'campaignIdFilter', 'adIdFilter', 'maxResults', 'nextToken'}:
            raise ValueError('Unsupported target promotion group recommendation fields')
        if 'maxResults' in request:
            if type(request['maxResults']) is not int or not 1 <= request['maxResults'] <= 1000:
                raise ValueError('Max results must be 1 to 1000')
            body['maxResults'] = request['maxResults']
        if 'nextToken' in request:
            if not isinstance(request['nextToken'], str) or not 1 <= len(request['nextToken']) <= 4096:
                raise ValueError('Bounded pagination token required')
            body['nextToken'] = request['nextToken']
        if len(json.dumps(body)) > 100000:
            raise ValueError('Recommendation request exceeds local JSON bound')
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targetPromotionGroups/recommendations',
                                   body=body, media_type='application/vnd.spTargetPromotionGroupsRecommendations.v1+json',
                                   accept_type='application/vnd.spTargetPromotionGroupsRecommendations.v1+json')
        return self._recommendation_object(data)

    async def keyword_group_recommendations(self, subject, region, profile_id, request, *, locale=None):
        """SP keyword group recommendations (Suite S22, read).

        Verified against the pinned SP model: POST
        /sp/targeting/recommendations/keywordGroups with v1.0 media.
        asins is required, 1–1000 items of at most 32 characters (pinned);
        countryCode/nextToken, when present, are strings. locale, when
        given, goes as a locale header (the pinned spec's locale header).
        """
        if not isinstance(request, dict) or not request:
            raise ValueError('Recommendation request object required')
        asins = request.get('asins')
        if not isinstance(asins, list) or not 1 <= len(asins) <= 1000 or any(not isinstance(a, str) or not a or len(a) > 32 for a in asins):
            raise ValueError('Keyword group recommendation asins must be 1 to 1000 strings of at most 32 characters')
        for key in ('countryCode', 'nextToken'):
            if key in request and (not isinstance(request[key], str) or not request[key].strip()):
                raise ValueError('Keyword group recommendation %s must be a nonempty string' % key)
        if set(request) - {'asins', 'countryCode', 'nextToken'}:
            raise ValueError('Unsupported keyword group recommendation fields')
        if len(json.dumps(request)) > 100000:
            raise ValueError('Recommendation request exceeds local JSON bound')
        headers = None
        if locale is not None:
            if not isinstance(locale, str) or not locale.strip() or len(locale.strip()) > 50:
                raise ValueError('Keyword group recommendation locale must be a nonempty string')
            headers = {'locale': locale.strip()}
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targeting/recommendations/keywordGroups',
                                   body=request, media_type='application/vnd.spkeywordgroupsrecommendations.v1.0+json',
                                   accept_type='application/vnd.spkeywordgroupsrecommendations.v1.0+json',
                                   headers=headers)
        return self._recommendation_object(data)

    async def negative_brand_recommendations(self, subject, region, profile_id):
        """SP negative brand recommendations (Suite S22, read).

        Verified against the pinned SP model: GET
        /sp/negativeTargets/brands/recommendations with v3 response media.
        The pinned Prefer header is not passable through this adapter and
        is left to provider defaults.
        """
        data = await self._request(subject, region, profile_id, 'GET', '/sp/negativeTargets/brands/recommendations',
                                   media_type=JSON_MEDIA,
                                   accept_type='application/vnd.spproducttargetingresponse.v3+json')
        return self._recommendation_object(data)

    async def global_bid_recommendations(self, subject, region, profile_id, request, *, account_id):
        """SP multi-country bid recommendations (Suite S22, read).

        Verified against the pinned SP model: POST
        /sp/global/targets/bid/recommendations with plain application/json
        request media and global v1 response media. recommendationType is
        discriminated (BIDS_FOR_EXISTING_AD_GROUP / BIDS_FOR_NEW_AD_GROUP)
        and checked. The pinned AccountId header is required and is sent
        from the caller's account_id argument (never from stored state).
        """
        if not isinstance(account_id, str) or not account_id.strip() or len(account_id.strip()) > 100:
            raise ValueError('Global recommendation account id required, maximum 100 characters')
        body = self._recommendation_request(request, discriminator_values={'BIDS_FOR_EXISTING_AD_GROUP', 'BIDS_FOR_NEW_AD_GROUP'})
        data = await self._request(subject, region, profile_id, 'POST', '/sp/global/targets/bid/recommendations',
                                   body=body, media_type=JSON_MEDIA,
                                   accept_type='application/vnd.spthemebasedglobalbidrecommendation.v1+json',
                                   headers={'Amazon-Ads-AccountId': account_id.strip()})
        return self._recommendation_object(data)

    async def global_keyword_recommendations(self, subject, region, profile_id, request, *, account_id):
        """SP multi-country keyword recommendations (Suite S22, read).

        Verified against the pinned SP model: POST
        /sp/global/targets/keywords/recommendations/list with v5 media.
        recommendationType is discriminated (KEYWORDS_FOR_ADGROUP /
        KEYWORDS_FOR_ASINS) and checked. The pinned AccountId header is
        required and is sent from the caller's account_id argument.
        """
        if not isinstance(account_id, str) or not account_id.strip() or len(account_id.strip()) > 100:
            raise ValueError('Global recommendation account id required, maximum 100 characters')
        body = self._recommendation_request(request, discriminator_values={'KEYWORDS_FOR_ADGROUP', 'KEYWORDS_FOR_ASINS'})
        media = 'application/vnd.spkeywordsrecommendation.v5+json'
        data = await self._request(subject, region, profile_id, 'POST', '/sp/global/targets/keywords/recommendations/list',
                                   body=body, media_type=media, accept_type=media,
                                   headers={'Amazon-Ads-AccountId': account_id.strip()})
        return self._recommendation_object(data)

    # -- SP targeting discovery + promotion groups (Suite S23) -------------------------
    def _path_segment(self, value, what):
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 100 or '/' in value or any(ord(c) < 32 for c in value):
            raise ValueError('%s must be a nonempty path-safe string' % what)
        return value.strip()

    async def list_targetable_categories(self, subject, region, profile_id, *, locale=None):
        """List SP targetable categories (Suite S23, read).

        Verified against the pinned SP model: GET /sp/targets/categories
        with an optional locale query param. The v3 response media is used
        as Accept; v4/v5 differ only via the pinned Prefer header, which
        is not passable through this adapter and is left to defaults.
        """
        params = None
        if locale is not None:
            if not isinstance(locale, str) or not locale.strip() or len(locale.strip()) > 50:
                raise ValueError('Category locale must be a nonempty string')
            params = {'locale': locale.strip()}
        data = await self._request(subject, region, profile_id, 'GET', '/sp/targets/categories',
                                   media_type=JSON_MEDIA, params=params,
                                   accept_type='application/vnd.spproducttargetingresponse.v3+json')
        return self._recommendation_object(data)

    async def get_category_refinements(self, subject, region, profile_id, category_id, *, locale=None):
        """Get refinements for one SP targetable category (Suite S23, read).

        Verified against the pinned SP model: GET
        /sp/targets/category/{categoryId}/refinements (singular 'category'
        in the path — the matrix's '/sp/targets/categories/...' spelling
        would 404) with an optional locale query param.
        """
        segment = self._path_segment(category_id, 'Category id')
        params = None
        if locale is not None:
            if not isinstance(locale, str) or not locale.strip() or len(locale.strip()) > 50:
                raise ValueError('Category locale must be a nonempty string')
            params = {'locale': locale.strip()}
        data = await self._request(subject, region, profile_id, 'GET',
                                   '/sp/targets/category/' + segment + '/refinements',
                                   media_type=JSON_MEDIA, params=params,
                                   accept_type='application/vnd.spproducttargetingresponse.v3+json')
        return self._recommendation_object(data)

    async def get_targetable_asin_counts(self, subject, region, profile_id, request):
        """Get SP targetable ASIN counts for a category (Suite S23, read).

        Verified against the pinned SP model: POST /sp/targets/products/count
        with v3 targeting media. category is required (pinned); the
        range/brand/genre filters are provider-validated; isPrimeShipping,
        when present, must be a boolean.
        """
        if not isinstance(request, dict) or not request:
            raise ValueError('Targetable ASIN count request object required')
        category = request.get('category')
        if not isinstance(category, str) or not category.strip():
            raise ValueError('Targetable ASIN count requires category')
        if 'isPrimeShipping' in request and not isinstance(request['isPrimeShipping'], bool):
            raise ValueError('Targetable ASIN count isPrimeShipping must be a boolean')
        if set(request) - {'category', 'ageRanges', 'brands', 'genres', 'isPrimeShipping', 'priceRange', 'ratingRange'}:
            raise ValueError('Unsupported targetable ASIN count fields')
        if len(json.dumps(request)) > 100000:
            raise ValueError('Targetable ASIN count request exceeds local JSON bound')
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targets/products/count',
                                   body=request, media_type='application/vnd.spproducttargeting.v3+json',
                                   accept_type='application/vnd.spproducttargetingresponse.v3+json')
        return self._recommendation_object(data)

    async def search_brands(self, subject, region, profile_id, keyword):
        """Search SP brands for negative targeting (Suite S23, read).

        Verified against the pinned SP model: POST
        /sp/negativeTargets/brands/search with v3 targeting media, body
        {keyword}. Assigned here (not S22): it is a discovery read, and
        S22 covered only the brands *recommendations* GET.
        """
        if not isinstance(keyword, str) or not keyword.strip() or len(keyword.strip()) > 255:
            raise ValueError('Brand search keyword required, maximum 255 characters')
        data = await self._request(subject, region, profile_id, 'POST', '/sp/negativeTargets/brands/search',
                                   body={'keyword': keyword.strip()},
                                   media_type='application/vnd.spproducttargeting.v3+json',
                                   accept_type='application/vnd.spproducttargetingresponse.v3+json')
        return self._recommendation_object(data)

    def _promotion_group_media(self, kind, version):
        if version not in {'v1', 'v2'}:
            raise ValueError('Promotion group version must be v1 or v2')
        base = {'group': 'sptargetpromotiongroup', 'targets': 'sptargetpromotiongrouptarget'}[kind]
        return 'application/vnd.%s.%s+json' % (base, version)

    def _promotion_create_group_v2(self, request):
        """Validate a v2 promotion-group create, mirroring the preflight.

        The sanctioned write path (ads_promotion_workflow.promotion_request)
        requires v2 media and exactly this shape: source adGroupId, 1–2
        existing destination ad groups, group name, optional adIds. Source
        and destinations must be distinct. This adapter mirrors that
        validation so a body rejected by the preflight never reaches the
        provider through this method either.
        """
        if not isinstance(request, dict) or set(request) - {'adGroupId', 'adIds', 'existingCampaignDetails', 'targetPromotionGroupName'}:
            raise ValueError('Promotion group create allows adGroupId, adIds, existingCampaignDetails, targetPromotionGroupName')
        if 'adGroupId' not in request or 'existingCampaignDetails' not in request or 'targetPromotionGroupName' not in request:
            raise ValueError('Promotion group create requires adGroupId, existingCampaignDetails, targetPromotionGroupName')
        name = request['targetPromotionGroupName']
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 255:
            raise ValueError('Promotion group name required, maximum 255 characters')
        out = {'adGroupId': _id(request['adGroupId']), 'targetPromotionGroupName': name.strip()}
        destinations = request['existingCampaignDetails']
        if not isinstance(destinations, list) or not 1 <= len(destinations) <= 2:
            raise ValueError('One or two existing destination ad groups required')
        checked_destinations = []
        for item in destinations:
            if not isinstance(item, dict) or set(item) != {'adGroupId'}:
                raise ValueError('Exact existing ad-group references required')
            checked_destinations.append({'adGroupId': _id(item['adGroupId'])})
        out['existingCampaignDetails'] = checked_destinations
        ids = [out['adGroupId']] + [item['adGroupId'] for item in checked_destinations]
        if len(ids) != len(set(ids)):
            raise ValueError('Source and destination ad groups must be distinct')
        if 'adIds' in request:
            ad_ids = request['adIds']
            if not isinstance(ad_ids, list) or not 1 <= len(ad_ids) <= 1000:
                raise ValueError('Promotion group adIds must be 1 to 1000 ids')
            out['adIds'] = [_id(value) for value in ad_ids]
        return out

    async def create_target_promotion_group(self, subject, region, profile_id, request, *, version='v2', before_send=None):
        """Create an SP target promotion group (Suite S23, spend mutation).

        Verified against the pinned SP model: POST /sp/targetPromotionGroups
        with v1/v2 media; v2 is the default because the promotion preflight
        workflow requires v2 media for this write, and v2 bodies are
        validated to the preflight's exact shape. v1 bodies are bounded
        passthrough (the v1 shape is model-present but not preflighted).
        Writes to promotion groups must additionally pass the pause
        preflight (ads_promotion_workflow.verify_promotion_pause) at the
        workflow layer — this adapter method alone does not grant it.
        """
        if version == 'v2':
            body = self._promotion_create_group_v2(request)
        else:
            if version != 'v1':
                raise ValueError('Promotion group version must be v1 or v2')
            if not isinstance(request, dict) or not request or len(json.dumps(request)) > 100000:
                raise ValueError('Promotion group create object required')
            body = request
        media = self._promotion_group_media('group', version)
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targetPromotionGroups',
                                   body=body, media_type=media, accept_type=media, before_send=before_send)
        return self._recommendation_object(data)

    def _promotion_list_body(self, request, *, version, target_list):
        allowed = {'adGroupIdFilter', 'targetPromotionGroupIdFilter', 'maxResults', 'nextToken'}
        if version == 'v2' and not target_list:
            allowed |= {'sourceAdGroupIdFilter', 'destinationAdGroupIdFilter'}
        if not isinstance(request, dict) or set(request) - allowed:
            raise ValueError('Unsupported promotion group list fields')
        body = {}
        for key in allowed & {'adGroupIdFilter', 'targetPromotionGroupIdFilter', 'sourceAdGroupIdFilter', 'destinationAdGroupIdFilter'}:
            if key in request:
                body[key] = self._recommendation_id_filter(request[key])
        if 'maxResults' in request:
            if type(request['maxResults']) is not int or not 1 <= request['maxResults'] <= 1000:
                raise ValueError('Max results must be 1 to 1000')
            body['maxResults'] = request['maxResults']
        if 'nextToken' in request:
            if not isinstance(request['nextToken'], str) or not 1 <= len(request['nextToken']) <= 4096:
                raise ValueError('Bounded pagination token required')
            body['nextToken'] = request['nextToken']
        return body

    async def list_target_promotion_groups(self, subject, region, profile_id, request=None, *, version='v2'):
        """List SP target promotion groups (Suite S23, read).

        Verified against the pinned SP model: POST /sp/targetPromotionGroups/list
        with v1/v2 media; v2 adds source/destination ad-group filters.
        """
        body = self._promotion_list_body(request or {}, version=version, target_list=False)
        media = self._promotion_group_media('group', version)
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targetPromotionGroups/list',
                                   body=body, media_type=media, accept_type=media)
        return self._recommendation_object(data)

    def _promotion_targets_v2(self, request):
        """Validate v2 promotion-group targets, mirroring the preflight.

        Exactly {targetPromotionGroupId, targets}; 1–20 targets; each item
        exactly one keywordTarget or productTarget with exact keys
        (keyword/target, matchType, bid); bid must be finite, positive and
        within the configured bid ceiling (the preflight's rule — no
        universal floor is applied here).
        """
        if not isinstance(request, dict) or set(request) != {'targetPromotionGroupId', 'targets'}:
            raise ValueError('Promotion targets require targetPromotionGroupId and targets')
        targets = request['targets']
        if not isinstance(targets, list) or not 1 <= len(targets) <= 20:
            raise ValueError('One to twenty promotion targets required')
        checked = []
        for item in targets:
            if not isinstance(item, dict) or len(item) != 1:
                raise ValueError('One exact keyword or product target required per item')
            kind = next(iter(item))
            if kind not in {'keywordTarget', 'productTarget'} or not isinstance(item[kind], dict):
                raise ValueError('Exact keyword or product target required')
            allowed = {'keyword', 'matchType', 'bid'} if kind == 'keywordTarget' else {'target', 'matchType', 'bid'}
            if set(item[kind]) != allowed:
                raise ValueError('Target text, match type and explicit bid required')
            bid = item[kind]['bid']
            if isinstance(bid, bool) or not isinstance(bid, (int, float)) or bid != bid or bid in (float('inf'), float('-inf')) or bid <= 0 or bid > float(self.limits.max_bid):
                raise ValueError('Target bid exceeds configured backend ceiling')
            checked.append({kind: dict(item[kind])})
        return {'targetPromotionGroupId': _id(request['targetPromotionGroupId']), 'targets': checked}

    async def create_target_promotion_group_targets(self, subject, region, profile_id, request, *, version='v2', before_send=None):
        """Add targets to an SP target promotion group (Suite S23, spend mutation).

        Verified against the pinned SP model: POST
        /sp/targetPromotionGroups/targets with v1/v2 target media; v2 is
        the default because the promotion preflight requires v2 media for
        this write, and v2 bodies are validated to the preflight's exact
        shape. The pause preflight (see create_target_promotion_group)
        applies at the workflow layer.
        """
        if version == 'v2':
            body = self._promotion_targets_v2(request)
        else:
            if version != 'v1':
                raise ValueError('Promotion group version must be v1 or v2')
            if not isinstance(request, dict) or not request or len(json.dumps(request)) > 100000:
                raise ValueError('Promotion targets object required')
            body = request
        media = self._promotion_group_media('targets', version)
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targetPromotionGroups/targets',
                                   body=body, media_type=media, accept_type=media, before_send=before_send)
        if not isinstance(data, dict):
            raise Rejected('invalid_sp_promotion_targets_response')
        data = dict(data)
        data['readback_required'] = True
        return data

    # -- SP budget usage + budget recommendations (Suite S14) -------------------------
    def _budget_campaign_ids(self, campaign_ids):
        if not isinstance(campaign_ids, list) or not 1 <= len(campaign_ids) <= 100:
            raise ValueError('Budget requests require 1 to 100 campaign ids')
        return [_id(value) for value in campaign_ids]

    async def campaign_budget_usage(self, subject, region, profile_id, campaign_ids):
        """SP campaign budget usage (Suite S14, POST read).

        Verified against the pinned SP model: POST
        /sp/campaigns/budget/usage with v1 media, body {campaignIds
        1–100}; 207 response {success, error} returned verbatim.
        Distinct from portfolio budget usage (S21).
        """
        media = 'application/vnd.spcampaignbudgetusage.v1+json'
        data = await self._request(subject, region, profile_id, 'POST', '/sp/campaigns/budget/usage',
                                   body={'campaignIds': self._budget_campaign_ids(campaign_ids)},
                                   media_type=media, accept_type=media)
        return self._recommendation_object(data)

    async def campaign_budget_recommendations(self, subject, region, profile_id, campaign_ids):
        """SP campaign budget recommendations (Suite S14, POST read).

        Verified against the pinned SP model: POST
        /sp/campaigns/budgetRecommendations with v3 media, body
        {campaignIds required, 1–100}. Returns recommended daily budgets
        plus estimated missed opportunities; a recommendation is advice,
        never an applied budget change.
        """
        media = 'application/vnd.budgetrecommendation.v3+json'
        data = await self._request(subject, region, profile_id, 'POST', '/sp/campaigns/budgetRecommendations',
                                   body={'campaignIds': self._budget_campaign_ids(campaign_ids)},
                                   media_type=media, accept_type=media)
        return self._recommendation_object(data)

    async def budget_rule_recommendations(self, subject, region, profile_id, campaign_id):
        """SP budget-rule recommendations for one campaign (Suite S14, POST read).

        Verified against the pinned SP model: POST
        /sp/campaigns/budgetRules/recommendations with v3 media; the
        request is discriminated on recommendationType, whose only pinned
        value is EVENTS_FOR_EXISTING_CAMPAIGN, with campaignId required.
        Response: recommended special events with suggested budget
        increases — the S24 rule events, scoped to one campaign.
        """
        media = 'application/vnd.spbudgetrulesrecommendation.v3+json'
        data = await self._request(subject, region, profile_id, 'POST', '/sp/campaigns/budgetRules/recommendations',
                                   body={'recommendationType': 'EVENTS_FOR_EXISTING_CAMPAIGN',
                                         'campaignId': _id(campaign_id)},
                                   media_type=media, accept_type=media)
        return self._recommendation_object(data)

    async def initial_budget_recommendation(self, subject, region, profile_id, request):
        """SP initial budget recommendation for a new campaign (Suite S14, POST read).

        Verified against the pinned SP model: POST
        /sp/campaigns/initialBudgetRecommendation with v3.4 media.
        Required: adGroups (exactly 1 pinned item, each with asins 1–50
        of 10 chars and targetingExpressions 1–100), bidding, targetingType
        in {auto, manual} (pinned lowercase enum). Optional startDate/
        endDate are YYYYMMDD strings. Response dailyBudget of -1 means
        the provider has too little information to recommend — returned
        verbatim, never replaced with a guessed budget.
        """
        if not isinstance(request, dict) or set(request) - {'adGroups', 'bidding', 'targetingType', 'startDate', 'endDate'}:
            raise ValueError('Initial budget recommendation allows adGroups, bidding, targetingType, startDate, endDate')
        if 'adGroups' not in request or 'bidding' not in request or 'targetingType' not in request:
            raise ValueError('Initial budget recommendation requires adGroups, bidding, targetingType')
        ad_groups = request['adGroups']
        if not isinstance(ad_groups, list) or len(ad_groups) != 1:
            raise ValueError('Initial budget recommendation requires exactly one ad group')
        group = ad_groups[0]
        if not isinstance(group, dict) or set(group) - {'adGroupId', 'asins', 'targetingExpressions'}:
            raise ValueError('Initial budget ad group allows adGroupId, asins, targetingExpressions')
        if 'asins' not in group or 'targetingExpressions' not in group:
            raise ValueError('Initial budget ad group requires asins and targetingExpressions')
        asins = group['asins']
        if not isinstance(asins, list) or not 1 <= len(asins) <= 50 or any(
                not isinstance(a, str) or not re.fullmatch(r'[A-Za-z0-9]{10}', a) for a in asins):
            raise ValueError('Initial budget asins must be 1 to 50 ten-character values')
        expressions = group['targetingExpressions']
        if not isinstance(expressions, list) or not 1 <= len(expressions) <= 100:
            raise ValueError('Initial budget targetingExpressions must be 1 to 100 items')
        if not isinstance(request['bidding'], dict) or not request['bidding']:
            raise ValueError('Initial budget bidding object required')
        if request['targetingType'] not in {'auto', 'manual'}:
            raise ValueError('Initial budget targetingType must be auto or manual')
        body = {'adGroups': [dict(group)], 'bidding': dict(request['bidding']),
                'targetingType': request['targetingType']}
        for key in ('startDate', 'endDate'):
            if key in request:
                if not isinstance(request[key], str) or not re.fullmatch(r'\d{8}', request[key]):
                    raise ValueError('Initial budget dates must be YYYYMMDD strings')
                body[key] = request[key]
        if len(json.dumps(body)) > 100000:
            raise ValueError('Initial budget recommendation request exceeds local JSON bound')
        media = 'application/vnd.spinitialbudgetrecommendation.v3.4+json'
        data = await self._request(subject, region, profile_id, 'POST', '/sp/campaigns/initialBudgetRecommendation',
                                   body=body, media_type=media, accept_type=media)
        return self._recommendation_object(data)

    async def list_rule_events(self, subject, region, profile_id):
        """List SP rule events (Suite S24, read).

        Verified against the pinned SP model: POST /sp/v1/events with an
        empty request object (plain JSON, no versioned media). The
        response carries special individual and grouped events with
        suggested date ranges — the events a budget rule (S13) can
        reference for automatic budget increases. A POST read: no
        mutation, and the gateway marks it read_only.
        """
        data = await self._request(subject, region, profile_id, 'POST', '/sp/v1/events',
                                   body={}, media_type=JSON_MEDIA)
        return self._recommendation_object(data)

    async def list_target_promotion_group_targets(self, subject, region, profile_id, request=None, *, version='v2'):
        """List targets of SP target promotion groups (Suite S23, read).

        Verified against the pinned SP model: POST
        /sp/targetPromotionGroups/targets/list with v1/v2 media; filter
        keys are the same in both versions.
        """
        body = self._promotion_list_body(request or {}, version=version, target_list=True)
        media = self._promotion_group_media('targets', version)
        data = await self._request(subject, region, profile_id, 'POST', '/sp/targetPromotionGroups/targets/list',
                                   body=body, media_type=media, accept_type=media)
        return self._recommendation_object(data)

    async def verify_updates(self, subject, region, profile_id, entity, changes):
        if entity not in ENTITIES:
            raise ValueError('Unsupported Ads entity')
        expected = self._changes(entity, changes)
        key, id_key, _, _ = _entity_spec(entity)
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
        if report_kind not in ('campaigns', 'keywords', 'audiences',
                               'sb_campaigns', 'sb_ad_groups', 'sb_ads',
                               'sd_campaigns', 'sd_ad_groups', 'sd_targets'):
            raise ValueError('Supported report kinds are campaigns, keywords, audiences, sb_campaigns, sb_ad_groups, sb_ads, sd_campaigns, sd_ad_groups, sd_targets')
        configuration = {'adProduct': 'SPONSORED_PRODUCTS', 'groupBy': ['campaign'],
                         'columns': REPORT_COLUMNS[:], 'reportTypeId': 'spCampaigns',
                         'timeUnit': 'DAILY', 'format': 'GZIP_JSON'}
        if report_kind == 'sb_campaigns':
            # B5: SB video reporting. The pinned Reporting spec leaves
            # reportTypeId/columns as free strings (only adProduct,
            # format and timeUnit are enums), so the type/groupBy/column
            # sets below come from the local contract mapping
            # (docs/mapping/ads_contract_review.json), which corroborates
            # the matrix's sbCampaigns/sbAdGroup/sbAds names and video
            # columns (5-second, complete, quartile views, unmutes). The
            # provider is the final arbiter: a wrong vocabulary is a
            # provider rejection, never a silent wrong report. Status and
            # download-contract machinery is report-type-agnostic, so SB
            # reports reuse report_status/report_download_contract as-is.
            # Video campaigns are identifiable via the SB adapter (B3:
            # creative.type BRAND_VIDEO/VIDEO) joined to these reports.
            configuration.update(adProduct='SPONSORED_BRANDS', groupBy=['campaign'],
                                 columns=SB_CAMPAIGN_REPORT_COLUMNS[:], reportTypeId='sbCampaigns',
                                 filters=[{'field': 'campaignStatus', 'values': ['ARCHIVED', 'ENABLED', 'PAUSED']}])
        if report_kind == 'sb_ad_groups':
            configuration.update(adProduct='SPONSORED_BRANDS', groupBy=['adGroup'],
                                 columns=SB_ADGROUP_REPORT_COLUMNS[:], reportTypeId='sbAdGroup',
                                 filters=[{'field': 'adStatus', 'values': ['ARCHIVED', 'ENABLED', 'PAUSED']}])
        if report_kind == 'sb_ads':
            configuration.update(adProduct='SPONSORED_BRANDS', groupBy=['ads'],
                                 columns=SB_AD_REPORT_COLUMNS[:], reportTypeId='sbAds',
                                 filters=[{'field': 'adStatus', 'values': ['ARCHIVED', 'ENABLED', 'PAUSED']}])
        if report_kind in ('sd_campaigns', 'sd_ad_groups', 'sd_targets'):
            # D14 remainder, modern path: SD Reporting v3 kinds, mirroring
            # B5. Type/groupBy/column sets verbatim from the local contract
            # mapping (docs/mapping/ads_contract_review.json); the pinned
            # Reporting spec leaves these as free strings, so the provider
            # arbitrates. Note the mapping's SD sets carry complete/
            # quartile/unmute video columns but no 5-second views — that
            # absence is preserved, not filled in. Status/download reuse
            # the type-agnostic v3 machinery, unlike the deprecated v2
            # flow (sd report_status/download contract), which stays for
            # v2 reportIds obtained outside this tree.
            sd_specs = {'sd_campaigns': ('sdCampaigns', ['campaign'], SD_CAMPAIGN_REPORT_COLUMNS),
                        'sd_ad_groups': ('sdAdGroup', ['adGroup'], SD_ADGROUP_REPORT_COLUMNS),
                        'sd_targets': ('sdTargeting', ['targeting'], SD_TARGETING_REPORT_COLUMNS)}
            report_type, group_by, columns = sd_specs[report_kind]
            configuration.update(adProduct='SPONSORED_DISPLAY', groupBy=group_by,
                                 columns=columns[:], reportTypeId=report_type)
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


def calculate_roas(sales, cost, *, currency, start_date, end_date, attribution_window):
    """App-side ROAS from summed report totals. Never an API-returned metric.

    Callers must pass SUMMED totals over one window, one currency and one
    attribution window (for example the SP 14-day attributed-sales column
    summed over the same rows as the cost column). This function accepts
    totals only, never rows, so averaging ROAS across rows is impossible by
    construction. ROAS = sales / cost. It is undefined at zero cost
    (returned as None with a reason, never as zero or infinity), and zero
    when cost is positive and sales are zero. ACOS is the reciprocal
    (cost / sales) and is not computed here.
    """
    _evidence_currency(currency)
    start, end = _date(start_date), _date(end_date)
    if start > end or (end - start).days >= 31:
        raise ValueError('Exact report window of 1 to 31 days required')
    if attribution_window not in ('14d', '7d', '30d', '1d'):
        raise ValueError('Attribution window must name the sales column it sums')
    total_sales = _evidence_money(sales)
    total_cost = _evidence_money(cost)
    if total_cost == 0:
        return {'roas': None, 'reason': 'undefined_zero_cost', 'sales': str(total_sales),
                'cost': str(total_cost), 'currency': currency,
                'start_date': start_date, 'end_date': end_date,
                'attribution_window': attribution_window}
    with localcontext() as context:
        context.prec = 50
        ratio = total_sales / total_cost
    return {'roas': str(ratio), 'sales': str(total_sales), 'cost': str(total_cost),
            'currency': currency, 'start_date': start_date, 'end_date': end_date,
            'attribution_window': attribution_window}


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
