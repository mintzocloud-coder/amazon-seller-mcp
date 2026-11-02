# PostgreSQL/concurrency and CI verification report

Status: implementation complete; actual PostgreSQL acceptance blocked locally.
Skipped tests are not successful acceptance. No cloud resource, live provider,
external database, or existing database was changed.

## Changed files and contracts

- `tests/test_postgres_concurrency.py`: 26 opt-in PostgreSQL tests for migration
  serialization/data preservation, idempotent enqueue/conflicts, shared quotas,
  claim ownership, fencing/recovery, single-use OAuth state and tenant isolation.
  Follow-up coverage includes v5/v6 tables and v4 upgrades, persisted rolling
  windows, encrypted/fenced workflow checkpoints, and concurrent hosted OAuth
  code exchange/refresh rotation with family replay revocation. Final additions
  cover concurrent v6-to-v7 expiry-index upgrades with OAuth-row preservation
  and concurrent durable accepted-feed recovery into one polling generation.
  The final two cases inspect v8 rule-table scope/reservation columns and race
  eight Ads children for one persistent pending rule reservation.
  An additional case verifies reclaimed child lease fencing and refusal to
  release/requeue an expired write-marked reservation.
  No application/core file was changed.
- `scripts/verify_postgres.py`: explicit acceptance entrypoint; missing URL or
  skipped tests fail closed. It never falls back to `DATABASE_URL` or SQLite.
- `.github/workflows/verify.yml`: ephemeral PostgreSQL 16 service, Python 3.12,
  locked runtime install, explicit PostgreSQL gate, complete unittest suite,
  compilation, Bandit and strict dependency vulnerability audit. No live secrets.
- `docs/POSTGRES_ACCEPTANCE.md`: exact opt-in procedure, schema cleanup/safety,
  assertion matrix, acceptance boundaries and local runtime blocker.

Each test owns a random schema; only that schema is migrated and dropped. The
URL must explicitly use `postgresql+psycopg`. Work is bounded with PostgreSQL
lock/statement timeouts, thread barriers and worker result timeouts. Concurrent
enqueue/migration tests use separate Store/engine instances; all concurrency
tests run through actual database connections when opted in.

## Commands and actual results

Working directory: `/workspace/scratch/2e9732fceb1b/amazon-seller`.

1. `PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_postgres_concurrency.py -v`
   initially discovered 15 tests, skipped all 15 because `TEST_DATABASE_URL` was unset.
   Discovery/import wiring works; PostgreSQL acceptance is **not executed**.
2. `PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 scripts/verify_postgres.py`
   returned exit 2 and `PostgreSQL acceptance NOT RUN: set TEST_DATABASE_URL to an
   isolated disposable PostgreSQL database.` This is the required fail-closed
   behavior, not a green acceptance run.
3. `python3 -m compileall -q tests/test_postgres_concurrency.py scripts/verify_postgres.py`
   returned exit 0.
4. After extending acceptance to migrations v5/v6,
   `PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -v`
   returned exit 0: **188 discovered, 167 executed successfully, 21 PostgreSQL
   tests skipped**, in 4.606 seconds. This is fixture/SQLite verification; none
   of the 21 PostgreSQL cases is counted as accepted.
5. `python3 -m compileall -q tests/test_postgres_concurrency.py` after the extension
   returned exit 0. The source security scan was not established by this subtask;
   a local invocation reported `No module named bandit`. Parent/CI owns the
   complete security gate evidence.
6. The read-only v7/recovery review ran `test_crash_recovery.py` and
   `test_migrations.py`: five SQLite tests passed in 0.468 seconds. PostgreSQL
   dialect compilation produced valid joined `FOR UPDATE SKIP LOCKED` recovery
   SQL and both `CREATE INDEX ... (expires)` statements. Compilation is not real
   server execution.
7. After adding the two PostgreSQL v7/recovery cases,
   `PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_postgres_concurrency.py -v`
   discovered **23 tests, all 23 skipped** because `TEST_DATABASE_URL` remains
   unset. `python3 -m compileall -q tests/test_postgres_concurrency.py` returned
   exit 0. All 23 require successful execution through the fail-closed CI gate
   before database acceptance can be claimed.
8. After the parent integrated migration v8 and standing Ads/listing rules,
   focused PostgreSQL discovery found **25 tests, all skipped** with the URL
   unset. Full unittest discovery ran **290 tests in 8.927 seconds: 265 passed,
   25 PostgreSQL skipped**. Compilation of the Ads module, its 17 passing unit
   tests and the expanded PostgreSQL suite succeeded. The four parent Ads
   report/worker integration tests also passed separately in 0.651 seconds.
9. After adding mandatory Ads reservation leases and its real-PostgreSQL case,
   full unittest discovery ran **296 tests in 9.829 seconds: 270 passed, 26
   PostgreSQL skipped**. All 19 module tests and four parent Ads integration
   cases pass; compilation of the modified sources/tests succeeded. The new
   PostgreSQL lease-fencing assertion remains unexecuted locally.

