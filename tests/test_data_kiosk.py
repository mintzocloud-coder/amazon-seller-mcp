"""Data Kiosk builder/parser tests (Wave 1, P2). Pure functions; no Amazon contact.

The query strings asserted here mirror Amazon's own sample solution
(amzn/selling-partner-api-samples, Data Kiosk MCP server) — argument
names, root fields and selection sets — cross-checked against the
schema-generated field lists for the 2023-11-15 dataset.
"""
import unittest
from decimal import Decimal

from seller_backend.data_kiosk import (
    build_sales_traffic_query,
    interpret_query,
    next_page_spec,
    normalize_sales_traffic_row,
    parse_data_kiosk_jsonl,
    sum_sales_traffic,
    validate_query_length,
)


def by_date_row(**overrides):
    row = {
        'startDate': '2026-10-01',
        'endDate': '2026-10-07',
        'marketplaceId': 'ATVPDKIKX0DER',
        'sales': {
            'orderedProductSales': {'amount': 1234.56, 'currencyCode': 'USD'},
            'unitsOrdered': '42',
            'totalOrderItems': '40',
            'unitsRefunded': '1',
            'unitsShipped': '41',
            'ordersShipped': '38',
        },
        'traffic': {
            'sessions': '1000',
            'pageViews': '1500',
            'buyBoxPercentage': 87.5,
            'unitSessionPercentage': 4.2,
        },
    }
    row.update(overrides)
    return row


class BuildQueryTests(unittest.TestCase):
    def test_by_date_default_schema(self):
        q = build_sales_traffic_query(
            'by_date', '2026-10-01', '2026-10-07', 'DAY', ['ATVPDKIKX0DER'])
        self.assertIn('analytics_salesAndTraffic_2024_04_24', q)
        self.assertIn('salesAndTrafficByDate(', q)
        self.assertIn('aggregateBy: DAY', q)
        self.assertIn('startDate: "2026-10-01"', q)
        self.assertIn('endDate: "2026-10-07"', q)
        self.assertIn('marketplaceIds: ["ATVPDKIKX0DER"]', q)
        self.assertIn('orderedProductSales {\n          amount\n          currencyCode\n        }', q)
        self.assertIn('unitsRefunded', q)
        self.assertNotIn('parentAsin', q)
        self.assertNotIn('B2B', q)

    def test_by_date_b2b_and_legacy_schema(self):
        q = build_sales_traffic_query(
            'by_date', '2026-10-01', '2026-10-31', 'MONTH',
            ['ATVPDKIKX0DER'], include_b2b=True, schema='2023_11_15')
        self.assertIn('analytics_salesAndTraffic_2023_11_15', q)
        self.assertIn('aggregateBy: MONTH', q)
        self.assertIn('orderedProductSalesB2B', q)
        self.assertIn('sessionsB2B', q)

    def test_by_asin_child_and_sku_keys(self):
        child = build_sales_traffic_query(
            'by_asin', '2026-10-01', '2026-10-07', 'CHILD', ['ATVPDKIKX0DER'])
        self.assertIn('salesAndTrafficByAsin(', child)
        self.assertIn('parentAsin', child)
        self.assertIn('childAsin', child)
        self.assertNotIn('sku', child.split('sales {')[0])
        sku = build_sales_traffic_query(
            'by_asin', '2026-10-01', '2026-10-07', 'SKU', ['ATVPDKIKX0DER'])
        self.assertIn('childAsin', sku)
        self.assertIn('      sku\n', sku)
        parent = build_sales_traffic_query(
            'by_asin', '2026-10-01', '2026-10-07', 'PARENT', ['ATVPDKIKX0DER'])
        self.assertNotIn('childAsin', parent)
        self.assertIn('browserPageViewsPercentage', child)
        self.assertNotIn('unitsRefunded', child)

    def test_by_asin_parent_has_no_child_or_sku_keys(self):
        q = build_sales_traffic_query(
            'by_asin', '2026-10-01', '2026-10-07', 'PARENT', ['ATVPDKIKX0DER'])
        head = q.split('sales {')[0]
        self.assertIn('parentAsin', head)
        self.assertNotIn('childAsin', head)
        self.assertNotIn('sku', head)

    def test_rejections(self):
        base = dict(aggregation='by_date', start_date='2026-10-01',
                    end_date='2026-10-07', granularity='DAY',
                    marketplace_ids=['ATVPDKIKX0DER'])
        with self.assertRaises(ValueError):
            build_sales_traffic_query(**{**base, 'granularity': 'PARENT'})
        with self.assertRaises(ValueError):
            build_sales_traffic_query(**{**base, 'granularity': 'CHILD'})
        with self.assertRaises(ValueError):
            build_sales_traffic_query(**{**base, 'start_date': '2026-13-01'})
        with self.assertRaises(ValueError):
            build_sales_traffic_query(**{**base, 'start_date': '2026-10-08'})
        with self.assertRaises(ValueError):
            build_sales_traffic_query(**{**base, 'marketplace_ids': []})
        with self.assertRaises(ValueError):
            build_sales_traffic_query(**{**base, 'marketplace_ids': ['ATVPDKIKX0DER"; DROP']})
        with self.assertRaises(ValueError):
            build_sales_traffic_query(**{**base, 'schema': '2099_01_01'})
        with self.assertRaises(ValueError):
            build_sales_traffic_query('by_week', '2026-10-01', '2026-10-07',
                                      'DAY', ['ATVPDKIKX0DER'])

    def test_query_length_guard(self):
        with self.assertRaises(ValueError):
            validate_query_length('query { ' + 'x' * 9000 + ' }')
        self.assertEqual(validate_query_length('query { a }'), 'query { a }')


