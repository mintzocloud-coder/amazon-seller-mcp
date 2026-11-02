# Standing Sponsored Products keyword bid rules

Company automation defaults ON. No standing Ads rule means no autonomous Ads
write. A rule targets one backend-verified Ads profile, its region and currency,
and at most 25 explicit keyword IDs. Separate Seller linkage, Ads consent and Ads
API approval remain necessary. No language model decides the bid.

Standing automation supports the verified two-decimal policy currencies USD,
GBP, INR, CAD, MXN and EUR. Other currency read/manual operations are separate;
this policy does not apply unverified cent rounding to JPY or other currencies.

The standing policy requires target ACOS, meaningful click/spend thresholds,
minimum/maximum bid and an explicit maximum observed daily spend. Bid changes
are at most 10% per application; successful applications are at least one day
apart. Checks run no more frequently than hourly. The configured historical
window is 14–31 inclusive days, ending at least 15 calendar days before the
verified profile-local day, so the complete final daily bucket has at least
14 full days to mature. Historical report generation must also be at most
24 hours old and never future-dated, independent of that local calendar day. The pure
planner applies its existing mature-evidence checks and ACOS deadband; sparse,
missing, out-of-window or ambiguous evidence does not authorize a change.

`max_daily_spend` is an **observed-spend guard**, not an Amazon hard spending cap.
Increases require a backend-fetched same-day spend snapshot in the correct
currency whose original acquisition timestamp is no more than one hour old and
whose observed cost is below the configured limit. Missing spend evidence or a
reached limit permits only bounded bid reductions. An asynchronous report can
lag actual spend; neither a bid change nor this snapshot prevents later charges
or guarantees ACOS, profit, sales growth or account-wide spending limits. The
worker must preserve the original report acquisition timestamp when downloading
or reusing its data. Re-downloading a frozen report does not refresh that age.

One standing policy is stored per company/region/profile. Saving that profile's
policy replaces its keyword selection and constraints and issues a new version.
The previous verified-application timestamp survives edits, so edits cannot
bypass cooldown. A pending mutation blocks replacement until it is resolved;
the company-wide pause can still stop new writes immediately.

## Internal integration contract

`seller_backend.ads_rules` owns `ads_rule_meta` and the `ads_rules` table. The
parent migration must call `ads_rule_meta.create_all(db)` within its normal
versioned migration transaction. The module does not migrate shared tables,
download reports, access tokens, or issue provider requests.

| Entry point | Contract |
| --- | --- |
| `AdsRule` | Pydantic standing-policy model; forbids extra fields, caller company/metrics, duplicate IDs and unsafe bounds |
| `report_window(rule, today=None)` | Returns `(start_date, end_date)` as ISO dates for the required mature window |
| `AdsRules(store).save(subject, rule)` | Verifies company/profile/currency/active regional consent; returns `id`, new `version`, `enabled` |
| `list(subject)` / `get(subject, id)` | Company-scoped rows; `get` returns `(saved_row, AdsRule)`; other-company IDs are unavailable |
| `schedule(now=None)` | Enqueues only due enabled `ads_rule` planning jobs with `{rule_id, version, region}` and `autonomous=True`; idempotent per rule/version/interval slot |
| `update_report(job, report_id, start_date, end_date, requested_at=None)` | Stores report identity/window/original backend request timestamp only for the current fenced `ads_rule` lease; retries preserve that timestamp, a different report invalidates previous evidence |
| `plan(job, rows, current_keywords, *, today=None, now=None, daily_spend=None)` | Persists normalized backend evidence and digest; returns `{code: 'planned', payload, dedup}` or `{code: 'no_permitted_bid_change'}` |
| `guard_update(subject, payload, current_keywords, *, job_id=None, today=None, now=None, daily_spend=None)` | Recomputes the exact proposed changes from persisted evidence and current keyword bids; checks policy, day, profile, company, cooldown and observed spend |
| `reserve_update(subject, payload, job_id, now=None, *, lease)` | Locks the running child/runtime before the rule, checks the current unexpired lease and unsent execute phase, then reserves `pending_job`, `pending_lease` and `last_attempt` |
| `release_not_sent(subject, payload, job_id, *, lease)` | Worker-only release after definite non-send/rejection; current unexpired execute lease must match the pending lease |
| `mark_applied(subject, payload, job_id, now=None, *, lease)` | Worker-only settlement after matching read-back; current unexpired reconcile lease may clear the same job's older send reservation and persist `last_applied` |

`plan`, report persistence and reservation/settlement methods are internal worker
entry points. Never expose them as caller-metrics tools. A company ID, report
body or performance row from a tool caller is not evidence. The worker obtains
reports using the active company/profile gateway, binds their requested window,
and normalizes the downloaded provider data before planning.

The normalized `rows` contract is a bounded list of at most 25 aggregate rows,
each containing exactly:

```json
{
  "keyword_id": "101",
  "currency": "USD",
  "start_date": "2026-09-27",
  "end_date": "2026-10-10",
  "clicks": 100,
  "cost": "40.00",
  "sales14d": "100.00"
}
```

There is one aggregate row per selected keyword, never duplicate daily rows.
IDs must belong to the rule and every row must match its exact requested window
and currency. Missing keywords cannot produce writes. The parent aggregates
bounded provider DAILY keyword rows and selects the configured IDs; it must not
mislabel campaign totals as keyword metrics.

