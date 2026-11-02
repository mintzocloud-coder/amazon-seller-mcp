"""Reviewed policies for the 208 pinned Ads operations in the implementation plan.

A policy is an authorization constraint, never evidence of live Ads entitlement.
The executor must check ads_enabled, company/region/profile grants, strict pinned
schemas, durable mutation jobs, and the spend guard before any network dispatch.

POST list/search/recommendation/preview/status operations below are explicitly
classified from their pinned OpenAPI descriptions, not HTTP method heuristics.
The local 0.1 RPS / burst 1 ceiling is conservative, NOT an Amazon quota claim.

Every ad-configuration write is conservatively spend-affecting, including removal
of negative targeting, creative updates, migrations and rule disassociation.
Use the mature ads_ops AdsLimits/capped workflows where supported. Do not accept
arbitrary family writes merely because numeric budget fields pass a recursive
limit check: enabling existing entities, stacking budget rules, bid multipliers,
and parent campaign budgets require operation-specific effective-exposure proof.
Unimplemented exposure checks must reject before dispatch. A readback establishes
observed resource state only; it does not itself prove a mutation succeeded.
"""


def _policy(source, *, read_only, notes, discovery=False, spend_mutation=False,
            readback=None):
    result = {
        'read_only': read_only,
        'rate': 0.1,
        'burst': 1,
        'quota_source': (
            'local_conservative_ceiling; no verified operation/account quota in '
            + source
        ),
        'source': 'docs/references/official_ads_models/' + source,
        'authority': 'ads_discovery' if discovery else 'ads_profile',
        'sensitive_response': True,
        'response_mode': 'redacted',
        'spend_mutation': spend_mutation,
        'notes': notes,
        'constraints': (
            'ads_enabled_required',
            'company_region_authorization_required',
            'discovery_results_filtered_to_tenant_grants' if discovery
            else 'all_profile_identifiers_must_match_authorized_profile',
            'pinned_schema_and_bounded_pagination_required',
            'no_secrets_signed_urls_or_raw_html_in_response',
        ) + (() if read_only else ('durable_job_and_idempotency_required',))
          + (('capped_ads_workflow_or_verified_effective_exposure_required',)
             if spend_mutation else ()),
    }
    if readback is not None:
        result['readback'] = readback
    return result


