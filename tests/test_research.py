import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from seller_backend.errors import Rejected
from seller_backend import research


def catalog_item(**overrides):
    item = {
        'asin': 'B0EXAMPLE1',
        'summaries': [{'marketplaceId': 'ATVPDKIKX0DER', 'itemName': 'Test Widget'}],
        'attributes': {'brand': [{'value': 'Acme'}]},
        'images': [{'marketplaceId': 'ATVPDKIKX0DER',
                    'images': [{'variant': 'MAIN'}, {'variant': 'PT01'}]}],
        'dimensions': [{'marketplaceId': 'ATVPDKIKX0DER',
                        'package': {'height': 5, 'length': 10, 'width': 3}}],
        'relationships': [{'type': 'variation'}],
        'classifications': [{'classificationId': '12345'}],
        'salesRanks': [{'marketplaceId': 'ATVPDKIKX0DER',
                        'classificationRanks': [{'classificationId': '12345', 'rank': 42}]}],
    }
    item.update(overrides)
    return item


class ValidationTests(unittest.TestCase):
    def test_asin_validation(self):
        self.assertEqual(research.validate_asin('B0ABCDEFGH'), 'B0ABCDEFGH')
        for bad in ('short', 'b0abcdefgh', 'B0ABCDEFGH1', '', 123, None, 'B0ABC EFGH'):
            with self.assertRaises(ValueError, msg=repr(bad)):
                research.validate_asin(bad)

    def test_region_marketplace_currency(self):
        self.assertEqual(research.validate_region('NA'), 'NA')
        with self.assertRaises(ValueError):
            research.validate_region('XX')
        self.assertEqual(research.validate_marketplace_id('ATVPDKIKX0DER'), 'ATVPDKIKX0DER')
        with self.assertRaises(ValueError):
            research.validate_marketplace_id('atv!')
        self.assertEqual(research.validate_currency('USD'), 'USD')
        with self.assertRaises(ValueError):
            research.validate_currency('usd')

    def test_money_validation(self):
        self.assertEqual(research.validate_money('29.99', 'price'), Decimal('29.99'))
        self.assertEqual(research.validate_money(10, 'price'), Decimal('10'))
        for bad in (True, None, -1, '1000000001', 'abc', float('nan'), float('inf')):
            with self.assertRaises(ValueError, msg=repr(bad)):
                research.validate_money(bad, 'price')

    def test_keyword_and_asin_lists(self):
        self.assertEqual(research.validate_keywords(['a', 'b']), ['a', 'b'])
        for bad in ([], ['x'] * 21, ['a', 'a'], ['']):
            with self.assertRaises(ValueError, msg=repr(bad)):
                research.validate_keywords(bad)
        self.assertEqual(research.validate_seed_asins(['B0ABCDEFGH']), ['B0ABCDEFGH'])
        with self.assertRaises(ValueError):
            research.validate_seed_asins(['B0ABCDEFGH', 'B0ABCDEFGH'])
        with self.assertRaises(ValueError):
            research.validate_compare_asins(['B0ABCDEFGH'])
        with self.assertRaises(ValueError):
            research.validate_compare_asins(['B0ABCDEFGH'] * 11)
        self.assertEqual(len(research.validate_compare_asins(['B0ABCDEFGH', 'B0ABCDEF12'])), 2)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 10, 29, 12, 0, 0, tzinfo=timezone.utc)

    def snapshot(self, **overrides):
        snap = {'marketplace_id': 'ATVPDKIKX0DER', 'region': 'NA',
                'collected_at': '2026-10-29T11:59:00+00:00'}
        snap.update(overrides)
        return snap

    def test_fresh_snapshot_ok(self):
        research.validate_snapshot(self.snapshot(), 'ATVPDKIKX0DER', 'NA', now=self.now)

    def test_stale_snapshot_rejected(self):
        with self.assertRaises(ValueError):
            research.validate_snapshot(self.snapshot(collected_at='2026-10-29T11:00:00+00:00'),
                                       'ATVPDKIKX0DER', 'NA', now=self.now)

    def test_future_snapshot_rejected(self):
        with self.assertRaises(ValueError):
            research.validate_snapshot(self.snapshot(collected_at='2026-10-29T12:01:00+00:00'),
                                       'ATVPDKIKX0DER', 'NA', now=self.now)

    def test_mismatched_snapshot_rejected(self):
        with self.assertRaises(ValueError):
            research.validate_snapshot(self.snapshot(), 'OTHER', 'NA', now=self.now)
        with self.assertRaises(ValueError):
            research.validate_snapshot(self.snapshot(), 'ATVPDKIKX0DER', 'EU', now=self.now)

    def test_malformed_snapshot_rejected(self):
        with self.assertRaises(ValueError):
            research.validate_snapshot({'marketplace_id': 'ATVPDKIKX0DER', 'region': 'NA'},
                                       'ATVPDKIKX0DER', 'NA', now=self.now)
        with self.assertRaises(ValueError):
            research.validate_snapshot(self.snapshot(collected_at='not-a-time'),
                                       'ATVPDKIKX0DER', 'NA', now=self.now)


