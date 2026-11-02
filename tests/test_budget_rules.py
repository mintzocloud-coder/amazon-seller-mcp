"""Standing Ads rules use persisted provider evidence and fenced write reservations."""
import importlib
import itertools
import json
import tempfile
import time
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet
from pydantic import ValidationError
from sqlalchemy import select, update
from seller_backend.errors import Blocked
from seller_backend.store import Store, jobs


TODAY = date(2026, 10, 25)
NOW = datetime(2026, 10, 25, 12, tzinfo=timezone.utc).timestamp()


class BudgetRulesTests(unittest.TestCase):
    def setUp(self):
        try:
            self.module = importlib.import_module("seller_backend.budget_rules")
        except ModuleNotFoundError:
            self.fail("Standing Ads rule persistence and final guard are not implemented")
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store("sqlite:///" + str(Path(self.tmp.name) / "rules.db"), Fernet.generate_key())
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.store.engine.dispose)
        self.store.initialize()
        self.module.budget_rule_meta.create_all(self.store.engine)
        self.rules = self.module.BudgetRules(self.store)
        self.store.provision("alice", "a")
        self.store.provision("bob", "b")
        self.store.connect("alice", "seller", "NA", "seller-a", "refresh")
        self.store.connect("alice", "ads", "NA", "ads-a", "refresh")
        self.store.bind_ads_profile("alice", "NA", "123", "US", "USD", "seller-a")

    def rule(self, **changes):
        values = dict(region="NA", profile_id="123", currency="USD", campaign_ids=["101"],
            target_acos="0.3", min_clicks=30, min_spend="10", min_daily_budget="0.10", max_daily_budget="2.00",
            max_step="0.10", cooldown_seconds=86400, reporting_window_days=14,
            reporting_lag_days=15, max_daily_spend="50", max_combined_daily_budget="5", interval_seconds=3600)
        return self.module.BudgetRule(**dict(values, **changes))

    def ready(self, *, cost="40", daily_spend=None):
        saved = self.rules.save("alice", self.rule())
        jobids = self.rules.schedule(now=NOW)
        self.assertEqual(len(jobids), 1)
        job = self.store.claim(jobids[0])
        start, end = self.module.report_window(self.rule(), today=TODAY)
        self.rules.update_report(job, "fixture-report", start, end, requested_at=NOW)
        rows = [dict(campaignId="101", date=end, campaignBudgetCurrencyCode="USD",
                     clicks=100, cost=cost, sales14d="100", purchases14d=5, impressions=1000)]
        current = [dict(campaignId="101", budget={"budgetType": "DAILY", "budget": 1.0}, state="ENABLED")]
        planned = self.rules.plan(job, rows, current, today=TODAY, now=NOW, daily_spend=daily_spend)
        return saved, job, rows, current, planned

    def multi_ready(self, *, ceiling="2.10", costs=("10", "30"), budgets=("1", "1")):
        rule = self.rule(campaign_ids=["101", "102"], max_combined_daily_budget=ceiling)
        self.rules.save("alice", rule)
        job = self.store.claim(self.rules.schedule(now=NOW)[0])
        start, end = self.module.report_window(rule, today=TODAY)
        self.rules.update_report(job, "multi-report", start, end, requested_at=NOW)
        rows = [dict(campaignId=ident, date=end, campaignBudgetCurrencyCode="USD",
                     clicks=100, cost=cost, sales14d="100", purchases14d=5, impressions=1000)
                for ident, cost in zip(rule.campaign_ids, costs)]
        current = [dict(campaignId=ident, budget={"budgetType": "DAILY", "budget": budget}, state="ENABLED")
                   for ident, budget in zip(rule.campaign_ids, budgets)]
        return job, rows, current

    def child(self, planned):
        ident = self.store.enqueue("alice", "ads_update", planned["payload"], planned["dedup"], True)
        return self.store.claim(ident)

    def reconcile(self, child):
        self.store.finish(child, "submitted", {"ads_outcomes": {"results": [{"index": 0, "status": "submitted"}]}},
                          phase="reconcile")
        return self.store.claim(child["id"])

    def spend(self, **changes):
        return dict(dict(cost="10", currency="USD", day=TODAY.isoformat(), fetched_at=NOW, requested_at=NOW), **changes)

    def test_policy_rejects_unsafe_or_ambiguous_standing_configuration(self):
        for changes in ({"max_step": ".11"}, {"cooldown_seconds": 86399},
                        {"reporting_window_days": 13}, {"reporting_lag_days": 14},
                        {"interval_seconds": 3599}, {"campaign_ids": ["101", "101"]},
                        {"campaign_ids": [str(i) for i in range(26)]}, {"min_daily_budget": "3"},
                        {"campaign_ids": ["1" * 31]}, {"profile_id": "1" * 31},
                        {"currency": "JPY"}, {"currency": "BRL"},
                        {"target_acos": "NaN"}, {"max_daily_spend": 0}, {"company": "other"}):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                self.rule(**changes)

    def test_company_automation_on_without_rule_never_schedules_write(self):
        self.assertEqual(self.rules.schedule(now=NOW), [])
        self.assertEqual(self.store.jobs("alice"), [])

    def test_save_is_profile_company_bound_and_versioned(self):
        first = self.rules.save("alice", self.rule())
        second = self.rules.save("alice", self.rule(max_step=".05"))
        self.assertEqual(first["id"], second["id"])
        self.assertNotEqual(first["version"], second["version"])
        self.assertEqual(self.rules.list("bob"), [])
        with self.assertRaises(LookupError):
            self.rules.get("bob", first["id"])
        with self.assertRaises(Blocked):
            self.rules.save("bob", self.rule())
        with self.assertRaises(Blocked):
            self.rules.save("alice", self.rule(currency="EUR"))

    def test_schedule_deduplicates_slot_and_stops_when_company_paused(self):
        self.rules.save("alice", self.rule())
        self.assertEqual(len(self.rules.schedule(now=NOW)), 1)
        self.assertEqual(self.rules.schedule(now=NOW), [])
        self.store.set_enabled("alice", False)
        self.assertEqual(self.rules.schedule(now=NOW + 3601), [])

    def test_backend_report_evidence_plans_bounded_campaign_child(self):
        saved, job, rows, current, result = self.ready()
        self.assertEqual(result["code"], "planned")
        payload = result["payload"]
        self.assertEqual(payload["entity"], "campaigns")
        self.assertEqual(payload["changes"], [{"campaignId": "101", "budget": .9}])
        self.assertEqual(payload["_budget_rule"]["id"], saved["id"])
        self.assertTrue(result["dedup"].endswith(payload["_budget_rule"]["evidence_digest"]))
        again = self.rules.plan(job, rows, current, today=TODAY, now=NOW)
        self.assertEqual(result, again)
        self.rules.guard_update("alice", payload, current, today=TODAY, now=NOW)

    def test_caller_metrics_and_changed_bid_cannot_bypass_final_guard(self):
        _, _, _, current, result = self.ready()
        changed = {**result["payload"], "changes": [{"campaignId": "101", "budget": 1.1}],
                   "metrics": {"cost": 0}}
        with self.assertRaises(Blocked):
            self.rules.guard_update("alice", changed, current, today=TODAY, now=NOW)
        with self.assertRaises(Blocked):
            self.rules.guard_update("alice", result["payload"], [dict(current[0], budget={"budgetType": "DAILY", "budget": 1.5})], today=TODAY, now=NOW)

    def test_plan_rejects_mismatched_window_currency_duplicate_or_unknown_campaign(self):
        _, job, rows, current, _ = self.ready()
        for bad in ([dict(rows[0], campaignBudgetCurrencyCode="EUR")], [dict(rows[0], date=TODAY.isoformat())],
                    rows + rows, [dict(rows[0], campaignId="999", campaignBudgetCurrencyCode="EUR")], [dict(rows[0], clicks=True)],
                    [dict(rows[0], cost="NaN")]):
            with self.subTest(bad=bad), self.assertRaises(Blocked):
                self.rules.plan(job, bad, current, today=TODAY, now=NOW)

    def test_expired_planner_cannot_replace_report_or_evidence(self):
        _, job, rows, current, _ = self.ready()
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == job["id"]).values(lease_until=0))
        with self.assertRaises(Blocked):
            self.rules.update_report(job, "replacement", *self.module.report_window(self.rule(), today=TODAY))
        with self.assertRaises(Blocked):
            self.rules.plan(job, rows, current, today=TODAY, now=NOW)

    def test_increases_need_fresh_observed_spend_below_explicit_limit(self):
        _, job, rows, current, result = self.ready(cost="10")
        self.assertEqual(result["code"], "no_permitted_budget_change")
        result = self.rules.plan(job, rows, current, today=TODAY, now=NOW, daily_spend=self.spend())
        self.assertEqual(result["payload"]["changes"][0]["budget"], 1.1)
        for spend in (None, self.spend(cost="50"), self.spend(fetched_at=NOW - 3601),
                      self.spend(currency="EUR"), self.spend(day="2026-10-24")):
            with self.subTest(spend=spend), self.assertRaises(Blocked):
                self.rules.guard_update("alice", result["payload"], current, today=TODAY, now=NOW, daily_spend=spend)

    def test_combined_ceiling_counts_held_campaigns_and_allows_exact_boundary(self):
        job, rows, current = self.multi_ready()
        result = self.rules.plan(job, rows, current, today=TODAY, now=NOW, daily_spend=self.spend())
        self.assertEqual(result["payload"]["changes"], [{"campaignId": "101", "budget": 1.1}])
        self.rules.guard_update("alice", result["payload"], current, today=TODAY, now=NOW, daily_spend=self.spend())
        for changed in (current[:1], [current[0], dict(current[1], budget={"budgetType": "DAILY", "budget": "1.10"})]):
            with self.subTest(changed=changed), self.assertRaises(Blocked):
                self.rules.guard_update("alice", result["payload"], changed, today=TODAY, now=NOW, daily_spend=self.spend())

    def test_combined_ceiling_never_funds_increases_with_unconfirmed_decreases(self):
        job, rows, current = self.multi_ready(ceiling="2.00", costs=("10", "40"))
        result = self.rules.plan(job, rows, current, today=TODAY, now=NOW, daily_spend=self.spend())
        self.assertEqual(result["payload"]["changes"], [{"campaignId": "102", "budget": .9}])
        self.rules.guard_update("alice", result["payload"], current, today=TODAY, now=NOW, daily_spend=self.spend())

    def test_existing_scope_above_ceiling_fails_closed(self):
        job, rows, current = self.multi_ready(ceiling="1.99", costs=("40", "40"))
        with self.assertRaisesRegex(Blocked, "budget_configured_scope_ceiling_exceeded"):
            self.rules.plan(job, rows, current, today=TODAY, now=NOW)

    def test_combined_ceiling_rejects_batch_of_individually_affordable_increases(self):
        job, rows, current = self.multi_ready(ceiling="2.10", costs=("10", "10"))
        self.assertEqual(self.rules.plan(job, rows, current, today=TODAY, now=NOW,
                                       daily_spend=self.spend()), {"code": "no_permitted_budget_change"})

    def test_currency_rounding_never_exceeds_relative_step(self):
        job, rows, current = self.multi_ready(costs=("10", "40"), budgets=(".11", ".11"))
        result = self.rules.plan(job, rows, current, today=TODAY, now=NOW, daily_spend=self.spend())
        self.assertEqual(result["payload"]["changes"],
                         [{"campaignId": "101", "budget": .12}, {"campaignId": "102", "budget": .10}])

    def test_campaign_snapshot_requires_exact_enabled_daily_sp_scope(self):
        _, job, rows, current, _ = self.ready()
        for bad in ([], current + current, [dict(current[0], campaignId="999")],
                    [dict(current[0], state="PAUSED")], [dict(current[0], adProduct="SPONSORED_BRANDS")],
                    [dict(current[0], budget={"budgetType": "LIFETIME", "budget": 1})],
                    [dict(current[0], budget={"budgetType": "DAILY", "budget": ".999"})]):
            with self.subTest(bad=bad), self.assertRaises(Blocked):
                self.rules.plan(job, rows, bad, today=TODAY, now=NOW)

    def test_daily_spend_generation_provenance_cannot_be_refreshed_by_fetch(self):
        _, job, rows, current, _ = self.ready(cost="10")
        for spend in (self.spend(requested_at=NOW - 3601), self.spend(requested_at=NOW + 1),
                      self.spend(fetched_at=NOW + 1), self.spend(requested_at=NOW, fetched_at=NOW - 1),
                      self.spend(cost=True), self.spend(cost="NaN")):
            with self.subTest(spend=spend), self.assertRaises(Blocked):
                self.rules.plan(job, rows, current, today=TODAY, now=NOW, daily_spend=spend)

    def test_atomic_pending_reservation_blocks_other_jobs_and_rule_edits(self):
        saved, _, _, current, planned = self.ready()
        child = self.child(planned)
        self.rules.guard_update("alice", planned["payload"], current, job_id=child["id"], today=TODAY, now=NOW)
        self.rules.reserve_update("alice", planned["payload"], child["id"], now=NOW, lease=child["lease"])
        self.rules.reserve_update("alice", planned["payload"], child["id"], now=NOW, lease=child["lease"])
        with self.assertRaises(Blocked):
            self.rules.reserve_update("alice", planned["payload"], "another-job", now=NOW, lease=child["lease"])
        with self.assertRaises(Blocked):
            self.rules.save("alice", self.rule(max_step=".05"))
        self.assertEqual(self.rules.schedule(now=NOW + 86400), [])
        self.assertEqual(self.rules.get("alice", saved["id"])[0]["pending_job"], child["id"])

    def test_only_matching_definitely_unsent_job_can_release_reservation(self):
        saved, _, _, _, planned = self.ready()
        child = self.child(planned)
        self.rules.reserve_update("alice", planned["payload"], child["id"], now=NOW, lease=child["lease"])
        with self.assertRaises(Blocked):
            self.rules.release_not_sent("alice", planned["payload"], "other", lease=child["lease"])
        self.rules.release_not_sent("alice", planned["payload"], child["id"], lease=child["lease"])
        self.assertIsNone(self.rules.get("alice", saved["id"])[0]["pending_job"])

    def test_verified_completion_persists_cooldown_across_rule_version_changes(self):
        saved, _, _, current, planned = self.ready()
        child = self.child(planned)
        self.rules.reserve_update("alice", planned["payload"], child["id"], now=NOW, lease=child["lease"])
        child = self.reconcile(child)
        self.rules.mark_applied("alice", planned["payload"], child["id"], now=NOW, lease=child["lease"])
        row, _ = self.rules.get("alice", saved["id"])
        self.assertEqual(row["last_applied"], NOW)
        self.assertIsNone(row["pending_job"])
        self.assertEqual(self.rules.schedule(now=NOW + 3600), [])
        self.rules.save("alice", self.rule())
        self.assertEqual(self.rules.schedule(now=NOW + 3600), [])
        with self.assertRaises(Blocked):
            self.rules.guard_update("alice", planned["payload"], current, today=TODAY, now=NOW)

    def test_report_or_evidence_storage_tampering_is_blocked(self):
        saved, _, _, current, planned = self.ready()
        with self.store.engine.begin() as db:
            db.execute(update(self.module.budget_rules).where(self.module.budget_rules.c.id == saved["id"])
                       .values(evidence='{"metrics":[]}'))
        with self.assertRaises(Blocked):
            self.rules.guard_update("alice", planned["payload"], current, today=TODAY, now=NOW)

    def test_report_generation_older_than_24_hours_blocks_child_even_same_local_day(self):
        _, job, rows, current, planned = self.ready()
        with self.assertRaises(Blocked):
            self.rules.guard_update("alice", planned["payload"], current, today=TODAY, now=NOW + 86401)
        with self.assertRaises(Blocked):
            self.rules.plan(job, rows, current, today=TODAY, now=NOW + 86401)

    def test_report_generation_timestamp_cannot_be_refreshed_for_same_report(self):
        saved, job, rows, current, planned = self.ready()
        self.rules.update_report(job, "fixture-report", *self.module.report_window(self.rule(), today=TODAY))
        row, _ = self.rules.get("alice", saved["id"])
        import json
        self.assertEqual(json.loads(row["report_state"])["requested_at"], NOW)
        with self.assertRaises(Blocked):
            self.rules.update_report(job, "fixture-report", *self.module.report_window(self.rule(), today=TODAY), requested_at=NOW + 60)
        self.rules.guard_update("alice", planned["payload"], current, today=TODAY, now=NOW + 86400)
        with self.assertRaises(Blocked):
            self.rules.guard_update("alice", planned["payload"], current, today=TODAY, now=NOW - 1)
        with self.assertRaises(Blocked):
            self.rules.plan(job, rows, current, today=TODAY, now=NOW - 1)

    def test_revoked_profile_and_company_pause_block_existing_child(self):
        _, _, _, current, planned = self.ready()
        self.store.disconnect("alice", "seller", "NA")
        with self.assertRaises(Blocked):
            self.rules.guard_update("alice", planned["payload"], current, today=TODAY, now=NOW)

    def test_pause_allows_known_unsent_release_and_verified_settlement(self):
        saved, _, _, _, planned = self.ready()
        child = self.child(planned)
        self.rules.reserve_update("alice", planned["payload"], child["id"], now=NOW, lease=child["lease"])
        self.store.set_enabled("alice", False)
        self.rules.release_not_sent("alice", planned["payload"], child["id"], lease=child["lease"])
        self.assertIsNone(self.rules.get("alice", saved["id"])[0]["pending_job"])
        self.store.set_enabled("alice", True)
        self.rules.reserve_update("alice", planned["payload"], child["id"], now=NOW, lease=child["lease"])
        child = self.reconcile(child)
        self.store.set_enabled("alice", False)
        self.rules.mark_applied("alice", planned["payload"], child["id"], now=NOW, lease=child["lease"])
        self.assertEqual(self.rules.get("alice", saved["id"])[0]["last_applied"], NOW)

    def test_stale_lease_cannot_reserve_or_clear_reclaimed_child_reservation(self):
        saved, _, _, _, planned = self.ready()
        stale = self.child(planned)
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == stale["id"]).values(lease_until=0))
        self.store.recover_expired()
        current = self.store.claim(stale["id"])
        with self.assertRaises(Blocked):
            self.rules.reserve_update("alice", planned["payload"], stale["id"], lease=stale["lease"])
        self.rules.reserve_update("alice", planned["payload"], current["id"], lease=current["lease"])
        self.store.guard(current, mark_write=True)
        with self.assertRaises(Blocked):
            self.rules.release_not_sent("alice", planned["payload"], stale["id"], lease=stale["lease"])
        with self.assertRaises(Blocked):
            self.rules.mark_applied("alice", planned["payload"], stale["id"], lease=stale["lease"])
        self.assertEqual(self.rules.get("alice", saved["id"])[0]["pending_job"], current["id"])

    def test_recovered_never_sent_lease_can_transfer_pending_reservation(self):
        saved, _, _, _, planned = self.ready()
        stale = self.child(planned)
        self.rules.reserve_update("alice", planned["payload"], stale["id"], lease=stale["lease"])
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == stale["id"]).values(lease_until=0))
        self.store.recover_expired()
        current = self.store.claim(stale["id"])
        self.rules.reserve_update("alice", planned["payload"], current["id"], lease=current["lease"])
        self.assertEqual(self.rules.get("alice", saved["id"])[0]["pending_lease"], current["lease"])
        with self.assertRaises(Blocked):
            self.rules.release_not_sent("alice", planned["payload"], stale["id"], lease=stale["lease"])
        self.rules.release_not_sent("alice", planned["payload"], current["id"], lease=current["lease"])

    def test_all_partial_and_reordered_provider_effects_remain_under_scope_ceiling(self):
        job, rows, current = self.multi_ready(ceiling="2.10", costs=("10", "40"))
        result = self.rules.plan(job, rows, current, today=TODAY, now=NOW, daily_spend=self.spend())
        changes = result["payload"]["changes"]
        self.assertEqual(changes, [{"campaignId": "101", "budget": 1.1},
                                   {"campaignId": "102", "budget": .9}])
        from decimal import Decimal
        for order in itertools.permutations(changes):
            observed = {row["campaignId"]: Decimal(str(row["budget"]["budget"])) for row in current}
            for change in order:
                observed[change["campaignId"]] = Decimal(str(change["budget"]))
                self.assertLessEqual(sum(observed.values()), Decimal("2.10"))
        self.rules.guard_update("alice", result["payload"], list(reversed(current)),
                                today=TODAY, now=NOW, daily_spend=self.spend())

    def test_partial_provider_acceptance_cannot_be_replayed_or_replanned(self):
        job, rows, current = self.multi_ready(ceiling="2.10", costs=("10", "40"))
        planned = self.rules.plan(job, rows, current, today=TODAY, now=NOW, daily_spend=self.spend())
        child = self.child(planned)
        self.rules.reserve_update("alice", planned["payload"], child["id"], now=NOW, lease=child["lease"])
        self.store.guard(child, mark_write=True)
        self.store.finish(child, "submitted", {"ads_outcomes": {"results": [
            {"index": 0, "status": "submitted"}, {"index": 1, "status": "rejected"}]}}, phase="reconcile")
        reconciler = self.store.claim(child["id"])
        with self.assertRaises(Blocked):
            self.rules.reserve_update("alice", planned["payload"], child["id"], now=NOW, lease=reconciler["lease"])
        with self.assertRaises(Blocked):
            self.rules.release_not_sent("alice", planned["payload"], child["id"], lease=reconciler["lease"])
        with self.assertRaises(Blocked):
            self.rules.plan(job, rows, current, today=TODAY, now=NOW, daily_spend=self.spend())

    def test_expired_marked_write_never_requeues_or_releases_reservation(self):
        saved, _, _, _, planned = self.ready()
        child = self.child(planned)
        self.rules.reserve_update("alice", planned["payload"], child["id"], now=NOW, lease=child["lease"])
        self.store.guard(child, mark_write=True)
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == child["id"]).values(lease_until=0))
        self.store.recover_expired()
        self.assertEqual(self.store.get_job("alice", child["id"])["status"], "needs_reconciliation")
        self.assertIsNone(self.store.claim(child["id"]))
        with self.assertRaises(Blocked):
            self.rules.release_not_sent("alice", planned["payload"], child["id"], lease=child["lease"])
        self.assertEqual(self.rules.get("alice", saved["id"])[0]["pending_job"], child["id"])

    def test_expired_reconcile_lease_cannot_settle_new_reconciler(self):
        saved, _, _, _, planned = self.ready()
        child = self.child(planned)
        self.rules.reserve_update("alice", planned["payload"], child["id"], now=NOW, lease=child["lease"])
        stale = self.reconcile(child)
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == stale["id"]).values(lease_until=0))
        self.store.recover_expired()
        fresh = self.store.claim(stale["id"])
        with self.assertRaises(Blocked):
            self.rules.mark_applied("alice", planned["payload"], stale["id"], now=NOW, lease=stale["lease"])
        self.rules.mark_applied("alice", planned["payload"], fresh["id"], now=NOW, lease=fresh["lease"])
        self.assertEqual(self.rules.get("alice", saved["id"])[0]["last_applied"], NOW)

    def test_planned_evidence_cannot_be_replaced_even_by_live_planner(self):
        saved, job, rows, current, planned = self.ready()
        with self.assertRaisesRegex(Blocked, "budget_rule_evidence_immutable"):
            self.rules.plan(job, [dict(rows[0], cost="45")], current, today=TODAY, now=NOW)
        self.assertEqual(self.rules.get("alice", saved["id"])[0]["evidence_digest"],
                         planned["payload"]["_budget_rule"]["evidence_digest"])
        self.rules.guard_update("alice", planned["payload"], current, today=TODAY, now=NOW)

    def test_local_date_and_exact_report_generation_provenance_are_required(self):
        _, job, rows, current, _ = self.ready()
        for today in (None, TODAY.isoformat(), datetime(2026, 10, 25)):
            with self.subTest(today=today), self.assertRaises(Blocked):
                self.rules.plan(job, rows, current, today=today, now=NOW)
        with self.assertRaisesRegex(Blocked, "budget_rule_report_generation_time_missing"):
            self.rules.update_report(job, "new-report", *self.module.report_window(self.rule(), today=TODAY))
        with self.assertRaisesRegex(Blocked, "budget_rule_report_window_changed"):
            self.rules.update_report(job, "fixture-report", "2026-09-26", "2026-10-09", requested_at=NOW)

    def test_normalization_aggregates_days_and_validates_unselected_rows(self):
        _, _, rows, _, _ = self.ready()
        start, end = self.module.report_window(self.rule(), today=TODAY)
        normalize = lambda data: self.module.normalize_campaign_report(data, campaign_ids=["101", "102"],
            currency="USD", start_date=start, end_date=end)
        metrics = normalize(rows + [dict(rows[0], date=start, cost="10", clicks=20)])
        self.assertEqual(metrics[0]["cost"], "50")
        self.assertEqual(metrics[0]["clicks"], 120)
        self.assertEqual(metrics[1]["cost"], "0")
        self.assertEqual(normalize([])[0]["clicks"], 0)
        for extra in (dict(rows[0], campaignId="999", campaignBudgetCurrencyCode="EUR"),
                      dict(rows[0], campaignId="999", purchases14d=True),
                      dict(rows[0], campaignId="999", impressions=-1),
                      dict(rows[0], campaignId="999", cost="NaN")):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                normalize(rows + [extra])
        with self.assertRaises(ValueError):
            normalize(rows + rows)
        with self.assertRaises(ValueError):
            normalize([{key: value for key, value in rows[0].items() if key != "sales14d"}])

    def test_evidence_thresholds_zero_sales_and_deadband(self):
        _, job, rows, current, _ = self.ready(cost="10")
        for metric in (dict(rows[0], clicks=29), dict(rows[0], cost="9.99"),
                       dict(rows[0], cost="30"), dict(rows[0], cost="27"), dict(rows[0], cost="33")):
            with self.subTest(metric=metric):
                self.assertEqual(self.rules.plan(job, [metric], current, today=TODAY, now=NOW,
                    daily_spend=self.spend())["code"], "no_permitted_budget_change")
        zero_sales = self.rules.plan(job, [dict(rows[0], sales14d="0")], current, today=TODAY, now=NOW)
        self.assertEqual(zero_sales["payload"]["changes"], [{"campaignId": "101", "budget": .9}])


if __name__ == "__main__":
    unittest.main()
