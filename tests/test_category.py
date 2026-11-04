import unittest
from decimal import Decimal

from seller_backend import category as cat
from seller_backend.errors import Rejected


def row(asin, brand=None, rank=None, offers=1, sellers=1, price=None, currency='USD'):
    return {'asin': asin, 'brand': brand, 'best_sales_rank': rank, 'offer_count': offers,
            'seller_count': sellers, 'lowest_price': price, 'currency': currency}


class ValidationTests(unittest.TestCase):
    def test_date_range(self):
        self.assertEqual(cat.validate_date_range('LAST_30_DAYS'), 'LAST_30_DAYS')
        self.assertIsNone(cat.validate_date_range(None))
        with self.assertRaises(ValueError):
            cat.validate_date_range('LAST_YEAR')

    def test_fulfillment_model(self):
        self.assertEqual(cat.validate_fulfillment_model('FBM'), 'FBM')
        with self.assertRaises(ValueError):
            cat.validate_fulfillment_model('DROPSHIP')

    def test_sample_size(self):
        self.assertEqual(cat.validate_sample_size(None), 10)
        self.assertEqual(cat.validate_sample_size(20), 20)
        with self.assertRaises(ValueError):
            cat.validate_sample_size(21)
        with self.assertRaises(ValueError):
            cat.validate_sample_size(True)

    def test_keywords(self):
        self.assertEqual(cat.validate_category_keywords(['a', 'b']), ['a', 'b'])
        with self.assertRaises(ValueError):
            cat.validate_category_keywords([])
        with self.assertRaises(ValueError):
            cat.validate_category_keywords(['a'] * 11)
        with self.assertRaises(ValueError):
            cat.validate_category_keywords(['a', 'a'])


class OfferNormalizationTests(unittest.TestCase):
    def test_sellers_extracted(self):
        data = {'payload': {'Offers': [
            {'SellerId': 'S1', 'ListingPrice': {'Money': {'CurrencyCode': 'USD', 'Amount': '10.00'}}},
            {'SellerId': 'S2', 'ListingPrice': {'Money': {'CurrencyCode': 'USD', 'Amount': '12.00'}}},
            {'SellerId': 'S1', 'ListingPrice': {'Money': {'CurrencyCode': 'USD', 'Amount': '11.00'}}},
        ], 'Summary': {'TotalOfferCount': 3}}}
        out = cat.normalize_category_offers(data, 'B000000001')
        self.assertEqual(out['offer_count'], 3)
        self.assertEqual(out['seller_ids'], ['S1', 'S2'])
        self.assertEqual(out['seller_count'], 2)
        self.assertEqual(out['lowest_price'], Decimal('10.00'))

    def test_mixed_currency_fails(self):
        data = {'payload': {'Offers': [
            {'SellerId': 'S1', 'ListingPrice': {'Money': {'CurrencyCode': 'USD', 'Amount': '10.00'}}},
            {'SellerId': 'S2', 'ListingPrice': {'Money': {'CurrencyCode': 'EUR', 'Amount': '9.00'}}},
        ], 'Summary': {'TotalOfferCount': 2}}}
        with self.assertRaises(ValueError):
            cat.normalize_category_offers(data, 'B000000001')


class SummaryTests(unittest.TestCase):
    def test_distributions_and_brands(self):
        rows = [row('B000000001', 'Acme', 5, 3, 2, Decimal('10.00')),
                row('B000000002', 'Acme', 15, 1, 1, Decimal('20.00')),
                row('B000000003', 'Other', 25, 2, 2, Decimal('30.00'))]
        out = cat.summarize_sample_rows(rows)
        self.assertEqual(out['sample_size'], 3)
        self.assertEqual(out['sales_rank']['median'], 15)
        self.assertEqual(out['lowest_price']['min'], '10.00')
        self.assertEqual(out['lowest_price']['currency'], 'USD')
        self.assertEqual(out['brands']['distinct_brands_in_sample'], 2)
        self.assertEqual(out['brands']['top_brand'], 'Acme')
        self.assertIn('not a category census', out['sample_basis'])

    def test_mixed_currency_rows_fail(self):
        rows = [row('B000000001', price=Decimal('10.00'), currency='USD'),
                row('B000000002', price=Decimal('9.00'), currency='EUR')]
        with self.assertRaises(ValueError):
            cat.summarize_sample_rows(rows)


class FeedbackNormalizationTests(unittest.TestCase):
    def test_return_topics(self):
        data = {'payload': {'browseNodeId': '123', 'topics': [
            {'topic': 'Too small', 'browseNodeMetrics': {'mentions': 7}},
            {'topic': 'Defective'}]}}
        out = cat.normalize_feedback_topics(data, 'returns')
        self.assertEqual(out[0]['topic'], 'Too small')
        self.assertEqual(out[0]['metrics'], {'mentions': 7})
        self.assertIsNone(out[1]['metrics'])

    def test_review_topics(self):
        data = {'payload': {'topics': {'positiveTopics': [{'topic': 'Soft'}],
                                       'negativeTopics': [{'topic': 'Thin'}]}}}
        out = cat.normalize_feedback_topics(data, 'reviews')
        self.assertEqual(out['positive_topics'][0]['topic'], 'Soft')
        self.assertEqual(out['negative_topics'][0]['topic'], 'Thin')

    def test_invalid_feedback_shape(self):
        with self.assertRaises(Rejected):
            cat.normalize_feedback_topics({'payload': {'topics': 'nope'}}, 'returns')
        with self.assertRaises(Rejected):
            cat.normalize_browse_node({'payload': {}})

    def test_return_trends_passthrough(self):
        data = {'payload': {'returnTrends': [{'topic': 'Too small', 'trendMetrics': [{'t': 1}]}]}}
        out = cat.normalize_feedback_trends(data)
        self.assertEqual(out[0]['topic'], 'Too small')
        self.assertEqual(out[0]['points'], [{'t': 1}])

    def test_unavailable_entries(self):
        entries = cat.unavailable_entries('return_ratio', 'search_volume')
        self.assertTrue(all(e['status'] == 'UNAVAILABLE' for e in entries))
        self.assertEqual(entries[0]['metric'], 'return_ratio')


if __name__ == '__main__':
    unittest.main()
