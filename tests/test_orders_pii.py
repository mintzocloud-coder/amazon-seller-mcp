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


if __name__ == '__main__':
    unittest.main()
