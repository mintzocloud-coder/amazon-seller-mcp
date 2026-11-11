"""Tests for 329 group B: Orders v0 PII reads ride the RDT grant rule."""
import unittest

from seller_backend import contract_catalog
from seller_backend.family_policies_commerce import POLICIES
from seller_backend.gateway import RDT_REQUIRED_KEYS

PII_KEYS = (
    'GET /orders/v0/orders/{orderId}/address',
    'GET /orders/v0/orders/{orderId}/buyerInfo',
    'GET /orders/v0/orders/{orderId}/orderItems',
    'GET /orders/v0/orders/{orderId}/orderItems/buyerInfo',
)


class OrdersPiiTests(unittest.TestCase):
    def test_pii_reads_require_restricted_token_without_fallback(self):
        for key in PII_KEYS:
            with self.subTest(key=key):
                self.assertIn(key, RDT_REQUIRED_KEYS)
        self.assertIn('GET /orders/v0/orders/{orderId}/regulatedInfo', RDT_REQUIRED_KEYS)

    def test_pii_policies_are_read_only_sensitive_and_redacted(self):
        for key in PII_KEYS:
            with self.subTest(key=key):
                policy = POLICIES['seller_api_orders', key]
                self.assertIs(policy['read_only'], True)
                self.assertIs(policy['sensitive_response'], True)
                self.assertEqual(policy['response_mode'], 'redacted')
                self.assertEqual(policy['authority'], 'seller')
                self.assertGreater(policy['rate'], 0)
                self.assertGreaterEqual(policy['burst'], 1)
                self.assertIn('official_models/', policy['quota_source'])

    def test_pii_operations_resolve_in_the_pinned_catalog(self):
        operations = contract_catalog.operations('seller_api_orders')
        for key in PII_KEYS:
            with self.subTest(key=key):
                self.assertIn(key, operations)
                entry = contract_catalog.get('seller_api_orders', key)
                self.assertEqual(entry['model'], 'models/orders-api-model/ordersV0.json')
                self.assertEqual(entry['provider'], 'seller')

    def test_deprecated_pii_operations_build_only_with_explicit_opt_in(self):
        # 5 Nov 2026 live probe: getOrderAddress failed at contract build
        # ("Deprecated operation is outside rollout") because the pinned v0
        # model marks these four reads deprecated — yet the 2026-01-01
        # model has no PII equivalent, so the block made the deliberate
        # group B wiring uncallable. The catalog opt-in restores it.
        from seller_backend.contracts import ContractError, OperationContract
        for key in PII_KEYS:
            with self.subTest(key=key):
                entry = contract_catalog.get('seller_api_orders', key)
                self.assertIs(entry.get('allow_deprecated'), True)
                contract = contract_catalog.contract(entry)
                self.assertEqual(contract.method, 'GET')
                self.assertEqual(contract.path, key[4:])
                document = contract_catalog._document(entry['document_id'])
                with self.assertRaises(ContractError):
                    OperationContract(document, 'GET', key[4:])

    def test_allow_deprecated_flag_is_narrow(self):
        import json
        from pathlib import Path
        catalog = json.loads((Path(__file__).resolve().parents[1]
                              / 'seller_backend/contract_data/catalog.json').read_text())
        flagged = [(e['group'], e['key']) for e in catalog['entries']
                   if e.get('allow_deprecated')]
        self.assertEqual(len(flagged), 4)
        for key in PII_KEYS:
            self.assertIn(('seller_api_orders', key), flagged)


if __name__ == '__main__':
    unittest.main()
