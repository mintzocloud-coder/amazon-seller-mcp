# Amazon Ads coverage and operational boundaries

Reviewed 25 October 2026. This is source and fixture-tested integration, not evidence of Amazon Ads application approval, advertiser consent, production access, deployed scheduling, or live write/read-back success. SP-API access never grants Amazon Ads API access.

## Consent and company ownership

Ads access requires all of `ADS_APPROVED=true`, separate Ads client credentials, a separately authorized active regional Ads connection, and a backend-verified profile binding. The approval flag is an operator gate, not proof of Amazon approval.

`Gateway.discover_ads_profiles` reads the regional Ads profiles and the company's active regional SP-API marketplace participations. Seller profiles must match the stored seller merchant identifier and a single participating country/currency. `bind_advertising_profile` selects a provider-derived candidate; tool input cannot supply company membership, profile metadata, credentials, or grants. Bindings are unique by region/profile and `Store.allowed_ads_profiles` filters them by authenticated company and active matching seller connection. Vendor/agency profiles without this seller proof are unavailable.

`AdsOps` independently checks the authenticated subject's company, the active Ads connection, and an injected backend-owned mapping on every operation and immediately before HTTP dispatch. The default mapping denies profile operations. Its callback contract is `allowed_profiles(subject, region) -> {profile_id: {company, region, currency, ...}}`. Company and region must match trusted identity; currency must be an uppercase three-letter code.

NA, EU and FE use the fixed regional Ads hosts in `amazon.py`. Scoped calls send the Ads client identifier, bearer token and verified profile identifier through the transport. Global Ads Account APIs are not implemented.

## Endpoint coverage

These are the implemented profile-scoped API families. Read pagination returns one bounded page and its next token; it does not silently claim a complete account inventory.

| Method | Relative path | Implemented behavior | Request / response media |
| --- | --- | --- | --- |
| GET | `/v2/profiles` | Discovery; only company-verifiable seller profiles can be bound | JSON |
| POST | `/sp/campaigns/list` | Campaign reads and read-back | `application/vnd.spCampaign.v3+json` |
| POST | `/sp/campaigns` | Create one initially paused campaign, fixed bid strategy | `application/vnd.spCampaign.v3+json` |
| PUT | `/sp/campaigns` | Daily budget and ENABLED/PAUSED updates | `application/vnd.spCampaign.v3+json` |
| POST / PUT | `/sp/adGroups/list`, `/sp/adGroups` | Ad group reads; default bid and ENABLED/PAUSED updates | `application/vnd.spAdGroup.v3+json` |
| POST / PUT | `/sp/keywords/list`, `/sp/keywords` | Keyword reads; bid and ENABLED/PAUSED updates | `application/vnd.spKeyword.v3+json` |
| POST / PUT | `/sp/targets/list`, `/sp/targets` | Target reads; bid and ENABLED/PAUSED updates | `application/vnd.spTargetingClause.v3+json` |
| POST | `/reporting/reports` | Request Sponsored Products campaign or manual-keyword evidence | Request `application/vnd.createasyncreportrequest.v3+json`; response `application/vnd.createasyncreportresponse.v3+json` |
| GET | `/reporting/reports/{reportId}` | Status and provider-sourced download metadata | Response `application/vnd.getasyncreportresponse.v3+json` |

Target request/response arrays are named `targetingClauses`; campaign, ad group and keyword arrays use their resource names. IDs, pagination, fields, states, date ranges, numeric values and batch lengths are validated before sending. Create/update support for ad groups, keywords and targets is limited to the update operations listed above; creating them, archiving/deleting entities, placements, bidding strategies, recommendations, Sponsored Brands, Sponsored Display and Global Sponsored Products are not implemented.

`create_report(..., report_kind='campaigns')` preserves the campaign default: `spCampaigns`, `SPONSORED_PRODUCTS`, groupBy `["campaign"]`, DAILY and GZIP_JSON, with date, campaignId, campaignName, impressions, clicks, cost, purchases14d, sales14d and campaignBudgetCurrencyCode columns. Local validation allows at most 31 inclusive days within the 95-day retention boundary. Trusted workflow callers supply the verified profile-local current day to validation.

`report_kind='keywords'` requests the current public v3 keyword-report contract:

