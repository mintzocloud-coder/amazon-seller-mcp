import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
from seller_backend.store import Store
from seller_backend.quota import reserve


class QuotaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'quota.db'),Fernet.generate_key())
        self.store.initialize()

    def tearDown(self):
        self.store.engine.dispose();self.tmp.cleanup()

    def test_burst_refill(self):
        self.assertEqual(reserve(self.store.engine,[('seller',0.5,2)],100),0)
        self.assertEqual(reserve(self.store.engine,[('seller',0.5,2)],100),0)
        self.assertEqual(reserve(self.store.engine,[('seller',0.5,2)],100),2)
        self.assertEqual(reserve(self.store.engine,[('seller',0.5,2)],102),0)

    def test_app_quota_shared_across_sellers(self):
        self.assertEqual(reserve(self.store.engine,[('alice',1,2),('app',1,1)],100),0)
        self.assertEqual(reserve(self.store.engine,[('bob',1,2),('app',1,1)],100),1)
        self.assertEqual(reserve(self.store.engine,[('bob',1,2)],100),0)

    def test_invalid_config(self):
        with self.assertRaises(ValueError): reserve(self.store.engine,[('x',0,1)],100)
