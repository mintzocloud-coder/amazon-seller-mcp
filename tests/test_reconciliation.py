import asyncio
import json
import tempfile
import time
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
from sqlalchemy import insert, select, update
from seller_backend.reconciliation import Reconciliation
from seller_backend.store import Store, jobs, runtime, outbox, operation_state, job_events
from seller_backend.worker import Worker


class ReadsOnly:
    def __init__(self):
        self.calls = []
        self.attributes = {'item_name': [{'value': 'New', 'marketplace_id': 'US'}]}
        self.on_read = None
        self.entered = None
        self.release = None
        self.ads_results = [{'index': 0, 'status': 'succeeded'}]

    async def get_listing(self, subject, payload):
        self.calls.append(('get_listing', subject))
        if self.on_read:
            self.on_read()
        if self.entered:
            self.entered.set()
            await self.release.wait()
        return {'attributes': self.attributes}

    async def ads_verify(self, subject, payload):
        self.calls.append(('ads_verify', subject))
        return {'results': self.ads_results}

    async def ads_verify_create(self, subject, payload, prior):
        self.calls.append(('ads_verify_create', subject))
        return True


class ReconciliationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'jobs.db'), Fernet.generate_key())
        self.store.initialize()
        self.store.provision('operator', 'ops', admin=True)
        self.store.provision('alice', 'a')
        self.store.provision('bob', 'b')
        self.store.connect('alice', 'seller', 'NA', 'seller-a', 'refresh')
        self.store.connect('alice', 'ads', 'NA', 'ads-a', 'refresh')
        self.remote = ReadsOnly()
        self.reconcile = Reconciliation(self.store, self.remote)
        self.payload = {'region': 'NA', 'marketplace_id': 'US', 'sku': 'private-sku',
            'product_type': 'PRODUCT', 'patches': [{'op': 'replace', 'path': '/attributes/item_name',
                'value': [{'value': 'New', 'marketplace_id': 'US'}]}], 'expected': 'before-fingerprint'}

    def tearDown(self):
        self.store.engine.dispose()
        self.tmp.cleanup()

    def job(self, kind='listing_patch', payload=None, prior=None):
        job_id = self.store.enqueue('alice', kind, payload or self.payload, str(time.time_ns()), False)
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == job_id).values(status='needs_reconciliation',
                result=json.dumps(prior) if prior is not None else None))
            db.execute(update(runtime).where(runtime.c.job_id == job_id).values(write_started=True))
        return job_id

    def saved(self, job_id):
        return self.store.get_job('alice', job_id)

    async def test_verified_listing_never_resends_and_uses_persisted_actor(self):
        job_id = self.job()
        result = await self.reconcile.reconcile('operator', 'a', job_id)
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(self.remote.calls, [('get_listing', 'alice')])
        self.assertNotIn('private-sku', json.dumps(result))
        self.assertNotIn('attributes', json.dumps(result))
        self.assertEqual((await Worker(self.store, self.remote).run(job_id))['status'], 'idle')

    async def test_accepted_is_not_verified(self):
        job_id = self.job(prior={'accepted': True, 'submission_id': 'durable-id'})
        self.remote.attributes = {}
        result = await self.reconcile.reconcile('operator', 'a', job_id)
        self.assertEqual(result['status'], 'needs_reconciliation')
        self.assertIn('durable-id', self.saved(job_id)['result'])

    async def test_global_admin_and_explicit_company_are_required(self):
        job_id = self.job()
        for subject in ('alice', 'bob', 'unknown'):
            with self.assertRaises(PermissionError):
                await self.reconcile.reconcile(subject, 'a', job_id)
        with self.assertRaises(LookupError):
            await self.reconcile.reconcile('operator', 'b', job_id)
        self.assertEqual(self.remote.calls, [])

    async def test_concurrent_operators_and_workers_cannot_claim(self):
        job_id = self.job()
        self.remote.entered, self.remote.release = asyncio.Event(), asyncio.Event()
        first = asyncio.create_task(self.reconcile.reconcile('operator', 'a', job_id))
        await self.remote.entered.wait()
        duplicate = await self.reconcile.reconcile('operator', 'a', job_id)
        self.assertEqual(duplicate['status'], 'running')
        self.assertIsNone(self.store.claim(job_id))
        self.remote.release.set()
        self.assertEqual((await first)['status'], 'succeeded')
        self.assertEqual(len(self.remote.calls), 1)

    async def test_expired_read_lease_cannot_settle(self):
        job_id = self.job()
        def expire():
            with self.store.engine.begin() as db:
                db.execute(update(jobs).where(jobs.c.id == job_id).values(lease_until=0))
        self.remote.on_read = expire
        result = await self.reconcile.reconcile('operator', 'a', job_id)
        self.assertEqual(result['evidence']['code'], 'reconciliation_lease_lost')
        self.assertEqual(self.saved(job_id)['status'], 'running')
        self.store.recover_expired()
        with self.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(runtime.c.phase).where(runtime.c.job_id == job_id)), 'reconcile')
        self.assertEqual(self.saved(job_id)['status'], 'submitted')

    async def test_unknown_ids_never_execute_or_queue(self):
        for kind in ('bulk_feed', 'create_report', 'ads_report', 'ads_create'):
            job_id = self.job(kind)
            with self.store.engine.connect() as db:
                before = len(db.execute(select(outbox).where(outbox.c.job_id == job_id)).all())
            result = await self.reconcile.reconcile('operator', 'a', job_id)
            self.assertEqual(result['status'], 'needs_reconciliation')
            with self.store.engine.connect() as db:
                self.assertEqual(len(db.execute(select(outbox).where(outbox.c.job_id == job_id)).all()), before)
        self.assertEqual(self.remote.calls, [])

    async def test_known_complete_feed_checkpoint_schedules_only_reconcile(self):
        job_id = self.job('bulk_feed')
        checkpoint = {'feed_id': 'feed-1', 'document_id': 'doc-1', 'uploaded': True,
                      'submission_state': 'accepted'}
        with self.store.engine.begin() as db:
            db.execute(insert(operation_state).values(job_id=job_id,
                secret=self.store.cipher.encrypt(json.dumps(checkpoint).encode()).decode()))
        result = await self.reconcile.reconcile('operator', 'a', job_id)
        self.assertEqual(result['status'], 'submitted')
        with self.store.engine.connect() as db:
            saved_runtime = db.execute(select(runtime).where(runtime.c.job_id == job_id)).mappings().one()
            task = db.execute(select(outbox).where(outbox.c.job_id == job_id,
                outbox.c.generation == saved_runtime['generation'])).mappings().one()
        self.assertEqual(saved_runtime['phase'], 'reconcile')
        self.assertFalse(saved_runtime['write_started'])
        self.assertEqual(task['status'], 'pending')
        self.assertEqual(self.remote.calls, [])

    async def test_feed_id_without_document_upload_checkpoint_is_unresolved(self):
        job_id = self.job('bulk_feed')
        with self.store.engine.begin() as db:
            db.execute(insert(operation_state).values(job_id=job_id, secret=self.store.cipher.encrypt(
                json.dumps({'feed_id': 'feed-1', 'submission_state': 'accepted'}).encode()).decode()))
        self.assertEqual((await self.reconcile.reconcile('operator', 'a', job_id))['status'], 'needs_reconciliation')

    async def test_ads_updates_require_all_current_values(self):
        job_id = self.job('ads_update', {'region': 'NA', 'profile_id': '123', 'entity': 'keywords',
            'changes': [{'keywordId': '10', 'bid': '1.00'}]})
        self.remote.ads_results = [{'index': 0, 'status': 'submitted'}]
        self.assertEqual((await self.reconcile.reconcile('operator', 'a', job_id))['status'], 'needs_reconciliation')
        self.remote.ads_results = [{'index': 0, 'status': 'succeeded'}]
        self.assertEqual((await self.reconcile.reconcile('operator', 'a', job_id))['status'], 'succeeded')
        self.assertEqual(self.remote.calls, [('ads_verify', 'alice'), ('ads_verify', 'alice')])

    async def test_known_created_entity_verified_by_read_only(self):
        job_id = self.job('ads_create', prior={'ads_outcomes': {'results': [
            {'index': 0, 'status': 'submitted', 'entity_id': '123'}]}})
        self.assertEqual((await self.reconcile.reconcile('operator', 'a', job_id))['status'], 'succeeded')
        self.assertEqual(self.remote.calls, [('ads_verify_create', 'alice')])

    async def test_audit_is_sanitized(self):
        job_id = self.job()
        await self.reconcile.reconcile('operator', 'a', job_id)
        with self.store.engine.connect() as db:
            events = db.scalars(select(job_events.c.evidence).where(job_events.c.job_id == job_id,
                job_events.c.event == 'operator_reconcile')).all()
        self.assertTrue(events)
        self.assertNotIn('private-sku', json.dumps(events))
        self.assertNotIn('refresh', json.dumps(events))

    async def test_corrupt_durable_evidence_stays_quarantined_without_reads(self):
        for payload, prior in (('not-json', '{}'), ('[]', '{}'), ('{}', '[]')):
            job_id = self.job()
            with self.store.engine.begin() as db:
                db.execute(update(jobs).where(jobs.c.id == job_id).values(payload=payload, result=prior))
            answer = await self.reconcile.reconcile('operator', 'a', job_id)
            self.assertEqual(answer['evidence']['code'], 'durable_evidence_invalid')
            self.assertEqual(answer['status'], 'needs_reconciliation')
        self.assertEqual(self.remote.calls, [])

    async def test_malformed_created_entity_evidence_stays_quarantined(self):
        for outcomes in (None, [], {'results': None}, {'results': [None]}, {'results': 'x'}):
            job_id = self.job('ads_create', prior={'ads_outcomes': outcomes})
            answer = await self.reconcile.reconcile('operator', 'a', job_id)
            self.assertEqual(answer['evidence']['code'], 'durable_created_entity_id_unavailable')
            self.assertEqual(answer['status'], 'needs_reconciliation')
        self.assertEqual(self.remote.calls, [])

    async def test_nonobject_feed_checkpoint_stays_quarantined(self):
        job_id = self.job('bulk_feed')
        with self.store.engine.begin() as db:
            db.execute(insert(operation_state).values(job_id=job_id,
                secret=self.store.cipher.encrypt(b'[]').decode()))
        answer = await self.reconcile.reconcile('operator', 'a', job_id)
        self.assertEqual(answer['evidence']['code'], 'durable_feed_checkpoint_unavailable')
        self.assertEqual(answer['status'], 'needs_reconciliation')
        self.assertEqual(self.remote.calls, [])

    async def test_standing_ads_and_budget_markers_settle_with_new_read_lease(self):
        from tests.test_ads_rules import AdsRulesTests, NOW as ADS_NOW
        from tests.test_budget_rules import BudgetRulesTests, NOW as BUDGET_NOW
        for case_type, reserved_at in ((AdsRulesTests, ADS_NOW), (BudgetRulesTests, BUDGET_NOW)):
            fixture = case_type()
            fixture.setUp()
            try:
                fixture.store.provision('operator', 'ops', admin=True)
                saved, _, _, _, planned = fixture.ready()
                child = fixture.child(planned)
                fixture.rules.reserve_update('alice', planned['payload'], child['id'],
                    now=reserved_at, lease=child['lease'])
                fixture.store.guard(child, mark_write=True)
                fixture.store.finish(child, 'needs_reconciliation', {'code': 'uncertain_write'})
                table = getattr(fixture.module, 'ads_rules', None)
                if table is None:
                    table = fixture.module.budget_rules
                with fixture.store.engine.connect() as db:
                    before = db.execute(select(table).where(table.c.id == saved['id'])).mappings().one()
                    self.assertEqual(before['pending_lease'], child['lease'])
                result = await Reconciliation(fixture.store, self.remote).reconcile(
                    'operator', 'a', child['id'])
                self.assertEqual(result['status'], 'succeeded')
                with fixture.store.engine.connect() as db:
                    after = db.execute(select(table).where(table.c.id == saved['id'])).mappings().one()
                    self.assertIsNone(after['pending_job'])
                    self.assertIsNone(after['pending_lease'])
                    self.assertIsNotNone(after['last_applied'])
            finally:
                fixture.doCleanups()

    async def test_standing_marker_cannot_clear_reservation_on_unmatched_read(self):
        from tests.test_budget_rules import BudgetRulesTests, NOW
        fixture = BudgetRulesTests()
        fixture.setUp()
        try:
            fixture.store.provision('operator', 'ops', admin=True)
            saved, _, _, _, planned = fixture.ready()
            child = fixture.child(planned)
            fixture.rules.reserve_update('alice', planned['payload'], child['id'], now=NOW, lease=child['lease'])
            fixture.store.guard(child, mark_write=True)
            fixture.store.finish(child, 'needs_reconciliation', {'code': 'uncertain_write'})
            self.remote.ads_results = [{'index': 0, 'status': 'submitted'}]
            result = await Reconciliation(fixture.store, self.remote).reconcile('operator', 'a', child['id'])
            self.assertEqual(result['status'], 'needs_reconciliation')
            table = fixture.module.budget_rules
            with fixture.store.engine.connect() as db:
                self.assertEqual(db.scalar(select(table.c.pending_job).where(table.c.id == saved['id'])), child['id'])
        finally:
            fixture.doCleanups()

    async def test_crash_after_fenced_rule_settlement_cannot_replay_write(self):
        from tests.test_budget_rules import BudgetRulesTests, NOW
        fixture = BudgetRulesTests()
        fixture.setUp()
        try:
            fixture.store.provision('operator', 'ops', admin=True)
            saved, _, _, _, planned = fixture.ready()
            child = fixture.child(planned)
            fixture.rules.reserve_update('alice', planned['payload'], child['id'], now=NOW, lease=child['lease'])
            fixture.store.guard(child, mark_write=True)
            fixture.store.finish(child, 'needs_reconciliation', {'code': 'uncertain_write'})
            reconciler = Reconciliation(fixture.store, self.remote)
            authorize = reconciler._authorize
            calls = 0
            def crash_before_completion(db, subject, company):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise RuntimeError('simulated operator process interruption')
                return authorize(db, subject, company)
            reconciler._authorize = crash_before_completion
            with self.assertRaises(RuntimeError):
                await reconciler.reconcile('operator', 'a', child['id'])
            table = fixture.module.budget_rules
            with fixture.store.engine.begin() as db:
                self.assertIsNone(db.scalar(select(table.c.pending_job).where(table.c.id == saved['id'])))
                self.assertEqual(db.scalar(select(runtime.c.phase).where(runtime.c.job_id == child['id'])), 'reconcile')
                db.execute(update(jobs).where(jobs.c.id == child['id']).values(lease_until=0))
            fixture.store.recover_expired()
            result = await Worker(fixture.store, self.remote).run(child['id'])
            self.assertNotEqual(result['status'], 'succeeded')
            self.assertEqual(self.remote.calls, [('ads_verify', 'alice')])
        finally:
            fixture.doCleanups()
