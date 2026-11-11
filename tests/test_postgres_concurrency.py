"""Opt-in PostgreSQL acceptance tests; SQLite cannot substitute for these checks.

TEST_DATABASE_URL must identify a disposable PostgreSQL database whose user can
create schemas. Every test creates and drops only its own random schema.
"""
import asyncio
import concurrent.futures
import os
import secrets
import threading
import time
import unittest

from cryptography.fernet import Fernet
from sqlalchemy import create_engine, func, insert, inspect, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from seller_backend.errors import Blocked
from seller_backend.migrations import versions, version_meta
from seller_backend.quota import reserve, reserve_window
from seller_backend.store import (
    Store, audit, companies, connections, job_events, jobs, meta, outbox,
    quotas, runtime, states, operation_state, window_events,
)

# Includes the existing multi-seller (10) and worker-heartbeat (11) migrations.
CURRENT_VERSIONS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
POST_V1_TABLES = {"job_runtime", "task_outbox", "price_rules", "job_events",
                 "ads_profile_bindings", "operation_state", "window_events"}


def drop_v9_tables(db):
    """Only an isolated test schema: recreate the exact pre-v9 table inventory."""
    from seller_backend.budget_rules import budget_rule_meta
    from seller_backend.retention import retention_metadata
    from seller_backend.onboarding import onboarding_metadata
    for metadata in (budget_rule_meta, retention_metadata, onboarding_metadata):
        metadata.drop_all(db)


