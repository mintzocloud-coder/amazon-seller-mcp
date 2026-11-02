# Standing campaign budget automation

A company can save an explicit policy for up to 25 campaign IDs in one verified Ads profile and region. Rules default to enabled **after configuration**. Enabling the company alone creates no budget policy or budget writes. Approved Ads configuration, active seller and Ads connections, and a matching company/profile/currency binding are prerequisites. No live Ads requests or model decisions are involved in the tests.

Only currently `ENABLED` Sponsored Products campaigns returned by the SP campaigns endpoint with `DAILY` budgets qualify. The automation changes only daily budget amounts. It never enables a campaign or changes state, targeting, placement, bidding strategy, keywords, or bids.

## Policy

Save through `save_advertising_budget_rule`; inspect through `list_advertising_budget_rules`. Unknown fields and incomplete policies are rejected. An example policy is:

```json
{
  "region": "NA",
  "profile_id": "123",
  "currency": "USD",
  "campaign_ids": ["101", "102"],
  "target_acos": "0.30",
  "min_clicks": 30,
  "min_spend": "10.00",
  "min_daily_budget": "1.00",
  "max_daily_budget": "50.00",
  "max_combined_daily_budget": "75.00",
  "max_daily_spend": "60.00",
  "max_step": "0.05",
  "cooldown_seconds": 86400,
  "reporting_window_days": 14,
  "reporting_lag_days": 15,
  "interval_seconds": 3600,
  "enabled": true
}
```

The configured backend Ads daily-budget ceiling also limits policy saves. Campaign IDs must be unique numeric strings. Supported currencies are USD, GBP, INR, CAD, MXN and EUR. Budget bounds and the combined ceiling require currency cents. The reporting range is 14–31 days and ends at least 15 days before the profile-local day. Cooldown is at least 24 hours; maximum change is 10% per applied adjustment.

`max_combined_daily_budget` is a hard guard on the sum of **configured campaigns' daily budget settings**. It is not an account-wide ceiling when other campaigns are unlisted. Every configured campaign, including those being held, must appear in both the planning and final snapshots. An already over-ceiling scope fails closed. An increase batch must fit available headroom before any simultaneous reductions: unconfirmed reductions never fund increases. This also bounds every partial acceptance or provider execution order.

`max_daily_spend` is a ceiling on observed report spend that blocks increases. It is **not an Amazon hard spend cap** or a real-time auction guarantee. Amazon reporting delay, unlisted campaigns, external edits and provider spending behavior remain outside that guarantee. Missing fresh spend evidence permits eligible reductions but prevents increases.

## Evidence and decisions

The worker creates and waits for completed campaign reports. Raw DAILY rows must contain `date`, `campaignId`, `cost`, `sales14d`, `purchases14d`, `clicks`, `impressions`, and `campaignBudgetCurrencyCode`. Normalization validates all downloaded rows, including unselected campaigns, before aggregating the configured subset. Duplicate campaign-days, invalid numbers, missing columns, mismatched currency and out-of-window dates fail closed. Missing campaign-days represent no reported activity; the minimum click and spend thresholds still apply.

Historical report generation must be no more than 24 hours old. Current-day spend generation must be no more than one hour old. Re-downloading an old report cannot refresh its generation timestamp. Report identity, requested window and generation time remain bound together; once a plan exists, changing its evidence requires a new report. Both planning and final execution require an explicit date resolved from the verified profile timezone.

For campaigns with sufficient evidence, ACOS above 110% of target, or positive qualifying spend with zero sales, produces a bounded reduction. ACOS below 90% of target produces a bounded increase only with fresh observed spend below its ceiling. The inclusive 90–110% band holds. Amounts are rounded toward the existing budget so currency precision cannot exceed the configured relative step. Budgets already outside the policy range fail closed.

## Durable execution and recovery

`BudgetRules.schedule` creates `ads_budget_rule` jobs. A fenced planner persists report provenance, normalized metrics, all selected campaign snapshots, spend evidence and exact changes. It emits an ordinary `ads_update` child with `entity="campaigns"`, budget-only changes, an expected snapshot fingerprint and `_budget_rule` evidence guard. The adapter converts `{ "campaignId": "101", "budget": 10.00 }` into the documented DAILY budget provider payload.

Before sending, the worker retrieves the complete configured campaign scope. The final guard verifies the unchanged evidence and exact payload, fresh report/spend provenance, enabled company/rule, active profile ownership, cooldown and the combined ceiling recomputed from that fresh scope. External changes to held campaigns also block execution.

Reservations bind the pending child job and its live lease. Transitions lock job/runtime before the rule, and do not acquire a company row lock after locking the rule. A reclaimed lease may take over only a demonstrably unsent execution. Known rejection or definite non-send can release a reservation. A write that may have reached Amazon stays reserved for reconciliation and is never automatically replayed.

Read-back determines completion; API acceptance alone does not. Partially rejected batches are reconciled for accepted items and never resent as a whole. Verified applied changes start the persistent cooldown. Rule edits preserve the previous application time, and pending reconciliation blocks rule replacement and additional scheduled writes. Pausing a company or losing profile authorization blocks new sends while allowing settlement of known outcomes.

## Verification

`tests/test_budget_rules.py` exercises company/profile isolation, policy validation, exact configured-scope sums, held campaigns, all partial/reordered provider effects, no credit from simultaneous decreases, full-snapshot enforcement, rounding, report normalization, immutable evidence, fresh generation timestamps, cooldown, pauses, pending reservations, safe lease transfer and uncertain-write non-replay. Tests use local SQLite and synthetic provider evidence.