No PostgreSQL-specific core defect has been established without a working server;
the tests intentionally retain real database assertions instead of replacing
PostgreSQL locks with mocks. CI has been authored, not dispatched or observed.

## Follow-up read-only core review

Reviewed `seller_backend/migrations.py`, `quota.py`, Store job/checkpoint methods,
and hosted OAuth token exchange logic after v5/v6 integration. No reproducible
core defect was established in this review. PostgreSQL migrations retain the
transaction-scoped advisory lock; v5/v6 add hosted OAuth and workflow tables.
The rolling-window reservation locks a shared anchor before counting/inserting
events. Token exchanges lock the credential family and conditionally consume the
grant; a losing replay commits family revocation. Checkpoints lock and check the
active job lease before replacing encrypted state.

The previous acceptance assertions for versions 1–4 were stale and are now
updated to 1–8; legacy fixtures exclude all post-v1 tables. Added tests cover
v4 data preservation, v6-to-v7 expiry indexes, and the new concurrency paths. These are designed
assertions awaiting a real server, not observed PostgreSQL outcomes.

The v6 upgrade test removes only v7's two indexes and version record from an
isolated current schema, seeds retained OAuth rows, then runs eight independent
initializers. It asserts pre-upgrade absence and post-upgrade index names/columns,
exact schema versions and unchanged OAuth data. The known-feed recovery test
asserts one recovery, one event, outbox generations `[0, 1]`, reconcile phase and
cleared lease/write marker; it then verifies stale-checkpoint rejection and one
new polling lease with the original accepted feed checkpoint. No provider send
occurs in this database-level recovery test.

The v6 fixture now removes the empty v8 rule tables and versions greater than
six before applying current migrations, so it represents a real v6 starting
schema. The new v8 inventory test checks stored rule company/profile uniqueness
and version/pending/evidence columns. The Ads reservation test deliberately
creates independently deduplicated candidate child jobs, then asserts exactly
one reservation across eight separate Store replicas. Its ambiguous outcome
remains pending, blocks rescheduling and editing, and is never automatically
released. These PostgreSQL assertions have not executed locally.

A subsequent code review found a real reservation bug reproducible on SQLite:
the original internal Ads reservation API accepted a job ID without the worker's
lease, allowing a stale worker to release the same job's newer reservation. It
was fixed with mandatory lease parameters, a stored `pending_lease`, and current
running/unexpired job/runtime checks before locking the rule. Reservation
transfer requires an unsent execute phase; cleanup requires the exact pending
lease, while verified reconcile settlement may use the active read-back lease.
Two local unit regressions and the four Ads integration cases pass. The expanded
PostgreSQL suite discovers 26 cases, all still unrun without the explicit URL.

## Legitimate packaged runtime investigation

`command -v postgres pg_ctl initdb psql` found none. Docker and Podman were absent.
The workspace process is `uid=0(root) gid=0(root)`. The prior system-package
installation attempt was already blocked by sandbox identity operations; it was
not repeated or escalated.

`python3 -m pip index versions pgserver` reported 0.1.4, and
`python3 -m pip download --no-deps pgserver==0.1.4 -d /tmp/seller-postgres-package`
successfully downloaded:

```text
pgserver-0.1.4-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl
SHA256 1a5d07c61d51f2abfef4ef61e2ef5cd014b994f7e09de8d3c140d2cf370e84a8
```

Package metadata identifies repository `https://github.com/orm011/pgserver`.
The wheel was extracted into `/tmp/seller-postgres-package/extracted`; only its
bundled executable file modes were restored after ZIP extraction. Source
inspection of `pgserver/postgres_server.py`, `_commands.py` and `utils.py` showed
that root support creates another Unix user, changes ownership and launches
PostgreSQL using that child's user identity. Those helper mutations were not run.

Direct bundled-executable checks returned:

```text
postgres --version -> exit 0: postgres (PostgreSQL) 16.2
initdb -D /tmp/seller-pg-acceptance-data -> exit 1:
initdb: error: cannot be run as root
initdb: hint: Please log in (using, e.g., "su") as the (unprivileged) user that will own the server process.
```

A normal Python `subprocess.run(['id'], user='nobody', group='nogroup',
capture_output=True, text=True)` failed before execution with
`OSError: [Errno 22] Invalid argument`. This supplies a precise runtime blocker:
the bundle runs, but PostgreSQL initialization requires an unprivileged process
identity unavailable through the environment's normal child-process mechanism.
No escalation, identity shim, patched executable or sandbox bypass was attempted.

## Remaining acceptance

Run `python scripts/verify_postgres.py` in the prepared ephemeral CI service or a
dedicated local PostgreSQL 16 database; preserve the complete test output. Any
failure is a release blocker and must be investigated by the core owner. The
workflow's security checks and full suite must also run successfully. No passing
CI, production database isolation, multi-process deployment behavior, restore
test, or live provider result is claimed here.
