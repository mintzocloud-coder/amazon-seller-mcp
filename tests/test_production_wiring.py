import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
from seller_backend.store import Store
from seller_backend.quota import reserve_window


class ProductionStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'p.db'),Fernet.generate_key())
        self.store.initialize();self.store.provision('alice','a');self.store.provision('bob','b')
        self.store.connect('alice','seller','NA','seller-a','refresh')

    def tearDown(self):self.store.engine.dispose();self.tmp.cleanup()

    def test_profile_mapping_is_company_scoped_and_disconnect_sensitive(self):
        self.store.bind_ads_profile('alice','NA','123','US-ID','USD','seller-a')
        self.assertIn('123',self.store.allowed_ads_profiles('alice','NA'))
        self.assertEqual(self.store.allowed_ads_profiles('bob','NA'),{})
        self.store.disconnect('alice','seller','NA')
        self.assertEqual(self.store.allowed_ads_profiles('alice','NA'),{})

    def test_exact_feed_rolling_window(self):
        for _ in range(5):self.assertEqual(reserve_window(self.store.engine,'account',now=100),0)
        self.assertEqual(reserve_window(self.store.engine,'account',now=200),200)
        self.assertEqual(reserve_window(self.store.engine,'other',now=200),0)
        self.assertEqual(reserve_window(self.store.engine,'account',now=400),0)

    def test_report_planning_phase_does_not_bypass_automation_pause(self):
        from sqlalchemy import update
        from seller_backend.store import runtime
        from seller_backend.errors import Blocked
        self.store.connect('alice','ads','NA','company:a','ads-refresh')
        ident=self.store.enqueue('alice','ads_rule',{'region':'NA'},'planner',True)
        with self.store.engine.begin() as db:
            db.execute(update(runtime).where(runtime.c.job_id==ident).values(phase='reconcile'))
        job=self.store.claim(ident)
        self.store.set_enabled('alice',False)
        with self.assertRaises(Blocked):self.store.guard(job)