```json
{
  "adProduct": "SPONSORED_PRODUCTS",
  "reportTypeId": "spTargeting",
  "groupBy": ["targeting"],
  "timeUnit": "DAILY",
  "format": "GZIP_JSON",
  "filters": [{"field": "keywordType", "values": ["BROAD", "PHRASE", "EXACT"]}],
  "columns": ["keywordId", "campaignId", "adGroupId", "date", "cost", "sales14d", "purchases14d", "clicks", "impressions", "campaignBudgetCurrencyCode", "matchType"]
}
```

The official migration guide describes `spKeywords` as a separate closed-beta variant and recommends `spTargeting` with a keyword filter. This implementation rejects literal `spKeywords` and unknown report kinds. This does not implement the newer unified reporting API or its migration.

## Limits and mutation completion

`AdsLimits` defaults to a maximum submitted daily budget of 1,000 and a maximum submitted base bid of 10, expressed in the verified profile's currency. The adapter accepts stricter backend-injected limits, with hard constructor ceilings of 1,000,000 for a daily budget and 10,000 for a base bid. App wiring currently uses the adapter defaults; there is no per-company Ads limits editing tool. Values must be finite, positive and use at most two decimal places. Currency-specific provider minimums, permitted increments and account constraints can reject otherwise locally valid requests; these have not been live verified. Existing placement multipliers and dynamic bidding settings are not rewritten by bid updates, so base-bid limits are not assertions about every effective auction bid.

Pages and update batches are capped at 100; duplicate entities and unsupported fields fail before dispatch. Campaign creation fixes state to PAUSED and bidding strategy to MANUAL. The worker owns durable idempotency and the final before-send lease/identity/connection guard. Ads updates snapshot the profile-scoped entities before queueing, recheck the snapshot before dispatch, and read back only the non-rejected items. Accepted items remain submitted until matching values are observed. Mixed outcomes retain per-item statuses; the job cannot claim complete success when any item was rejected.

The adapter never retries writes. Missing result rows become `needs_reconciliation`; malformed indices, duplicate responses, mismatched identities, uncertain network failures and ambiguous server responses cannot become success. The worker does not automatically repeat ambiguous writes. A report job completing means its request was accepted and a report ID was retained; readiness is checked separately.

Gateway reserves persisted account and application buckets for Ads operations at a local rate/burst of 1/1. This is a conservative implementation setting, not a published service quota or guaranteed throughput. Actual application/profile throttles and permissions require approval and live acceptance; HTTP 429 remains a bounded retryable known rejection. POST `/list` is classified as a read by the backend, not by tool input.

## Safe report downloads

Only a report-status response from the authorized regional/profile API can supply a URL. The private `ReportDownloadContract` hides the signed URL in representations. `report_status` never returns it. `ADS_REPORT_DOWNLOAD_HOSTS` must name exact allowed lowercase S3 or CloudFront storage hosts; wildcards, arbitrary AWS services, arbitrary DNS, numeric/IP aliases and empty configurations cannot authorize downloads. URL checks require HTTPS, no credentials, no explicit port, exact host, no fragment, no control/whitespace/backslash characters and an unexpired timezone-qualified expiry.

`Gateway.ads_report_download` fetches without Ads authorization/cookies or redirects, disables environment proxies, uses bounded socket timeouts and a total 45-second deadline, and limits the raw response to 10 MB. Only identity HTTP content encoding is accepted. GZIP decoding has a 50 MB expanded-byte limit and 100,000 row cap. JSON must be an array of row objects, and NaN/infinity literals or numeric overflow are rejected at any nesting level. Tool output is paged separately; signed URLs never appear in it. The exact production S3/CloudFront host remains a deployment configuration requirement.

## Normalized evidence and deterministic optimization

`normalize_keyword_report(rows, *, keyword_ids, currency, start_date, end_date)` accepts a completely downloaded DAILY report from the trusted backend. It validates all profile-wide rows before selecting the configured keyword subset. Rows require every requested keyword column, a manual match type, nonnegative finite metrics, exact profile currency, a date inside the trusted request window, and stable keyword/campaign/ad-group identity. Duplicate keyword/day rows fail closed. Valid other keywords are ignored. Missing configured keywords produce zero evidence, which cannot satisfy minimum click/spend requirements.

It returns one sorted row per configured keyword with exactly `keyword_id`, `currency`, `start_date`, `end_date`, `clicks`, `cost`, `sales14d`. Money is serialized as decimal strings and summed with Decimal arithmetic. Local evidence bounds are 100,000 raw rows, 100 selected keywords (standing rules narrow this to 25), integer counts and aggregate clicks no greater than 1 billion, and monetary values/totals no greater than 1 quadrillion with at most 12 fractional places. These are defensive local resource bounds, not provider bid denomination rules.

