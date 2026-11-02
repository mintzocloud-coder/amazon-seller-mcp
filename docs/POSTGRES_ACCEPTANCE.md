# PostgreSQL acceptance

PostgreSQL acceptance has **not run successfully in this workspace**. The local
fixture/SQLite suite and discovery of skipped PostgreSQL tests are separate
evidence. Neither proves PostgreSQL row locks, advisory locks, or transaction
behavior. The CI workflow is prepared but has not been dispatched here.

## Run against a disposable database

Use PostgreSQL 16 and Python 3.12 with `requirements.txt` installed. Provide an
explicit `TEST_DATABASE_URL` using the `postgresql+psycopg` dialect. Never use the
production `DATABASE_URL`; the runner deliberately does not read that variable.
The database role needs `CREATE` on a dedicated, disposable test database.

For example, an operator with Docker available can create an isolated local
service (all values below are disposable test values):

```sh
docker run --rm --name seller-postgres-acceptance \
  -e POSTGRES_USER=seller_test \
  -e POSTGRES_PASSWORD=ephemeral-test-only \
  -e POSTGRES_DB=seller_test \
  -p 127.0.0.1:55432:5432 -d postgres:16
docker exec seller-postgres-acceptance pg_isready -U seller_test -d seller_test
export TEST_DATABASE_URL='postgresql+psycopg://seller_test:ephemeral-test-only@127.0.0.1:55432/seller_test'
python scripts/verify_postgres.py
docker stop seller-postgres-acceptance
```

Wait for `pg_isready` to report ready before running the tests. Stop the test
container even if the runner fails. No Amazon, Google Cloud, or OAuth server
credential is required. Do not paste a real database URL into a report or chat.

Every test creates a cryptographically random `seller_acceptance_<hex>` schema.
Application connections use only that schema in `search_path`; the harness checks
`current_schema()` before using them. Cleanup drops only that exact generated
schema after disposing its application engines. Existing objects in the supplied
database are never migrated, truncated, or dropped. A killed interpreter can
leave one of these disposable schemas behind; discard the dedicated database
after the run. Do not point this test harness at a shared production database.

The dedicated runner returns status 2 when `TEST_DATABASE_URL` is absent or any
test is skipped, status 1 for a failure/error, and status 0 only when every
discovered PostgreSQL acceptance test executes successfully. Ordinary unittest
discovery intentionally skips these tests when the opt-in variable is absent.
The CI workflow runs this fail-closed runner before the complete suite, static
compilation, Bandit medium/high-confidence findings, and a strict dependency
vulnerability audit. Its PostgreSQL service credentials exist only in the
temporary CI job. CI failures must be resolved before claiming acceptance.

## Assertions

The 28 acceptance tests exercise actual PostgreSQL with eight synchronized
threads and independent database connections. Enqueue and fresh-migration tests
also use separate `Store` instances to model separate backend replicas.

