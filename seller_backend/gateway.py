import json
import asyncio
import re
from urllib.parse import quote
import httpx
from .amazon import Amazon
from .quota import reserve
from .errors import Retryable,Rejected


# Family operations whose calls must carry a restricted-data token (RDT)
# obtained per call for the exact resource path. Report documents are the
# only entry with a plain-token fallback; every orders PII entry fails
# closed when the grant fails, never retrying with a plain token.
RDT_REQUIRED_KEYS = frozenset({
    'GET /reports/2021-06-30/documents/{reportDocumentId}',
    'GET /orders/v0/orders/{orderId}/regulatedInfo',
    'GET /orders/v0/orders/{orderId}/address',
    'GET /orders/v0/orders/{orderId}/buyerInfo',
    'GET /orders/v0/orders/{orderId}/orderItems',
    'GET /orders/v0/orders/{orderId}/orderItems/buyerInfo',
})


def validate_patch(payload):
    if not re.fullmatch(r'[A-Z0-9_]{1,100}',payload.get('product_type','')):raise ValueError('Valid product type required')
    patches=payload.get('patches')
    if not isinstance(patches,list) or not 1<=len(patches)<=100:raise ValueError('1 to 100 patches required')
    if len(json.dumps(patches,allow_nan=False))>100000:raise ValueError('Patch payload too large')
    paths=set()
    def selectors(value):
        if isinstance(value,list):
            for v in value:selectors(v)
        elif isinstance(value,dict):
            for k,v in value.items():
                if k=='marketplace_id' and v!=payload['marketplace_id']:raise ValueError('Cross-marketplace selector')
                selectors(v)
    for patch in patches:
        if not isinstance(patch,dict) or set(patch)-{'op','path','value'}:raise ValueError('Invalid patch fields')
        if patch.get('op') not in {'add','replace'}:raise ValueError('Initial verified listing updates support add/replace only')
        path=patch.get('path','')
        if not re.fullmatch(r'/attributes/[a-z][a-z0-9_]{0,150}',path) or path in paths:raise ValueError('Unique top-level attribute paths required')
        paths.add(path)
        if not isinstance(patch.get('value'),list):raise ValueError('Attribute value array required')
        selectors(patch['value'])