`normalize_campaign_spend(rows, *, currency, day, fetched_at)` validates campaign/day/currency/cost, rejects duplicate campaign/day rows, sums distinct campaigns and returns `{cost, currency, day, fetched_at}`. The timestamp comes from a trusted backend request/checkpoint rather than the model. Empty completed reports yield observed zero. Intraday reporting can lag actual auction spend; this gate is an observed-spend limit, not a real-time hard cap or a guarantee against spending beyond a seller budget.

The pure `plan_bid_change` uses a closed window of 7–31 days, at least 14 days of attribution maturity, at most 60 days of age, explicit click/spend floors, target ACOS and a 10% deadband. Minimum evidence cannot be configured below 20 clicks or positive spend. Each adjustment respects minimum/maximum base bid and a configured fractional step, rounded without exceeding the bound. Zero sales permits a bounded reduction rather than division by zero.

Standing-policy source now exists in `ads_rules.py`, with trusted reporting orchestration in `ads_workflow.py`. The parent-owned workflow requests completed keyword and current-day campaign reports, normalizes provider rows, reads current keyword bids, and emits durable guarded child jobs. A standing policy selects a verified profile/currency, at most 25 keywords, a 14–31-day window with at least 14 days of reporting lag, meaningful minimum clicks/spend, minimum/maximum base bid, maximum step of 10%, at least 24 hours of cooldown and a maximum observed daily spend. Increases require fresh same-day observed spend below the configured threshold. Profile-local day boundaries must use the provider's verified `timezone` field rather than a country guess or UTC day. Keyword report freshness must be tied to its retained backend request timestamp (maximum 24 hours), never reset merely by downloading again.

Rules/evidence/version, current bids, company pause, connection/profile ownership and cooldown are checked before send. Atomic pending-job reservations prevent another autonomous write while a prior mutation awaits reconciliation. Ambiguous outcomes remain reserved and are never automatically replayed. Only matching read-back settles an applied change. The standing scheduler and its cloud delivery still require actual deployment and live acceptance; no active Ads schedule or live campaign action is established by local source or fixture tests.

## Sources and remaining acceptance

Official primary references checked during implementation/review:

- [Sponsored Products v3 campaign management OpenAPI](https://advertising.amazon.com/API/docs/en-us/sponsored-products/3-0/openapi/prod): resource paths, schemas, media types and indexed per-item responses.
- [Creating Sponsored Products campaigns](https://advertising.amazon.com/API/docs/en-us/guides/sponsored-products/campaigns): campaign hierarchy and configuration.
- [Profiles v2](https://advertising.amazon.com/API/docs/en-us/reference/2/profiles): separate advertiser profiles and account information.
- [Retrieve and use a profile ID](https://advertising.amazon.com/API/docs/en-us/guides/get-started/retrieve-profiles): profile selection for Ads requests.
- [Reporting v3 OpenAPI](https://advertising.amazon.com/API/docs/en-us/offline-report-prod-3p): request/status schemas, distinct response media and completed download metadata.
- [Campaign reports](https://advertising.amazon.com/API/docs/en-us/guides/reporting/v3/report-types/campaign): campaign metrics, currency column and reporting windows.
- [Targeting reports](https://advertising.amazon.com/API/docs/en-us/guides/reporting/v3/report-types/targeting): targeting grouping, manual keyword filter and keyword metrics/currency columns.
- [Reporting v2-to-v3 migration](https://advertising.amazon.com/API/docs/en-us/reference/migration-guides/reporting-v2-v3): public keyword reporting uses filtered spTargeting; legacy spKeywords was closed beta.
- [Official Amazon repository keyword-report answer](https://github.com/amzn/ads-advanced-tools-docs/discussions/108): explicit spTargeting/groupBy targeting/keywordType request example.
- [Profiles v2](https://advertising.amazon.com/API/docs/en-us/reference/2/profiles): lowercase timezone field; [legacy profile schema](https://advertising.amazon.com/API/docs/en-us/reference/1/profiles) describes tz-database timezones for date-based operations.

External blockers: obtain and verify actual Amazon Ads API approval and Ads LWA application configuration; obtain advertiser consent in every intended region; verify merchant/profile/marketplace bindings against real accounts; configure actual storage hosts; acceptance-test vendor media types, service throttles, currency-specific limits, report propagation and mutation read-back using an authorized test advertiser before any live budget. SP-API credentials do not resolve these blockers. No Amazon API writes or live downloads were performed during development.
