# Amazon Seller — v0.7 source checkpoint

27 October 2026. Source implementation verified locally; not deployed or production accepted.

Authenticated local HTTP discovery exposes 59 MCP tools. New capabilities include finance transactions/events, sales/traffic and returns analytics from backend-fetched reports, inbound fulfillment and bounded outbound status/tracking, campaign daily-budget policies, operator reconciliation and retention preview/purge, and verified company-to-regional-seller linkage. Existing listings, bulk feeds, prices, keyword bid policies, admin controls and hosted OAuth remain integrated. Schema migrations 1–9 are additive.

Final verification: 500 tests discovered, 472 passed and 28 PostgreSQL tests skipped. The explicit PostgreSQL gate exits 2 without TEST_DATABASE_URL. Skips are not production acceptance. The suite includes six real build_app HTTP tests for the new tools; only provider HTTP and identity verification use fixtures. Source compilation, shell syntax and git whitespace checks pass. A fresh Bandit scan at medium/high severity and confidence thresholds reports no findings. Dependency audit evidence from v0.5 is historical, not a fresh v0.7 audit.

Safety checks include immutable company ownership approval, new-token provider proof before seller activation, one-use bounded OAuth states, streamed response limits and identity encoding, exact finance/fulfillment routes, report provenance and exact decimal aggregation, complete campaign-scope budget checks, lease-fenced writes, pause/revocation, partial acceptance, uncertain-write quarantine and operator-only readback reconciliation. API acceptance is not verified completion. Observed ad spend is not a real-time Amazon hard spend guarantee.

Remaining product work: self-service public identity/company onboarding is implemented behind PUBLIC_SIGNUP_ENABLED=false. Private mode still requires provisioning; public mode creates an isolated non-admin company only after verified OIDC. Amazon ownership approval remains separate. Broader Seller Central parity (including additional shipping/fulfillment mutations and additional Ads surfaces) is incomplete. Public consent additionally requires live positive/negative proof of Amazon token/account correspondence. Retention is bounded operator execution with preview, not a deployed scheduled retention service.

External acceptance remains open: GCP project/runtime identities and secure secret references; Google OIDC and ChatGPT OAuth registration; actual PostgreSQL concurrency; clean image build/start/load; real Cloud Tasks/Scheduler/IAM and backup/restore/log canaries; Amazon regional access and controlled mutations/readback; separate Ads API approval/credentials; deployed MCP discovery and actual ChatGPT installation. No live changes, cloud services, active schedules, public publication or plugin installation were performed.

Read SETUP.md and docs/PRODUCTION_GATES.md for deployment inputs and checks. This archive is source, not an installable connected plugin; scripts/package_plugin.py creates that artifact only after authenticated deployed discovery.


The v0.7 additions include atomic/idempotent first-login bootstrap, invalid signature/nonce rejection, full hosted login-to-MCP signup tests, the company-scoped account_setup_status tool, and a nonmutating deployment preflight. The current preflight is BLOCKED because runtime/cloud/secret-reference configuration is unavailable. This is an offline diagnostic, not a live permission or connectivity test.

## Research layer addendum — 29 October 2026 (v0.8, local verification only)

Five read-only, Amazon-only research tools were added and wired once from
build_app: research_product_opportunity, analyze_competitor,
compare_competitor_asins, calculate_product_profitability,
score_product_launch_opportunity. Tool inventory is now 110 names
(docs/IMPLEMENTED_TOOLS.json, version 0.8.0); live build_app discovery matches
the registry exactly (tests/test_research_integration.py). See
docs/RESEARCH_LAYER.md for tools, safety rules and limits.

Final verification on this tree: 634 tests passed, 28 PostgreSQL tests skipped
(569 pre-existing + 65 new research tests), 466 subtests passed, 0 failed.
python -m compileall on seller_backend clean. Bandit at medium/high severity
and confidence reports no findings (7 Low-severity findings, all in
pre-existing files, none in the research modules). PostgreSQL acceptance,
live Amazon, OAuth, deployed MCP discovery and ChatGPT installation remain
unverified; deployment inputs (GCP project/credentials, MCP_URL, OAuth
verification, Ads API approval) remain open. No live changes were performed.
