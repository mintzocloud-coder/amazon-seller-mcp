# Ads management implementation and review report

25 October 2026. Source implemented and fixture-tested; no real Amazon API writes, credential use, account approval or live read-back verification.

## Owned deliverables

- `seller_backend/ads_ops.py`: independently gated/profile-scoped Sponsored Products reads, paused campaign creation, campaign budget/status and ad group/keyword/target bid/status updates, per-item outcomes and read-back, reporting request/status/download contract, bounded report decoder and pure deterministic bid planner.
- `tests/test_ads_ops.py`: 19 unit tests covering company/region/consent/profile isolation, schema and monetary caps, vendor transport contracts, mixed/ambiguous mutations, verification, reporting dates/status, signed URL boundaries, unsafe host configuration, compressed/expanded limits, numeric overflow and mature-metric optimization.
- `docs/ADS_API_COVERAGE.md`: exact endpoint/media coverage, current app/worker integration, local throttles, limits, safe downloads, missing Ads automation runtime, official sources and live acceptance blockers.
- This report.

Parent owns and integrated `app.py`, `gateway.py`, `store.py`, `worker.py`, migrations and transport. I did not edit those shared files. Shared wiring now provides provider-derived company profile binding, durable Ads create/update/report jobs, lease/idempotency guards, pre-write snapshots and read-back, and bounded report download paging. `tests/test_ads_worker_integration.py` is parent-owned and verifies a scoped budget update is sent once and subsequently succeeds only after read-back.

## Public Python contracts

`AdsOps(store, gateway, config, *, allowed_profiles=None, limits=None, download_hosts=())` accepts only a backend-owned ownership callback. Callback: `allowed_profiles(subject, region)` returns a mapping keyed by numeric profile ID; values contain trusted `company`, `region`, `currency`. Missing/unverified mappings deny scoped access. Config requires `ads_enabled`, `ads_id` and `ads_secret`; an active separate Ads connection is also required. Currency metadata and authenticated company/region are checked again at the immediate dispatch callback.

Adapter methods:

- `profiles(subject, region)` returns only already verified mapped company profiles.
- `list_campaigns`, `list_ad_groups`, `list_keywords`, `list_targets` take `(subject, region, profile_id)` with resource-specific ID filter, `max_results` and `next_token` keyword arguments.
- `create_campaign(subject, region, profile_id, *, name, daily_budget, targeting_type, start_date, before_send=None)` creates exactly one PAUSED campaign with MANUAL bidding strategy.
- `update_campaigns`, `update_ad_groups`, `update_keywords`, `update_targets` take `(subject, region, profile_id, changes, before_send=None)`.
- `verify_updates(subject, region, profile_id, entity, changes)` performs reads only; expected mutable fields must match before an item becomes succeeded.
- `create_report(subject, region, profile_id, start_date, end_date, *, report_kind='campaigns', today=None, before_send=None)` returns requested/report ID, not readiness.
- `report_status(subject, region, profile_id, report_id)` omits signed locations; `report_download_contract(...)` returns a private URL-bearing contract after exact destination and expiry checks.
- `decode_report(compressed, *, max_compressed_bytes=10000000, max_uncompressed_bytes=50000000, max_rows=100000)` rejects invalid/overexpanded/nonfinite row arrays.
- `plan_bid_change(current_bid, metrics, policy, *, today=None)` is pure and makes no API requests.

Gateway transport kwargs are `body`, `profile`, `media_type`, `accept_type` and the synchronous `before_send` callback. Gateway/transport alone owns destinations, credentials and read-only classification. Sponsored Products use identical request/response media per entity; reporting needs separate request and response media. See coverage table for exact values.

## Review findings and fixes