`current_keywords` contains raw gateway keyword snapshot dictionaries such as
`{keywordId, bid, state}`. The initial plan can include all selected keywords;
the final guard receives exactly the changed keyword IDs, with the same raw
fields used by `Gateway.ads_snapshot`. Only `ENABLED` keywords are eligible.
The child is an existing `ads_update` payload with `entity='keywords'`, bounded
bid changes, the existing snapshot fingerprint and:

```json
{"_ads_rule": {"id": "stored-rule-id", "version": "stored-version", "evidence_digest": "sha256"}}
```

The payload must remain exact. Do not attach caller metrics or overwrite its
expected fingerprint. The child deduplication key includes rule ID, version and
persisted evidence digest. Repeated planning with identical evidence therefore
cannot create another equivalent write. The final guard accepts only the exact
persisted child, revalidates the digest and re-runs the pure bid planner; editing
payload bids, report rows, current bids, currency, policy or evidence blocks it.

`daily_spend` is either absent or exactly:

```json
{"cost": "10.00", "currency": "USD", "day": "2026-10-25", "fetched_at": 1792929600}
```

Use the original backend acquisition time, UTC reporting day and profile
currency. The module retains that provenance in evidence. The final worker may
reuse the same immutable snapshot only while it remains within one hour; a new
timestamp without a new provider observation is invalid. The numeric example is
illustrative, not an instruction to supply a fabricated observation.

## Send, retry and reconciliation

The worker verifies the external-edit fingerprint and calls `guard_update` with
the current gateway snapshot immediately before the provider request. Its final
send callback must reserve the child and then call `Store.guard(job,
mark_write=True)` before actual transport. If that last storage guard fails
before send, it may release the matching reservation. Known non-send/throttle or
definite rejection can also release; uncertainty cannot.

The persistent pending reservation prevents another planning tick or child from
sending while an earlier write is unresolved. It has no automatic expiration.
An accepted write remains pending until all sent keyword bids match read-back;
only then may `mark_applied` clear it and begin cooldown. An ambiguous write stays
pending for operator reconciliation and is never blindly resumed. A crash
between reservation and actual send is conservatively unresolved unless the
worker can establish non-send. This trades availability for avoiding duplicate
or competing bid mutations.

Reservations bind the child job ID and its send lease. An expired worker cannot
reserve, release, or settle work owned by a newer lease. A reclaimed execute
lease can take over a reservation only while storage proves the child has never
started its write. Once a write is marked, ambiguous crash recovery does not
requeue it. Read-back naturally runs under a new reconcile lease; verified
settlement is allowed under that active lease without authorizing another send.
Reservation methods lock job/runtime before rule, matching worker fencing and
avoiding an inverted rule-to-job lock order.

If an operator cannot establish a verified outcome or definite non-send, the
rule remains blocked. This module provides no automatic uncertainty override or
blind retry, and does not claim a completed operator-resolution UI.

Pausing a company or revoking a connection blocks planning and new sends. It
still permits releasing proven-unsent work or recording already-verified
completion; those bookkeeping methods do not authorize provider writes. A rule
edit cannot erase an unresolved reservation.

## Verification and boundaries

Module tests use real Store transactions in temporary SQLite databases and the
real deterministic `plan_bid_change`; they do not contact Amazon. Tests cover
validation, no-rule defaults, profile/company scope, scheduling, fenced report
state, evidence/payload tampering, fresh observed spend, pending reservations,
definite non-send release, cooldown across edits, and bookkeeping after pause.
PostgreSQL row-lock behavior, real reporting availability/latency, Ads account
approval and live propagation remain separate acceptance gates. Root integration
owns the actual report request/download path and worker/tool wiring.

Implementation verification: tests were written before this module; the initial
14 cases failed because standing-rule persistence/guards did not exist. The
completed focused suite runs 19 tests successfully, including report-generation
freshness independent of calendar day, prevention of timestamp refresh,
settling/releasing reservations after pause, identifier/currency bounds, stale
worker cleanup rejection and safe unsent lease transfer.
The four parent report/worker integration cases also pass: backend report to
bounded bid to verified cooldown, uncertain-write reservation retention,
definite-throttle release, and pause at final send. The full local command
`PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -v`
then discovered 296 tests: 270 executed successfully, 26 PostgreSQL acceptance
tests skipped, in 9.829 seconds. Compilation of the new module/tests passed.
Skipped PostgreSQL cases do not establish row-lock/reservation acceptance.

## Root transport integration

The worker requests and downloads reports through the scoped backend; MCP callers cannot supply report metrics. Keyword performance uses the verified Reporting v3 spTargeting manual-keyword filter, not legacy spKeywords. Profile dates come from the selected verified profile's IANA timezone; missing/invalid timezone blocks automatic work. The image uses pinned tzdata. A minimum15-day lag keeps full daily buckets beyond14-day attribution maturity.

Current-day spend is observed report data, not a realtime hard spending cap. Its age uses the original backend request timestamp (<=1hour), never a re-download timestamp. Keyword report age uses its original request timestamp (<=24hours). Final bid checks recompute policy and compare a fresh current keyword snapshot. Pending mutations stop new rule writes; confirmed readback records cooldown.

Analytic report generation has a deliberate recovery boundary: a process death after acceptance but before its report-ID checkpoint can create an unused duplicate report on recovery. These bounded analytical requests can consume quota; they never repeat a bid or listing mutation. An observed ambiguous report response is held for reconciliation. Explicit report jobs use their separate no-replay boundary.