class JsonlTests(unittest.TestCase):
    def test_parse_and_normalize_by_date(self):
        doc = ('{"startDate":"2026-10-01","endDate":"2026-10-07",'
               '"marketplaceId":"ATVPDKIKX0DER","sales":{"orderedProductSales":'
               '{"amount":1234.56,"currencyCode":"USD"},"unitsOrdered":"42"},'
               '"traffic":{"sessions":"1000","buyBoxPercentage":87.5}}\n')
        rows = parse_data_kiosk_jsonl(doc)
        self.assertEqual(len(rows), 1)
        norm = normalize_sales_traffic_row(rows[0], 'by_date')
        self.assertEqual(norm['sales']['orderedProductSales']['amount'], Decimal('1234.56'))
        self.assertEqual(norm['sales']['orderedProductSales']['currencyCode'], 'USD')
        self.assertEqual(norm['sales']['unitsOrdered'], 42)
        self.assertIsInstance(norm['sales']['unitsOrdered'], int)
        self.assertEqual(norm['traffic']['sessions'], 1000)
        self.assertEqual(norm['traffic']['buyBoxPercentage'], 87.5)
        # Absent B2B stays absent, never zero-filled.
        self.assertNotIn('unitsOrderedB2B', norm['sales'])

    def test_parse_rejections(self):
        with self.assertRaises(ValueError):
            parse_data_kiosk_jsonl('{"a": 1}\nnot json\n')
        with self.assertRaises(ValueError):
            parse_data_kiosk_jsonl('[1, 2]\n')
        with self.assertRaises(ValueError):
            parse_data_kiosk_jsonl('{"a": NaN}\n')
        self.assertEqual(parse_data_kiosk_jsonl(''), [])
        self.assertEqual(parse_data_kiosk_jsonl('\n\n'), [])

    def test_normalize_rejections(self):
        row = by_date_row()
        del row['sales']
        with self.assertRaises(ValueError):
            normalize_sales_traffic_row(row, 'by_date')
        bad = by_date_row()
        bad['sales']['unitsOrdered'] = '4.5'
        with self.assertRaises(ValueError):
            normalize_sales_traffic_row(bad, 'by_date')
        bad = by_date_row()
        bad['sales']['orderedProductSales'] = {'amount': 'lots', 'currencyCode': 'USD'}
        with self.assertRaises(ValueError):
            normalize_sales_traffic_row(bad, 'by_date')
        with self.assertRaises(ValueError):
            normalize_sales_traffic_row(by_date_row(), 'by_asin')

    def test_by_asin_requires_parent(self):
        row = by_date_row()
        row['parentAsin'] = 'B0EXAMPLE01'
        norm = normalize_sales_traffic_row(row, 'by_asin')
        self.assertEqual(norm['parentAsin'], 'B0EXAMPLE01')
        with self.assertRaises(ValueError):
            normalize_sales_traffic_row(by_date_row(), 'by_asin')

    def test_unknown_fields_pass_through(self):
        row = by_date_row()
        row['sales']['claimsAmount'] = {'amount': 5, 'currencyCode': 'USD'}
        norm = normalize_sales_traffic_row(row, 'by_date')
        self.assertEqual(norm['sales']['claimsAmount']['amount'], Decimal('5'))