class NormalizationTests(unittest.TestCase):
    def test_catalog_item_full(self):
        out = research.normalize_catalog_item(catalog_item())
        self.assertEqual(out['asin'], 'B0EXAMPLE1')
        self.assertEqual(out['title'], 'Test Widget')
        self.assertEqual(out['brand'], 'Acme')
        self.assertEqual(out['image_count'], 2)
        self.assertEqual(out['dimensions'], {'height': 5, 'length': 10, 'width': 3})
        self.assertEqual(out['relationship_count'], 1)
        self.assertEqual(out['classification_ids'], ['12345'])
        self.assertEqual(out['sales_ranks'], [{'rank': 42, 'category': '12345'}])
        self.assertIn('summaries', out['present_sections'])

    def test_catalog_item_missing_sections_stay_missing(self):
        out = research.normalize_catalog_item({'asin': 'B0EXAMPLE1'})
        self.assertIsNone(out['title'])
        self.assertIsNone(out['brand'])
        self.assertEqual(out['image_count'], 0)
        self.assertIsNone(out['dimensions'])
        self.assertEqual(out['sales_ranks'], [])
        self.assertEqual(out['present_sections'], [])

    def test_catalog_item_bad_shape_rejected(self):
        with self.assertRaises(Rejected):
            research.normalize_catalog_item({'asin': 'bad'})
        with self.assertRaises(Rejected):
            research.normalize_catalog_item('nope')

    def test_offers_normalization(self):
        data = {'payload': {'Offers': [
            {'ListingPrice': {'Money': {'CurrencyCode': 'USD', 'Amount': '19.99'}}},
            {'ListingPrice': {'Money': {'CurrencyCode': 'USD', 'Amount': '24.50'}}},
        ], 'Summary': {'TotalOfferCount': 2}}}
        out = research.normalize_offers(data, 'B0EXAMPLE1')
        self.assertEqual(out['offer_count'], 2)
        self.assertEqual(out['currency'], 'USD')
        self.assertEqual(out['lowest_price'], Decimal('19.99'))

    def test_offers_mixed_currency_fails_closed(self):
        data = {'Offers': [
            {'ListingPrice': {'Money': {'CurrencyCode': 'USD', 'Amount': '19.99'}}},
            {'ListingPrice': {'Money': {'CurrencyCode': 'EUR', 'Amount': '18.00'}}},
        ]}
        with self.assertRaises(ValueError):
            research.normalize_offers(data, 'B0EXAMPLE1')

    def test_offers_missing_shape_rejected(self):
        with self.assertRaises(Rejected):
            research.normalize_offers({'payload': {}}, 'B0EXAMPLE1')

    def test_fee_estimate(self):
        data = {'payload': {'FeesEstimateResult': {'FeesEstimate': {
            'TotalFeesEstimate': {'Money': {'CurrencyCode': 'USD', 'Amount': '5.50'}}}}}}
        out = research.normalize_fee_estimate(data, 'USD')
        self.assertEqual(out['estimated_fees'], Decimal('5.50'))
        with self.assertRaises(ValueError):
            research.normalize_fee_estimate(data, 'EUR')
        with self.assertRaises(Rejected):
            research.normalize_fee_estimate({'payload': {}}, 'USD')


class ProfitabilityTests(unittest.TestCase):
    def test_hand_computed(self):
        out = research.calculate_profitability('29.99', '10.00', '2.50', ['1.00'], '5.50')
        self.assertEqual(out['total_cost'], Decimal('13.50'))
        self.assertEqual(out['contribution'], Decimal('10.99'))
        self.assertEqual(out['margin_pct'], Decimal('36.65'))
        self.assertEqual(out['break_even_price'], Decimal('19.00'))
        self.assertTrue(out['break_even_approximate'])

    def test_zero_price_rejected(self):
        with self.assertRaises(ValueError):
            research.calculate_profitability('0', '1', '1', [], '1')

    def test_negative_cost_rejected(self):
        with self.assertRaises(ValueError):
            research.calculate_profitability('10', '-1', '1', [], '1')