# Each operation key is intentionally enumerated. Adding a contract path does not
# authorize it, and changing an operation method does not inherit another policy.
POLICIES = {
    # ads_api_profiles
    ('ads_api_profiles', 'GET /v2/profiles'): _policy(
        'profiles_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of profiles. Discover only tenant-authorized profiles; response is not a grant.',
        discovery=True,
    ),
    ('ads_api_profiles', 'PUT /v2/profiles'): _policy(
        'profiles_3-0_openapi.yaml', read_only=False,
        notes='Update the daily budget for one or more profiles. Mutation acceptance is not verification; retain per-item failures. Every array item profileId must equal the authorized profile; dailyBudget requires the spend guard.',
        spend_mutation=True,
    ),
    ('ads_api_profiles', 'GET /v2/profiles/{profileId}'): _policy(
        'profiles_3-0_openapi.yaml', read_only=True,
        notes='Gets a profile specified by identifier.',
    ),
    # ads_api_reporting
    ('ads_api_reporting', 'POST /reporting/reports'): _policy(
        'OfflineReport_prod_3p.json', read_only=False,
        notes='Creates a report request Mutation acceptance is not verification; retain per-item failures.',
        readback={'operation_key': 'GET /reporting/reports/{reportId}', 'path_bindings': {'reportId': 'response.reportId'}, 'query_bindings': {}},
    ),
    ('ads_api_reporting', 'DELETE /reporting/reports/{reportId}'): _policy(
        'OfflineReport_prod_3p.json', read_only=False,
        notes='Deletes a report by id Mutation acceptance is not verification; retain per-item failures.',
        readback={'operation_key': 'GET /reporting/reports/{reportId}', 'path_bindings': {'reportId': 'path.reportId'}, 'query_bindings': {}},
    ),
    ('ads_api_reporting', 'GET /reporting/reports/{reportId}'): _policy(
        'OfflineReport_prod_3p.json', read_only=True,
        notes='Gets a generation status of report by id',
    ),
    # ads_api_sponsored_brands
    ('ads_api_sponsored_brands', 'POST /sb/v4/campaigns'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create campaigns Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'PUT /sb/v4/campaigns'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Update campaigns Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/campaigns/list'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='List campaigns',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/campaigns/delete'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Delete campaigns. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/adGroups'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create ad groups Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'PUT /sb/v4/adGroups'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Update ad groups Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/adGroups/list'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='List ad groups',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/adGroups/delete'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Delete ad groups Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/ads/autoCollection'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create Sponsored Brands Auto Collection Ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/ads/manualCollection'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create Sponsored Brands Manual Collection Ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/ads/brandVideo'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create brand video ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/ads/video'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create video ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/ads/storeSpotlight'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create store spotlight ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'PUT /sb/v4/ads'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Update ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/ads/creatives/autoCollection'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Update Sponsored Brands Auto Collection Ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/ads/creatives/manualCollection'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Update Sponsored Brands Manual Collection Ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/ads/list'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='List ads',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/ads/delete'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Delete ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/ads/creatives/brandVideo'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create new version of brand video ad creative Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/ads/creatives/video'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create new version of video ad creative Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/ads/creatives/storeSpotlight'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create new version of store spotlight ad creative Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/ads/creatives/list'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='List ad creatives',
    ),
    ('ads_api_sponsored_brands', 'GET /sb/negativeTargets/brands/recommendations'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get brand recommendations for negative targeting',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/recommendations/optimization'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get recommendation for optimization rule',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/recommendations/creative/headline'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get recommendations for creative headline',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/campaigns/budgetRecommendations'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get budget recommendations',
    ),
    ('ads_api_sponsored_brands', 'GET /sb/targets/categories'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get targetable categories',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/targets/products/count'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get number of products in a category',
    ),
    ('ads_api_sponsored_brands', 'GET /sb/targets/categories/{categoryRefinementId}/refinements'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get refinements for category',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/campaigns/insights'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get insights for campaigns',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/budgetRules'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create budget rules Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'PUT /sb/budgetRules'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Update budget rules Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'GET /sb/budgetRules'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get budget rules',
    ),
    ('ads_api_sponsored_brands', 'GET /sb/budgetRules/{budgetRuleId}'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get budget rule by ID',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/campaigns/{campaignId}/budgetRules'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Associate budget rules to campaign Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'GET /sb/campaigns/{campaignId}/budgetRules'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get budget rules associated to campaign',
    ),
    ('ads_api_sponsored_brands', 'GET /sb/budgetRules/{budgetRuleId}/campaigns'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get campaigns associated with budget rule',
    ),
    ('ads_api_sponsored_brands', 'DELETE /sb/campaigns/{campaignId}/budgetRules/{budgetRuleId}'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Disassociate budget rule from campaign Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/campaigns/budget/usage'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get budget usage',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/forecasts'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Get performance forecasts for campaigns',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/rules/optimization'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Create optimization rules Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'PUT /sb/rules/optimization'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Update optimization rules Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/rules/optimization/associate'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Associate optimization rules Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/rules/optimization/list'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='List optimization rules',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/rules/optimization/disassociate'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Disassociate optimization rules Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/legacyCampaigns/migrationJob'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=False,
        notes='Creates Migration Job for V3 campaigns. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/legacyCampaigns/migrationJob/results'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='List Migration Results of all Campaign.',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/legacyCampaigns/migrationJob/status'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='List Migration Job Status.',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/legacyCampaigns/overallMigrationResults'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Lists all Campaign Migration results for an advertiser.',
    ),
    ('ads_api_sponsored_brands', 'POST /sb/v4/migrations/list'): _policy(
        'sponsored-brands_4-0_openapi.json', read_only=True,
        notes='Lists eligible Product Collection ads with recommended SB Collection replacement options.',
    ),
    # ads_api_sponsored_display
    ('ads_api_sponsored_display', 'GET /sd/campaigns'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of campaigns.',
    ),
    ('ads_api_sponsored_display', 'PUT /sd/campaigns'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Updates one or more campaigns. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'POST /sd/campaigns'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Creates one or more campaigns. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'GET /sd/campaigns/{campaignId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a requested campaign.',
    ),
    ('ads_api_sponsored_display', 'DELETE /sd/campaigns/{campaignId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Sets the campaign status to archived. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
        readback={'operation_key': 'GET /sd/campaigns/{campaignId}', 'path_bindings': {'campaignId': 'path.campaignId'}, 'query_bindings': {}},
    ),
    ('ads_api_sponsored_display', 'GET /sd/campaigns/extended'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of campaigns with extended fields.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/campaigns/extended/{campaignId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets extended information for a requested campaign.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/adGroups'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of ad groups.',
    ),
    ('ads_api_sponsored_display', 'PUT /sd/adGroups'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Updates on or more ad groups. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'POST /sd/adGroups'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Creates one or more ad groups. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'GET /sd/adGroups/{adGroupId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a requested ad group.',
    ),
    ('ads_api_sponsored_display', 'DELETE /sd/adGroups/{adGroupId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Sets the ad group status to archived. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
        readback={'operation_key': 'GET /sd/adGroups/{adGroupId}', 'path_bindings': {'adGroupId': 'path.adGroupId'}, 'query_bindings': {}},
    ),
    ('ads_api_sponsored_display', 'GET /sd/adGroups/extended'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of ad groups with extended fields.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/adGroups/extended/{adGroupId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets extended information for a requested ad group.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/productAds'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of product ads.',
    ),
    ('ads_api_sponsored_display', 'PUT /sd/productAds'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Updates one or more product ads. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'POST /sd/productAds'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Creates one or more product ads. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'GET /sd/productAds/{adId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a requested product ad.',
    ),
    ('ads_api_sponsored_display', 'DELETE /sd/productAds/{adId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Sets the status of a sproduct ad to archived. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
        readback={'operation_key': 'GET /sd/productAds/{adId}', 'path_bindings': {'adId': 'path.adId'}, 'query_bindings': {}},
    ),
    ('ads_api_sponsored_display', 'GET /sd/productAds/extended'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of product ads with extended fields.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/productAds/extended/{adId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets extended information for a product ad.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/brandSafety/deny'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes="Gets a list of websites/apps that are on the advertiser's Brand Safety Deny List.",
    ),
    ('ads_api_sponsored_display', 'POST /sd/brandSafety/deny'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Creates one or more domains to add to a Brand Safety Deny List. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'DELETE /sd/brandSafety/deny'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Archives all of the domains in the Brand Safety Deny List. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'GET /v2/reports/{reportId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets the status of a report previously requested.',
    ),
    ('ads_api_sponsored_display', 'GET /v2/reports/{reportId}/download'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Downloads a previously requested report identified by reportId. Signed redirect URLs are bearer secrets; never expose or follow through authenticated transport.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/targets'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of targeting clauses.',
    ),
    ('ads_api_sponsored_display', 'PUT /sd/targets'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Updates one or more targeting clauses. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'POST /sd/targets'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Creates one or more targeting clauses. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'GET /sd/targets/{targetId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a targeting clause specified by identifier.',
    ),
    ('ads_api_sponsored_display', 'DELETE /sd/targets/{targetId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Sets the `state` of a targeting clause to `archived`. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
        readback={'operation_key': 'GET /sd/targets/{targetId}', 'path_bindings': {'targetId': 'path.targetId'}, 'query_bindings': {}},
    ),
    ('ads_api_sponsored_display', 'GET /sd/targets/extended'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of targeting clause objects with extended fields.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/targets/extended/{targetId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets extended information for a targeting clause.',
    ),
    ('ads_api_sponsored_display', 'POST /sd/targets/recommendations'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Returns a set of recommended products and categories to target',
    ),
    ('ads_api_sponsored_display', 'POST /sd/campaigns/budgetRecommendations'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Returns recommended daily budget and estimated missed opportunities for campaigns',
    ),
    ('ads_api_sponsored_display', 'GET /sd/negativeTargets'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of negative targeting clauses.',
    ),
    ('ads_api_sponsored_display', 'PUT /sd/negativeTargets'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Updates one or more negative targeting clauses. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'POST /sd/negativeTargets'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Creates one or more negative targeting clauses. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'GET /sd/negativeTargets/{negativeTargetId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a negative targeting clause specified by identifier.',
    ),
    ('ads_api_sponsored_display', 'DELETE /sd/negativeTargets/{negativeTargetId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Sets the `state` of a negative targeting clause to `archived`. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
        readback={'operation_key': 'GET /sd/negativeTargets/{negativeTargetId}', 'path_bindings': {'negativeTargetId': 'path.negativeTargetId'}, 'query_bindings': {}},
    ),
    ('ads_api_sponsored_display', 'GET /sd/negativeTargets/extended'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of negative targeting clause objects with extended fields.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/negativeTargets/extended/{negativeTargetId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets extended information for a negative targeting clause.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/creatives'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of creatives',
    ),
    ('ads_api_sponsored_display', 'PUT /sd/creatives'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Updates one or more creatives. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'POST /sd/creatives'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='A POST request of one or more creatives. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'POST /sd/creatives/preview'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets creative preview HTML.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/moderation/creatives'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of creative moderations',
    ),
    ('ads_api_sponsored_display', 'GET /sd/brandSafety/{requestId}/results'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets the results for the given request',
    ),
    ('ads_api_sponsored_display', 'GET /sd/brandSafety/{requestId}/status'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets the status of the given request',
    ),
    ('ads_api_sponsored_display', 'GET /sd/brandSafety/status'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='List status of all requests',
    ),
    ('ads_api_sponsored_display', 'POST /sd/targets/bid/recommendations'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Returns a set of bid recommendations for targeting clauses',
    ),
    ('ads_api_sponsored_display', 'POST /sd/recommendations/creative/headline'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='You can use this Sponsored Display API to retrieve creative headline recommendations from an array of ASINs.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/optimizationRules'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of optimization rules.',
    ),
    ('ads_api_sponsored_display', 'PUT /sd/optimizationRules'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Updates one or more optimization rules. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'POST /sd/optimizationRules'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Creates one or more optimization rules, also known as outcome optimizations. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'GET /sd/optimizationRules/{optimizationRuleId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a requested optimization rule.',
    ),
    ('ads_api_sponsored_display', 'POST /sd/adGroups/{adGroupId}/optimizationRules'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Associate one or more optimization rules to an ad group specified by identifier. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'GET /sd/adGroups/{adGroupId}/optimizationRules'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of optimization rules associated to an adgroup specified by identifier.',
    ),
    ('ads_api_sponsored_display', 'POST /sd/adGroups/{adGroupId}/optimizationRules/disassociate'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Disassociate one or more optimization rules from an ad group specified by identifier. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'POST /sd/forecasts'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Return forecasts for an ad group that may or may not exist.',
    ),
    ('ads_api_sponsored_display', 'GET /sd/budgetRules/{budgetRuleId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a budget rule specified by identifier.',
    ),
    ('ads_api_sponsored_display', 'POST /sd/budgetRules'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Creates one or more budget rules. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'GET /sd/budgetRules'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Get all budget rules created by an advertiser',
    ),
    ('ads_api_sponsored_display', 'PUT /sd/budgetRules'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Update one or more budget rules. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'GET /sd/budgetRules/{budgetRuleId}/campaigns'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets all the campaigns associated with a budget rule',
    ),
    ('ads_api_sponsored_display', 'DELETE /sd/campaigns/{campaignId}/budgetRules/{budgetRuleId}'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Disassociates a budget rule specified by identifier from a campaign specified by identifier. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'POST /sd/campaigns/{campaignId}/budgetRules'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Associates one or more budget rules to a campaign specified by identifer. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'GET /sd/campaigns/{campaignId}/budgetRules'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of budget rules associated to a campaign specified by identifier.',
    ),
    ('ads_api_sponsored_display', 'POST /sd/campaigns/budget/usage'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Budget usage API for SD campaigns',
    ),
    ('ads_api_sponsored_display', 'GET /sd/locations'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=True,
        notes='Gets a list of locations associated with ad groups.',
    ),
    ('ads_api_sponsored_display', 'POST /sd/locations'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Creates one or more locations associated with an ad group. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_display', 'POST /sd/locations/delete'): _policy(
        'sponsored-display_3-0_openapi.yaml', read_only=False,
        notes='Sets the `state` of each Location clause given to `archived`. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    # ads_api_sponsored_products
    ('ads_api_sponsored_products', 'POST /sp/adGroups'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Create ad groups Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/adGroups'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Update ad groups Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/adGroups/delete'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Delete ad groups Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/adGroups/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='List ad groups',
    ),
    ('ads_api_sponsored_products', 'GET /sp/budgetRules'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Get all budget rules created by an advertiser',
    ),
    ('ads_api_sponsored_products', 'POST /sp/budgetRules'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Creates one or more budget rules. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/budgetRules'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Updates one or more budget rules. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'GET /sp/budgetRules/{budgetRuleId}'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Gets a budget rule specified by identifier.',
    ),
    ('ads_api_sponsored_products', 'GET /sp/budgetRules/{budgetRuleId}/campaigns'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Gets all the campaigns associated with a budget rule',
    ),
    ('ads_api_sponsored_products', 'POST /sp/budgetRulesAssociation'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Associates budget rules to one or more campaigns. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/budgetRulesAssociation/delete'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='DisAssociates budget rules from one or more campaigns Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'GET /sp/campaign/recommendations'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Gets the top consolidated recommendations across bid, budget, targeting for SP campaigns given an advertiser profile id. The recommendations are refreshed everyday.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaign/recommendations'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Gets the top consolidated recommendations across bid, budget, targeting for SP campaigns given an advertiser profile id. The recommendations are refreshed everyday.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaignNegativeKeywords'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Create campaign negative keywords Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/campaignNegativeKeywords'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Update campaign negative keywords Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaignNegativeKeywords/delete'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Delete campaign negative keywords Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaignNegativeKeywords/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='List campaign negative keywords',
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaignNegativeTargets'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Create campaign negative targeting clauses Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/campaignNegativeTargets'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Update campaign negative targeting clauses Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaignNegativeTargets/delete'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Delete campaign negative targeting clauses Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaignNegativeTargets/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='List campaign negative targeting clauses',
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaigns'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Create campaigns Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/campaigns'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Update campaigns Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaigns/budget/usage'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Budget usage API for SP campaigns',
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaigns/budgetRecommendations'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Get recommended daily budget and estimated missed opportunities for campaigns.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaigns/budgetRules/recommendations'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Gets a list of special events with suggested date range and suggested budget increase for a campaign specified by identifier.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaigns/delete'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Delete campaigns Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaigns/initialBudgetRecommendation'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Creates daily budget recommendation along with benchmark metrics when creating a new campaign.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaigns/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='List campaigns',
    ),
    ('ads_api_sponsored_products', 'GET /sp/campaigns/{campaignId}/budgetRules'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Gets a list of budget rules associated to a campaign specified by identifier.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaigns/{campaignId}/budgetRules'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Associates one or more budget rules to a campaign specified by identifer. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'DELETE /sp/campaigns/{campaignId}/budgetRules/{budgetRuleId}'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Disassociates a budget rule specified by identifier from a campaign specified by identifier. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/campaigns/{campaignId}/optimizationRules'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Associates one or multiple optimization rules with a campaign. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/global/targets/bid/recommendations'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Get bid recommendations for multi-country ad groups',
    ),
    ('ads_api_sponsored_products', 'POST /sp/global/targets/keywords/recommendations/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Get global keyword recommendations',
    ),
    ('ads_api_sponsored_products', 'POST /sp/keywords'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Create keywords Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/keywords'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Update keywords Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/keywords/delete'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Delete keywords Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/keywords/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='List keywords',
    ),
    ('ads_api_sponsored_products', 'POST /sp/negativeKeywords'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Create negative keywords Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/negativeKeywords'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Update negative keywords Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/negativeKeywords/delete'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Delete negative keywords Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/negativeKeywords/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='List negative keywords',
    ),
    ('ads_api_sponsored_products', 'POST /sp/negativeTargets'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Create negative targeting clauses Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/negativeTargets'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Update negative targeting clauses Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'GET /sp/negativeTargets/brands/recommendations'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Returns brands recommended for negative targeting.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/negativeTargets/brands/search'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Returns brands related to keyword input for negative targeting.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/negativeTargets/delete'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Delete negative targeting clauses Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/negativeTargets/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='List negative targeting clauses',
    ),
    ('ads_api_sponsored_products', 'POST /sp/productAds'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Create product ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/productAds'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Update product ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/productAds/delete'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Delete product ads Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/productAds/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='List product ads',
    ),
    ('ads_api_sponsored_products', 'POST /sp/rules/campaignOptimization'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Creates a campaign optimization rule. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/rules/campaignOptimization'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Updates a campaign optimization rule. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/rules/campaignOptimization/eligibility'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Gets a campaign optimization rule eligibility for SP campaigns.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/rules/campaignOptimization/state'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Gets campaign optimization rule state. Recommended refresh frequency is once a day.',
    ),
    ('ads_api_sponsored_products', 'DELETE /sp/rules/campaignOptimization/{campaignOptimizationId}'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Deletes a campaign optimization rule specified by identifier. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'GET /sp/rules/campaignOptimization/{campaignOptimizationId}'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Gets a campaign optimization rule specified by identifier.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/rules/optimization'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Creates one or more optimization rules. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/rules/optimization'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Updates one or more optimization rules. Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/rules/optimization/search'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Searches optimization rules based on optional filters.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/targetPromotionGroups'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Creates a target promotion group, by grouping the auto-targeting adGroupId Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/targetPromotionGroups/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Returns the target promotion groups for an advertiser and / or adGroupId, and / or target',
    ),
    ('ads_api_sponsored_products', 'POST /sp/targetPromotionGroups/recommendations'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Retrieves keyword and product targets of an auto-targeting campaign as recommendations for promoting to a manual-targeting campaign. The recommendations are based on performance heuristics of the targets.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/targetPromotionGroups/targets'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Creates keyword and/or product targets in the manual adGroup that are part of the target promotion group Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/targetPromotionGroups/targets/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Returns the targets created through target promotion groups for an advertiser and / or given target promotion group.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/targeting/recommendations/keywordGroups'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='This API (currently beta) recommends Keyword Group targets for a given list of Ad ASINs. Keyword Groups is a new control for Amazon Ads Sponsored Products keyword-based campaigns that enables advertisers to reach relevant audiences through a collection of keywords.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/targets'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Create targeting clauses Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'PUT /sp/targets'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Update targeting clauses Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/targets/bid/recommendations'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Get bid recommendations for ad groups',
    ),
    ('ads_api_sponsored_products', 'GET /sp/targets/categories'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Returns all targetable categories.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/targets/categories/recommendations'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Returns a list of category recommendations for the input list of ASINs.',
    ),
    ('ads_api_sponsored_products', 'GET /sp/targets/category/{categoryId}/refinements'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Returns refinements according to category input.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/targets/delete'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=False,
        notes='Delete targeting clauses Mutation acceptance is not verification; retain per-item failures.',
        spend_mutation=True,
    ),
    ('ads_api_sponsored_products', 'POST /sp/targets/keywords/recommendations'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Get keyword recommendations',
    ),
    ('ads_api_sponsored_products', 'POST /sp/targets/list'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='List targeting clauses',
    ),
    ('ads_api_sponsored_products', 'POST /sp/targets/products/count'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Get number of targetable asins based on refinements provided by the user.',
    ),
    ('ads_api_sponsored_products', 'POST /sp/targets/products/recommendations'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes='Suggested target ASINs for your advertised product',
    ),
    ('ads_api_sponsored_products', 'POST /sp/v1/events'): _policy(
        'SponsoredProducts_prod_3p.json', read_only=True,
        notes="Gets all special individual and grouped events with suggested date range in advertiser's marketplace.",
    ),
}


# These are concrete request-envelope contracts, not URL-prefix authorization.
_ENTITY_WRITES = {
    '/sp/campaigns': ('campaigns', 'campaignId', 'campaign'),
    '/sp/adGroups': ('adGroups', 'adGroupId', 'ad_group'),
    '/sp/keywords': ('keywords', 'keywordId', 'target'),
    '/sp/targets': ('targetingClauses', 'targetId', 'target'),
    '/sp/productAds': ('productAds', 'adId', 'ad'),
    '/sb/v4/campaigns': ('campaigns', 'campaignId', 'campaign'),
    '/sb/v4/adGroups': ('adGroups', 'adGroupId', 'ad_group'),
    '/sb/v4/ads': ('ads', 'adId', 'ad'),
    '/sb/v4/ads/autoCollection': ('ads', 'adId', 'ad'),
    '/sb/v4/ads/manualCollection': ('ads', 'adId', 'ad'),
    '/sb/v4/ads/brandVideo': ('ads', 'adId', 'ad'),
    '/sb/v4/ads/video': ('ads', 'adId', 'ad'),
    '/sb/v4/ads/storeSpotlight': ('ads', 'adId', 'ad'),
    '/sd/campaigns': (None, 'campaignId', 'campaign'),
    '/sd/adGroups': (None, 'adGroupId', 'ad_group'),
    '/sd/productAds': (None, 'adId', 'ad'),
    '/sd/targets': (None, 'targetId', 'target'),
}
_SPEND_REDUCING_KEYS = frozenset({
    'POST /sp/budgetRulesAssociation/delete',
    'DELETE /sp/campaigns/{campaignId}/budgetRules/{budgetRuleId}',
    'DELETE /sb/campaigns/{campaignId}/budgetRules/{budgetRuleId}',
    'DELETE /sd/campaigns/{campaignId}/budgetRules/{budgetRuleId}',
    'POST /sp/campaigns/delete', 'POST /sp/adGroups/delete',
    'POST /sp/keywords/delete', 'POST /sp/targets/delete',
    'POST /sp/productAds/delete', 'POST /sb/v4/campaigns/delete',
    'POST /sb/v4/adGroups/delete', 'POST /sb/v4/ads/delete',
    'DELETE /sd/campaigns/{campaignId}',
    'DELETE /sd/adGroups/{adGroupId}',
    'DELETE /sd/productAds/{adId}', 'DELETE /sd/targets/{targetId}',
    'POST /sd/brandSafety/deny',
    'POST /sp/campaignNegativeKeywords',
    'POST /sp/campaignNegativeTargets', 'POST /sp/negativeKeywords',
    'POST /sp/negativeTargets', 'POST /sd/negativeTargets',
})

_NEGATIVE_ENABLE_WRITES = {
    'PUT /sp/campaignNegativeKeywords': ('campaignNegativeKeywords', 'keywordId'),
    'PUT /sp/campaignNegativeTargets': ('campaignNegativeTargetingClauses', 'targetId'),
    'PUT /sp/negativeKeywords': ('negativeKeywords', 'keywordId'),
    'PUT /sp/negativeTargets': ('negativeTargetingClauses', 'targetId'),
    'PUT /sd/negativeTargets': (None, 'targetId'),
}
_DETACHED_BUDGET_RULE_WRITES = frozenset({
    'POST /sp/budgetRules', 'POST /sb/budgetRules', 'POST /sd/budgetRules',
})
_INACTIVE_OPTIMIZATION_WRITES = frozenset({
    'POST /sp/rules/optimization', 'PUT /sp/rules/optimization',
    'POST /sd/optimizationRules',
})


def validate_ads_mutation(entry, policy, body, limits, profile_id=None,
                          path_parameters=None, content_type=None):
    """Reject unbounded exposure; return None for a supported bounded mutation.

    Call after strict schema validation and tenant/profile authorization, both at
    enqueue and immediately before dispatch. ``limits`` is the existing AdsLimits
    instance, using its max_daily_budget, max_bid and max_batch. This guard does
    not normalize or modify body, grant access, or promise provider acceptance.
    Read-only/report operations do not need monetary checks. Enabled creations,
    reactivation, rule changes and migration require dedicated stateful workflows.
    """
    from .ads_ops import _money

    if policy['read_only'] or not policy.get('spend_mutation', False):
        return None
    if isinstance(entry, str):
        key = entry
    else:
        key = entry.get('operation_key') or entry.get('key')
        if not key:
            key = entry.get('method', '').upper() + ' ' + entry.get('path', '')
    if not isinstance(key, str) or ' ' not in key:
        raise ValueError('ads_spend_guard: missing exact operation key')
    method, path = key.split(' ', 1)

    def bounded_arrays(value):
        if isinstance(value, list):
            if len(value) > limits.max_batch:
                raise ValueError('ads_spend_guard: request array exceeds max_batch')
            for child in value:
                bounded_arrays(child)
        elif isinstance(value, dict):
            for child in value.values():
                bounded_arrays(child)

    bounded_arrays(body)
    from .ads_budget_family_workflow import BUDGET_WORKFLOW_KEYS, validate_budget_mutation
    if key in BUDGET_WORKFLOW_KEYS:
        validate_budget_mutation(key, body, path_parameters)
        return None
    from .ads_migration_workflow import MIGRATION_SAFE_KEYS, validate_staged_migration
    if key in MIGRATION_SAFE_KEYS:
        validate_staged_migration(key, body)
        return None
    from .ads_promotion_workflow import PROMOTION_PREFLIGHT_KEYS, promotion_request
    if key in PROMOTION_PREFLIGHT_KEYS:
        promotion_request(key, body, content_type, limits.max_bid)
        return None
    from .ads_optimization_workflow import OPTIMIZATION_PREFLIGHT_KEYS, optimization_targets
    if key in OPTIMIZATION_PREFLIGHT_KEYS:
        optimization_targets(key, body, path_parameters, limits)
        return None
    from .ads_location_workflow import LOCATION_PREFLIGHT_KEYS, location_targets
    if key in LOCATION_PREFLIGHT_KEYS:
        location_targets(key, body)
        return None
    from .ads_negative_workflow import NEGATIVE_PREFLIGHT_KEYS, negative_ids
    if key in NEGATIVE_PREFLIGHT_KEYS:
        negative_ids(key, body)
        return None
    from .ads_creative_workflow import CREATIVE_PREFLIGHT_KEYS, creative_targets
    if key in CREATIVE_PREFLIGHT_KEYS:
        creative_targets(key, body)
        # FamilyOperations.execute must obtain independent provider pause proof
        # and enforce freshness in the actual transport send fence.
        return None
    if key in _SPEND_REDUCING_KEYS:
        return None
    if key in _NEGATIVE_ENABLE_WRITES:
        envelope, identifier = _NEGATIVE_ENABLE_WRITES[key]
        if envelope is None:
            items = body
        elif isinstance(body, dict) and set(body) == {envelope}:
            items = body[envelope]
        else:
            raise ValueError('ads_spend_guard: exact negative-target envelope required')
        if not isinstance(items, list) or not items:
            raise ValueError('ads_spend_guard: nonempty negative-target list required')
        for item in items:
            if (not isinstance(item, dict) or set(item) != {identifier, 'state'}
                    or not isinstance(item['state'], str) or item['state'].upper() != 'ENABLED'):
                raise ValueError('ads_spend_guard: only enabling an unchanged negative constraint is supported')
        return None
    if key in _DETACHED_BUDGET_RULE_WRITES:
        # These exact schemas create standalone rule definitions. Association to
        # campaigns is a separate API and continues to require exposure proof.
        if not isinstance(body, dict) or set(body) != {'budgetRulesDetails'}:
            raise ValueError('ads_spend_guard: standalone rule envelope required')
        items = body['budgetRulesDetails']
        if not isinstance(items, list) or not 1 <= len(items) <= 25:
            raise ValueError('ads_spend_guard: 1 to 25 standalone budget rules required')
        allowed = {'name', 'budgetIncreaseBy', 'duration', 'performanceMeasureCondition', 'recurrence', 'ruleType'}
        for item in items:
            if not isinstance(item, dict) or set(item) - allowed:
                raise ValueError('ads_spend_guard: association or unknown rule field is forbidden')
            increase = item.get('budgetIncreaseBy')
            if not isinstance(increase, dict) or set(increase) != {'type', 'value'} or increase['type'] != 'PERCENT':
                raise ValueError('ads_spend_guard: explicit bounded percentage required')
            _money(increase['value'], 100)
        return None
    if key in _INACTIVE_OPTIMIZATION_WRITES:
        if key == 'POST /sd/optimizationRules':
            if not isinstance(body, list) or not body:
                raise ValueError('ads_spend_guard: standalone optimization rules required')
            for item in body:
                if (not isinstance(item, dict) or set(item) - {'state', 'ruleName', 'ruleConditions'}
                        or item.get('state') != 'enabled'):
                    raise ValueError('ads_spend_guard: only detached SD rule creation is supported')
                conditions = item.get('ruleConditions')
                if not isinstance(conditions, list) or len(conditions) != 1:
                    raise ValueError('ads_spend_guard: one finite optimization condition required')
                condition = conditions[0]
                if not isinstance(condition, dict) or set(condition) != {'metricName', 'comparisonOperator', 'threshold'}:
                    raise ValueError('ads_spend_guard: exact optimization condition fields required')
                cap = limits.max_bid if condition['metricName'] == 'COST_PER_CLICK' else limits.max_daily_budget
                _money(condition['threshold'], cap)
            # adGroup/entity associations are absent from this pinned create
            # contract and explicitly forbidden above. Association stays gated.
            return None
        if not isinstance(body, dict) or set(body) != {'optimizationRules'}:
            raise ValueError('ads_spend_guard: exact optimization rule envelope required')
        items = body['optimizationRules']
        if not isinstance(items, list) or not items:
            raise ValueError('ads_spend_guard: nonempty optimization rules required')
        allowed = {'action', 'conditions', 'recurrence', 'ruleCategory', 'ruleName',
                   'ruleSubCategory', 'status'}
        if key.startswith('PUT '):allowed.add('optimizationRuleId')
        for item in items:
            if (not isinstance(item, dict) or set(item) - allowed
                    or item.get('status') != 'PAUSED' or item.get('ruleCategory') != 'BID'):
                raise ValueError('ads_spend_guard: optimization rule must explicitly remain PAUSED and BID-only')
            action = item.get('action')
            if not isinstance(action, dict) or set(action) != {'actionType', 'actionDetails'} or action['actionType'] != 'ADOPT':
                raise ValueError('ads_spend_guard: explicit optimization action required')
            details = action['actionDetails']
            if (not isinstance(details, dict) or set(details) != {'actionOperator', 'actionUnit', 'value'}
                    or details['actionOperator'] != 'INCREMENT' or details['actionUnit'] != 'PERCENT'):
                raise ValueError('ads_spend_guard: only bounded percentage action definitions supported')
            _money(details['value'], 100)
        return None
    if key == 'PUT /v2/profiles':
        if profile_id is None:
            raise ValueError('ads_spend_guard: authorized profile_id required')
        if not isinstance(body, list) or not body:
            raise ValueError('ads_spend_guard: nonempty profile array required')
        for item in body:
            if not isinstance(item, dict) or set(item) - {'profileId', 'dailyBudget'}:
                raise ValueError('ads_spend_guard: profile update supports dailyBudget only')
            if str(item.get('profileId')) != str(profile_id):
                raise ValueError('ads_spend_guard: profileId differs from authorized profile')
            _money(item.get('dailyBudget'), limits.max_daily_budget)
        return None
    if path not in _ENTITY_WRITES or method not in {'POST', 'PUT'}:
        raise ValueError(
            'ads_spend_guard: this rule, migration, creative, negative-target change '
            'or other operation requires a dedicated effective-exposure workflow'
        )
    envelope, id_field, entity = _ENTITY_WRITES[path]
    if envelope is None:
        items = body
    elif isinstance(body, dict) and set(body) == {envelope}:
        items = body[envelope]
    else:
        raise ValueError('ads_spend_guard: unexpected entity envelope')
    if not isinstance(items, list) or not items:
        raise ValueError('ads_spend_guard: nonempty entity array required')
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('ads_spend_guard: entity must be an object')
        state = item.get('state')
        state = state.upper() if isinstance(state, str) else state
        if method == 'POST' and state != 'PAUSED':
            raise ValueError('ads_spend_guard: creations must explicitly be PAUSED')
        if method == 'PUT' and state not in {None, 'PAUSED', 'ARCHIVED'}:
            raise ValueError('ads_spend_guard: enabling requires existing effective-exposure verification')
        if method == 'PUT':
            allowed = {id_field, 'name', 'state'}
            if entity == 'campaign':
                allowed.add('budget')
                if path == '/sd/campaigns':
                    allowed.add('budgetType')
            elif entity in {'ad_group', 'target'}:
                allowed.update({'bid', 'defaultBid'})
            if set(item) - allowed:
                raise ValueError('ads_spend_guard: update includes an unverified exposure field')
        else:
            # Paused creations may carry normal targeting/creative metadata, but
            # not automanagement or bid adjustments that bypass the monetary caps.
            blocked = {'dynamicBidding', 'bidding', 'autoManageCampaign',
                       'offAmazonSettings', 'bidOptimization', 'optimizationRuleId',
                       'optimizationRules', 'budgetRules', 'bidAdjustments'}
            if set(item) & blocked:
                raise ValueError('ads_spend_guard: bidding/automation settings need a dedicated workflow')
        for field in ('bid', 'defaultBid'):
            if field in item:
                # Null would inherit an unknown parent bid, so is not capped.
                _money(item[field], limits.max_bid)
        if 'budget' in item:
            budget = item['budget']
            if isinstance(budget, dict):
                if set(budget) != {'budget', 'budgetType'} or budget['budgetType'] != 'DAILY':
                    raise ValueError('ads_spend_guard: only explicit DAILY budgets are supported')
                amount = budget['budget']
            else:
                # SP has a typed budget object. SB/SD use numeric budgets. SB
                # updates omit budgetType; an active unknown lifetime budget must
                # not be interpreted as a daily budget based on this request alone.
                if path == '/sp/campaigns':
                    raise ValueError('ads_spend_guard: SP requires a typed DAILY budget')
                budget_type = item.get('budgetType')
                if budget_type is not None and str(budget_type).upper() != 'DAILY':
                    raise ValueError('ads_spend_guard: lifetime budgets need a dedicated cap')
                if path == '/sb/v4/campaigns' and budget_type is None and state != 'PAUSED':
                    raise ValueError('ads_spend_guard: SB budget type requires readback or PAUSED state')
                amount = budget
            _money(amount, limits.max_daily_budget)
        elif method == 'POST' and entity == 'campaign':
            raise ValueError('ads_spend_guard: campaign creation requires an explicit capped budget')
    return None