class IsolatedPostgres:
    """Never migrate or drop objects in the supplied URL's existing schemas."""

    def __init__(self, url):
        parsed = make_url(url)
        if parsed.get_backend_name() != "postgresql":
            raise ValueError("TEST_DATABASE_URL must use PostgreSQL")
        if parsed.get_driver_name() != "psycopg":
            raise ValueError("Use postgresql+psycopg for TEST_DATABASE_URL")
        self.schema = "seller_acceptance_" + secrets.token_hex(16)
        self.admin = create_engine(parsed, pool_pre_ping=True)
        # A random identifier generated above is the only SQL interpolation.
        self.admin.connect().close()
        try:
            with self.admin.begin() as db:
                db.execute(text(f'CREATE SCHEMA "{self.schema}"'))
        except BaseException:
            self.admin.dispose()
            raise
        options = parsed.query.get("options", "")
        if not isinstance(options, str):
            self.close()
            raise ValueError("Repeated connection options are unsupported")
        self.url = parsed.update_query_dict({
            "options": options + f" -csearch_path={self.schema} -clock_timeout=10000 -cstatement_timeout=30000",
        })
        self.stores = []

    def store(self):
        store = Store(self.url, Fernet.generate_key())
        self.stores.append(store)
        with store.engine.connect() as db:
            if db.scalar(text("SELECT current_schema()")) != self.schema:
                raise RuntimeError("PostgreSQL schema isolation was not applied")
        return store

    def close(self):
        for store in getattr(self, "stores", []):
            store.engine.dispose()
        try:
            with self.admin.begin() as db:
                db.execute(text(f'DROP SCHEMA "{self.schema}" CASCADE'))
        finally:
            self.admin.dispose()


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "TEST_DATABASE_URL is unset; PostgreSQL acceptance not executed")
class PostgresConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self.sandbox = IsolatedPostgres(os.environ["TEST_DATABASE_URL"])
        self.addCleanup(self.sandbox.close)
        self.store = self.sandbox.store()

    def ready(self):
        self.store.initialize()
        self.store.provision("alice", "company-a", admin=True)
        self.store.provision("bob", "company-b", admin=True)

    def together(self, operation, count=8):
        barrier = threading.Barrier(count, timeout=20)

        def run(index):
            barrier.wait()
            return operation(index)

        with concurrent.futures.ThreadPoolExecutor(max_workers=count) as executor:
            futures = [executor.submit(run, index) for index in range(count)]
            return [future.result(timeout=45) for future in futures]

    def count(self, table):
        with self.store.engine.connect() as db:
            return db.scalar(select(func.count()).select_from(table))

    def expire(self, jobid):
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == jobid).values(lease_until=time.time() - 1))

    def test_concurrent_fresh_migrations_are_serialized_and_repeatable(self):
        replicas = [self.sandbox.store() for _ in range(8)]
        self.together(lambda i: replicas[i].initialize())
        self.store.initialize()
        with self.store.engine.connect() as db:
            from seller_backend.oauth_server import oauth_metadata
            from seller_backend.ads_rules import ads_rule_meta
            from seller_backend.listing_rules import listing_metadata
            from seller_backend.budget_rules import budget_rule_meta
            from seller_backend.retention import retention_metadata
            from seller_backend.onboarding import onboarding_metadata
            self.assertEqual(list(db.scalars(select(versions.c.version).order_by(versions.c.version))), CURRENT_VERSIONS)
            self.assertTrue((set(meta.tables) | set(oauth_metadata.tables) | set(ads_rule_meta.tables) |
                             set(listing_metadata.tables) | set(budget_rule_meta.tables) |
                             set(retention_metadata.tables) | set(onboarding_metadata.tables))
                            .issubset(inspect(db).get_table_names()))

    def test_v8_rule_table_inventory_preserves_company_scope_and_reservation_columns(self):
        self.store.initialize()
        self.store.initialize()
        with self.store.engine.connect() as db:
            inspector = inspect(db)
            self.assertEqual(list(db.scalars(select(versions.c.version).order_by(versions.c.version))), CURRENT_VERSIONS)
            ads_columns = {column["name"] for column in inspector.get_columns("ads_rules")}
            self.assertTrue({"company", "subject", "version", "next_at", "last_applied", "last_attempt",
                             "pending_job", "pending_lease", "report_state", "evidence", "evidence_digest"}.issubset(ads_columns))
            unique_columns = {tuple(constraint["column_names"]) for constraint in inspector.get_unique_constraints("ads_rules")}
            self.assertIn(("company", "region", "profile_id"), unique_columns)
            listing_columns = {column["name"] for column in inspector.get_columns("listing_content_rules")}
            self.assertTrue({"company", "subject", "version", "next_at", "pending_key",
                             "pending_payload", "pending_job_id"}.issubset(listing_columns))

    def test_legacy_migration_blocks_jobs_without_actor_and_retains_data(self):
        legacy = [table for table in meta.sorted_tables
                  if table.name not in POST_V1_TABLES]
        meta.create_all(self.store.engine, tables=legacy)
        with self.store.engine.begin() as db:
            db.execute(insert(companies).values(id="legacy", enabled=True, policy_version="v"))
            db.execute(insert(jobs).values(id="legacy-job", company="legacy", kind="sync",
                payload="{}", dedup="one", autonomous=False, policy_version="v", status="queued", created=1))
        self.store.initialize()
        self.store.initialize()
        with self.store.engine.connect() as db:
            row = db.execute(select(jobs).where(jobs.c.id == "legacy-job")).mappings().one()
            self.assertEqual(row["status"], "blocked")
            self.assertEqual(row["company"], "legacy")
            self.assertEqual(db.scalar(select(func.count()).select_from(runtime)), 0)
            self.assertEqual(list(db.scalars(select(versions.c.version).order_by(versions.c.version))), CURRENT_VERSIONS)

    def test_v4_upgrade_adds_oauth_and_workflow_tables_without_blocking_owned_jobs(self):
        from sqlalchemy import delete
        from seller_backend.oauth_server import oauth_metadata
        added_v6 = {"ads_profile_bindings", "operation_state", "window_events"}
        meta.create_all(self.store.engine, tables=[table for table in meta.sorted_tables if table.name not in added_v6])
        version_meta.create_all(self.store.engine)
        with self.store.engine.begin() as db:
            drop_v9_tables(db)
            db.execute(delete(versions).where(versions.c.version > 4))
            db.execute(insert(versions), [{"version": version, "applied_at": 1} for version in range(1, 5)])
        self.store.provision("alice", "company-a", admin=True)
        jobid = self.store.enqueue("alice", "patch", {"region": "NA"}, "v4-owned")
        self.store.connect("alice", "seller", "NA", "seller-a", "fixture-refresh")
        self.store.initialize()
        self.store.initialize()
        self.assertEqual(self.store.get_job("alice", jobid)["status"], "queued")
        self.assertEqual(self.store.token("alice", "seller", "NA"), "fixture-refresh")
        with self.store.engine.connect() as db:
            self.assertEqual(list(db.scalars(select(versions.c.version).order_by(versions.c.version))), CURRENT_VERSIONS)
            self.assertTrue((set(oauth_metadata.tables) | added_v6).issubset(inspect(db).get_table_names()))
            self.assertEqual(db.scalar(select(runtime.c.subject).where(runtime.c.job_id == jobid)), "alice")
        self.assertEqual(self.count(outbox), 1)

    def test_concurrent_v6_upgrade_adds_expiry_indexes_and_preserves_oauth_rows(self):
        from sqlalchemy import delete
        from seller_backend.oauth_server import oauth_flows, oauth_families
        self.ready()
        # v7 changes only these indexes and the version record. Remove them to
        # reproduce the real v6 schema, retaining all v6 tables and data.
        with self.store.engine.begin() as db:
            for table in (oauth_flows, oauth_families):
                for index in table.indexes:
                    index.drop(db)
            # Current versions also include v8 rule tables. Remove its empty
            # additions to reproduce v6 rather than a partially marked v8 DB.
            from seller_backend.ads_rules import ads_rule_meta
            from seller_backend.listing_rules import listing_metadata
            ads_rule_meta.drop_all(db)
            listing_metadata.drop_all(db)
            drop_v9_tables(db)
            db.execute(delete(versions).where(versions.c.version > 6))
            db.execute(insert(oauth_flows).values(hash="fixture-flow", client_id="fixture-client",
                body="{}", stage="login", expires=100))
            db.execute(insert(oauth_families).values(id="fixture-family", revoked=False, expires=200))
        with self.store.engine.connect() as db:
            self.assertEqual(list(db.scalars(select(versions.c.version).order_by(versions.c.version))), list(range(1, 7)))
            for table in (oauth_flows, oauth_families):
                self.assertFalse({index.name for index in table.indexes} &
                                 {index["name"] for index in inspect(db).get_indexes(table.name)})
        replicas = [self.sandbox.store() for _ in range(8)]
        self.together(lambda i: replicas[i].initialize())
        self.store.initialize()
        with self.store.engine.connect() as db:
            self.assertEqual(list(db.scalars(select(versions.c.version).order_by(versions.c.version))), CURRENT_VERSIONS)
            for table in (oauth_flows, oauth_families):
                indexes = {index["name"]: index["column_names"] for index in inspect(db).get_indexes(table.name)}
                for index in table.indexes:
                    self.assertEqual(indexes[index.name], ["expires"])
            self.assertEqual(db.scalar(select(oauth_flows.c.stage).where(oauth_flows.c.hash == "fixture-flow")), "login")
            self.assertFalse(db.scalar(select(oauth_families.c.revoked).where(oauth_families.c.id == "fixture-family")))
            self.assertEqual(db.scalar(select(oauth_families.c.expires).where(oauth_families.c.id == "fixture-family")), 200)

    def test_v8_to_v9_adds_tables_preserves_jobs_and_retention_dedup_tombstone(self):
        import hashlib
        from sqlalchemy import delete
        from seller_backend.retention import (REDACTED, RetentionPolicy, purge_batch,
                                             retention_tombstones)
        self.ready()
        active_payload = {"sku": "active-fixture"}
        old_payload = {"sku": "retained-private-fixture"}
        queued = self.store.enqueue("alice", "listing_patch", active_payload, "v8-active")
        terminal = self.store.enqueue("alice", "listing_patch", old_payload, "v8-terminal")
        now = time.time()
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == terminal).values(status="succeeded", created=now - 200000))
            db.execute(insert(job_events).values(id="old-event", job_id=terminal, event="succeeded",
                evidence='{"private":"fixture"}', created=now - 200000))
            db.execute(insert(operation_state).values(job_id=terminal, secret="fixture-encrypted-state"))
            before = dict(db.execute(select(jobs).where(jobs.c.id == terminal)).mappings().one())
            drop_v9_tables(db)
            db.execute(delete(versions).where(versions.c.version > 8))
            self.assertEqual(list(db.scalars(select(versions.c.version).order_by(versions.c.version))), list(range(1, 9)))
            self.assertFalse({"budget_rules", "retention_tombstones", "verified_company_sellers"} &
                             set(inspect(db).get_table_names()))
        replicas = [self.sandbox.store() for _ in range(8)]
        self.together(lambda i: replicas[i].initialize())
        with self.store.engine.connect() as db:
            inspector = inspect(db)
            self.assertEqual(list(db.scalars(select(versions.c.version).order_by(versions.c.version))), CURRENT_VERSIONS)
            self.assertTrue({"budget_rules", "retention_tombstones", "verified_company_sellers"}
                            .issubset(inspector.get_table_names()))
            self.assertEqual(dict(db.execute(select(jobs).where(jobs.c.id == terminal)).mappings().one()), before)
            self.assertEqual(db.scalar(select(jobs.c.status).where(jobs.c.id == queued)), "queued")
            self.assertEqual(db.scalar(select(runtime.c.subject).where(runtime.c.job_id == terminal)), "alice")
            self.assertTrue({"pending_job", "pending_lease", "last_applied", "evidence_digest"}.issubset(
                {column["name"] for column in inspector.get_columns("budget_rules")}))
            self.assertIn(("company", "region", "profile_id"),
                {tuple(index["column_names"]) for index in inspector.get_unique_constraints("budget_rules")})
            self.assertEqual(inspector.get_pk_constraint("verified_company_sellers")["constrained_columns"], ["company", "region", "seller_id"])
            self.assertIn(("region", "seller_id"),
                {tuple(index["column_names"]) for index in inspector.get_unique_constraints("verified_company_sellers")})
        result = purge_batch(self.store, policy=RetentionPolicy(job_seconds=86400, oauth_seconds=86400),
            dry_run=False, now=now, company="company-a", operator_subject="alice")
        self.assertEqual(result.jobs, 1)
        self.assertEqual((result.events, result.operation_states, result.outbox), (1, 1, 1))
        self.store.initialize()
        with self.store.engine.connect() as db:
            scrubbed = dict(db.execute(select(jobs).where(jobs.c.id == terminal)).mappings().one())
            marker = db.execute(select(retention_tombstones).where(retention_tombstones.c.job_id == terminal)).mappings().one()
            self.assertEqual(marker["payload_sha256"], hashlib.sha256(before["payload"].encode()).hexdigest())
            self.assertEqual(scrubbed["payload"], REDACTED)
            self.assertEqual(scrubbed["result"], REDACTED)
            for field in ("id", "company", "kind", "dedup", "status", "created"):
                self.assertEqual(scrubbed[field], before[field])
            self.assertEqual(db.scalar(select(runtime.c.subject).where(runtime.c.job_id == terminal)), "alice")
        with self.assertRaises(ValueError):
            self.store.enqueue("alice", "listing_patch", old_payload, "v8-terminal")
        self.assertEqual(self.store.enqueue("alice", "listing_patch", active_payload, "v8-active"), queued)
        self.assertEqual(self.count(jobs), 2)

    def test_concurrent_enqueue_creates_one_job_runtime_outbox_and_audit(self):
        self.ready()
        replicas = [self.sandbox.store() for _ in range(8)]
        ids = self.together(lambda i: replicas[i].enqueue("alice", "patch", {"sku": "A"}, "same"))
        self.assertEqual(len(set(ids)), 1)
        for table in (jobs, runtime, outbox, audit):
            self.assertEqual(self.count(table), 1, table.name)

    def test_concurrent_idempotency_conflict_never_accepts_different_payload(self):
        self.ready()

        def enqueue(index):
            try:
                return (index, self.store.enqueue("alice", "patch", {"value": index}, "collision"))
            except ValueError:
                return (index, None)

        outcomes = self.together(enqueue)
        accepted = [(index, jobid) for index, jobid in outcomes if jobid]
        self.assertEqual(len(accepted), 1)
        self.assertEqual(self.count(jobs), 1)
        self.assertEqual(self.count(outbox), 1)
        winner, jobid = accepted[0]
        self.assertEqual(self.store.enqueue("alice", "patch", {"value": winner}, "collision"), jobid)

    def test_concurrent_new_quota_bucket_respects_burst(self):
        self.ready()
        delays = self.together(lambda _: reserve(self.store.engine, [("app", 0.5, 3)], now=100))
        self.assertEqual(delays.count(0), 3)
        self.assertEqual(delays.count(2), 5)
        with self.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(quotas.c.tokens).where(quotas.c.key == "app")), 0)

    def test_concurrent_multibucket_quota_does_not_spend_losing_seller_tokens(self):
        self.ready()
        delays = self.together(lambda i: reserve(self.store.engine,
            [(f"seller-{i}", 1, 1), ("shared-app", 1, 1)], now=100))
        self.assertEqual(delays.count(0), 1)
        self.assertEqual(delays.count(1), 7)
        with self.store.engine.connect() as db:
            balances = dict(db.execute(select(quotas.c.key, quotas.c.tokens)).all())
        self.assertEqual(balances.pop("shared-app"), 0)
        self.assertEqual(sorted(balances.values()), [0] + [1] * 7)

    def test_opposite_quota_order_cannot_deadlock(self):
        self.ready()
        delays = self.together(lambda i: reserve(self.store.engine,
            [("a", 1, 2), ("b", 1, 2)][::1 if i % 2 else -1], now=100))
        self.assertEqual(delays.count(0), 2)
        self.assertEqual(delays.count(1), 6)

    def test_concurrent_rolling_window_reservations_have_exact_shared_limit(self):
        self.ready()
        delays = self.together(lambda _: reserve_window(self.store.engine, "seller:feed", now=100))
        self.assertEqual(delays.count(0), 5)
        self.assertEqual(delays.count(300), 3)
        self.assertEqual(self.count(window_events), 5)
        self.assertEqual(reserve_window(self.store.engine, "other-seller:feed", now=100), 0)
        self.assertEqual(reserve_window(self.store.engine, "seller:feed", now=399), 1)
        self.assertEqual(reserve_window(self.store.engine, "seller:feed", now=400), 0)

    def test_rolling_window_expires_each_event_at_its_own_boundary(self):
        self.ready()
        self.assertEqual(reserve_window(self.store.engine, "staggered", limit=2, seconds=300, now=100), 0)
        self.assertEqual(reserve_window(self.store.engine, "staggered", limit=2, seconds=300, now=150), 0)
        self.assertEqual(reserve_window(self.store.engine, "staggered", limit=2, seconds=300, now=399), 1)
        self.assertEqual(reserve_window(self.store.engine, "staggered", limit=2, seconds=300, now=400), 0)
        self.assertEqual(reserve_window(self.store.engine, "staggered", limit=2, seconds=300, now=400), 50)
        self.assertEqual(reserve_window(self.store.engine, "staggered", limit=2, seconds=300, now=450), 0)

    def test_concurrent_claim_has_exactly_one_lease_owner(self):
        self.ready()
        jobid = self.store.enqueue("alice", "patch", {"region": "NA"}, "claim")
        claimed = [row for row in self.together(lambda _: self.store.claim(jobid)) if row]
        self.assertEqual(len(claimed), 1)
        self.assertEqual(claimed[0]["id"], jobid)
        self.assertEqual(claimed[0]["runtime"]["attempts"], 1)

    def test_parallel_queue_drain_claims_each_job_once(self):
        self.ready()
        expected = {self.store.enqueue("alice", "patch", {"n": i}, f"job-{i}") for i in range(12)}

        def drain(_):
            claimed = []
            while True:
                job = self.store.claim()
                if job is None:
                    return claimed
                claimed.append(job["id"])

        claimed = [jobid for group in self.together(drain) for jobid in group]
        self.assertEqual(set(claimed), expected)
        self.assertEqual(len(claimed), len(expected))

    def test_expired_lease_is_fenced_from_all_worker_writes(self):
        self.ready()
        self.store.connect("alice", "seller", "NA", "seller-a", "fixture-refresh")
        jobid = self.store.enqueue("alice", "patch", {"region": "NA"}, "fence")
        stale = self.store.claim(jobid)
        self.expire(jobid)
        self.assertEqual(self.store.recover_expired(), 1)
        current = self.store.claim(jobid)
        self.assertNotEqual(stale["lease"], current["lease"])
        with self.assertRaises(ValueError):
            self.store.complete(jobid, stale["lease"], {"stale": True})
        with self.assertRaises(ValueError):
            self.store.finish(stale, "succeeded", {"stale": True})
        with self.assertRaises(ValueError):
            self.store.evidence(stale, "stale", {"stale": True})
        with self.assertRaises(Blocked):
            self.store.guard(stale, mark_write=True)
        self.store.guard(current, mark_write=True)
        self.store.finish(current, "succeeded", {"current": True})
        self.assertEqual(self.store.get_job("alice", jobid)["status"], "succeeded")
        self.assertEqual([event["event"] for event in self.store.history("alice", jobid)], ["lease_recovered", "succeeded"])

    def test_checkpoint_is_encrypted_and_fenced_from_recovered_worker(self):
        self.ready()
        jobid = self.store.enqueue("alice", "feed", {"region": "NA"}, "checkpoint")
        stale = self.store.claim(jobid)
        before = {"document": "fixture-doc", "url": "https://example.invalid/upload?signature=fixture-secret"}
        self.store.checkpoint(stale, before)
        self.assertEqual(self.store.saga(stale), before)
        with self.store.engine.connect() as db:
            encrypted = db.scalar(select(operation_state.c.secret))
        self.assertNotIn("fixture-secret", encrypted)
        self.expire(jobid)
        self.store.recover_expired()
        current = self.store.claim(jobid)
        with self.assertRaises(ValueError):
            self.store.checkpoint(stale, {"stale": True})
        self.assertEqual(self.store.saga(current), before)
        after = {"document": "fixture-doc", "uploaded": True}
        self.store.checkpoint(current, after)
        self.assertEqual(self.store.saga(current), after)
        self.assertEqual(self.count(operation_state), 1)

    def test_concurrent_recovery_publishes_one_new_generation(self):
        self.ready()
        jobid = self.store.enqueue("alice", "patch", {}, "recovery")
        self.store.claim(jobid)
        self.expire(jobid)
        self.assertEqual(sum(self.together(lambda _: self.store.recover_expired())), 1)
        self.assertEqual(self.count(outbox), 2)
        self.assertEqual(self.count(job_events), 1)
        with self.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(runtime.c.generation)), 1)

    def test_concurrent_known_feed_recovery_publishes_one_polling_generation(self):
        self.ready()
        self.store.connect("alice", "seller", "NA", "seller-a", "fixture-refresh")
        jobid = self.store.enqueue("alice", "bulk_feed", {"region": "NA"}, "known-feed-recovery")
        stale = self.store.claim(jobid)
        self.store.guard(stale, mark_write=True)
        saved = {"document_id": "fixture-document", "feed_id": "fixture-feed",
                 "uploaded": True, "submission_state": "accepted"}
        self.store.checkpoint(stale, saved)
        self.expire(jobid)
        self.assertEqual(sum(self.together(lambda _: self.store.recover_expired())), 1)
        with self.store.engine.connect() as db:
            job = db.execute(select(jobs).where(jobs.c.id == jobid)).mappings().one()
            details = db.execute(select(runtime).where(runtime.c.job_id == jobid)).mappings().one()
            self.assertEqual(job["status"], "submitted")
            self.assertIsNone(job["lease"])
            self.assertIsNone(job["lease_until"])
            self.assertEqual(details["phase"], "reconcile")
            self.assertFalse(details["write_started"])
            self.assertEqual(details["generation"], 1)
            self.assertEqual(list(db.scalars(select(outbox.c.generation).where(outbox.c.job_id == jobid)
                                            .order_by(outbox.c.generation))), [0, 1])
            self.assertEqual(list(db.scalars(select(job_events.c.event).where(job_events.c.job_id == jobid))), ["lease_recovered"])
        with self.assertRaises(ValueError):
            self.store.checkpoint(stale, {"submission_state": "not_submitted"})
        claimed = [row for row in self.together(lambda _: self.store.claim(jobid)) if row]
        self.assertEqual(len(claimed), 1)
        current = claimed[0]
        self.assertEqual(current["runtime"]["phase"], "reconcile")
        self.assertEqual(current["runtime"]["attempts"], 2)
        self.assertEqual(self.store.saga(current), saved)
        self.assertEqual(self.count(outbox), 2)

    def test_write_started_expiry_requires_reconciliation_without_reenqueue(self):
        self.ready()
        self.store.connect("alice", "seller", "NA", "seller-a", "fixture-refresh")
        jobid = self.store.enqueue("alice", "patch", {"region": "NA"}, "uncertain")
        job = self.store.claim(jobid)
        self.store.guard(job, mark_write=True)
        self.expire(jobid)
        self.assertEqual(sum(self.together(lambda _: self.store.recover_expired())), 1)
        self.assertEqual(self.store.get_job("alice", jobid)["status"], "needs_reconciliation")
        self.assertIsNone(self.store.claim(jobid))
        self.assertEqual(self.count(outbox), 1)

    def test_concurrent_oauth_state_consumes_once(self):
        self.ready()
        state = self.store.issue_state("alice", "seller", "NA")

        def consume(_):
            try:
                return self.store.consume_state(state, "seller")
            except ValueError:
                return None

        consumed = [row for row in self.together(consume) if row]
        self.assertEqual(len(consumed), 1)
        self.assertEqual(consumed[0]["subject"], "alice")
        with self.store.engine.connect() as db:
            self.assertTrue(db.scalar(select(states.c.used)))

    def test_invalid_oauth_provider_or_expiry_cannot_consume_valid_state(self):
        self.ready()
        valid = self.store.issue_state("alice", "seller", "NA")
        with self.assertRaises(ValueError):
            self.store.consume_state(valid, "ads")
        self.assertEqual(self.store.consume_state(valid, "seller")["subject"], "alice")
        expired = self.store.issue_state("bob", "ads", "EU")
        with self.store.engine.begin() as db:
            db.execute(update(states).where(states.c.subject == "bob").values(expires=time.time() - 1))
        with self.assertRaises(ValueError):
            self.store.consume_state(expired, "ads")

    def oauth_code(self):
        """Seed one already-authorized fixture code; exercise real exchange logic."""
        import json
        from mcp.server.auth.provider import AuthorizationParams
        from mcp.shared.auth import OAuthClientInformationFull
        from seller_backend.oauth_server import (
            OAuthConfig, OAuthProvider, digest, oauth_families, oauth_tokens, pkce,
        )
        config = OAuthConfig(base_url="https://seller.example", oidc_client_id="fixture-client",
                             oidc_client_secret="fixture-secret")
        provider = OAuthProvider(self.store, config)
        client = OAuthClientInformationFull(client_id="fixture-chatgpt",
            redirect_uris=["https://chatgpt.com/oauth/callback"], token_endpoint_auth_method="none", scope="seller.manage")
        asyncio.run(provider.register_client(client))
        params = AuthorizationParams(state="fixture-state", scopes=["seller.manage"],
            code_challenge=pkce("p" * 64), redirect_uri=client.redirect_uris[0],
            redirect_uri_provided_explicitly=True, resource=config.resource)
        code = secrets.token_urlsafe(32)
        family = secrets.token_hex(32)
        with self.store.engine.begin() as db:
            db.execute(insert(oauth_families).values(id=family, revoked=False, expires=time.time() + 3600))
            db.execute(insert(oauth_tokens).values(hash=digest(code), kind="code", family=family,
                client_id=client.client_id, subject="alice", scopes=json.dumps(params.scopes),
                resource=config.resource, body=params.model_dump_json(), expires=time.time() + 60, used=False))
        loaded = asyncio.run(provider.load_authorization_code(client, code))
        self.assertIsNotNone(loaded)
        return provider, client, loaded, family

    def test_concurrent_oauth_code_exchange_consumes_once_and_replay_revokes_family(self):
        from mcp.server.auth.provider import TokenError
        from seller_backend.oauth_server import oauth_families, oauth_tokens
        self.ready()
        provider, client, code, family = self.oauth_code()

        def exchange(_):
            try:
                return asyncio.run(provider.exchange_authorization_code(client, code))
            except TokenError:
                return None

        accepted = [token for token in self.together(exchange) if token]
        self.assertEqual(len(accepted), 1)
        self.assertIsNone(asyncio.run(provider.load_access_token(accepted[0].access_token)))
        with self.store.engine.connect() as db:
            self.assertTrue(db.scalar(select(oauth_families.c.revoked).where(oauth_families.c.id == family)))
            self.assertEqual(db.scalar(select(func.count()).select_from(oauth_tokens)), 3)

    def test_concurrent_refresh_rotation_has_one_winner_and_replay_revokes_descendants(self):
        from mcp.server.auth.provider import TokenError
        from seller_backend.oauth_server import oauth_families, oauth_tokens
        self.ready()
        provider, client, code, family = self.oauth_code()
        first = asyncio.run(provider.exchange_authorization_code(client, code))
        loaded = asyncio.run(provider.load_refresh_token(client, first.refresh_token))

        def rotate(_):
            try:
                return asyncio.run(provider.exchange_refresh_token(client, loaded, ["seller.manage"]))
            except TokenError:
                return None

        accepted = [token for token in self.together(rotate) if token]
        self.assertEqual(len(accepted), 1)
        self.assertNotEqual(accepted[0].refresh_token, first.refresh_token)
        self.assertIsNone(asyncio.run(provider.load_access_token(first.access_token)))
        self.assertIsNone(asyncio.run(provider.load_access_token(accepted[0].access_token)))
        self.assertIsNone(asyncio.run(provider.load_refresh_token(client, accepted[0].refresh_token)))
        with self.store.engine.connect() as db:
            self.assertTrue(db.scalar(select(oauth_families.c.revoked).where(oauth_families.c.id == family)))
            self.assertEqual(db.scalar(select(func.count()).select_from(oauth_tokens)), 5)

    def test_tenant_isolation_and_per_company_idempotency(self):
        self.ready()
        first = self.store.enqueue("alice", "patch", {}, "same-key")
        second = self.store.enqueue("bob", "patch", {}, "same-key")
        self.assertNotEqual(first, second)
        self.assertEqual([job["id"] for job in self.store.jobs("alice")], [first])
        self.assertEqual([job["id"] for job in self.store.jobs("bob")], [second])
        for subject, other in (("alice", second), ("bob", first)):
            with self.assertRaises(LookupError):
                self.store.get_job(subject, other)
            with self.assertRaises(LookupError):
                self.store.history(subject, other)
        self.store.connect("alice", "seller", "NA", "seller-a", "fixture-refresh-a")
        self.assertEqual(self.store.connections("bob"), [])
        with self.assertRaises(LookupError):
            self.store.token("bob", "seller", "NA")
        with self.assertRaises(IntegrityError):
            self.store.connect("bob", "seller", "NA", "seller-a", "fixture-refresh-b")
        self.assertEqual(self.count(connections), 1)
        self.assertEqual(self.store.token("alice", "seller", "NA"), "fixture-refresh-a")

    def ads_plan(self):
        from datetime import datetime, timezone
        from seller_backend.ads_rules import AdsRule, AdsRules, ads_rules, report_window
        self.ready()
        self.store.connect("alice", "seller", "NA", "seller-a", "fixture-refresh")
        self.store.connect("alice", "ads", "NA", "ads-a", "fixture-refresh")
        self.store.bind_ads_profile("alice", "NA", "123", "US", "USD", "seller-a")
        rules = AdsRules(self.store)
        rule = AdsRule(region="NA", profile_id="123", currency="USD", keyword_ids=["101"],
            target_acos=".3", min_clicks=30, min_spend=10, min_bid=".1", max_bid=2,
            max_step=".1", max_daily_spend=50)
        saved = rules.save("alice", rule)
        now = time.time()
        today = datetime.now(timezone.utc).date()
        planner = self.store.claim(rules.schedule(now=now)[0])
        start, end = report_window(rule, today)
        rules.update_report(planner, "fixture-report", start, end, requested_at=now)
        metrics = [{"keyword_id": "101", "currency": "USD", "start_date": start, "end_date": end,
                    "clicks": 100, "cost": "40", "sales14d": "100"}]
        current = [{"keywordId": "101", "bid": 1.0, "state": "ENABLED"}]
        planned = rules.plan(planner, metrics, current, today=today, now=now)
        return rules, rule, saved, planned, now

    def test_concurrent_ads_rule_reservation_has_one_owner_and_keeps_uncertainty_pending(self):
        from seller_backend.ads_rules import AdsRules, ads_rules
        rules, rule, saved, planned, now = self.ads_plan()
        # Deliberately simulate independently deduplicated children to test the
        # stronger shared rule reservation, in addition to normal stable dedup.
        children = [self.store.claim(self.store.enqueue("alice", "ads_update", planned["payload"],
                    f"contention-child-{index}", True)) for index in range(8)]
        replicas = [AdsRules(self.sandbox.store()) for _ in range(8)]

        def reserve_child(index):
            try:
                replicas[index].reserve_update("alice", planned["payload"], children[index]["id"], now=now,
                                               lease=children[index]["lease"])
                return children[index]
            except Blocked:
                return None

        winners = [child for child in self.together(reserve_child) if child]
        self.assertEqual(len(winners), 1)
        winner = winners[0]
        with self.store.engine.connect() as db:
            row = db.execute(select(ads_rules).where(ads_rules.c.id == saved["id"])).mappings().one()
            self.assertEqual(row["pending_job"], winner["id"])
            self.assertEqual(row["pending_lease"], winner["lease"])
            self.assertEqual(row["last_attempt"], now)
            self.assertIsNone(row["last_applied"])
        rules.reserve_update("alice", planned["payload"], winner["id"], now=now, lease=winner["lease"])
        self.store.finish(winner, "needs_reconciliation", {"code": "fixture_ambiguous_write"})
        self.assertIsNone(self.store.claim(winner["id"]))
        self.assertEqual(rules.schedule(now=now + 172800), [])
        self.assertEqual(rules.get("alice", saved["id"])[0]["pending_job"], winner["id"])
        with self.assertRaises(Blocked):
            rules.save("alice", rule)

    def test_ads_reservation_reclaim_fences_old_lease_before_and_after_send_mark(self):
        from seller_backend.ads_rules import AdsRules
        rules, _, saved, planned, now = self.ads_plan()
        ident = self.store.enqueue("alice", "ads_update", planned["payload"], planned["dedup"], True)
        stale = self.store.claim(ident)
        rules.reserve_update("alice", planned["payload"], ident, lease=stale["lease"])
        self.expire(ident)
        self.assertEqual(self.store.recover_expired(), 1)
        current = self.store.claim(ident)
        self.assertNotEqual(stale["lease"], current["lease"])
        replica = AdsRules(self.sandbox.store())
        for operation in (replica.reserve_update, replica.release_not_sent, replica.mark_applied):
            with self.assertRaises(Blocked):
                operation("alice", planned["payload"], ident, lease=stale["lease"])
        rules.reserve_update("alice", planned["payload"], ident, lease=current["lease"])
        self.store.guard(current, mark_write=True)
        with self.assertRaises(Blocked):
            replica.release_not_sent("alice", planned["payload"], ident, lease=stale["lease"])
        self.assertEqual(rules.get("alice", saved["id"])[0]["pending_lease"], current["lease"])
        self.expire(ident)
        self.assertEqual(self.store.recover_expired(), 1)
        self.assertEqual(self.store.get_job("alice", ident)["status"], "needs_reconciliation")
        self.assertIsNone(self.store.claim(ident))
        with self.assertRaises(Blocked):
            rules.release_not_sent("alice", planned["payload"], ident, lease=current["lease"])
        self.assertEqual(rules.get("alice", saved["id"])[0]["pending_job"], ident)

    def test_concurrent_budget_pending_lease_has_one_owner_and_fences_reclaim(self):
        from datetime import datetime, timezone
        from seller_backend.budget_rules import BudgetRule, BudgetRules, report_window
        self.ready()
        self.store.connect("alice", "seller", "NA", "seller-a", "fixture-refresh")
        self.store.connect("alice", "ads", "NA", "ads-a", "fixture-refresh")
        self.store.bind_ads_profile("alice", "NA", "123", "US", "USD", "seller-a")
        rules = BudgetRules(self.store)
        rule = BudgetRule(region="NA", profile_id="123", currency="USD", campaign_ids=["101"],
            target_acos=".3", min_clicks=30, min_spend=10, min_daily_budget=".1", max_daily_budget=2,
            max_step=".1", max_daily_spend=50, max_combined_daily_budget=5)
        saved = rules.save("alice", rule)
        now = time.time()
        today = datetime.now(timezone.utc).date()
        planner = self.store.claim(rules.schedule(now=now)[0])
        start, end = report_window(rule, today)
        rules.update_report(planner, "fixture-budget-report", start, end, requested_at=now)
        rows = [{"campaignId": "101", "date": end, "campaignBudgetCurrencyCode": "USD",
                 "clicks": 100, "cost": "40", "sales14d": "100", "purchases14d": 5, "impressions": 1000}]
        current_campaigns = [{"campaignId": "101", "budget": {"budgetType": "DAILY", "budget": 1.0}, "state": "ENABLED"}]
        planned = rules.plan(planner, rows, current_campaigns, today=today, now=now)
        self.assertEqual(planned["payload"]["changes"], [{"campaignId": "101", "budget": .9}])
        rules.guard_update("alice", planned["payload"], current_campaigns, today=today, now=now)
        children = [self.store.claim(self.store.enqueue("alice", "ads_update", planned["payload"],
                    f"budget-contention-{index}", True)) for index in range(8)]
        replicas = [BudgetRules(self.sandbox.store()) for _ in range(8)]

        def reserve(index):
            try:
                replicas[index].reserve_update("alice", planned["payload"], children[index]["id"],
                    now=now, lease=children[index]["lease"])
                return children[index]
            except Blocked:
                return None

        winners = [child for child in self.together(reserve) if child]
        self.assertEqual(len(winners), 1)
        stale = winners[0]
        row, _ = rules.get("alice", saved["id"])
        self.assertEqual((row["pending_job"], row["pending_lease"]), (stale["id"], stale["lease"]))
        self.assertIsNone(row["last_applied"])
        self.expire(stale["id"])
        self.assertEqual(self.store.recover_expired(), 1)
        current = self.store.claim(stale["id"])
        self.assertNotEqual(current["lease"], stale["lease"])
        for operation in (rules.reserve_update, rules.release_not_sent, rules.mark_applied):
            with self.assertRaises(Blocked):
                operation("alice", planned["payload"], stale["id"], lease=stale["lease"])
        rules.reserve_update("alice", planned["payload"], current["id"], lease=current["lease"])
        self.store.guard(current, mark_write=True)
        self.expire(current["id"])
        self.assertEqual(self.store.recover_expired(), 1)
        self.assertEqual(self.store.get_job("alice", current["id"])["status"], "needs_reconciliation")
        self.assertIsNone(self.store.claim(current["id"]))
        with self.assertRaises(Blocked):
            rules.release_not_sent("alice", planned["payload"], current["id"], lease=current["lease"])
        self.assertEqual(rules.schedule(now=now + 172800), [])
        with self.assertRaises(Blocked):
            rules.save("alice", rule)
        row, _ = rules.get("alice", saved["id"])
        self.assertEqual((row["pending_job"], row["pending_lease"]), (current["id"], current["lease"]))
        self.assertIsNone(row["last_applied"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
