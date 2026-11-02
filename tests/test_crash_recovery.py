"""Crash recovery may poll a durably known feed but must never resubmit uncertainty."""
import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
from sqlalchemy import update, select
from seller_backend.store import Store, jobs, runtime


class FeedCrashRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'test.db'),Fernet.generate_key())
        self.store.initialize();self.store.provision('alice','company')
        self.store.connect('alice','seller','NA','seller','refresh')

    def tearDown(self):
        self.store.engine.dispose();self.tmp.cleanup()

    def crash(self,state):
        ident=self.store.enqueue('alice','bulk_feed',{'region':'NA'},'feed-key')
        job=self.store.claim(ident);self.store.guard(job,mark_write=True)
        if state:self.store.checkpoint(job,state)
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id==ident).values(lease_until=0))
        self.assertEqual(self.store.recover_expired(),1)
        with self.store.engine.connect() as db:
            return dict(db.execute(select(jobs.c.status,runtime.c.phase).join(runtime,runtime.c.job_id==jobs.c.id).where(jobs.c.id==ident)).mappings().one())

    def test_known_feed_recovers_to_polling(self):
        row=self.crash({'feed_id':'known-feed','submission_state':'accepted'})
        self.assertEqual(row,{'status':'submitted','phase':'reconcile'})

    def test_intent_without_response_never_resubmits(self):
        row=self.crash({'submission_state':'intent'})
        self.assertEqual(row['status'],'needs_reconciliation')

    def test_identifier_without_accepted_stage_never_resubmits(self):
        row=self.crash({'feed_id':'untrusted'})
        self.assertEqual(row['status'],'needs_reconciliation')
