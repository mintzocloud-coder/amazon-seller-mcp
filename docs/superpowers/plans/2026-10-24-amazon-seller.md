# Amazon Seller Implementation Plan

> For agentic workers: continue with superpowers:executing-plans; use a reviewer for completed changes.

**Goal:** One-company, multiple-marketplace Amazon Seller plugin operated through ChatGPT, free initially, with private owner testing before public onboarding.

**Architecture:** Authenticated remote MCP on Cloud Run, PostgreSQL data, Amazon-specific seller and Ads consent, durable background dispatch through Cloud Tasks and Scheduler. Interactive analysis uses ChatGPT; unattended optimization uses bounded fixed rules.

**Tech Stack:** Python 3.12, official MCP SDK, Starlette, SQLAlchemy, PostgreSQL/psycopg, httpx, PyJWT/cryptography, Cloud Run.

**Spec:** README.md records user decisions and intended full product. SETUP.md is the authoritative implemented/pending boundary.

## Global constraints

- One company per verified subject; regional identities never freely substituted by tool callers.
- Seller and Ads authorization are separate. Private seller app does not enable other sellers.
- Direct explicit changes need no extra product confirmation; host requirements still apply.
- Autonomous mode is default ON but missing cost/limits block applicable changes.
- Never package tokens or invent a working MCP URL. Installation follows verified deployed discovery.
- Do not claim live operations from test fixtures or endpoint research notes.

## Completed in v0.2

- [x] Pure offline price/bid bounded decisions: automation.py, tests/test_automation.py.
- [x] Tenant/provisioned identity, encrypted tokens, one-use OAuth state, durable idempotent jobs/leases/pause policy: seller_backend/store.py, tests/test_backend.py.
- [x] CSV cost validation/import: seller_backend/service.py, tests/test_backend.py.
- [x] Initial seller/Ads HTTP adapter and LWA exchanges: seller_backend/amazon.py, fixture contract tests.
- [x] Authenticated SDK MCP server, 14 tools, callbacks and JWKS verifier: seller_backend/app.py, tests/test_server.py and tests/test_auth.py.
- [x] Persistent hierarchical token buckets: seller_backend/quota.py, tests/test_quota.py.
- [x] Container, Cloud Run script, plugin metadata, authenticated discovery-before-packaging script.
- [x] Independent review and fixes verified by regression tests and full suite.

## Remaining execution tasks

Each task starts with its named failing integration test, then minimal implementation, full regression suite and recorded evidence. These are not all blocked on credentials; continue independent coding before live setup.

1. Versioned migrations, constraints and PostgreSQL concurrency. Files: seller_backend/migrations/, tests/test_postgres_concurrency.py. Preserve current schema; verify concurrent idempotency, quota and job leases against an actual PostgreSQL instance. Current SQLite tests do not prove row locks.
2. Managed authorization server integration and seller onboarding. Files: seller_backend/onboarding.py, tests/test_onboarding.py. Server validates issuer/audience/scope before membership provisioning. Public flow must verify eligibility and explicit same-company regional linkage; cannot rely on prompt or arbitrary company argument. Tests: rejected cross-company link, revoked identity, PKCE/resource audience and redirect mismatch. Live issuer/client configuration supplied later.
3. Durable worker and outbox. Files: seller_backend/worker.py, seller_backend/dispatch.py, tests/test_worker.py. Consume Store.claim() jobs with scoped handlers; complete only using lease token. Add transactional outbox, due time, bounded retries, uncertain-write reconciliation. Tests: duplicate task delivery, pause/disconnect after enqueue, timeout after remote acceptance, policy change, expired lease. Actual Cloud Tasks invocation identity verified before execution.
4. Automation policy persistence and execution. Files: seller_backend/policies.py, tests/test_policy_worker.py. Store per-marketplace/SKU versioned price/margin/budget/bid rules and cooldown/data maturity. Re-read authorization, policy and current remote snapshot before each write; use automation.decide() only as a bounded decision step. Test missing costs, fee/tax basis, stale reports, cumulative step changes, manual edits, currency precision, concurrent budget use and rollback evidence. Never translate an ON switch into arbitrary writes.
5. Seller operation batches. Files: seller_backend/adapters/ and matching contract tests. Add verified current orders, report create/download with restricted-data handling, listing validation and patches, bulk feeds with per-item reconciliation, pricing/fees, returns/fulfillment and finance reads. Match operations by API/version/path, role, region and eligibility; research files contain unverified/deprecated entries. Acceptance includes actual returned Amazon status and remote read-back, not HTTP submission alone.
6. Ads approval/profile mapping then campaigns, bids and reports. Files: seller_backend/ads.py, tests/test_ads.py. Verify selected profile belongs to consent and marketplace. Enforce explicit budget cap and mature attribution data before autonomous changes. Negative tests cover wrong profile, unavailable Ads approval, expired token and currency mismatch. Live approval supplied later.
7. XLSX input and file-handling route. Files: seller_backend/imports.py, tests/test_imports.py. No arbitrary URL fetch or formula execution; bounded file size/rows and atomic validation. Reuse cost row semantics; handle duplicate SKU/marketplace and currency correctly.
8. Deployment and recovery. Files: deploy/ and operational tests. Provision reviewed Cloud Run/Cloud SQL/Tasks/Scheduler/secret permissions, key rotation, platform-log callback-query redaction, retention and restore. Validate failure/restart recovery and stable OAuth redirects. Project details supplied later.
9. Verified ChatGPT plugin. Run scripts/package_plugin.py only with real endpoint and registered OAuth client after remote tool discovery succeeds. Inspect archive metadata and credential absence, save with Plugin Creator, verify installed tools and owner read flows. Public publishing is a separate requested stage.

## Review focus

Wrong company or marketplace, signing-key revocation, callback replay, quota shared across replicas, and ambiguous write outcomes require explicit regression tests in their owning tasks. Never treat an accepted feed or queued job as a completed listing change.

## v0.3 execution checkpoint — 25 October 2026

- [x] Versioned additive schema and legacy-job upgrade test (versions 1–4). Production PostgreSQL concurrency remains unverified.
- [x] Durable worker, transactional outbox, typed retry/uncertain-write handling, lease recovery and private service-account-authenticated task endpoints. Actual GCP delivery remains unverified.
- [x] Saved fixed-rule price policies, explicit cost/fee/margin floor, scheduler planning, child patch execution, pre-send policy/cost checks and read-back verification.
- [x] Explicit top-level add/replace listing updates and report requests added to MCP. Merge/delete, bulk feeds and full remaining APIs stay pending.
- [x] Bounded formula-free XLSX-to-cost import; actual ChatGPT file-attachment handling remains unverified.
- [x] Independent review fixes covered by regression tests: pause-safe reconciliation, actual send-boundary authorization, and rejecting unsupported mutation semantics.
- [x] 79 local tests pass; Python compilation, shell syntax and plugin manifest identity checks complete.
- [ ] Configured MCP OAuth authorization server/public onboarding, live database/IAM acceptance, Ads campaigns, cloud deployment and verified ChatGPT installation.

No actual seller account operations or cloud schedules were enabled. v0.3 is the next source checkpoint; follow STATUS.md and SETUP.md for exact boundaries.