| Boundary | Evidence required |
| --- | --- |
| Fresh migrations | Eight concurrent initializers; exactly versions 1–9; all application, hosted OAuth, Ads/listing/budget rule, retention and seller-ownership tables; repeat initialization |
| Legacy migration | Retained original job/company data; ownerless queued job blocked; no guessed runtime actor |
| v4 upgrade | Hosted OAuth/workflow tables added; owned queued job, runtime actor, outbox and encrypted seller connection retained |
| v6 index upgrade | Eight concurrent initializers add both v7 expiry indexes to an existing v6 schema, preserve OAuth data, and record one v7 migration |
| v8 rule inventory | Ads/listing tables have company scope, version/evidence/checkpoint columns and profile uniqueness after repeat initialization |
| v8→v9 migration and retention | Budget rules, retention tombstones and verified seller ownership added under concurrent initialization; existing queued/terminal jobs retain actor, dedup, payload and status; subsequent scrub preserves the job/dedup tombstone and original payload digest through repeat initialization |
| Idempotent enqueue | One job, runtime row, outbox row, and audit row from simultaneous identical requests |
| Conflicting idempotency | Exactly one different payload accepted; other requests rejected; no extra outbox |
| Quota reservation | Exact shared burst under contention, including simultaneous bucket creation |
| Multiple quotas | Losing reservations spend no seller token; opposite caller key orders do not deadlock |
| Rolling window | Five simultaneous reservations accepted, further reservations delayed; separate sellers independent; events expire at their individual boundaries |
| Claims | One lease for one job; each queued job claimed once during a parallel drain |
| Lease fencing | Previous lease cannot complete, finish, record evidence, or mark a new write after recovery |
| Workflow checkpoints | Secret state encrypted at rest, survives recovery, and cannot be overwritten through an expired lease |
| Recovery | One new outbox generation and event from concurrent recovery; uncertain writes require reconciliation and are never re-enqueued |
| Accepted feed recovery | Eight recovery callers publish one polling generation for a durable accepted feed; exactly one new reconcile lease; feed checkpoint retained and stale worker fenced |
| OAuth state | One successful consumption from eight callers; wrong provider and expiry rejected |
| Hosted OAuth grants | One authorization-code exchange/refresh rotation succeeds under contention; replay revokes the family and descendant credentials |
| Standing Ads reservation | Eight candidate children produce one rule reservation; unresolved outcome retains that pending owner and blocks subsequent scheduling/editing |
| Ads lease fencing | Expired worker cannot reserve/release/settle a reclaimed child; only unsent work transfers its lease; marked uncertainty remains pending and cannot requeue |
| Budget lease contention | Eight competing campaign-budget children produce one pending job/lease; stale reserve/release/settlement is rejected after reclaim; ambiguous write stays quarantined and blocks new scheduling/editing |
| Tenant isolation | Separate job listings and idempotency namespaces; cross-company job/history/token access rejected; duplicate external account ownership rejected |

These checks cover database behavior, not real Cloud Tasks delivery, IAM/OIDC,
Amazon processing, or a live multi-process/cloud deployment. Successful CI would
establish this database acceptance gate only.

The hosted OAuth concurrency tests start from already-authorized fixture grants
stored in the isolated schema and call the real provider exchange methods.
Signed upstream identity and SDK HTTP/PKCE behavior are exercised separately by
the local HTTP tests; this PostgreSQL gate does not contact an identity provider.

The older v4/v6 fixtures explicitly remove v9 budget, retention and ownership
tables before simulating an old schema; the v6 fixture also removes v8 rule
tables and later version records. The v8 fixture drops only v9 additions and its
version, retaining existing job/outbox/runtime/evidence rows. No fixture drops
anything outside its generated test schema.

Restored-workspace verification on 26 October 2026: focused discovery found 28
PostgreSQL tests and skipped all 28 because `TEST_DATABASE_URL` was unset.
Compilation passed. The local budget/retention/reconciliation suites executed
60 tests successfully; full discovery ran 425 tests, with 397 successful local
tests and those same 28 PostgreSQL skips. PostgreSQL dialect compilation also
succeeded for the v9 table definitions and joined budget lease-lock query.
These results validate local wiring and fixtures, not PostgreSQL execution.

## Current local runtime blocker

Retest on 29 October 2026: the managed runtime still had no Docker CLI. The
bundled PostgreSQL 16.2 fallback was installed successfully, but this runtime's
UID mapping rejected ownership transfer to the existing non-root account with
`Invalid argument`; creating a temporary service account was also unavailable.
PostgreSQL correctly refuses `initdb` as root. No permission bypass or binary
patch was attempted. The prepared PostgreSQL 16 CI service remains the supported
acceptance path for all 28 tests.

No PostgreSQL executable or Docker/Podman runtime was preinstalled. A normal
HTTPS package download obtained `pgserver==0.1.4`, including PostgreSQL 16.2
executables, without changing application requirements. Its bundled `postgres
--version` worked. Its `initdb` rejected the workspace's UID 0: `cannot be run as
root`. An ordinary child process requested as existing `nobody:nogroup` failed
with `OSError: [Errno 22] Invalid argument`. The package's documented root support
also requires another Unix user. No binary patch, privilege workaround,
escalation, cloud credentials, or external database was used.

The precise command evidence and wheel digest are retained in
`docs/engineering/reports/postgres_verification.md`. Run the prepared CI workflow
or the disposable-service instructions above to remove this acceptance blocker.