class FactorTests(unittest.TestCase):
    def test_demand_mapping(self):
        self.assertEqual(research.demand_value([{'rank': 42}]), 90.0)
        self.assertEqual(research.demand_value([{'rank': 5000}]), 60.0)
        self.assertEqual(research.demand_value([{'rank': 500000}]), 25.0)
        self.assertIsNone(research.demand_value([]))
        self.assertIsNone(research.demand_value([{'rank': -3}]))

    def test_competition_mapping(self):
        self.assertEqual(research.competition_value(1), 90.0)
        self.assertEqual(research.competition_value(8), 55.0)
        self.assertEqual(research.competition_value(30), 20.0)
        self.assertIsNone(research.competition_value(None))
        with self.assertRaises(ValueError):
            research.competition_value(-1)

    def test_price_room_mapping(self):
        self.assertEqual(research.price_room_value('20', '25'), 90.0)
        self.assertEqual(research.price_room_value('25', '25'), 60.0)
        self.assertEqual(research.price_room_value('30', '25'), 25.0)
        self.assertIsNone(research.price_room_value(None, '25'))
        self.assertIsNone(research.price_room_value('20', None))

    def test_margin_mapping(self):
        self.assertEqual(research.margin_value(Decimal('30')), 75.0)
        self.assertEqual(research.margin_value(Decimal('-5')), 10.0)
        self.assertIsNone(research.margin_value(None))

    def test_listing_quality_gaps(self):
        self.assertEqual(research.listing_quality_value(5, True, True), 100.0)
        self.assertEqual(research.listing_quality_value(0, False, False), 35.0)
        self.assertIsNone(research.listing_quality_value(None, None, None))

    def test_ads_breadth(self):
        self.assertEqual(research.ads_breadth_value(12), 90.0)
        self.assertEqual(research.ads_breadth_value(0), 10.0)
        self.assertIsNone(research.ads_breadth_value(None))


class ScoringTests(unittest.TestCase):
    def test_full_score_math(self):
        result = research.score_opportunity({
            'demand': 90.0, 'competition': 75.0, 'price_room': 60.0,
            'margin': 60.0, 'listing_quality': 100.0, 'ads_breadth': None})
        self.assertEqual(result['score'], 75.3)
        self.assertEqual(result['confidence'], 'high')
        self.assertAlmostEqual(result['coverage'], 1.0)
        self.assertAlmostEqual(sum(result['weights_used'].values()), 1.0, places=5)
        self.assertIn('x', result['calculation'])

    def test_insufficient_factors_no_score(self):
        result = research.score_opportunity({'demand': 90.0, 'competition': 75.0})
        self.assertIsNone(result['score'])
        self.assertEqual(result['reason'], 'insufficient_evidence')

    def test_low_coverage_no_score(self):
        result = research.score_opportunity({'demand': 90.0, 'listing_quality': 100.0})
        self.assertIsNone(result['score'])

    def test_missing_factors_renormalized(self):
        result = research.score_opportunity({'demand': 80.0, 'competition': 80.0, 'margin': 80.0})
        self.assertEqual(result['score'], 80.0)
        self.assertNotIn('price_room', result['present_factors'])
        self.assertIn('price_room', result['missing_factors'])

    def test_bad_factor_values_rejected(self):
        with self.assertRaises(ValueError):
            research.score_opportunity({'demand': 101.0, 'competition': 50.0, 'margin': 50.0})
        with self.assertRaises(ValueError):
            research.score_opportunity({'demand': float('nan'), 'competition': 50.0, 'margin': 50.0})
        with self.assertRaises(ValueError):
            research.score_opportunity({'unknown': 50.0, 'demand': 50.0, 'margin': 50.0})

    def test_ranking_deterministic(self):
        ranked = research.rank_candidates([
            {'asin': 'B0BBBBBBBB', 'score': 70.0},
            {'asin': 'B0AAAAAAAA', 'score': 70.0},
            {'asin': 'B0CCCCCCCC', 'score': None},
            {'asin': 'B0DDDDDDDD', 'score': 80.0},
        ])
        self.assertEqual([c['asin'] for c in ranked],
                         ['B0DDDDDDDD', 'B0AAAAAAAA', 'B0BBBBBBBB', 'B0CCCCCCCC'])


class ComparisonTests(unittest.TestCase):
    def test_row_and_matrix(self):
        catalog = {'title': 'Widget', 'brand': 'Acme', 'image_count': 3,
                   'sales_ranks': [{'rank': 100}]}
        offers = {'offer_count': 5, 'lowest_price': Decimal('19.99'), 'currency': 'USD'}
        row = research.comparison_row('B0EXAMPLE1', catalog, offers, Decimal('5.00'))
        self.assertEqual(row['best_sales_rank'], 100)
        self.assertEqual(row['fee_estimate'], Decimal('5.00'))
        self.assertEqual(row['missing_fields'], [])
        empty = research.comparison_row('B0EXAMPLE2', None, None)
        self.assertIn('title', empty['missing_fields'])
        matrix = research.missing_data_matrix([row, empty], ['title', 'lowest_price'])
        self.assertTrue(matrix['B0EXAMPLE1']['title'])
        self.assertFalse(matrix['B0EXAMPLE2']['lowest_price'])

    def test_serialize(self):
        out = research.serialize({'price': Decimal('19.99'), 'nested': [Decimal('1.50')]})
        self.assertEqual(out, {'price': '19.99', 'nested': ['1.50']})


if __name__ == '__main__':
    unittest.main()