class StatusTests(unittest.TestCase):
    def test_interpret(self):
        self.assertEqual(interpret_query({'processingStatus': 'IN_QUEUE'}), ('pending', None))
        self.assertEqual(interpret_query({'processingStatus': 'IN_PROGRESS'}), ('pending', None))
        self.assertEqual(interpret_query({'processingStatus': 'CANCELLED'}), ('cancelled', None))
        self.assertEqual(interpret_query({'processingStatus': 'DONE'}), ('done_no_data', None))
        self.assertEqual(interpret_query({'processingStatus': 'DONE', 'dataDocumentId': 'd1'}),
                         ('done_with_data', 'd1'))
        self.assertEqual(interpret_query({'processingStatus': 'DONE', 'errorDocumentId': 'e1'}),
                         ('done_with_error', 'e1'))
        self.assertEqual(interpret_query({'processingStatus': 'FATAL', 'errorDocumentId': 'e1'}),
                         ('fatal', 'e1'))
        with self.assertRaises(ValueError):
            interpret_query({'processingStatus': 'DONE', 'dataDocumentId': 'd1',
                             'errorDocumentId': 'e1'})
        with self.assertRaises(ValueError):
            interpret_query({'processingStatus': 'WEIRD'})

    def test_next_page(self):
        obj = {'query': 'query { x }', 'pagination': {'nextToken': 'tok-1'}}
        self.assertEqual(next_page_spec(obj),
                         {'query': 'query { x }', 'paginationToken': 'tok-1'})
        self.assertIsNone(next_page_spec({'query': 'query { x }', 'pagination': {}}))
        self.assertIsNone(next_page_spec({'query': 'query { x }'}))
        with self.assertRaises(ValueError):
            next_page_spec({'pagination': {'nextToken': 'tok-1'}})


class TotalsTests(unittest.TestCase):
    def test_sum_and_currency_guard(self):
        rows = [normalize_sales_traffic_row(by_date_row(), 'by_date'),
                normalize_sales_traffic_row(by_date_row(
                    sales={'orderedProductSales': {'amount': 100, 'currencyCode': 'USD'},
                           'unitsOrdered': '8'},
                    traffic={'sessions': '500'}), 'by_date')]
        totals = sum_sales_traffic(rows, 'by_date')
        self.assertEqual(totals['rows'], 2)
        self.assertEqual(totals['sales']['orderedProductSales']['amount'], Decimal('1334.56'))
        self.assertEqual(totals['sales']['unitsOrdered'], 50)
        self.assertEqual(totals['traffic']['sessions'], 1500)
        # Percentages are never summed.
        self.assertNotIn('buyBoxPercentage', totals['traffic'])
        eur = normalize_sales_traffic_row(by_date_row(
            sales={'orderedProductSales': {'amount': 10, 'currencyCode': 'EUR'}}),
            'by_date')
        with self.assertRaises(ValueError):
            sum_sales_traffic([rows[0], eur], 'by_date')


if __name__ == '__main__':
    unittest.main()
