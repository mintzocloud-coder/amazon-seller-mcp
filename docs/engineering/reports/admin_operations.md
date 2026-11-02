# Administrative operations implementation report

25 October 2026. Implemented the minimal trusted-operator control surface with no automatic job retries.

## Files and interfaces

Assigned files created:

- `seller_backend/admin_ops.py`
- `tests/test_admin_ops.py`
- `docs/ADMIN_OPERATIONS.md`
- This report.

No shared Store/app/worker files, dependencies, migrations, or external services were changed. Parent owns ChatGPT tool wiring.

Public synchronous class API:

```python
AdminOperations(store)
list_companies(subject, *, limit=50, before=None)
summary(subject, company)
pause_company_automation(subject, company)
list_attention_jobs(subject, company, *, limit=50, before=None)
```

The authenticated subject must be supplied by the application. Every company-specific operation requires an explicit target company; every operation rechecks the trusted `identities.admin` flag within its transaction. This follows existing `Service.admin_status` global operational-admin semantics, confirmed by parent; it does not introduce seller self-assigned or implicit company admin authorization.

Summary returns only target-company runtime aggregates and regional connection counts, without credentials, seller identifiers, raw payloads/results, subjects, buyer data, or costs/SKUs. Attention-job output is company-scoped, contains fixed sanitized fields, and uses bounded `limit` plus stable `(created,id)` keyset pagination. `before` is the previous response's `next_before` job ID; foreign and unavailable cursors fail identically.

Pause uses a transaction and PostgreSQL row-lock intent to update the target company and rotate policy version only when the state changes. It inserts linked `<operation_id>:actor` and `<operation_id>:target` audit records so the existing schema retains both actor-company and target context. Audit failure rolls back the state change. No-op requests are still audited without repeatedly rotating policy. The method does not cancel already transmitted mutations or interfere with accepted-write reconciliation.

## Why no retry method exists

Inspected `Store.finish`, `Store.claim`, `Store.recover_expired`, and `Worker.run`. `Store.finish` resets the persisted `write_started` marker to false for terminal outcomes. Some failed/blocked jobs can therefore have `write_started == false` and `phase == execute` after a mutation was attempted. Existing history is not a universal immutable send ledger, and absence of a recorded event cannot prove absence of an outbound mutation. Parent agreed to omit retry rather than infer safety from these fields.

`retry_available` is always false with fixed reason `durable_no_send_proof_unavailable`. The class has no `retry_job` method, never enqueues jobs, never writes task outbox rows, and never changes uncertain jobs back to queued. Implementing safe retries later requires a durable never-sent/definite-rejection proof model and appropriate transactional checks, owned by a separate worker/storage change.

## Verification

Tests were written and run first; initial failure was missing `seller_backend.admin_ops`. After implementation:

```bash
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_admin_ops.py -v
```

Result: **15 tests passed**. Tests use actual Store/SQLAlchemy/SQLite and verify:

- Nonadmins/unprovisioned identities cannot use any operation.
- Explicit target company is validated; summary and job reads stay within the chosen company.
- Summary does not decrypt credentials or leak fixture credentials/seller IDs/buyer data/payloads/results.
- Pause affects only its target, links immutable actor/target audit context, and is state-idempotent while auditing every request.
- An audit insertion collision rolls back the pause.
- Existing worker claim behavior blocks a previously queued autonomous job after pause.
- Attention status filtering, strict limits, equal-timestamp pagination, foreign cursor rejection, and sanitized unknown labels work.
- Cleared `write_started` on an uncertain terminal job never enables retries or creates new outbox records.

## Remaining acceptance

Parent must expose the four methods through authenticated ChatGPT tool wiring and run full integration tests. PostgreSQL production transaction/locking behavior and actual ChatGPT access were not tested by this isolated suite. Administrative action history uses the existing audit schema; consuming the two linked rows for a richer audit UI is a separate concern. No live provider operations or cloud changes occurred.


## Company discovery and standing-rule count extension

Added `list_companies(subject, *, limit=50, before=None)` so an operator can discover company IDs without an external dashboard. It uses the same transactional, row-locked trusted-admin authorization. Output is restricted to `{id, enabled}` rows and `next_before`; no identities/contact fields are queried for listing output. Pagination is descending lexical ID using the database collation, with strict 1–100 row limits and a validated lexical `before` boundary. Two dedicated tests cover authorization, bounds, cursor validation, stable pagination, and absence of fixture credentials/subjects/provider IDs.

Expanded summary with company-scoped `ads_rule_counts` and `listing_content_rule_counts`, each containing only `{total, enabled}`. Existing `price_rule_counts` remains. Added `ads_rule` to known attention-job kinds. A third test inserts rule rows for different companies and verifies count isolation, enabled counts, known Ads kind, and absence of stored bodies/evidence/report state. These counts depend on the already integrated migration 8 tables exported by `ads_rules` and `listing_rules`; no migrations were edited.

New extension tests were run red first (missing list method/count keys), then all 15 admin tests passed using the command above. Parent owns the new `admin_companies` tool wiring.
