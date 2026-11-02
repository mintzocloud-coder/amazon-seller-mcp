"""Standing Ads rules use persisted provider evidence and fenced write reservations."""
import importlib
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


class AdsRulesTests(unittest.TestCase):
    def setUp(self):
        try:
            self.module = importlib.import_module("seller_backend.ads_rules")
        except ModuleNotFoundError:
            self.fail("Standing Ads rule persistence and final guard are not implemented")
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store("sqlite:///" + str(Path(self.tmp.name) / "rules.db"), Fernet.generate_key())
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.store.engine.dispose)
        self.store.initialize()
        self.module.ads_rule_meta.create_all(self.store.engine)
        self.rules = self.module.AdsRules(self.store)
        self.store.provision("alice", "a")
        self.store.provision("bob", "b")
        self.store.connect("alice", "seller", "NA", "seller-a", "refresh")
        self.store.connect("alice", "ads", "NA", "ads-a", "refresh")
        self.store.bind_ads_profile("alice", "NA", "123", "US", "USD", "seller-a")

    def rule(self, **changes):
        values = dict(region="NA", profile_id="123", currency="USD", keyword_ids=["101"],
            target_acos="0.3", min_clicks=30, min_spend="10", min_bid="0.10", max_bid="2.00",
            max_step="0.10", cooldown_seconds=86400, reporting_window_days=14,
            reporting_lag_days=15, max_daily_spend="50", interval_seconds=3600)
        return self.module.AdsRule(**dict(values, **changes))

    def ready(self, *, cost="40", daily_spend=None):
        saved = self.rules.save("alice", self.rule())
        jobids = self.rules.schedule(now=NOW)
        self.assertEqual(len(jobids), 1)
        job = self.store.claim(jobids[0])
        start, end = self.module.report_window(self.rule(), today=TODAY)
        self.rules.update_report(job, "fixture-report", start, end, requested_at=NOW)
        rows = [dict(keyword_id="101", currency="USD", start_date=start, end_date=end,
                     clicks=100, cost=cost, sales14d="100")]
        current = [dict(keywordId="101", bid=1.0, state="ENABLED")]
        planned = self.rules.plan(job, rows, current, today=TODAY, now=NOW, daily_spend=daily_spend)
        return saved, job, rows, current, planned

    def child(self, planned):
        ident = self.store.enqueue("alice", "ads_update", planned["payload"], planned["dedup"], True)
        return self.store.claim(ident)

    def reconcile(self, child):
        self.store.finish(child, "submitted", {"ads_outcomes": {"results": [{"index": 0, "status": "submitted"}]}},
                          phase="reconcile")
        return self.store.claim(child["id"])

    def spend(self, **changes):
        return dict(dict(cost="10", currency="USD", day=TODAY.isoformat(), fetched_at=NOW), **changes)

    def test_policy_rejects_unsafe_or_ambiguous_standing_configuration(self):
        for changes in ({"max_step": ".11"}, {"cooldown_seconds": 86399},
                        {"reporting_window_days": 13}, {"reporting_lag_days": 14},
                        {"interval_seconds": 3599}, {"keyword_ids": ["101", "101"]},
                        {"keyword_ids": [str(i) for i in range(26)]}, {"min_bid": "3"},
                        {"keyword_ids": ["1" * 31]}, {"profile_id": "1" * 31},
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

    def test_backend_report_evidence_plans_bounded_keyword_child(self):
        saved, job, rows, current, result = self.ready()
        self.assertEqual(result["code"], "planned")
        payload = result["payload"]
        self.assertEqual(payload["entity"], "keywords")
        self.assertEqual(payload["changes"], [{"keywordId": "101", "bid": .9}])
        self.assertEqual(payload["_ads_rule"]["id"], saved["id"])
        self.assertTrue(result["dedup"].endswith(payload["_ads_rule"]["evidence_digest"]))
        again = self.rules.plan(job, rows, current, today=TODAY, now=NOW)
        self.assertEqual(result, again)
        self.rules.guard_update("alice", payload, current, today=TODAY, now=NOW)

    def test_caller_metrics_and_changed_bid_cannot_bypass_final_guard(self):
        _, _, _, current, result = self.ready()
        changed = {**result["payload"], "changes": [{"keywordId": "101", "bid": 1.1}],
                   "metrics": {"cost": 0}}
        with self.assertRaises(Blocked):
            self.rules.guard_update("alice", changed, current, today=TODAY, now=NOW)
        with self.assertRaises(Blocked):
            self.rules.guard_update("alice", result["payload"], [dict(current[0], bid=1.5)], today=TODAY, now=NOW)

    def test_plan_rejects_mismatched_window_currency_duplicate_or_unknown_keyword(self):
        _, job, rows, current, _ = self.ready()
        for bad in ([dict(rows[0], currency="EUR")], [dict(rows[0], end_date=TODAY.isoformat())],
                    rows + rows, [dict(rows[0], keyword_id="999")], [dict(rows[0], clicks=True)],
                    [dict(rows[0], cost="NaN")]):
            with self.subTest(bad=bad), self.assertRaises(Blocked):
                self.rules.plan(job, bad, current, today=TODAY, now=NOW)

    def test_expired_planner_cannot_replace_report_or_evidence(self):
        _, job, rows, current, _ = self.ready()
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == job["id"]).values(lease_until=0))
        with self.assertRaises(Blocked):
            self.rules.update_report(job, "replacement", rows[0]["start_date"], rows[0]["end_date"])
        with self.assertRaises(Blocked):
            self.rules.plan(job, rows, current, today=TODAY, now=NOW)

    def test_increases_need_fresh_observed_spend_below_explicit_limit(self):
        _, job, rows, current, result = self.ready(cost="10")
        self.assertEqual(result["code"], "no_permitted_bid_change")
        result = self.rules.plan(job, rows, current, today=TODAY, now=NOW, daily_spend=self.spend())
        self.assertEqual(result["payload"]["changes"][0]["bid"], 1.1)
        for spend in (None, self.spend(cost="50"), self.spend(fetched_at=NOW - 3601),
                      self.spend(currency="EUR"), self.spend(day="2026-10-24")):
            with self.subTest(spend=spend), self.assertRaises(Blocked):
                self.rules.guard_update("alice", result["payload"], current, today=TODAY, now=NOW, daily_spend=spend)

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
            db.execute(update(self.module.ads_rules).where(self.module.ads_rules.c.id == saved["id"])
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
        self.rules.update_report(job, "fixture-report", rows[0]["start_date"], rows[0]["end_date"])
        row, _ = self.rules.get("alice", saved["id"])
        import json
        self.assertEqual(json.loads(row["report_state"])["requested_at"], NOW)
        with self.assertRaises(Blocked):
            self.rules.update_report(job, "fixture-report", rows[0]["start_date"], rows[0]["end_date"], requested_at=NOW + 60)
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


if __name__ == "__main__":
    unittest.main()
