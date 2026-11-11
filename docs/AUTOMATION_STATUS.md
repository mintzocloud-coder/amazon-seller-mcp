# Automation status: configuration is not readiness

The read-only `automation_status` tool retains `enabled`, `policy_version`,
`execution_status`, and `worker_last_seen_seconds_ago`. It adds:

- `worker_liveness_scope: global_scheduler`: a heartbeat proves that the shared
  scheduler ran recently, not that this company's rules executed.
- `coverage.rules`: total, enabled and disabled counts for price, listing content,
  Ads bid and Ads budget rules. Each family is `no_rules`, `disabled_only`, or
  `configured`. Configured means an enabled stored rule exists; it does not mean
  that the worker can execute it or that the rule is a production rule.
- `coverage.cost_row_count` and `enabled_price_rules_missing_costs`: costs are
  matched by company, marketplace and SKU. Rows for another marketplace/company
  do not satisfy a rule's cost requirement. Presence does not prove cost freshness
  or correctness.
- `coverage.blockers`: known local conditions (company paused, no enabled rules,
  enabled price rules without costs, or unverified jobs). This list is not exhaustive.
- `reconciliation.job_counts`: full-history company counts, independent of the
  latest-100 `list_jobs` window. Unknown status labels are counted as `other`.
- `reconciliation.unverified_job_count` and
  `oldest_unverified_job_created_at` (Unix seconds or null): jobs in submitted or
  needs_reconciliation status, plus non-succeeded jobs in the reconcile phase.
  The count is a union, so jobs are not double-counted. Missing runtime rows do
  not hide submitted or needs_reconciliation jobs.

`production_readiness` remains `not_verified` and `catalog_coverage` remains
`unknown`. These aggregates do not fetch Amazon listings, validate credentials,
measure SKU coverage, distinguish test rules from production rules, or verify
fresh performance evidence. No rule is enabled and no job is retried by this tool.

Use `job_status` and `job_history` for known jobs; administrators can page through
`admin_attention_jobs` for failed, blocked and needs_reconciliation jobs.
Submitted jobs are still awaiting verification. Inspect durable evidence and
current Amazon state before considering any retry: generic family operations may
need manual reconciliation, and listing verification retains its existing exact
attribute comparison. This change does not infer success from an accepted response.

Counts are observational reads and can change while workers run. They are not a
transactional authorization decision or a replacement for the worker's live guards.
