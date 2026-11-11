import concurrent.futures
import json
import tempfile
import unittest
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import insert, select, update, func

from seller_backend.store import Store, jobs, runtime, outbox, job_events, operation_state
from seller_backend.oauth_server import oauth_families, oauth_tokens, oauth_flows
from seller_backend.listing_rules import listing_content_rules
from seller_backend.ads_rules import ads_rules
from seller_backend.retention import (RetentionPolicy, REDACTED, purge_batch,
    retention_metadata, retention_tombstones)


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'retention.db'), Fernet.generate_key())
        self.addCleanup(self.store.engine.dispose)
        self.store.initialize()
        retention_metadata.create_all(self.store.engine)
        self.store.provision('alice', 'a')
        self.store.provision('bob', 'b')
        self.store.provision('operator', 'ops', admin=True)
        self.now = 2000000000
        self.policy = RetentionPolicy(job_seconds=86400, oauth_seconds=86400)

    def batch(self, **kwargs):
        return purge_batch(self.store, now=self.now, policy=self.policy, operator_subject='operator', **kwargs)

    def job(self, status='succeeded', subject='alice', **extra):
        ident = self.store.enqueue(subject, 'listing_patch', {'sku': 'sensitive'}, 'key-' + str(self.count(jobs)))
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == ident).values(status=status, created=self.now-200000, **extra))
            db.execute(insert(job_events).values(id=ident, job_id=ident, event='finished', evidence='sensitive', created=self.now-100000))
            db.execute(insert(operation_state).values(job_id=ident, secret='ciphertext'))
        return ident

    def count(self, table):
        with self.store.engine.connect() as db:
            return db.scalar(select(func.count()).select_from(table))

    def test_dry_run_then_scrub_preserves_dedup_actor_and_bounded_children(self):
        ident = self.job()
        with self.store.engine.begin() as db:
            for i in range(3):
                db.execute(insert(job_events).values(id=f'e{i}', job_id=ident, event='old', evidence='private', created=self.now-100000))
        preview = self.batch(limit=1)
        self.assertEqual(preview.to_dict()['jobs'], 1)
        self.assertEqual(preview.events, 1)
        self.assertEqual(self.count(retention_tombstones), 0)
        self.assertEqual(self.store.get_job('alice', ident)['payload'], '{"sku":"sensitive"}')
        actual = self.batch(dry_run=False, limit=1)
        self.assertEqual(actual.to_dict() | {'dry_run': True}, preview.to_dict())
        self.assertEqual(self.store.get_job('alice', ident)['payload'], REDACTED)
        with self.assertRaises(ValueError):
            self.store.enqueue('alice', 'listing_patch', {'sku': 'sensitive'}, 'key-0')
        with self.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(runtime.c.subject).where(runtime.c.job_id == ident)), 'alice')
        for _ in range(5):
            self.batch(dry_run=False, limit=1)
        self.assertEqual(self.count(job_events), 0)
        self.assertEqual(self.count(jobs), 1)
        self.assertEqual(self.batch(dry_run=False).jobs, 0)
        self.assertEqual(self.count(operation_state), 0)
        self.assertEqual(self.count(outbox), 0)
        self.assertNotIn('sensitive', json.dumps(actual.to_dict()))

    def test_active_fresh_lease_reconciliation_and_recent_evidence_excluded(self):
        for status in ('queued', 'running', 'submitted', 'needs_reconciliation'):
            self.job(status)
        self.job(lease='still-leased', lease_until=self.now+100)
        reconcile = self.job()
        fresh = self.job()
        with self.store.engine.begin() as db:
            db.execute(update(runtime).where(runtime.c.job_id == reconcile).values(phase='reconcile'))
            db.execute(update(job_events).where(job_events.c.job_id == fresh).values(created=self.now-1))
        self.assertEqual(self.batch(dry_run=False).jobs, 0)

    def test_tenant_and_pending_listing_and_ads_references(self):
        listing, ads, other = self.job(), self.job(), self.job(subject='bob')
        with self.store.engine.begin() as db:
            db.execute(insert(listing_content_rules).values(id='l', company='a', subject='alice', region='NA', marketplace_id='US', sku='x', attribute='item_name', language_tag='en_US', body='{}', version='v', enabled=False, next_at=0, pending_key='key-0'))
            db.execute(insert(ads_rules).values(id='a', company='a', subject='alice', region='NA', profile_id='1', currency='USD', body='{}', version='v', enabled=False, next_at=0, pending_job=ads))
        self.assertEqual(self.batch(dry_run=False, company='a').jobs, 0)
        self.assertEqual(self.batch(dry_run=False, company='b').jobs, 1)
        self.assertEqual(self.store.get_job('alice', listing)['result'], None)
        self.assertEqual(self.store.get_job('bob', other)['result'], REDACTED)

    def test_enabled_rule_evidence_is_preserved(self):
        ident = self.job()
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == ident).values(payload=json.dumps({'_ads_rule': {'id': 'a'}})))
            db.execute(insert(ads_rules).values(id='a', company='a', subject='alice', region='NA', profile_id='1', currency='USD', body='{}', version='v', enabled=True, next_at=0))
        self.assertEqual(self.batch(dry_run=False).jobs, 0)

    def test_expired_oauth_cleanup_keeps_live_family_replay_evidence(self):
        with self.store.engine.begin() as db:
            for family, expires in [('live', self.now+100), ('old', self.now-100000)]:
                db.execute(insert(oauth_families).values(id=family, expires=expires, revoked=True))
                for i in range(3):
                    db.execute(insert(oauth_tokens).values(hash=f'{family}{i}', family=family, kind='refresh', client_id='client', subject='alice', scopes='[]', resource='resource', body='{}', expires=self.now-100000, used=True))
            db.execute(insert(oauth_flows).values(hash='oldflow', client_id='c', body='secret', stage='done', expires=self.now-100000))
        self.assertEqual(self.batch(company='a').oauth_tokens, 0)
        preview = self.batch(limit=2)
        self.assertEqual((preview.oauth_tokens, preview.oauth_families, preview.oauth_flows), (2, 0, 1))
        self.assertEqual(self.count(oauth_tokens), 6)
        self.batch(dry_run=False, limit=2)
        final = self.batch(dry_run=False, limit=2)
        self.assertEqual((final.oauth_tokens, final.oauth_families), (1, 1))
        self.assertEqual(self.count(oauth_tokens), 3)
        self.assertEqual(self.count(oauth_families), 1)

    def test_concurrent_operators_scrub_once(self):
        for _ in range(8):
            self.job()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.batch(dry_run=False), range(2)))
        self.assertEqual(sum(r.jobs for r in results), 8)
        self.assertEqual(self.count(retention_tombstones), 8)
        self.assertIsNone(self.store.claim())

    def test_budget_rule_and_write_started_evidence_is_preserved(self):
        planner, child, ambiguous = self.job(), self.job(), self.job()
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == planner).values(kind='ads_budget_rule'))
            db.execute(update(jobs).where(jobs.c.id == child).values(payload=json.dumps({'_budget_rule': {'id': 'b'}})))
            db.execute(update(runtime).where(runtime.c.job_id == ambiguous).values(write_started=True))
        self.assertEqual(self.batch(dry_run=False).jobs, 0)
        self.assertEqual(self.count(job_events), 3)
        self.assertEqual(self.count(operation_state), 3)

    def test_purge_requires_operator_and_cannot_cross_scope(self):
        ident = self.job()
        with self.assertRaises(PermissionError):
            purge_batch(self.store, dry_run=False)
        with self.assertRaises(PermissionError):
            purge_batch(self.store, dry_run=False, company='a', operator_subject='alice')
        with self.assertRaises(LookupError):
            self.batch(dry_run=False, company='missing')
        self.assertNotEqual(self.store.get_job('alice', ident)['payload'], REDACTED)

    def test_batch_and_clock_validation(self):
        for kwargs in ({'limit': 0}, {'limit': True}, {'dry_run': 1}, {'now': float('nan')}, {'company': ''}, {'policy': False}, {'policy': {}}, {'policy': 0}):
            with self.assertRaises(ValueError):
                purge_batch(self.store, **kwargs)
        for seconds in (0, -1, float('inf'), True):
            with self.assertRaises(ValueError):
                RetentionPolicy(job_seconds=seconds)


if __name__ == '__main__':
    unittest.main()
