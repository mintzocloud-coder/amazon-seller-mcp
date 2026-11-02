# Bounded retention maintenance

Retention maintenance reduces stored job evidence without deleting job identities
or allowing an old idempotency key to execute another mutation. It performs local
database operations only; it does not call Amazon, decrypt operation state, change
currency handling, or make provider or legal retention guarantees.

`RetentionPolicy` defaults to 90 days for terminal job evidence and a one-day grace
period after OAuth expiry. These are application defaults for an operator to
review against their own requirements, not a compliance policy. Each configured
window must be finite and at least one day.

## Preview and explicit purge

```python
from seller_backend.retention import RetentionPolicy, purge_batch

policy = RetentionPolicy(job_seconds=90 * 86400, oauth_seconds=86400)
preview = purge_batch(store, policy=policy, company="company-id", limit=100,
                      operator_subject="provisioned-operator-subject")
print(preview.to_dict())

# Explicit maintenance operation, after reviewing the preview:
result = purge_batch(store, policy=policy, company="company-id",
                     dry_run=False, limit=100,
                     operator_subject="provisioned-operator-subject")
```

The default is `dry_run=True`. Preview and purge return only counters and the
`dry_run` flag. A preview does not scrub or delete evidence. When
`operator_subject` is supplied, authorization and company validation occur in the
same transaction and a maintenance audit entry is recorded, including previews.
Purges require `operator_subject`; it must resolve to a provisioned global admin.
Unauthenticated internal Python calls can only preview. The authenticated MCP
`admin_retention(company, dry_run=True, limit=100)` wrapper obtains the subject
from the current session, requires an explicit company, and uses the fixed default
retention policy. It cannot lower the windows or run global OAuth maintenance.
Both preview and explicitly requested purge pass the transaction-local operator
check and produce an audit entry. The module does not start background cleanup
or execute maintenance on import.

`company` scopes job maintenance and disables global OAuth cleanup. Omitting it
is a global operator operation. An authorized global operation is audited under
the operator's own company with an action ending in `_global`. OAuth maintenance requires no OIDC client
secret or provider configuration. All examples are illustrative; tests use
throwaway databases and do not purge user data.

## Eligibility and preservation

Only `succeeded`, `failed`, or `blocked` jobs older than the configured window
qualify. Recent job events, recent or live leases, missing runtime, a marked write,
or a reconciliation phase exclude a job. `queued`, `running`, `submitted`,
`needs_reconciliation`, and unknown statuses are excluded regardless of age.

Pending listing references are checked by job ID and dedup key. Pending Ads rule
references are checked by job ID. Evidence linked through a job payload to an
enabled listing or Ads rule is preserved. Budget rule planner and child jobs are
conservatively preserved in full. Rule rows, report evidence, and rule reservations
are never deleted or scrubbed by this module.

For eligible jobs, the payload and result become `{"retention":"redacted"}`.
Job ID, company, dedup key, kind, status, policy metadata, creation time, and runtime
actor remain. A tombstone retains the scrub time and the original payload's SHA-256
digest. Events, outbox rows, and encrypted operation state are removed in bounded
batches. Runtime rows remain to preserve the actor. Reusing the original request
and dedup key after scrubbing raises the existing idempotency conflict rather than
executing a new mutation. Callers should use the original job ID for status;
request replay no longer returns an equivalent response after evidence expires.

OAuth flows are eligible only after expiry plus the configured grace period.
Tokens are deleted only for families whose own expiry plus grace period has
passed. Expired individual tokens and used refresh tokens in a still-live family
remain replay evidence, even when that family has been revoked. A family row is
removed only when all its tokens have been removed. Client registrations remain.

Company, identity, connection, cost, and audit rows are untouched. In particular,
this module does not resolve or delete outstanding audits or reconciliation work.

## Bounds and concurrency

`limit` must be an integer from 1 to 1000. Each returned counter is independently
bounded by that limit: jobs, events, outbox, operation states, OAuth flows, OAuth
tokens, and OAuth families. The total row changes can therefore exceed `limit`.
A job with many events may require multiple batches after its initial scrub.

PostgreSQL locks terminal jobs, then runtime, then referenced rules, and uses a
status/payload/lease/runtime-generation comparison before the initial scrub. OAuth
cleanup locks family rows before deleting tokens, matching the exchange path.
Locked job/family rows are skipped. SQLite uses a write reservation before reading
candidates. Each call is one transaction; failures roll it back.

Eligibility inspection is also bounded. Protected old jobs can occupy the candidate
window, and locked or protected candidates can produce zero proposed changes even
when other work exists. A zero counter is not proof that the database has no
retention work. This conservative behavior favors evidence preservation.

## Schema and verification

Application migrations must create `retention_metadata`, which owns
`retention_tombstones`; the function does not migrate databases itself.

Focused tests cover dry-run behavior, bounded repeated batches, dedup and actor
preservation, active/reconciliation/write-started exclusions, recent evidence and
leases, pending and enabled rule references, budget evidence preservation, tenant
scope, OAuth family replay retention, concurrent SQLite operators, and argument
validation. PostgreSQL locking behavior requires the separate production database
acceptance environment; SQLite concurrency tests do not establish PostgreSQL
acceptance.