# Sponsored Brands / Sponsored Display routing for Gateway.request. Each entry
# is (method, path regex, quota operation, read_only). SB/SD paths are NEVER
# routed through the SP branches above: SP matches only /sp/ paths, and this
# table matches only /sb/, /sd/ and the SD report-status path. Unknown SB/SD
# paths fall through to 'Adapter operation not configured', exactly as before.
# Rate 1/burst 1 mirrors the SP adapter branches; it is a local ceiling, not
# an Amazon quota claim. POST .../list, usage, forecasts, insights and
# recommendation endpoints are read_only per their pinned policies.
_SB_SD_ROUTES = [
    ('POST', r'/sb/v4/campaigns', 'sb_create_campaigns', False),
    ('PUT', r'/sb/v4/campaigns', 'sb_update_campaigns', False),
    ('POST', r'/sb/v4/campaigns/list', 'sb_list_campaigns', True),
    ('POST', r'/sb/v4/campaigns/delete', 'sb_delete_campaigns', False),
    ('POST', r'/sb/v4/adGroups', 'sb_create_ad_groups', False),
    ('PUT', r'/sb/v4/adGroups', 'sb_update_ad_groups', False),
    ('POST', r'/sb/v4/adGroups/list', 'sb_list_ad_groups', True),
    ('POST', r'/sb/v4/adGroups/delete', 'sb_delete_ad_groups', False),
    ('POST', r'/sb/v4/ads/(autoCollection|manualCollection|brandVideo|video|storeSpotlight)', 'sb_create_ads', False),
    ('PUT', r'/sb/v4/ads', 'sb_update_ads', False),
    ('POST', r'/sb/v4/ads/list', 'sb_list_ads', True),
    ('POST', r'/sb/v4/ads/delete', 'sb_delete_ads', False),
    ('POST', r'/sb/ads/creatives/(autoCollection|manualCollection)', 'sb_update_ad_creatives', False),
    ('POST', r'/sb/ads/creatives/(brandVideo|video|storeSpotlight)', 'sb_create_ad_creative', False),
    ('POST', r'/sb/ads/creatives/list', 'sb_list_ad_creatives', True),
    ('GET', r'/sb/negativeTargets/brands/recommendations', 'sb_brand_recommendations', True),
    ('POST', r'/sb/recommendations/optimization', 'sb_optimization_recommendations', True),
    ('POST', r'/sb/recommendations/creative/headline', 'sb_headline_recommendations', True),
    ('POST', r'/sb/campaigns/budgetRecommendations', 'sb_budget_recommendations', True),
    ('GET', r'/sb/targets/categories', 'sb_target_categories', True),
    ('POST', r'/sb/targets/products/count', 'sb_target_products_count', True),
    ('GET', r'/sb/targets/categories/[^/]+/refinements', 'sb_category_refinements', True),
    ('POST', r'/sb/campaigns/insights', 'sb_campaign_insights', True),
    ('POST', r'/sb/budgetRules', 'sb_create_budget_rules', False),
    ('PUT', r'/sb/budgetRules', 'sb_update_budget_rules', False),
    ('GET', r'/sb/budgetRules', 'sb_list_budget_rules', True),
    ('GET', r'/sb/budgetRules/[^/]+', 'sb_get_budget_rule', True),
    ('POST', r'/sb/campaigns/[^/]+/budgetRules', 'sb_associate_budget_rules', False),
    ('GET', r'/sb/campaigns/[^/]+/budgetRules', 'sb_list_campaign_budget_rules', True),
    ('GET', r'/sb/budgetRules/[^/]+/campaigns', 'sb_list_budget_rule_campaigns', True),
    ('DELETE', r'/sb/campaigns/[^/]+/budgetRules/[^/]+', 'sb_disassociate_budget_rule', False),
    ('POST', r'/sb/campaigns/budget/usage', 'sb_campaign_budget_usage', True),
    ('POST', r'/sb/forecasts', 'sb_forecasts', True),
    ('POST', r'/sb/rules/optimization', 'sb_create_optimization_rules', False),
    ('PUT', r'/sb/rules/optimization', 'sb_update_optimization_rules', False),
    ('POST', r'/sb/rules/optimization/associate', 'sb_associate_optimization_rules', False),
    ('POST', r'/sb/rules/optimization/list', 'sb_list_optimization_rules', True),
    ('POST', r'/sb/rules/optimization/disassociate', 'sb_disassociate_optimization_rules', False),
    ('POST', r'/sb/v4/legacyCampaigns/migrationJob', 'sb_create_migration_job', False),
    ('POST', r'/sb/v4/legacyCampaigns/migrationJob/results', 'sb_migration_job_results', True),
    ('POST', r'/sb/v4/legacyCampaigns/migrationJob/status', 'sb_migration_job_status', True),
    ('POST', r'/sb/v4/legacyCampaigns/overallMigrationResults', 'sb_overall_migration_results', True),
    ('POST', r'/sb/v4/migrations/list', 'sb_list_migrations', True),
    ('GET', r'/sd/campaigns', 'sd_list_campaigns', True),
    ('PUT', r'/sd/campaigns', 'sd_update_campaigns', False),
    ('POST', r'/sd/campaigns', 'sd_create_campaigns', False),
    ('GET', r'/sd/campaigns/extended/[^/]+', 'sd_get_campaign_extended', True),
    ('GET', r'/sd/campaigns/extended', 'sd_list_campaigns_extended', True),
    ('GET', r'/sd/campaigns/[^/]+', 'sd_get_campaign', True),
    ('DELETE', r'/sd/campaigns/[^/]+', 'sd_delete_campaign', False),
    ('GET', r'/sd/adGroups', 'sd_list_ad_groups', True),
    ('PUT', r'/sd/adGroups', 'sd_update_ad_groups', False),
    ('POST', r'/sd/adGroups', 'sd_create_ad_groups', False),
    ('GET', r'/sd/adGroups/extended/[^/]+', 'sd_get_ad_group_extended', True),
    ('GET', r'/sd/adGroups/extended', 'sd_list_ad_groups_extended', True),
    ('GET', r'/sd/adGroups/[^/]+', 'sd_get_ad_group', True),
    ('DELETE', r'/sd/adGroups/[^/]+', 'sd_delete_ad_group', False),
    ('GET', r'/sd/productAds', 'sd_list_product_ads', True),
    ('PUT', r'/sd/productAds', 'sd_update_product_ads', False),
    ('POST', r'/sd/productAds', 'sd_create_product_ads', False),
    ('GET', r'/sd/productAds/extended/[^/]+', 'sd_get_product_ad_extended', True),
    ('GET', r'/sd/productAds/extended', 'sd_list_product_ads_extended', True),
    ('GET', r'/sd/productAds/[^/]+', 'sd_get_product_ad', True),
    ('DELETE', r'/sd/productAds/[^/]+', 'sd_delete_product_ad', False),
    ('GET', r'/sd/brandSafety/deny', 'sd_list_brand_safety_deny', True),
    ('POST', r'/sd/brandSafety/deny', 'sd_create_brand_safety_deny', False),
    ('DELETE', r'/sd/brandSafety/deny', 'sd_delete_brand_safety_deny', False),
    ('GET', r'/v2/reports/[^/]+', 'sd_report_status', True),
    ('GET', r'/v2/reports/[^/]+/download', 'sd_report_download', True),
    ('GET', r'/sd/targets', 'sd_list_targets', True),
    ('PUT', r'/sd/targets', 'sd_update_targets', False),
    ('POST', r'/sd/targets', 'sd_create_targets', False),
    ('GET', r'/sd/targets/extended/[^/]+', 'sd_get_target_extended', True),
    ('GET', r'/sd/targets/extended', 'sd_list_targets_extended', True),
    ('GET', r'/sd/targets/[^/]+', 'sd_get_target', True),
    ('DELETE', r'/sd/targets/[^/]+', 'sd_delete_target', False),
    ('POST', r'/sd/targets/recommendations', 'sd_targets_recommendations', True),
    ('POST', r'/sd/campaigns/budgetRecommendations', 'sd_campaign_budget_recommendations', True),
    ('GET', r'/sd/negativeTargets', 'sd_list_negative_targets', True),
    ('PUT', r'/sd/negativeTargets', 'sd_update_negative_targets', False),
    ('POST', r'/sd/negativeTargets', 'sd_create_negative_targets', False),
    ('GET', r'/sd/negativeTargets/extended/[^/]+', 'sd_get_negative_target_extended', True),
    ('GET', r'/sd/negativeTargets/extended', 'sd_list_negative_targets_extended', True),
    ('GET', r'/sd/negativeTargets/[^/]+', 'sd_get_negative_target', True),
    ('DELETE', r'/sd/negativeTargets/[^/]+', 'sd_delete_negative_target', False),
    ('GET', r'/sd/creatives', 'sd_list_creatives', True),
    ('PUT', r'/sd/creatives', 'sd_update_creatives', False),
    ('POST', r'/sd/creatives', 'sd_create_creatives', False),
    ('POST', r'/sd/creatives/preview', 'sd_preview_creative', True),
    ('GET', r'/sd/moderation/creatives', 'sd_list_moderation_creatives', True),
    ('GET', r'/sd/brandSafety/[^/]+/results', 'sd_brand_safety_request_results', True),
    ('GET', r'/sd/brandSafety/[^/]+/status', 'sd_brand_safety_request_status', True),
    ('GET', r'/sd/brandSafety/status', 'sd_brand_safety_status', True),
    ('POST', r'/sd/targets/bid/recommendations', 'sd_targets_bid_recommendations', True),
    ('POST', r'/sd/recommendations/creative/headline', 'sd_creative_headline_recommendations', True),
    ('GET', r'/sd/optimizationRules', 'sd_list_optimization_rules', True),
    ('PUT', r'/sd/optimizationRules', 'sd_update_optimization_rules', False),
    ('POST', r'/sd/optimizationRules', 'sd_create_optimization_rules', False),
    ('GET', r'/sd/optimizationRules/[^/]+', 'sd_get_optimization_rule', True),
    ('POST', r'/sd/adGroups/[^/]+/optimizationRules', 'sd_associate_optimization_rules', False),
    ('GET', r'/sd/adGroups/[^/]+/optimizationRules', 'sd_list_associated_optimization_rules', True),
    ('POST', r'/sd/adGroups/[^/]+/optimizationRules/disassociate', 'sd_disassociate_optimization_rules', False),
    ('POST', r'/sd/forecasts', 'sd_forecasts', True),
    ('GET', r'/sd/budgetRules/[^/]+/campaigns', 'sd_list_budget_rule_campaigns', True),
    ('POST', r'/sd/budgetRules', 'sd_create_budget_rules', False),
    ('GET', r'/sd/budgetRules', 'sd_list_budget_rules', True),
    ('PUT', r'/sd/budgetRules', 'sd_update_budget_rules', False),
    ('GET', r'/sd/budgetRules/[^/]+', 'sd_get_budget_rule', True),
    ('DELETE', r'/sd/campaigns/[^/]+/budgetRules/[^/]+', 'sd_disassociate_budget_rule', False),
    ('POST', r'/sd/campaigns/[^/]+/budgetRules', 'sd_associate_budget_rules', False),
    ('GET', r'/sd/campaigns/[^/]+/budgetRules', 'sd_list_campaign_budget_rules', True),
    ('POST', r'/sd/campaigns/budget/usage', 'sd_campaign_budget_usage', True),
    ('GET', r'/sd/locations', 'sd_list_locations', True),
    ('POST', r'/sd/locations', 'sd_create_locations', False),
    ('POST', r'/sd/locations/delete', 'sd_delete_locations', False),
]


