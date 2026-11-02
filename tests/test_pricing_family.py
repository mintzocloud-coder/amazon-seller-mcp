import unittest
from seller_backend.pricing_family import normalize_pricing_batch, validate_pricing_batch


class PricingFamilyTests(unittest.TestCase):
    operation = 'POST /batches/products/pricing/v0/itemOffers'

    def test_only_exact_get_subrequests_allowed(self):
        row = {'uri': '/products/pricing/v0/items/B000P6Q7MY/offers', 'method': 'GET'}
        validate_pricing_batch(self.operation, {'requests': [row]})
        for change in [{'method': 'DELETE'}, {'uri': '/orders/2026-01-01/orders'},
                       {'headers': {'Authorization': 'token'}}, {'body': {'x': 1}},
                       {'uri': 'https://example.org/path'}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_pricing_batch(self.operation, {'requests': [{**row, **change}]})


class ListingOffersQuotingTests(unittest.TestCase):
    operation = 'POST /batches/products/pricing/v0/listingOffers'

    def test_quoted_sku_validates_and_normalizes_to_encoded_form(self):
        body = {'requests': [{'method': 'GET',
                              'uri': '/products/pricing/v0/listings/COTTON_9_BLOUSE_BLACK_36"/offers'}]}
        validate_pricing_batch(self.operation, body)
        normalized = normalize_pricing_batch(self.operation, body)
        self.assertEqual(
            normalized['requests'][0]['uri'],
            '/products/pricing/v0/listings/COTTON_9_BLOUSE_BLACK_36%22/offers')
        # The caller's body is not mutated, and normalizing twice is stable
        # (the gateway prepares the same payload a second time).
        self.assertIn('36"', body['requests'][0]['uri'])
        validate_pricing_batch(self.operation, normalized)
        self.assertEqual(normalize_pricing_batch(self.operation, normalized), normalized)

    def test_encoded_sku_validates_and_is_unchanged(self):
        body = {'requests': [{'method': 'GET',
                              'uri': '/products/pricing/v0/listings/COTTON_9_BLOUSE_BLACK_36%22/offers'}]}
        validate_pricing_batch(self.operation, body)
        self.assertEqual(normalize_pricing_batch(self.operation, body), body)

    def test_bare_percent_and_bad_escape_still_rejected(self):
        for uri in ['/products/pricing/v0/listings/ABC%/offers',
                    '/products/pricing/v0/listings/ABC%ZZ/offers',
                    '/products/pricing/v0/listings/ABC/DEF/offers',
                    '/products/pricing/v0/listings/ABC?x=1/offers']:
            with self.subTest(uri=uri), self.assertRaises(ValueError):
                validate_pricing_batch(
                    self.operation, {'requests': [{'method': 'GET', 'uri': uri}]})
