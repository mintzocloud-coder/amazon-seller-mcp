# Bulk feeds implementation and integration review

25 October 2026. Fixture-verified; no live Amazon operation, credentials, cloud deployment or plugin installation performed.

## Files and interfaces

- `seller_backend/bulk_ops.py`: typed `BulkFeeds`, frozen checkpoint dataclasses, strict message/envelope validation, result classification, isolated bounded S3 upload/download transport, exact `operation_descriptor` gateway route metadata.
- `tests/test_bulk_ops.py`: 17 adapter/storage fixtures. The first run failed because the module did not exist. One later participation fixture used a cross-marketplace selector and was corrected by root to reach its intended guard.
- `seller_backend/feed_workflow.py`: root's PATCH-only saga integration extended with conservative URL/document timestamps, safe pre-submit renewal, explicit nonreplayable submit intent, definite rejection handling, bounded retained report evidence/actions and SKU reconstruction from immutable payload.
- `tests/test_feed_recovery.py`: six workflow fixtures. New issue-retention, expiry and intent tests failed against the prior integration before the fixes.
- `docs/BULK_FEEDS.md`: actual flow, boundaries, stage contracts, official source links and remaining acceptance work.

No new dependency was needed. Uses existing Python 3.12 standard library, httpx, Store and Gateway contracts. Shared app, gateway, store, worker, quota and migration wiring are root-owned; this report does not claim those files as this agent's changes.

## Exact integration contracts

`Gateway.request(subject, 'seller', region, method, path, body=..., params=..., before_send=...)` owns credentials, fixed regional API destinations, classification and quotas. `Gateway.ensure_market` owns regional participation. `gateway.store.identity/connections` provide authoritative company and seller identity.

Supported feed paths are POST documents, POST feeds, GET feeds/{feedId}, GET documents/{feedDocumentId}, all under `/feeds/2021-06-30`. The descriptor supplies operation/rate/burst/read_only, returning `None` outside the exact allowlist. `getFeedDocument` sets `enableContentEncodingUrlHeader=false`; storage downloads raw bytes and explicitly handles metadata-declared gzip.

`BulkFeeds` requires `eligibility=async(subject,region,market,messages)->True` and `validate_item=sync(message,market)->True`. The integrated worker supplies provider PATCH preview with a 15-minute fingerprint cache. It does not download product-definition schemas. Missing callbacks block mutations. The synchronous before-send callback must retain actor/lease/policy guarding and mark the actual feed submission write boundary.

Root Store APIs `saga(job)` and fenced `checkpoint(job,state)` persist encrypted state. State fields added by this follow-up: `document_created_at`, `document_expires_at`, `upload_url_expires_at`, `submission_state`, `submit_intent_at`, bounded `outcomes`, `report_summary`, `feed_issues`, `report_evidence_truncated`. `submission_state` values are `not_submitted`, `submitting`, `uncertain`, `accepted`. Accepted checkpoint includes `feed_id`. Known rejection can clear the current intent; uncertainty cannot.

The operation-state default vault budget is 16 KB. Report evidence budget is 8 KB measured using escaped JSON, leaving room for document/verification metadata; Unicode SKUs are not duplicated in state. Issue text is compact and visibly marked truncated. A raw result archive is intentionally absent.

## Review findings and disposition

1. The earlier integration dropped issues, actions and aggregate counts when retaining per-SKU states. Fixed here with bounded evidence; tests cover correction reasons and Unicode limits.
2. URL/document expiry had no checkpoint timestamps and could permanently fail safe resumable pre-submit work. Fixed here. Renewal is prohibited for unresolved submit intent or known feed ID. Missing old timestamps fail toward renewal only before submission.
3. A successful submission checkpoint followed by a crash before `Worker.finish` previously stranded a known feed in manual reconciliation. Reported to root; root now recognizes `submission_state=accepted` plus a feed ID in expired-lease recovery and resumes read-only polling. Root's three crash tests pass.
4. Create-document response before checkpoint can orphan an unused document after a crash. Still possible and safe for listing effects; no exactly-once claim is made.
5. Current rate-table language is account-scoped while the May 2025 announcement is region-scoped. The extra integration window is region/seller keyed at review time; root was advised to choose the conservative account-only scope before rollout.

No company-crossing or blind feed-replay path was found in the reviewed execution path. This is a bounded code/fixture review, not live service acceptance or a comprehensive security audit.

## Verification

Working directory: `/workspace/scratch/2e9732fceb1b/amazon-seller`.

```
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest tests.test_bulk_ops tests.test_feed_recovery -v
```

23 tests passed. Covers full staged submit/result flow, no credential forwarding, unsafe URLs, redirects, payload/gzip limits, invalid envelope/identity/mapping, immutable payloads, partial/global/fatal/inconsistent reports, expiry renewal, intent uncertainty, known rejection, known feed nonreplay and evidence budgets.

```
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_full_stack.py -v
```

Three root integration fixtures passed, including the actual Gateway/Worker upload → submit → gzip report → per-SKU attribute read-back path and two hosted authentication/MCP routes.

Root's `tests.test_crash_recovery` ran three passing fixtures. A combined module-style invocation of full-stack and crash tests initially could not import the full-stack helper `test_oauth_server`; the documented discovery command resolved its test import path. No production acceptance is inferred from these local SQLite/mock-HTTP results.

## Sources and blockers

Official primary references and current verified API rates are linked in `docs/BULK_FEEDS.md`. Important checks included the Amazon v2 feed schema (message IDs 1–2147483647, 25,000-message ceiling, operation envelopes), official v2 report identity/count semantics, single-market feed submission, Feeds API v2021-06-30 paths and current usage plans. Historical one-feed-per-five-minute figures were not copied.

External blockers: live authorized app/seller access, Product Listing role, actual regional marketplace participation, observed preview/report/S3 behavior, production PostgreSQL fencing/window acceptance, deployed IAM/Cloud Tasks/outbox recovery, real propagation timing and ChatGPT end-to-end connection. The complete worker remains PATCH-only, intentionally smaller than the adapter's envelope vocabulary. Unknown submission outcomes require operator investigation; neither a feed ID nor an invalid-message manifest is proof that all listing operations succeeded.

Parent integration update: the extra rolling-window key now uses company ID across all regional connections, a conservative local ceiling against the current per-account limit.