# SP adapter routes added by Suite batches 2-3. Before this table existed,
# the gateway only routed a fixed handful of SP paths (campaign/adGroup/
# keyword/target list + campaign create/update + portfolios + reports), so
# every newer SP adapter method failed closed with 'Adapter operation not
# configured' in production even though its unit tests passed against a
# mock gateway. POST reads (lists, searches, recommendations) are marked
# read_only, matching the existing /list treatment: a transport failure on
# them is Retryable, never UncertainWrite.
_SP_ROUTES = [
    # Batch 2: SP creates/deletes for policy-pinned ops.
    ('POST', r'/sp/campaigns/delete', 'sp_delete_campaigns', False),
    ('POST', r'/sp/adGroups', 'sp_create_ad_groups', False),
    ('POST', r'/sp/keywords', 'sp_create_keywords', False),
    ('POST', r'/sp/targets', 'sp_create_targets', False),
    # S11: productAds.
    ('POST', r'/sp/productAds', 'sp_create_product_ads', False),
    ('PUT', r'/sp/productAds', 'sp_update_product_ads', False),
    ('POST', r'/sp/productAds/list', 'sp_list_product_ads', True),
    ('POST', r'/sp/productAds/delete', 'sp_delete_product_ads', False),
    # S12: negative families.
    ('POST', r'/sp/negativeKeywords', 'sp_create_negative_keywords', False),
    ('PUT', r'/sp/negativeKeywords', 'sp_update_negative_keywords', False),
    ('POST', r'/sp/negativeKeywords/list', 'sp_list_negative_keywords', True),
    ('POST', r'/sp/negativeKeywords/delete', 'sp_delete_negative_keywords', False),
    ('POST', r'/sp/negativeTargets', 'sp_create_negative_targets', False),
    ('PUT', r'/sp/negativeTargets', 'sp_update_negative_targets', False),
    ('POST', r'/sp/negativeTargets/list', 'sp_list_negative_targets', True),
    ('POST', r'/sp/negativeTargets/delete', 'sp_delete_negative_targets', False),
    ('POST', r'/sp/campaignNegativeKeywords', 'sp_create_campaign_negative_keywords', False),
    ('PUT', r'/sp/campaignNegativeKeywords', 'sp_update_campaign_negative_keywords', False),
    ('POST', r'/sp/campaignNegativeKeywords/list', 'sp_list_campaign_negative_keywords', True),
    ('POST', r'/sp/campaignNegativeKeywords/delete', 'sp_delete_campaign_negative_keywords', False),
    ('POST', r'/sp/campaignNegativeTargets', 'sp_create_campaign_negative_targets', False),
    ('PUT', r'/sp/campaignNegativeTargets', 'sp_update_campaign_negative_targets', False),
    ('POST', r'/sp/campaignNegativeTargets/list', 'sp_list_campaign_negative_targets', True),
    ('POST', r'/sp/campaignNegativeTargets/delete', 'sp_delete_campaign_negative_targets', False),
    # S13: budget rules + associations.
    ('GET', r'/sp/budgetRules', 'sp_list_budget_rules', True),
    ('POST', r'/sp/budgetRules', 'sp_create_budget_rules', False),
    ('PUT', r'/sp/budgetRules', 'sp_update_budget_rules', False),
    ('GET', r'/sp/budgetRules/[^/]+', 'sp_get_budget_rule', True),
    ('GET', r'/sp/budgetRules/[^/]+/campaigns', 'sp_list_budget_rule_campaigns', True),
    ('POST', r'/sp/campaigns/[^/]+/budgetRules', 'sp_associate_budget_rules', False),
    ('GET', r'/sp/campaigns/[^/]+/budgetRules', 'sp_list_campaign_budget_rules', True),
    ('DELETE', r'/sp/campaigns/[^/]+/budgetRules/[^/]+', 'sp_disassociate_budget_rule', False),
    ('POST', r'/sp/budgetRulesAssociation', 'sp_bulk_associate_budget_rules', False),
    ('POST', r'/sp/budgetRulesAssociation/delete', 'sp_bulk_disassociate_budget_rules', False),
    # S19: campaign optimization rules.
    ('POST', r'/sp/rules/campaignOptimization', 'sp_create_campaign_optimization_rule', False),
    ('PUT', r'/sp/rules/campaignOptimization', 'sp_update_campaign_optimization_rule', False),
    ('GET', r'/sp/rules/campaignOptimization/[^/]+', 'sp_get_campaign_optimization_rule', True),
    ('DELETE', r'/sp/rules/campaignOptimization/[^/]+', 'sp_delete_campaign_optimization_rule', False),
    ('POST', r'/sp/rules/campaignOptimization/eligibility', 'sp_campaign_optimization_eligibility', True),
    ('POST', r'/sp/rules/campaignOptimization/state', 'sp_campaign_optimization_state', True),
    # S20: optimisation rules v1.
    ('POST', r'/sp/rules/optimization', 'sp_create_optimization_rules', False),
    ('PUT', r'/sp/rules/optimization', 'sp_update_optimization_rules', False),
    ('POST', r'/sp/rules/optimization/search', 'sp_search_optimization_rules', True),
    ('POST', r'/sp/campaigns/[^/]+/optimizationRules', 'sp_associate_optimization_rules', False),
    # S22: recommendations (all reads).
    ('GET', r'/sp/campaign/recommendations', 'sp_get_campaign_recommendations', True),
    ('POST', r'/sp/campaign/recommendations', 'sp_fetch_campaign_recommendations', True),
    ('POST', r'/sp/targets/keywords/recommendations', 'sp_keyword_recommendations', True),
    ('POST', r'/sp/targets/products/recommendations', 'sp_product_recommendations', True),
    ('POST', r'/sp/targets/categories/recommendations', 'sp_category_recommendations', True),
    ('POST', r'/sp/targets/bid/recommendations', 'sp_bid_recommendations', True),
    ('POST', r'/sp/targetPromotionGroups/recommendations', 'sp_target_promotion_group_recommendations', True),
    ('POST', r'/sp/targeting/recommendations/keywordGroups', 'sp_keyword_group_recommendations', True),
    ('GET', r'/sp/negativeTargets/brands/recommendations', 'sp_negative_brand_recommendations', True),
    ('POST', r'/sp/global/targets/bid/recommendations', 'sp_global_bid_recommendations', True),
    ('POST', r'/sp/global/targets/keywords/recommendations/list', 'sp_global_keyword_recommendations', True),
    # S23: targeting discovery + promotion groups.
    ('GET', r'/sp/targets/categories', 'sp_targetable_categories', True),
    ('GET', r'/sp/targets/category/[^/]+/refinements', 'sp_category_refinements', True),
    ('POST', r'/sp/targets/products/count', 'sp_targetable_asin_counts', True),
    ('POST', r'/sp/negativeTargets/brands/search', 'sp_search_brands', True),
    ('POST', r'/sp/targetPromotionGroups', 'sp_create_target_promotion_group', False),
    ('POST', r'/sp/targetPromotionGroups/list', 'sp_list_target_promotion_groups', True),
    ('POST', r'/sp/targetPromotionGroups/targets', 'sp_create_target_promotion_group_targets', False),
    ('POST', r'/sp/targetPromotionGroups/targets/list', 'sp_list_target_promotion_group_targets', True),
    # S24: rule events (POST read).
    ('POST', r'/sp/v1/events', 'sp_rule_events', True),
    # S14: budget usage + budget recommendations (POST reads).
    ('POST', r'/sp/campaigns/budget/usage', 'sp_campaign_budget_usage', True),
    ('POST', r'/sp/campaigns/budgetRecommendations', 'sp_campaign_budget_recommendations', True),
    ('POST', r'/sp/campaigns/budgetRules/recommendations', 'sp_budget_rule_recommendations', True),
    ('POST', r'/sp/campaigns/initialBudgetRecommendation', 'sp_initial_budget_recommendation', True),
]