1. Found report request media incorrectly reused as Accept. Verified official Reporting v3 OpenAPI distinguishes `createasyncreportrequest.v3+json`, `createasyncreportresponse.v3+json` and `getasyncreportresponse.v3+json`. Parent added independent `accept_type` transport support; I added adapter forwarding and regression assertions for exact response types.
2. Reproduced a report numeric overflow (`[{"cost":1e999}]`) decoding to infinity despite NaN-literal checks. Added positive and nested negative overflow regression cases, watched them fail, then added finite `parse_float` validation.
3. Tightened exact download configuration from a broad AWS suffix to bounded S3/CloudFront storage hostname patterns, rejecting non-storage AWS services, arbitrary DNS and numeric aliases. Tightened signed URL validation to reject control/whitespace/backslash characters, explicit ports and nonexact netloc. Regressions failed before the fix and pass afterward. Parent independently added a total streaming deadline and sanitized timeout/transport errors in Gateway.

No additional concrete cross-company grant, ambiguous-write replay or false read-back success defect was found in the reviewed Ads wiring. This is a limited code review and fixture result, not live provider acceptance.

## Validation

Initial test-first run failed because the new module did not yet exist. Initial implementation passed 18 isolated tests. Later security/reporting regressions reproduced missing behavior before fixes.

Final Ads command:

```sh
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p 'test_ads*.py' -v
```

Result: 20 tests passed (19 adapter tests plus 1 parent worker integration test).

Full project command:

```sh
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -v
```

Result after these changes: 206 tests run, OK, 21 skipped in 4.853 seconds. PostgreSQL tests require their separately documented acceptance environment; skipped tests are not production concurrency evidence. One Starlette/httpx deprecation warning and normal asyncio slow-task diagnostics were observed. No failing tests remained in this run. Other agents may subsequently add tests.

No added runtime dependencies or requirement changes from this module; standard library plus existing gateway/httpx/SQLAlchemy boundaries suffice.

## Quotas, limitations and blockers

Parent gateway currently uses persisted local 1 request/second, burst 1 account/application Ads buckets and handles provider throttling. These are conservative local defaults, not verified Amazon entitlements. Exact live quotas, role permissions, profile-specific/currency-specific minima and propagation need authorized acceptance.

Default adapter ceilings are 1,000 daily budget and 10 base bid in profile currency; maximum batch/page 100; operator-injected limits can narrow them. App wiring currently uses defaults and has no company-specific Ads limits editor. Two-decimal precision does not establish support for all market-specific monetary rules, and existing placements/dynamic bid multipliers are not bounded by a base-bid update.

At the initial checkpoint, automatic bid execution and keyword reports were absent. The next-wave addendum below records subsequently implemented keyword evidence and parent-owned standing runtime source. Global Sponsored Products, Sponsored Brands/Display, new unified reporting, ad-group/keyword/target creation and entity archival/deletion remain outside coverage. No live runtime or deployment was activated.

Actual external blockers remain: Amazon Ads API application approval; separate Ads LWA credentials and advertiser consent; verified real merchant/profile/marketplace bindings in every region; configured exact download storage hosts; permitted test advertiser and live request/read-back/report/limit validation. No cloud deployment or Ads approval was supplied or performed. SP-API grants do not resolve any Ads approval or consent blocker.

## Official primary sources

Checked current indexed official pages during implementation/review:

- https://advertising.amazon.com/API/docs/en-us/sponsored-products/3-0/openapi/prod
- https://advertising.amazon.com/API/docs/en-us/guides/sponsored-products/campaigns
- https://advertising.amazon.com/API/docs/en-us/reference/2/profiles
- https://advertising.amazon.com/API/docs/en-us/guides/get-started/retrieve-profiles
- https://advertising.amazon.com/API/docs/en-us/offline-report-prod-3p
- https://advertising.amazon.com/API/docs/en-us/guides/reporting/v3/report-types/campaign

These support the implemented API families, media/schema conventions and reporting configuration. No claim of a published numeric Ads quota is derived from these sources. The user-visible capability statement must continue to distinguish implemented source from the approval/live acceptance and missing automation runtime above.


## Next-wave keyword evidence implementation

Implemented after the initial checkpoint, without shared-file edits:

