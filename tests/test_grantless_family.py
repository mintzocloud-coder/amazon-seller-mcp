"""Focused grantless-family authority regressions (run in combined test phase)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from cryptography.fernet import Fernet

from seller_backend.errors import Blocked, Rejected
from seller_backend.grantless_family import (authorize, fence, is_grantless,
                                               job_is_grantless, scope)
from seller_backend.store import Store


POLICY = {'grantless': True, 'grantless_scope': 'sellingpartnerapi::notifications',
          'authority': 'operator'}
ENTRY = {'provider': 'seller'}
PAYLOAD = {'group': 'seller_api_notifications',
           'operation': 'GET /notifications/v1/destinations', 'region': 'NA'}


class GrantlessFamilyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store('sqlite:///' + str(Path(tmp.name) / 'grantless.db'),
                           Fernet.generate_key())
        self.addCleanup(self.store.engine.dispose)
        self.store.initialize()
        self.store.provision('operator', 'company', admin=True)
        self.store.provision('member', 'company')
        self.config = SimpleNamespace(seller_id='lwa-client-id')

    def test_operator_needs_no_seller_connection_or_refresh_token(self):
        authority = authorize(self.store, self.config, 'operator', PAYLOAD, ENTRY, POLICY)
        self.assertEqual('sellingpartnerapi::notifications', authority.scope)
        self.assertTrue(authority.external_id.startswith('grantless:'))
        self.assertNotIn('lwa-client-id', authority.external_id)
        with self.assertRaises(LookupError):
            self.store.token('operator', 'seller', 'NA')

    def test_non_operator_and_tenant_scoped_payload_are_rejected(self):
        with self.assertRaises(PermissionError):
            authorize(self.store, self.config, 'member', PAYLOAD, ENTRY, POLICY)
        scoped = dict(PAYLOAD, query={'marketplaceIds': ['ATVPDKIKX0DER']})
        with self.assertRaises(PermissionError):
            authorize(self.store, self.config, 'operator', scoped, ENTRY, POLICY)

    def test_policy_must_pin_an_allowlisted_scope(self):
        with self.assertRaises(Blocked):
            scope({'grantless': True, 'authority': 'operator'})
        with self.assertRaises(Blocked):
            scope({'grantless': True, 'authority': 'operator',
                   'grantless_scope': 'caller-selected'})
        with self.assertRaises(Blocked):
            scope({'grantless': True, 'authority': 'seller',
                   'grantless_scope': 'sellingpartnerapi::notifications'})

    def test_fence_detects_revoked_operator_authority(self):
        expected = authorize(self.store, self.config, 'operator', PAYLOAD, ENTRY, POLICY)
        # A different subject cannot inherit the queued operator's app authority.
        with self.assertRaises(Rejected):
            fence(self.store, self.config, 'member', PAYLOAD, ENTRY, POLICY, expected)

    def test_catalog_resolution_marks_only_grantless_operations(self):
        self.assertTrue(job_is_grantless(PAYLOAD))
        self.assertFalse(job_is_grantless({'group': 'seller_api_reports',
            'operation': 'GET /reports/2021-06-30/reports', 'region': 'NA'}))
        self.assertTrue(is_grantless(POLICY))


if __name__ == '__main__':
    unittest.main()