def _ads_profile_marketplace(participating, profile):
    """Pick the participating marketplace an Ads profile binds to, or None.

    Ownership checks (account type, seller ID) live in the caller and are
    unchanged. This helper only resolves the marketplace-cardinality rule.
    SP-API participations contain BOTH a retail marketplace and a
    'Non-Amazon' marketplace for the same country+currency (UK, DE, FR, IT,
    ES all have such twins), so the old exactly-one rule rejected every
    profile in those countries — including SEEANS' real UK profile — while
    single-marketplace countries (IE, BE, SE, PL, NL) verified fine. When
    several marketplaces match, prefer the single retail one (excluding
    entries whose name or domain says Non-Amazon); anything still ambiguous
    or unmatched fails closed with None, exactly as before.
    """
    matches = [m for m in participating
               if m.get('countryCode') == profile.get('countryCode')
               and m.get('defaultCurrencyCode') == profile.get('currencyCode')]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        retail = [m for m in matches
                  if 'non-amazon' not in str(m.get('name', '')).lower()
                  and 'non-amazon' not in str(m.get('domainName', '')).lower()]
        if len(retail) == 1:
            return retail[0]
    return None


class Gateway:
    def __init__(self,store,config,transport=None):
        self.store=store;self.config=config;self.transport=transport;self.token_cache={}
        from .ads_ops import AdsOps
        from .seller_ops import SellerOperations
        self.ads=AdsOps(store,self,config,allowed_profiles=store.allowed_ads_profiles,download_hosts=getattr(config,'ads_download_hosts',()))
        from .ads_sb_ops import SponsoredBrandsOps
        from .ads_sd_ops import SponsoredDisplayOps
        self.sb=SponsoredBrandsOps(self.ads)
        self.sd=SponsoredDisplayOps(self.ads)
        self.seller=SellerOperations(self,download_hosts=getattr(config,'report_download_hosts',()),transport=transport)
        from .families import FamilyOperations
        self.families=FamilyOperations(self)

    async def family_request(self,subject,payload,entry,policy,prepared,*,before_send=None):
        """Dispatch a compiled operation, never a caller-supplied URL or method."""
        from .contract_catalog import get
        if entry != get(payload['group'],payload['operation']):
            raise ValueError('Family catalog mismatch')
        # Re-derive the serialized request so internal misuse cannot widen routes.
        _,expected_policy,contract,expected=self.families.prepare(payload)
        if policy != expected_policy:raise ValueError('Family policy mismatch')
        if prepared != expected:raise ValueError('Family request mismatch')
        connection=await self.families.authorize(subject,payload,entry,policy)
        # Grantless authorize returns a GrantlessAuthority dataclass, not a
        # connection dict: it exposes external_id as a property, so
        # connection['external_id'] raises TypeError here and every grantless
        # family call fails before any Amazon request. Normalize once.
        external_id = connection['external_id'] if isinstance(connection, dict) else connection.external_id
        provider=entry['provider'];region=payload['region'];c=self.config
        from .grantless_family import is_grantless, fence as grantless_fence
        grantless=is_grantless(policy)
        refresh='' if grantless else self.store.token(subject,provider,region,seller_id=external_id)
        prefix=f"{provider}:{region}:family:{entry['operation']}"
        buckets=([(prefix+':application:'+external_id,policy['rate'],policy['burst'])]
                 if grantless else [(prefix+':account:'+external_id,policy['rate'],policy['burst']),
                                    (prefix+':application',policy['rate'],policy['burst'])])
        wait=reserve(self.store.engine,buckets)
        if wait>0:raise Retryable('local_quota',delay=wait)
        def fence():
            if grantless:
                grantless_fence(self.store,c,subject,payload,entry,policy,connection)
                if before_send is not None:before_send()
                return
            current=next((x for x in self.store.connections(subject) if x['provider']==provider
                and x['region']==region and x['external_id']==connection['external_id'] and x['active']),None)
            if current is None or current['external_id']!=connection['external_id']:
                raise Rejected('family_connection_revoked')
            if policy['authority']=='operator' and not self.store.identity(subject)['admin']:
                raise Rejected('family_operator_authority_revoked')
            if provider=='ads' and policy['authority']!='ads_discovery':
                if payload.get('profile_id') not in self.store.allowed_ads_profiles(subject,region):
                    raise Rejected('family_profile_binding_revoked')
            if before_send is not None:before_send()
        headers=dict(prepared.headers)
        if prepared.content_type is not None:headers['Content-Type']=prepared.content_type
        response_media=None
        for status,response in contract.operation.get('responses',{}).items():
            if str(status).startswith('2'):
                content=contract._resolve(response).get('content',{})
                choices=[media for media in content if 'json' in media]
                if choices:
                    response_media=choices[0];break
        if response_media:headers['Accept']=response_media
        async with httpx.AsyncClient(timeout=30,follow_redirects=False,trust_env=False,transport=self.transport) as client:
            api=Amazon(client,c.seller_id,c.seller_secret,c.ads_id,c.ads_secret,cache=self.token_cache)
            restricted=None
            # Report documents are the only restricted-token route with a plain-token
            # fallback: a document whose report type is not restricted is served with
            # the normal seller token, while Amazon rejects the restricted-token
            # attempt for it. RegulatedInfo (PII) never falls back, and a plain-token
            # retry cannot leak restricted content because Amazon denies it.
            # The four Orders v0 PII reads (329 group B) ride the same no-fallback
            # rule: a failed RDT grant fails the call, never a plain-token retry.
            document_fallback = provider=='seller' and entry['key']=='GET /reports/2021-06-30/documents/{reportDocumentId}'
            if provider=='seller' and entry['key'] in RDT_REQUIRED_KEYS:
                try:
                    grant=await self.request(subject,'seller',region,'POST','/tokens/2021-03-01/restrictedDataToken',
                        body={'restrictedResources':[{'method':'GET','path':prepared.path}]})
                    restricted=grant.get('restrictedDataToken')
                    if not isinstance(restricted,str) or not restricted:raise Rejected('restricted_permission_unavailable')
                except Rejected:
                    if not document_fallback:
                        raise
                    restricted=None
            try:
                result=await api.call(provider,region,refresh,prepared.method,prepared.path,
                    params=list(prepared.query),body=prepared.body,profile=payload.get('profile_id'),
                    request_headers=headers,read_only=policy['read_only'],before_send=fence,
                    grantless_scope=policy.get('grantless_scope'),restricted_token=restricted,return_metadata=True)
            except Rejected:
                if not document_fallback or restricted is None:
                    raise
                result=await api.call(provider,region,refresh,prepared.method,prepared.path,
                    params=list(prepared.query),body=prepared.body,profile=payload.get('profile_id'),
                    request_headers=headers,read_only=policy['read_only'],before_send=fence,
                    grantless_scope=policy.get('grantless_scope'),restricted_token=None,return_metadata=True)
            # The selected Accept is contract-owned. Status selects the matching
            # success schema; response bytes were already bounded by transport.
            return result

    async def request(self,subject,provider,region,method,path,seller_id=None,**kwargs):
        c=self.config
        if provider=='ads' and not c.ads_enabled:raise Rejected('ads_approval_pending')
        if seller_id is None and provider=='seller':
            markets=set()
            params=kwargs.get('params',{}) or {}
            for key in ('marketplaceIds','MarketplaceId'):
                value=params.get(key)
                if isinstance(value,str): markets.add(value)
                elif isinstance(value,(list,tuple)): markets.update(str(v) for v in value)
            body=kwargs.get('body',{}) or {}
            if isinstance(body,dict):
                for key in ('MarketplaceId','marketplaceIds'):
                    value=body.get(key)
                    if isinstance(value,str): markets.add(value)
                    elif isinstance(value,(list,tuple)): markets.update(str(v) for v in value)
            mapped={self.store.resolve_seller(subject,region,m) for m in markets}
            mapped.discard(None)
            if len(mapped)>1:raise Rejected('cross_seller_request')
            if len(mapped)==1: seller_id=mapped.pop()
        refresh=self.store.token(subject,provider,region,seller_id=seller_id)
        if seller_id is not None:
            connection=next(x for x in self.store.connections(subject) if x['provider']==provider and x['region']==region and x['external_id']==seller_id and x['active'])
        else:
            connection=next(x for x in self.store.connections(subject) if x['provider']==provider and x['region']==region and x['active'])
        read_only=method in {'GET','HEAD'}
        if provider=='seller' and path.startswith('/sellers/'):operation='participations';rate,burst=.016,15
        elif provider=='seller' and path.startswith('/listings/'):operation='patch_listing' if method=='PATCH' else 'get_listing';rate,burst=5,5
        elif provider=='seller' and path.startswith('/fba/inventory/'):operation='inventory';rate,burst=2,2
        elif provider=='seller' and method=='POST' and path=='/reports/2021-06-30/reports':
            operation='create_report' if method=='POST' else 'get_report';rate,burst=(.0167,15) if method=='POST' else (2,15)
        elif provider=='seller' and method=='POST' and path=='/tokens/2021-03-01/restrictedDataToken':operation='restricted_token';rate,burst=1,10
        elif provider=='ads' and path=='/v2/profiles':operation='profiles';rate,burst=1,1
        elif provider=='ads' and method=='POST' and re.fullmatch(r'/sp/(campaigns|adGroups|keywords|targets)/list',path):
            operation='list_'+path.split('/')[2];rate,burst=1,1;read_only=True
        elif provider=='ads' and ((method=='POST' and path=='/sp/campaigns') or (method=='PUT' and re.fullmatch(r'/sp/(campaigns|adGroups|keywords|targets)',path))):
            operation=method.lower()+'_'+path.split('/')[2];rate,burst=1,1
        elif provider=='ads' and ((method=='POST' and path=='/reporting/reports') or (method=='GET' and re.fullmatch(r'/reporting/reports/[A-Za-z0-9_-]+',path))):
            operation='ads_report_'+method.lower();rate,burst=1,1
        elif provider=='ads' and method=='POST' and path in {'/portfolios','/portfolios/list','/portfolios/budget/usage'}:
            operation='portfolios_create' if path=='/portfolios' else 'portfolios_'+path.split('/')[-1];rate,burst=1,1;read_only=path!='/portfolios'
        elif provider=='ads' and method=='PUT' and path=='/portfolios':
            operation='portfolios_update';rate,burst=1,1
        elif provider=='ads' and (path.startswith('/sb/') or path.startswith('/sd/') or re.fullmatch(r'/v2/reports/[^/]+',path)):
            matched=None
            for route_method,pattern,route_operation,route_read_only in _SB_SD_ROUTES:
                if method==route_method and re.fullmatch(pattern,path):
                    matched=(route_operation,route_read_only);break
            if matched is None:raise ValueError('Adapter operation not configured')
            operation,read_only=matched;rate,burst=1,1
        elif provider=='ads' and path.startswith('/sp/'):
            matched=None
            for route_method,pattern,route_operation,route_read_only in _SP_ROUTES:
                if method==route_method and re.fullmatch(pattern,path):
                    matched=(route_operation,route_read_only);break
            if matched is None:raise ValueError('Adapter operation not configured')
            operation,read_only=matched;rate,burst=1,1
        else:
            descriptor=None
            if provider=='seller':
                try:
                    from .seller_ops import operation_descriptor
                    descriptor=operation_descriptor(method,path)
                except ImportError:pass
                if descriptor is None:
                    try:
                        from .bulk_ops import operation_descriptor as bulk_descriptor
                        descriptor=bulk_descriptor(method,path)
                    except ImportError:pass
                if descriptor is None:
                    from .finance_ops import operation_descriptor as finance_descriptor
                    descriptor=finance_descriptor(method,path)
                if descriptor is None:
                    from .fulfillment_ops import operation_descriptor as fulfillment_descriptor
                    descriptor=fulfillment_descriptor(method,path)
            if descriptor is None:raise ValueError('Adapter operation not configured')
            operation=descriptor['operation'];rate=descriptor['rate'];burst=descriptor['burst']
            read_only=descriptor.get('read_only',read_only)
        if method=='POST' and path.startswith('/products/fees/'):read_only=True
        if method=='PATCH' and kwargs.get('params',{}).get('mode')=='VALIDATION_PREVIEW':read_only=True
        if 'read_only' in kwargs:raise ValueError('Read-only classification is backend-owned')
        if kwargs.get('capture_redirect') and not (method=='GET' and re.fullmatch(r'/v2/reports/[^/]+/download',path)):
            raise ValueError('Redirect capture is backend-owned for SD report download only')
        kwargs['read_only']=read_only
        prefix=f'{provider}:{region}:{operation}'
        wait=reserve(self.store.engine,[(prefix+':account:'+connection['external_id'],rate,burst),(prefix+':application',rate,burst)])
        if wait>0:raise Retryable('local_quota',delay=wait)
        async with httpx.AsyncClient(timeout=30,follow_redirects=False,trust_env=False,transport=self.transport) as client:
            api=Amazon(client,c.seller_id,c.seller_secret,c.ads_id,c.ads_secret,cache=self.token_cache)
            return await api.call(provider,region,refresh,method,path,**kwargs)

    async def request_restricted(self,subject,region,method,path,**kwargs):
        if method!='GET' or not re.fullmatch(r'/reports/2021-06-30/documents/[A-Za-z0-9%._~-]+',path):
            raise ValueError('Restricted report document path required')
        grant=await self.request(subject,'seller',region,'POST','/tokens/2021-03-01/restrictedDataToken',
            body={'restrictedResources':[{'method':method,'path':path}]})
        token=grant.get('restrictedDataToken')
        if not isinstance(token,str) or not token:raise Rejected('restricted_report_permission_unavailable')
        return await self.request(subject,'seller',region,method,path,restricted_token=token,**kwargs)

    async def discover_ads_profiles(self,subject,region):
        profiles=await self.request(subject,'ads',region,'GET','/v2/profiles')
        sellers=[c['external_id'] for c in self.store.connections(subject) if c['provider']=='seller' and c['region']==region and c['active']]
        participating_by_seller={}
        for sid in sellers:
            markets=await self.request(subject,'seller',region,'GET','/sellers/v1/marketplaceParticipations',seller_id=sid)
            participating_by_seller[sid]=[p['marketplace'] for p in markets.get('payload',[]) if p.get('participation',{}).get('isParticipating')]
        candidates=[]
        for profile in profiles:
            if not isinstance(profile,dict):continue
            info=profile.get('accountInfo',{})
            if info.get('type')!='seller' or str(info.get('id','')) not in participating_by_seller:continue
            market=_ads_profile_marketplace(participating_by_seller[str(info['id'])],profile)
            if market is None or not re.fullmatch(r'[0-9]{1,100}',str(profile.get('profileId',''))):continue
            candidates.append({'profile_id':str(profile['profileId']),'marketplace_id':market['id'],'currency':profile['currencyCode'],'seller_id':str(info['id'])})
        return candidates

    async def bind_ads(self,subject,region,profile_id):
        candidates=await self.discover_ads_profiles(subject,region)
        match=next((p for p in candidates if p['profile_id']==str(profile_id)),None)
        if match is None:raise Rejected('ads_profile_company_mapping_unverified')
        self.store.bind_ads_profile(subject,region,match['profile_id'],match['marketplace_id'],match['currency'],match['seller_id'])
        return {'profile_id':match['profile_id'],'marketplace_id':match['marketplace_id'],'bound':True}

    async def ads_update(self,subject,payload,before_send=None):
        methods={'campaigns':self.ads.update_campaigns,'adGroups':self.ads.update_ad_groups,'keywords':self.ads.update_keywords,'targets':self.ads.update_targets}
        if payload['entity'] not in methods:raise ValueError('Unsupported Ads entity')
        return await methods[payload['entity']](subject,payload['region'],payload['profile_id'],payload['changes'],before_send)

    async def ads_snapshot(self,subject,payload):
        from .ads_ops import ENTITIES
        entity=payload['entity'];changes=self.ads._changes(entity,payload['changes'])
        identifiers=[c[ENTITIES[entity][1]] for c in changes]
        data=await self.ads._list(subject,payload['region'],payload['profile_id'],entity,ids=identifiers)
        rows=data[ENTITIES[entity][0]]
        if {str(r.get(ENTITIES[entity][1])) for r in rows}!=set(identifiers):raise Rejected('ads_entities_not_owned_or_unavailable')
        return sorted(rows,key=lambda r:str(r[ENTITIES[entity][1]]))

    async def ads_verify(self,subject,payload):
        return await self.ads.verify_updates(subject,payload['region'],payload['profile_id'],payload['entity'],payload['changes'])

    async def ads_create(self,subject,payload,before_send=None):
        return await self.ads.create_campaign(subject,payload['region'],payload['profile_id'],before_send=before_send,**payload['campaign'])

    async def ads_verify_create(self,subject,payload,prior):
        from decimal import Decimal
        rows=prior.get('ads_outcomes',{}).get('results',[])
        if len(rows)!=1 or not rows[0].get('entity_id'):return False
        data=await self.ads.list_campaigns(subject,payload['region'],payload['profile_id'],campaign_ids=[rows[0]['entity_id']])
        if len(data['campaigns'])!=1:return False
        observed=data['campaigns'][0];expected=payload['campaign']
        return (str(observed.get('campaignId'))==rows[0]['entity_id'] and observed.get('name')==expected['name'].strip()
            and observed.get('state')=='PAUSED' and observed.get('targetingType')==expected['targeting_type']
            and observed.get('startDate')==expected['start_date']
            and observed.get('budget',{}).get('budgetType')=='DAILY'
            and Decimal(str(observed.get('budget',{}).get('budget',-1)))==Decimal(str(expected['daily_budget'])))

    async def ads_portfolio_create(self,subject,payload,before_send=None):
        return await self.ads.create_portfolios(subject,payload['region'],payload['profile_id'],payload['portfolios'],before_send)

    async def ads_portfolio_update(self,subject,payload,before_send=None):
        return await self.ads.update_portfolios(subject,payload['region'],payload['profile_id'],payload['portfolios'],before_send)

    async def ads_portfolio_verify_create(self,subject,payload,prior):
        from decimal import Decimal
        rows=prior.get('ads_outcomes',{}).get('results',[])
        submitted=[r for r in rows if r.get('status')=='submitted' and r.get('entity_id')]
        if not submitted or len(submitted)!=len(payload['portfolios']):return False
        data=await self.ads.list_portfolios(subject,payload['region'],payload['profile_id'],portfolio_ids=[r['entity_id'] for r in submitted])
        listed={str(p.get('portfolioId')):p for p in data['portfolios'] if isinstance(p,dict)}
        for row in submitted:
            found=listed.get(str(row['entity_id']))
            if not found or str(found.get('name','')).strip()!=str(payload['portfolios'][row['index']].get('name','')).strip():return False
        return True

    async def ads_portfolio_verify_update(self,subject,payload):
        from decimal import Decimal
        identifiers=[row['portfolioId'] for row in payload['portfolios']]
        data=await self.ads.list_portfolios(subject,payload['region'],payload['profile_id'],portfolio_ids=identifiers)
        listed={str(p.get('portfolioId')):p for p in data['portfolios'] if isinstance(p,dict)}
        results=[]
        for index,row in enumerate(payload['portfolios']):
            found=listed.get(str(row['portfolioId']))
            ok=found is not None
            if ok and 'name' in row and str(found.get('name','')).strip()!=str(row['name']).strip():ok=False
            if ok and 'state' in row and found.get('state')!=row['state']:ok=False
            if ok and 'budget' in row:
                observed=found.get('budget') or {}
                expected=row['budget']
                if ('amount' in expected and Decimal(str(observed.get('budget',observed.get('amount',-1))))!=Decimal(str(expected['amount']))):ok=False
                if 'currencyCode' in expected and observed.get('currencyCode')!=expected['currencyCode']:ok=False
                if 'policy' in expected and observed.get('policy')!=expected['policy']:ok=False
            results.append({'index':index,'status':'succeeded' if ok else 'failed'})
        return {'results':results}

    async def ads_profile_timezone(self,subject,region,profile_id):
        """Resolve date boundaries from the verified advertiser profile, never country guesses."""
        from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
        binding=self.store.allowed_ads_profiles(subject,region).get(str(profile_id))
        self.ads._authorized(subject,region,profile_id)
        if not binding:raise Rejected('ads_profile_timezone_unavailable')
        profiles=await self.request(subject,'ads',region,'GET','/v2/profiles')
        matches=[p for p in profiles if isinstance(p,dict) and str(p.get('profileId'))==str(profile_id) and p.get('currencyCode')==binding['currency']] if isinstance(profiles,list) else []
        if len(matches)!=1:raise Rejected('ads_profile_timezone_unavailable')
        value=matches[0].get('timezone')
        if not isinstance(value,str) or not 1<=len(value)<=100:raise Rejected('ads_profile_timezone_unavailable')
        try:ZoneInfo(value)
        except (ValueError,ZoneInfoNotFoundError):raise Rejected('ads_profile_timezone_unavailable') from None
        return value

    async def ads_report(self,subject,payload,before_send=None):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        today=datetime.now(ZoneInfo(await self.ads_profile_timezone(subject,payload['region'],payload['profile_id']))).date()
        return await self.ads.create_report(subject,payload['region'],payload['profile_id'],payload['start_date'],payload['end_date'],report_kind=payload.get('report_kind','campaigns'),today=today,before_send=before_send)

    async def ads_report_rows(self,subject,region,profile_id,report_id):
        """Backend-only bounded full report; provenance comes from scoped Ads retrieval."""
        from .ads_ops import decode_report
        contract=await self.ads.report_download_contract(subject,region,profile_id,report_id)
        wire=bytearray()
        try:
            async with asyncio.timeout(45):
                async with httpx.AsyncClient(timeout=30,trust_env=False,follow_redirects=False,transport=self.transport) as client:
                    async with client.stream('GET',contract.url,headers={'Accept-Encoding':'identity'}) as response:
                        if response.status_code!=200 or response.headers.get('content-encoding','identity')!='identity':raise Rejected('ads_report_download_failed')
                        async for chunk in response.aiter_raw():
                            if len(wire)+len(chunk)>contract.max_compressed_bytes:raise Rejected('ads_report_download_too_large')
                            wire.extend(chunk)
        except (TimeoutError,httpx.TransportError):raise Rejected('ads_report_download_unavailable') from None
        return decode_report(bytes(wire))

    async def ads_sd_report_rows(self,subject,region,profile_id,report_id):
        """Backend-only bounded SD v2 report; provenance comes from scoped Ads retrieval.

        Mirrors ads_report_rows for the deprecated v2 flow: the SD
        download contract's 30-second S3 location is fetched
        unauthenticated, redirects off, byte-capped, and decoded with
        decode_sd_report (GZIP_JSON or plain JSON, both bounded). A
        stale contract fails closed here — the caller must create a new
        report request rather than re-fetching an expired path.
        """
        from .ads_sd_ops import decode_sd_report
        contract=await self.sd.report_download_contract(subject,region,profile_id,report_id)
        if not contract.is_fresh():raise Rejected('sd_report_download_expired')
        wire=bytearray()
        try:
            async with asyncio.timeout(45):
                async with httpx.AsyncClient(timeout=30,trust_env=False,follow_redirects=False,transport=self.transport) as client:
                    async with client.stream('GET',contract.location,headers={'Accept-Encoding':'identity'}) as response:
                        if response.status_code!=200 or response.headers.get('content-encoding','identity')!='identity':raise Rejected('sd_report_download_failed')
                        async for chunk in response.aiter_raw():
                            if len(wire)+len(chunk)>contract.max_compressed_bytes:raise Rejected('sd_report_download_too_large')
                            wire.extend(chunk)
        except (TimeoutError,httpx.TransportError):raise Rejected('sd_report_download_unavailable') from None
        try:return decode_sd_report(bytes(wire))
        except ValueError:raise Rejected('sd_report_decode_failed') from None

    async def ads_sd_report_download(self,subject,region,profile_id,report_id,offset=0,limit=1000):
        if type(offset)is not int or not 0<=offset<=100000 or type(limit)is not int or not 1<=limit<=5000:raise ValueError('Bounded report window required')
        rows=await self.ads_sd_report_rows(subject,region,profile_id,report_id)
        page=rows[offset:offset+limit]
        return {'report_id':report_id,'rows':page,'total_rows':len(rows),'next_offset':offset+len(page) if offset+len(page)<len(rows) else None}

    async def ads_report_download(self,subject,region,profile_id,report_id,offset=0,limit=1000):
        if type(offset)is not int or not 0<=offset<=100000 or type(limit)is not int or not 1<=limit<=5000:raise ValueError('Bounded report window required')
        rows=await self.ads_report_rows(subject,region,profile_id,report_id)
        page=rows[offset:offset+limit]
        return {'report_id':report_id,'rows':page,'total_rows':len(rows),'next_offset':offset+len(page) if offset+len(page)<len(rows) else None}

    async def ensure_market(self,subject,region,market):
        if self.store.resolve_seller(subject,region,market) is not None:return
        sellers=[c['external_id'] for c in self.store.connections(subject) if c['provider']=='seller' and c['region']==region and c['active']]
        if not sellers:raise Rejected('marketplace_not_participating')
        for sid in sellers:
            allowed=self.store.cached_marketplaces(subject,region,seller_id=sid)
            if allowed is None:
                data=await self.request(subject,'seller',region,'GET','/sellers/v1/marketplaceParticipations',seller_id=sid)
                allowed=[p['marketplace']['id'] for p in data.get('payload',[]) if p.get('participation',{}).get('isParticipating',False)]
                self.store.cache_marketplaces(subject,region,allowed,seller_id=sid)
            if market in allowed:
                self.store.record_seller_marketplaces(subject,region,sid,allowed)
                return
        raise Rejected('marketplace_not_participating')

    def path(self,subject,payload):
        region=payload['region'];sku=payload['sku']
        if not isinstance(sku,str) or not 1<=len(sku)<=255:raise ValueError('SKU required')
        seller=self.store.resolve_seller(subject,region,payload['marketplace_id'])
        if seller is None:
            actives=[x for x in self.store.connections(subject) if x['provider']=='seller' and x['region']==region and x['active']]
            if len(actives)!=1:raise LookupError('Seller for marketplace could not be resolved')
            seller=actives[0]['external_id']
        return '/listings/2021-08-01/items/'+quote(seller,safe='')+'/'+quote(sku,safe='')

    async def get_listing(self,subject,payload):
        await self.ensure_market(subject,payload['region'],payload['marketplace_id'])
        return await self.request(subject,'seller',payload['region'],'GET',self.path(subject,payload),params={
            'marketplaceIds':payload['marketplace_id'],'includedData':'summaries,attributes,issues,offers,fulfillmentAvailability'})

    async def patch_listing(self,subject,payload,before_send=None):
        validate_patch(payload)
        await self.ensure_market(subject,payload['region'],payload['marketplace_id'])
        return await self.request(subject,'seller',payload['region'],'PATCH',self.path(subject,payload),params={'marketplaceIds':payload['marketplace_id']},
            body={'productType':payload['product_type'],'patches':payload['patches']},before_send=before_send)

    async def create_report(self,subject,payload,before_send=None):
        report_type=payload['report_type']
        if not re.fullmatch(r'[A-Z0-9_]{1,150}',report_type):raise ValueError('Invalid report type')
        await self.ensure_market(subject,payload['region'],payload['marketplace_id'])
        return await self.request(subject,'seller',payload['region'],'POST','/reports/2021-06-30/reports',
            body={'reportType':report_type,'marketplaceIds':[payload['marketplace_id']]},before_send=before_send)