- `create_report(..., *, report_kind='campaigns', today=None, before_send=None)` preserves the campaign default and adds `keywords`. Verified public API shape: `spTargeting`, groupBy `["targeting"]`, manual keywordType filter BROAD/PHRASE/EXACT, DAILY/GZIP_JSON. The wire columns are keywordId, campaignId, adGroupId, date, cost, sales14d, purchases14d, clicks, impressions, campaignBudgetCurrencyCode and matchType. Campaign reports now request campaignBudgetCurrencyCode as well.
- Unsupported literal `spKeywords` fails closed. The current official migration guide describes that name as closed beta and recommends filtered `spTargeting`. No undocumented variant was invented.
- `normalize_keyword_report(rows, *, keyword_ids, currency, start_date, end_date)` validates bounded complete raw rows, exact requested window/currency, manual match types, finite nonnegative metrics and stable parent identity; rejects duplicate keyword/day rows; validates all profile-wide rows before selecting the configured subset; aggregates Decimal cost/sales and integer clicks; emits zero-evidence rows for missing selected IDs. Exact normalized shape: `{keyword_id, currency, start_date, end_date, clicks, cost, sales14d}` with money strings.
- `normalize_campaign_spend(rows, *, currency, day, fetched_at)` validates exact campaign day/currency, rejects duplicate campaign/day rows, sums distinct campaigns with Decimal and returns `{cost, currency, day, fetched_at}`. Empty completed reports mean observed zero, not real-time proof of no spend. Freshness/profile/report provenance is a trusted worker responsibility rather than model input.
- Defensive helper bounds: 100,000 raw rows; at most 100 selected IDs (standing rules narrow to 25); each count/aggregate clicks at most 1 billion; finite nonnegative monetary rows/totals at most 1 quadrillion and 12 fractional places.

New report/evidence regressions were written and observed failing before implementation. Final owned adapter suite: 23 tests pass. Latest full-suite run at this addendum: 268 tests, 23 skipped, one unrelated in-progress import error `test_listing_rules` because `seller_backend.listing_rules` did not yet exist. A preceding concurrent run also had four Ads integration failures while the parent workflow still passed raw rows directly into AdsRules; those four passed after the parent integrated normalization. Parent has been notified of every failed run; the project is undergoing parallel implementation and should be rerun at its final stable checkpoint.

Parent-owned `ads_rules.py` and `ads_workflow.py` now provide standing policy persistence, report orchestration, durable guarded child jobs, observed-spend gating, pending reconciliation reservations and cooldown after verified application. This agent did not modify them. Required integration contract: obtain fresh COMPLETED reports from the verified profile, retain request timestamp and exact request dates/variant, reject keyword evidence older than 24 hours, use profile-local dates, obtain same-day spend no older than one hour before any bid increase, recheck policy/version/current bid/ownership/pause at send, and preserve uncertainty reservations. The parent-owned workflow now contains provider-timezone and retained-request-age checks; final integration acceptance remains parent-owned. Intraday analytics are delayed observations, so max_daily_spend is not a hard auction-spend cap.

Official primary verification for this wave:

- https://advertising.amazon.com/API/docs/en-us/guides/reporting/v3/report-types/targeting — public report type/grouping/manual keyword filters and requested columns.
- https://advertising.amazon.com/API/docs/en-us/reference/migration-guides/reporting-v2-v3 — legacy spKeywords closed-beta distinction and recommendation to use spTargeting.
- https://github.com/amzn/ads-advanced-tools-docs/discussions/108 — official repository answer with explicit filtered targeting report request.
- https://advertising.amazon.com/API/docs/en-us/guides/reporting/v3/report-types/campaign — campaignBudgetCurrencyCode valid for campaign grouping.
- https://advertising.amazon.com/API/docs/en-us/reference/2/profiles — lowercase timezone in provider profile response; timezone validity is established with ZoneInfo, not an inferred country mapping.
- https://advertising.amazon.com/API/docs/en-us/reference/1/profiles — legacy schema explicitly describes tz-database timezones for date-based operations.

External Ads approval, separate credentials/consent, real profile/marketplace verification, storage-host configuration, deployed scheduling and live report/limit/read-back acceptance remain necessary. No new dependency was introduced.

Latest Ads-family verification after the new helpers: `python3 -m unittest discover -s tests -p 'test_ads*.py' -v` with the documented PYTHONPATH ran 45 tests successfully, covering adapter, standing rules, automation integration, media transport and budget worker read-back.
