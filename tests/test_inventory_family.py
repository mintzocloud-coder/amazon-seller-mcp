"""Nested inventory requests must never become arbitrary request proxies."""
import unittest
from seller_backend.inventory_family import inventory_items


class InventoryFamilyTests(unittest.TestCase):
    def row(self, uri='/inventory/fetch?locationId=loc&skuId=sku'):
        return {'method': 'POST', 'uri': uri, 'body': {'marketplaceAttributes': {
            'marketplaceId': 'ATVPDKIKX0DER', 'channelName': 'MFN'}}}

    def test_fetch_classification(self):
        self.assertFalse(inventory_items({'requests': [self.row()]})[0]['update'])

    def test_foreign_and_ambiguous_nested_routes_rejected(self):
        for uri in ['https://example.com/inventory/fetch?locationId=x&skuId=y',
                    '//example.com/inventory/fetch?locationId=x&skuId=y',
                    '/inventory/../fetch?locationId=x&skuId=y',
                    '/inventory/fetch?locationId=x&locationId=y',
                    '/inventory/fetch?locationId=x&skuId=y&extra=z']:
            with self.subTest(uri=uri), self.assertRaises(ValueError):
                inventory_items({'requests': [self.row(uri)]})

    def test_duplicate_resource_and_missing_sequence_rejected(self):
        with self.assertRaises(ValueError):
            inventory_items({'requests': [self.row(), self.row()]})
        row = self.row('/inventory/update?locationId=loc&skuId=sku')
        row['body']['quantity'] = 5
        with self.assertRaises(ValueError):inventory_items({'requests': [row]})
        row['body']['clientSequenceNumber'] = 12
        self.assertTrue(inventory_items({'requests': [row]})[0]['update'])
