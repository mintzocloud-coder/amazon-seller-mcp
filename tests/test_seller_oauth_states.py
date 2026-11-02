"""Seller/Ads connection-state admission and subject-scoped expiry cleanup."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from sqlalchemy import event, func, insert, select

from seller_backend.errors import Retryable
from seller_backend.store import Store, quotas, states


class SellerOAuthStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store("sqlite:///" + str(Path(self.tmp.name) / "states.db"), Fernet.generate_key())
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.store.engine.dispose)
        self.store.initialize()
        self.store.provision("alice", "company-a")
        self.store.provision("alice-colleague", "company-a")
        self.store.provision("bob", "company-b")
        self.now = 2000000000.0
        clock = patch("seller_backend.store.time.time", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def count(self, table, *conditions):
        with self.store.engine.connect() as db:
            return db.scalar(select(func.count()).select_from(table).where(*conditions))

    def test_company_provider_quota_is_shared_across_regions_and_subjects(self):
        for index, region in enumerate(("NA", "EU", "FE", "NA", "EU")):
            subject = "alice" if index % 2 else "alice-colleague"
            self.store.issue_state(subject, "seller", region)
        with self.assertRaises(Retryable) as denied:
            self.store.issue_state("alice", "seller", "FE")
        self.assertEqual(denied.exception.code, "seller_oauth_state_rate_limited")
        self.assertAlmostEqual(denied.exception.delay, 30)
        self.assertEqual(self.count(states), 5)
        # Separate provider/company buckets still share application admission.
        self.store.issue_state("alice", "ads", "FE")
        self.store.issue_state("bob", "seller", "NA")
        self.assertEqual(self.count(states), 7)

    def test_company_quota_refills_one_token_per_30_seconds_without_denial_row(self):
        for _ in range(5):
            self.store.issue_state("alice", "seller", "NA")
        self.now += 29
        with self.assertRaises(Retryable) as denied:
            self.store.issue_state("alice", "seller", "EU")
        self.assertAlmostEqual(denied.exception.delay, 1)
        self.assertEqual(self.count(states), 5)
        self.now += 1
        self.store.issue_state("alice", "seller", "FE")
        with self.assertRaises(Retryable):
            self.store.issue_state("alice", "seller", "NA")
        self.assertEqual(self.count(states), 6)

    def test_global_app_quota_spans_companies_providers_and_refills_per_second(self):
        for company in range(12):
            subject = f"subject-{company}"
            self.store.provision(subject, f"company-{company}")
            provider = "seller" if company % 2 else "ads"
            for _ in range(5):
                self.store.issue_state(subject, provider, "NA")
        self.assertEqual(self.count(states), 60)
        with self.assertRaises(Retryable) as denied:
            self.store.issue_state("bob", "seller", "EU")
        self.assertEqual(denied.exception.code, "seller_oauth_state_rate_limited")
        self.assertEqual(denied.exception.delay, 1)
        self.assertEqual(self.count(states), 60)
        self.now += 1
        self.store.issue_state("bob", "seller", "FE")
        with self.assertRaises(Retryable):
            self.store.issue_state("alice", "ads", "EU")
        self.assertEqual(self.count(states), 61)

    def test_expired_cleanup_is_bounded_to_subject_and_preserves_unexpired_replay_state(self):
        original = self.store.issue_state("alice", "seller", "NA")
        with self.store.engine.begin() as db:
            for subject, count in (("alice", 105), ("alice-colleague", 7), ("bob", 5)):
                for index in range(count):
                    raw = f"expired-{subject}-{index}"
                    db.execute(insert(states).values(hash=hashlib.sha256(raw.encode()).hexdigest(),
                        subject=subject, provider="seller", region="NA", expires=self.now - index, used=False))
            db.execute(insert(states).values(hash=hashlib.sha256(b"already-used").hexdigest(),
                subject="alice", provider="ads", region="EU", expires=self.now + 500, used=True))
        fresh = self.store.issue_state("alice", "ads", "FE")
        self.assertEqual(self.count(states, states.c.subject == "alice", states.c.expires <= self.now), 5)
        self.assertEqual(self.count(states, states.c.subject == "alice-colleague"), 7)
        self.assertEqual(self.count(states, states.c.subject == "bob"), 5)
        self.assertEqual(self.count(states, states.c.subject == "alice", states.c.expires > self.now), 3)
        with self.store.engine.connect() as db:
            row = db.execute(select(states).where(states.c.hash == hashlib.sha256(fresh.encode()).hexdigest())).mappings().one()
            self.assertEqual(row["expires"], self.now + 600)
            self.assertNotEqual(row["hash"], fresh)
        self.assertEqual(self.store.consume_state(fresh, "ads")["subject"], "alice")
        with self.assertRaises(ValueError):
            self.store.consume_state(fresh, "ads")
        self.assertEqual(self.store.consume_state(original, "seller")["subject"], "alice")
        with self.assertRaises(ValueError):
            self.store.consume_state("already-used", "ads")
        with self.assertRaises(ValueError):
            self.store.consume_state("expired-alice-0", "seller")

    def test_invalid_scope_and_unprovisioned_identity_allocate_no_state_or_quota(self):
        for provider, region in (("other", "NA"), (None, "NA"), ([], "NA"),
                                 ("seller", "APAC"), ("ads", None), ("ads", [])):
            with self.subTest(provider=provider, region=region), self.assertRaises(ValueError):
                self.store.issue_state("alice", provider, region)
        with self.assertRaises(PermissionError):
            self.store.issue_state("unprovisioned", "seller", "NA")
        self.assertEqual(self.count(states), 0)
        self.assertEqual(self.count(quotas), 0)

    def test_cleanup_rolls_back_when_new_state_cannot_be_inserted(self):
        with self.store.engine.begin() as db:
            db.execute(insert(states).values(hash="old-fixture", subject="alice", provider="seller",
                region="NA", expires=self.now - 1, used=False))

        def fail_state_insert(connection, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("INSERT INTO OAUTH_STATES"):
                raise RuntimeError("synthetic insertion failure")

        event.listen(self.store.engine, "before_cursor_execute", fail_state_insert)
        try:
            with self.assertRaisesRegex(RuntimeError, "synthetic insertion failure"):
                self.store.issue_state("alice", "seller", "NA")
        finally:
            event.remove(self.store.engine, "before_cursor_execute", fail_state_insert)
        self.assertEqual(self.count(states), 1)
        self.assertEqual(self.count(states, states.c.hash == "old-fixture"), 1)


if __name__ == "__main__":
    unittest.main()
