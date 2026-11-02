# Administrative operations

`AdminOperations(store)` provides four synchronous backend operations for trusted operators. All require the authenticated `subject`; company-specific operations also require one explicit target `company`. The existing `identities.admin` flag is the established globally privileged operator role, assigned only through trusted provisioning. Seller tool inputs cannot assign this role. An operator can inspect or pause a company other than their own; an ordinary seller cannot use these operations even for their own company.

```python
admin = AdminOperations(store)
admin.list_companies(subject, limit=50, before=None)
admin.summary(subject, company)
admin.pause_company_automation(subject, company)
admin.list_attention_jobs(subject, company, *, limit=50, before=None)
```

The parent application supplies `subject` from verified authentication and exposes the methods as ChatGPT tools. Callers supply only the target company and bounded pagination arguments. The class accepts no credentials, provider destination, SQL fragment, result filter, or replacement job payload. Identity/admin authorization is checked inside each operation's database transaction; company-specific operations also check target-company existence. PostgreSQL row locks protect authorization and pause changes from concurrent updates.

## Company discovery

`list_companies` lets a trusted operator discover target company IDs entirely through ChatGPT. It returns only `companies: [{id, enabled}, ...]` and `next_before`. It never returns identity rows, subjects, contact details, seller identifiers, credentials, or provider payloads. `limit` must be an integer from 1 to 100, default 50. Results follow descending lexical company-ID order using the database's configured collation. Pass `next_before` as the next `before` boundary; the next page contains IDs strictly less than that boundary. The cursor is a lexical boundary and need not still exist. `next_before` is null when no further page exists. Authorization is row-locked in the same transaction as the bounded read.

## Runtime summary

`summary` returns target company ID, automation state, job counts by known status, attention-job count, missing-runtime count, task-outbox counts, regional connection counts by provider/region/active state, enabled/total price, Ads, and listing-content rule counts, and cost-row count. Unknown status labels are counted under `other`. Connection output excludes seller IDs and secrets. The summary does not decrypt credentials or include user subjects, buyer information, job payloads/results, raw error messages, SKUs, prices, costs, report documents, access tokens, or signed URLs. Counts are transactional observations, not provider health checks or proof that deployment is running.

## Pause automation

`pause_company_automation` sets only the target company's `enabled` flag to false. A newly applied pause rotates its `policy_version`, allowing existing worker policy guards to block new autonomous mutations. It does not stop already transmitted writes, cancel remote operations, or block read-only reconciliation of accepted work. Existing explicit-operation behavior remains governed by the worker.

Every successful request is audited, including an already-paused no-op. A no-op leaves the policy version unchanged. The result contains `company`, `automation_enabled: false`, `changed`, and a generated `operation_id`.

The existing audit schema has one company field and no separate actor-company field. Each pause writes two records in the same transaction:

| Record ID | Company field | Subject field | Action |
| --- | --- | --- | --- |
| `<operation_id>:actor` | Operator's company at action time | Authenticated operator | `admin.pause.actor` |
| `<operation_id>:target` | Explicit target company | Authenticated operator | `admin.automation.paused` or `admin.automation.pause_noop` |

These linked rows preserve actor-company and target context without a schema change. If audit insertion fails, the pause rolls back.

## Attention jobs

`list_attention_jobs` includes only the target company's `failed`, `blocked`, and `needs_reconciliation` jobs. `limit` must be an integer from 1 to 100. Rows are ordered by descending creation time and job ID. Use the returned `next_before` as the next call's `before`; it is a job ID cursor, and it must still identify an attention job in that same company. Unknown and foreign-company cursors are rejected uniformly. The page returns `next_before: null` when no further page exists.

Each row includes job ID, known kind/status, creation time, autonomous flag, attempts, phase, current write-started marker, reconciliation indicator, and retry availability. Unknown kinds/phases are labeled `other`/`unknown`. There are no provider payloads, saved saga state, raw errors, deduplication keys, subjects, or lease tokens.

There is deliberately no admin retry method. The worker's `Store.finish` currently resets `runtime.write_started` to false for terminal outcomes. Consequently a failed or blocked job in `execute` phase with `write_started == false` is not durable proof that no mutation was attempted. Every attention row and summary therefore reports `retry_available: false` with reason `durable_no_send_proof_unavailable`. Uncertain mutations are never requeued by this module. A future safe retry workflow needs an immutable send ledger or equivalent durable proof plus transactional ownership/policy/connection validation.

## Verification and boundaries

Fifteen local tests exercise trusted-admin authorization, explicit-company scoping, sanitized output without credential decryption, linked audit context, pause idempotency, transactional rollback on audit failure, worker claim blocking after a pause, bounded stable pagination, foreign cursor isolation, and absence of retries after write-marker erasure, sanitized company discovery/pagination, and company-scoped counts across all three standing-rule families. Migration 8 creates the Ads/listing-content rule tables required by the expanded summary. These tests use SQLite and actual Store behavior. PostgreSQL deployment/locking and actual ChatGPT tool access require separate integration acceptance. No Amazon, cloud, or other external API is called by these methods.
