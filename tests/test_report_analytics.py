"""Offline fixtures, never evidence of a live Amazon account or download."""
import json
import unittest
from decimal import localcontext
from unittest.mock import patch

from seller_backend.report_analytics import analyze_report, SALES_REPORT, RETURNS_REPORT

MARKET = 'ATVPDKIKX0DER'
CONTEXT = {'region': 'NA', 'marketplace_id': MARKET,
           'data_start_time': '2026-01-01T00:00:00Z', 'data_end_time': '2026-01-02T23:59:59Z',
           'timezone': 'America/Los_Angeles', 'pagination_complete': True}


def sales_payload():
    return {'reportSpecification': {'reportType': SALES_REPORT,
            'reportOptions': {'dateGranularity': 'DAY', 'asinGranularity': 'PARENT'},
            'marketplaceIds': [MARKET], 'dataStartTime': '2026-01-01', 'dataEndTime': '2026-01-02'},
            'salesAndTrafficByDate': [
                {'date': '2026-01-01', 'salesByDate': {'orderedProductSales': {'amount': '0.10', 'currencyCode': 'USD'},
                 'unitsOrdered': 2, 'totalOrderItems': 1},
                 'trafficByDate': {'sessions': 10, 'pageViews': 15, 'buyBoxPercentage': '75.5'}},
                {'date': '2026-01-02', 'salesByDate': {'orderedProductSales': {'amount': '0.20', 'currencyCode': 'USD'},
                 'unitsOrdered': 3, 'totalOrderItems': 2},
                 'trafficByDate': {'sessions': 20, 'pageViews': 25, 'buyBoxPercentage': 100}}],
            'salesAndTrafficByAsin': [{'salesByAsin': {'unitsOrdered': 999}}]}


def analyze_sales(payload=None, context=None):
    return analyze_report(SALES_REPORT, json.dumps(payload if payload is not None else sales_payload()), context or CONTEXT)


class ReportAnalyticsTests(unittest.TestCase):
    def test_sales_exact_decimal_daily_metrics_and_no_asin_double_count(self):
        result = analyze_sales()
        self.assertEqual(result['ordered_product_sales_by_currency'], [{'currency': 'USD', 'amount': '0.30'}])
        self.assertEqual(result['totals_for_observed_rows'], {'units_ordered': 5, 'total_order_items': 3, 'sessions': 30, 'page_views': 40})
        self.assertEqual(result['daily'][0]['buy_box_percentage'], '75.5')
        self.assertNotIn('buy_box_percentage', result['totals_for_observed_rows'])
        self.assertTrue(result['coverage']['date_coverage_complete'])
        self.assertEqual(result['warnings'], [])
        self.assertFalse(result['source']['live_account_verified'])
        self.assertEqual(result['source']['status'], 'downloaded_content_analyzed')
        self.assertEqual(result['source']['data_freshness_and_finality'], 'not_verified_by_parser')

    def test_money_sum_preserves_all_supported_digits_and_ignores_global_precision(self):
        payload = sales_payload()
        for row in payload['salesAndTrafficByDate']:
            row['salesByDate']['orderedProductSales']['amount'] = '999999999999999999.123456789012'
        with localcontext() as context:
            context.prec = 6
            result = analyze_sales(payload)
        self.assertEqual(result['ordered_product_sales_by_currency'],
                         [{'currency': 'USD', 'amount': '1999999999999999998.246913578024'}])

    def test_unhashable_region_rejected_with_safe_validation_error(self):
        for region in ([], {}):
            with self.subTest(region=region), self.assertRaisesRegex(ValueError, 'invalid_marketplace_context'):
                analyze_sales(context={**CONTEXT, 'region': region})

    def test_distinct_currencies_never_added(self):
        payload = sales_payload()
        payload['salesAndTrafficByDate'][1]['salesByDate']['orderedProductSales']['currencyCode'] = 'CAD'
        self.assertEqual(analyze_sales(payload)['ordered_product_sales_by_currency'],
                         [{'currency': 'CAD', 'amount': '0.20'}, {'currency': 'USD', 'amount': '0.10'}])

    def test_missing_day_and_field_are_not_zero(self):
        payload = sales_payload()
        payload['salesAndTrafficByDate'].pop()
        del payload['salesAndTrafficByDate'][0]['trafficByDate']['sessions']
        del payload['salesAndTrafficByDate'][0]['salesByDate']['orderedProductSales']
        result = analyze_sales(payload, {**CONTEXT, 'pagination_complete': False})
        self.assertEqual(result['coverage']['missing_dates'], ['2026-01-02'])
        self.assertIsNone(result['totals_for_observed_rows']['sessions'])
        self.assertIsNone(result['daily'][0]['ordered_product_sales'])
        self.assertIn('report_discovery_pagination_incomplete_or_unverified', result['warnings'])
        self.assertIn('ordered_product_sales_missing_for_observed_rows', result['warnings'])

    def test_empty_sales_no_invented_zero(self):
        payload = sales_payload(); payload['salesAndTrafficByDate'] = []
        result = analyze_sales(payload)
        self.assertIsNone(result['totals_for_observed_rows']['units_ordered'])
        self.assertFalse(result['coverage']['date_coverage_complete'])

    def test_metadata_mismatch_multi_market_and_nondaily_fail_closed(self):
        for key, value in [('marketplaceIds', ['A1PA6795UKMFR9']), ('marketplaceIds', [MARKET, 'A1PA6795UKMFR9']),
                           ('dataEndTime', '2026-01-03'), ('reportType', RETURNS_REPORT),
                           ('reportOptions', {'dateGranularity': 'MONTH'})]:
            payload = sales_payload(); payload['reportSpecification'][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError): analyze_sales(payload)

    def test_duplicate_and_out_of_period_days_rejected(self):
        for day in ('2026-01-01', '2025-12-31', 'bad'):
            payload = sales_payload(); payload['salesAndTrafficByDate'][1]['date'] = day
            with self.subTest(day=day), self.assertRaises(ValueError): analyze_sales(payload)

    def test_numeric_safety(self):
        for value in ('NaN', 'Infinity', '-1', '1e999', '1e-999', '=SUM(A1)', True, '1.1', None):
            payload = sales_payload(); payload['salesAndTrafficByDate'][0]['salesByDate']['unitsOrdered'] = value
            if value is None:
                self.assertIsNone(analyze_sales(payload)['totals_for_observed_rows']['units_ordered'])
            else:
                with self.subTest(value=value), self.assertRaises(ValueError): analyze_sales(payload)
        payload = sales_payload(); payload['salesAndTrafficByDate'][0]['trafficByDate']['buyBoxPercentage'] = 101
        with self.assertRaises(ValueError): analyze_sales(payload)
        for raw in ('{"x": NaN}', '{"x": Infinity}', '{"x":1,"x":2}', '[' * 2000):
            with self.subTest(raw=raw[:20]), self.assertRaises(ValueError): analyze_report(SALES_REPORT, raw, CONTEXT)

    def test_json_resource_limits(self):
        payload = sales_payload(); payload['salesAndTrafficByAsin'] = [{}] * 10001
        with self.assertRaisesRegex(ValueError, 'row_limit'): analyze_sales(payload)
        payload = sales_payload(); payload.update({str(i): i for i in range(129)})
        with self.assertRaisesRegex(ValueError, 'field_limit'): analyze_sales(payload)
        with patch('seller_backend.report_analytics.MAX_BYTES', 20):
            with self.assertRaises(ValueError): analyze_report(SALES_REPORT, 'é' * 11, CONTEXT)
        with self.assertRaises(ValueError): analyze_report(SALES_REPORT, '\ud800', CONTEXT)

    def test_returns_receipts_rows_quantities_reasons_and_pii_exclusion(self):
        text = ('return-date\torder-id\tquantity\treason\tcustomer-comments\tbuyer-email\n'
                '2026-01-01T10:20:30+00:00\t111-2222222-3333333\t2\tDEFECTIVE\tAlice Jones 555-5555\talice@example.com\n'
                '2026-01-01\t111-2222222-3333333\t1\t=HYPERLINK("https://evil")\t=1+1\tsecret@example.com\n'
                '2026-01-02\t222-2222222-3333333\t4\talice@example.com\tprivate address\tprivate\n')
        result = analyze_report(RETURNS_REPORT, text, CONTEXT)
        self.assertEqual(result['report_rows'], 3)
        self.assertEqual(result['quantity_received'], 7)
        self.assertEqual(result['reasons'], [{'reason': 'DEFECTIVE', 'report_rows': 1, 'quantity_received': 2},
                                           {'reason': 'OTHER_OR_UNRECOGNIZED', 'report_rows': 2, 'quantity_received': 5}])
        self.assertIsNone(result['refund_amount'])
        self.assertIsNone(result['distinct_returns_or_orders'])
        self.assertIsNone(result['coverage']['date_coverage_complete'])
        output = json.dumps(result)
        for secret in ('alice@', 'secret@', 'Alice', '555-5555', '111-2222222', 'HYPERLINK', 'private address'):
            self.assertNotIn(secret, output)

    def test_sales_unknown_fields_and_pii_never_echoed(self):
        payload = sales_payload(); payload['buyer-email'] = 'private@example.com'
        payload['salesAndTrafficByDate'][0]['customer-comments'] = '=HYPERLINK("secret")'
        result = json.dumps(analyze_sales(payload))
        self.assertNotIn('private@example.com', result)
        self.assertNotIn('HYPERLINK', result)

    def test_returns_strict_schema_and_bad_cells(self):
        for text in ('return-date,quantity,reason\n2026-01-01,1,DEFECTIVE',
                     'return-date\tquantity\tquantity\treason\n',
                     'return-date\tquantity\treason\n2026-01-01\t2\n',
                     'return-date\tquantity\treason\n2026-01-01\t-1\tDEFECTIVE\n',
                     'return-date\tquantity\treason\n2026-01-01\t=1+1\tDEFECTIVE\n',
                     'return-date\tquantity\treason\n2025-01-01\t1\tDEFECTIVE\n'):
            with self.subTest(text=text), self.assertRaises(ValueError): analyze_report(RETURNS_REPORT, text, CONTEXT)
        text = 'return-date\tquantity\treason\n2026-01-01\t1\tDEFECTIVE\n'
        with patch('seller_backend.report_analytics.MAX_ROWS', 0):
            with self.assertRaisesRegex(ValueError, 'row_limit'): analyze_report(RETURNS_REPORT, text, CONTEXT)
        with patch('seller_backend.report_analytics.MAX_FIELD_CHARS', 15):
            with self.assertRaisesRegex(ValueError, 'field_size_limit'):
                analyze_report(RETURNS_REPORT, text.replace('DEFECTIVE', 'A' * 16), CONTEXT)

    def test_bad_context_allowlist_and_nontext(self):
        for report_type, text, context in [('UNKNOWN', '{}', CONTEXT), (SALES_REPORT, b'{}', CONTEXT),
                                          (SALES_REPORT, '{}', {}), (SALES_REPORT, '{}', {**CONTEXT, 'region': 'OTHER'}),
                                          (SALES_REPORT, '{}', {**CONTEXT, 'pagination_complete': 'true'}),
                                          (SALES_REPORT, '{}', {**CONTEXT, 'data_end_time': '2025-01-01'}),
                                          (SALES_REPORT, '{}', {**CONTEXT, 'data_end_time': '2030-01-01'}),
                                          (SALES_REPORT, '{}', {**CONTEXT, 'data_start_time': '2026-01-01T00:00:00'})]:
            with self.subTest(context=context), self.assertRaises(ValueError): analyze_report(report_type, text, context)


SETTLEMENT_HEADER = ('settlement-id\tsettlement-start-date\tsettlement-end-date\tdeposit-date\ttotal-amount\t'
                     'currency\ttransaction-type\torder-id\tmerchant-order-id\tadjustment-id\tshipment-id\t'
                     'marketplace-name\tamount-type\tamount-description\tamount\tfulfillment-id\tposted-date\t'
                     'posted-date-time\torder-item-code\tmerchant-order-item-id\tmerchant-adjustment-item-id\tsku\t'
                     'quantity-purchased')


def settlement_text():
    return (SETTLEMENT_HEADER + '\n'
            '111\t2026-01-01\t2026-01-15\t2026-01-20\t100.00\tUSD\tOrder\t111-1111111-1111111\t'
            '111-1111111-1111111\t\t\tAmazon.com\tItemPrice\tPrincipal\t60.00\t\t2026-01-05\t2026-01-05T10:00:00Z\t'
            '1\t1\t\tTESTSKU\t1\n'
            '111\t2026-01-01\t2026-01-15\t2026-01-20\t100.00\tUSD\tOrder\t111-1111111-1111111\t'
            '111-1111111-1111111\t\t\tAmazon.com\tItemFees\tCommission\t-9.00\t\t2026-01-05\t2026-01-05T10:00:00Z\t'
            '1\t1\t\tTESTSKU\t1\n'
            '111\t2026-01-01\t2026-01-15\t2026-01-20\t100.00\tUSD\tRefund\t222-2222222-2222222\t'
            '222-2222222-2222222\t\t\tAmazon.com\tItemPrice\tPrincipal\t-20.00\t\t2026-01-06\t2026-01-06T10:00:00Z\t'
            '2\t2\t\tTESTSKU\t1\n'
            '222\t2026-01-01\t2026-01-15\t2026-01-20\t50.00\tCAD\tOrder\t333-3333333-3333333\t'
            '333-3333333-3333333\t\t\tAmazon.ca\tItemPrice\tPrincipal\t50.00\t\t2026-01-05\t2026-01-05T10:00:00Z\t'
            '3\t3\t\tTESTSKU\t1\n')


def analyze_settlement(text=None, context=None):
    from seller_backend.report_analytics import SETTLEMENT_REPORT_V2
    return analyze_report(SETTLEMENT_REPORT_V2, text if text is not None else settlement_text(),
                          context or CONTEXT)


def settlement_row(sid='', start='', end='', deposit='', total='', currency='', txn='',
                   order='', merchant='', adjustment='', shipment='', market='',
                   amount_type='', description='', amount='', fulfillment='',
                   posted='', posted_time='', item_code='', merchant_item='',
                   merchant_adj='', sku='', quantity=''):
    """One 23-field settlement row in SETTLEMENT_HEADER order (no promotion-id)."""
    return '\t'.join([sid, start, end, deposit, total, currency, txn, order, merchant,
                      adjustment, shipment, market, amount_type, description, amount,
                      fulfillment, posted, posted_time, item_code, merchant_item,
                      merchant_adj, sku, quantity])


class SettlementAnalyticsTests(unittest.TestCase):
    def test_multi_marketplace_file_filtered_to_requested_marketplace(self):
        result = analyze_settlement()
        self.assertEqual(result['report_rows'], 4)
        self.assertEqual(result['filtered_rows'], 3)
        self.assertEqual(result['rows_by_marketplace_name'],
                         [{'marketplace_name': 'Amazon.ca', 'rows': 1},
                          {'marketplace_name': 'Amazon.com', 'rows': 3}])
        self.assertEqual(result['totals_by_currency'], [{'currency': 'USD', 'amount': '31.00', 'rows': 3}])
        self.assertEqual(result['settlements'][0]['settlement_id'], '111')
        self.assertEqual(result['settlements'][0]['stated_total_amount'], '100.00')
        self.assertEqual(result['settlements'][0]['filtered_amount_by_currency'], {'USD': '31.00'})
        self.assertEqual(result['settlements'][0]['filtered_rows'], 3)
        self.assertIn('settlement_file_multi_marketplace_rows_filtered', result['warnings'])
        self.assertIsNone(result['coverage']['date_coverage_complete'])
        output = json.dumps(result)
        for secret in ('111-1111111', '222-2222222', 'TESTSKU'):
            self.assertNotIn(secret, output)

    def test_transaction_type_and_description_grouping_with_signed_amounts(self):
        result = analyze_settlement()
        by_key = {(g['transaction_type'], g['amount_type'], g['amount_description']): g['amount']
                  for g in result['totals_by_transaction']}
        self.assertEqual(by_key[('Order', 'ItemPrice', 'Principal')], '60.00')
        self.assertEqual(by_key[('Order', 'ItemFees', 'Commission')], '-9.00')
        self.assertEqual(by_key[('Refund', 'ItemPrice', 'Principal')], '-20.00')

    def test_missing_required_columns_and_unknown_marketplace_fail_closed(self):
        with self.assertRaisesRegex(ValueError, 'missing_settlement_columns'):
            analyze_settlement(SETTLEMENT_HEADER.replace('\tmarketplace-name', '') + '\n')
        with self.assertRaisesRegex(ValueError, 'settlement_marketplace_name_unknown'):
            analyze_settlement(context={**CONTEXT, 'marketplace_id': 'A3DF9ELF54FPP6'})

    def test_repeated_header_rows_skipped_not_counted(self):
        text = settlement_text() + SETTLEMENT_HEADER + '\n'
        result = analyze_settlement(text)
        self.assertEqual(result['skipped_header_rows'], 1)
        self.assertEqual(result['report_rows'], 4)

    def test_omitted_promotion_column_accepted(self):
        text = settlement_text()
        self.assertNotIn('promotion-id', text)
        self.assertEqual(analyze_settlement(text)['filtered_rows'], 3)

    def test_filtered_row_with_invalid_currency_skipped_not_fatal(self):
        lines = settlement_text().splitlines()
        bad_currency = lines[1].replace('\tUSD\t', '\tusd\t', 1)
        bad_amount = lines[1].replace('\t60.00\t', '\tabc\t', 1)
        result = analyze_settlement(settlement_text() + bad_currency + '\n' + bad_amount + '\n')
        self.assertEqual(result['report_rows'], 6)
        self.assertEqual(result['filtered_rows'], 3)
        self.assertEqual(result['skipped_rows'], {'invalid_amount': 1, 'invalid_currency': 1})
        self.assertEqual(result['skipped_row_count'], 2)
        self.assertEqual(result['totals_by_currency'], [{'currency': 'USD', 'amount': '31.00', 'rows': 3}])
        self.assertIn('settlement_rows_skipped', result['warnings'])

    def test_unmapped_marketplace_names_broken_out_distinctly(self):
        lines = settlement_text().splitlines()
        blank_name = lines[4].replace('\tAmazon.ca\t', '\t\t', 1)
        weird_name = lines[4].replace('\tAmazon.ca\t', '\tAmazon!\t', 1)
        result = analyze_settlement(settlement_text() + blank_name + '\n' + weird_name + '\n')
        self.assertEqual(result['report_rows'], 6)
        self.assertEqual(result['filtered_rows'], 3)
        self.assertEqual(result['rows_by_marketplace_name'],
                         [{'marketplace_name': 'Amazon.ca', 'rows': 1},
                          {'marketplace_name': 'Amazon.com', 'rows': 3},
                          {'marketplace_name': 'OTHER', 'rows': 2}])
        self.assertEqual(result['unmapped_marketplace_names'],
                         [{'marketplace_name': '', 'rows': 1},
                          {'marketplace_name': 'Amazon!', 'rows': 1}])


    def test_real_v2_shape_summary_row_currency_inherited_by_blank_currency_rows(self):
        # Real shape from file 89580020745: summary row carries dates, total and
        # currency with blanks elsewhere; transaction rows carry blanks in the
        # five settlement-level fields and inherit the settlement's currency.
        text = (SETTLEMENT_HEADER + '\n'
                + settlement_row('27697041521', '2026-10-05 10:07:50 UTC', '2026-10-19 10:07:51 UTC',
                                 '2026-10-21 10:07:51 UTC', '1974.41', 'USD') + '\n'
                + settlement_row('27697041521', txn='Order', order='111-1111111-1111111',
                                 merchant='111-1111111-1111111', shipment='SHIP1', market='Amazon.com',
                                 amount_type='ItemPrice', description='Principal', amount='17.14',
                                 fulfillment='AFN', posted='2026-10-05',
                                 posted_time='2026-10-05 11:40:56 UTC', item_code='1', sku='TESTSKU',
                                 quantity='1') + '\n'
                + settlement_row('27697041521', txn='Order', order='111-1111111-1111111',
                                 merchant='111-1111111-1111111', shipment='SHIP1', market='Amazon.com',
                                 amount_type='ItemFees', description='Commission', amount='-1.59',
                                 fulfillment='AFN', posted='2026-10-05',
                                 posted_time='2026-10-05 11:40:56 UTC', item_code='1', sku='TESTSKU',
                                 quantity='1') + '\n'
                + settlement_row('27697041521', txn='Order', order='111-1111111-1111111',
                                 merchant='111-1111111-1111111', shipment='SHIP1', market='Amazon.com',
                                 amount_type='ItemPrice', description='Tax', amount='0.94',
                                 fulfillment='AFN', posted='2026-10-05',
                                 posted_time='2026-10-05 11:40:56 UTC', item_code='1', sku='TESTSKU',
                                 quantity='1') + '\n'
                + settlement_row('27697041521', currency='USD', txn='Order',
                                 order='111-1111111-1111111', merchant='111-1111111-1111111',
                                 shipment='SHIP1', market='Amazon.com', amount_type='ItemPrice',
                                 description='Principal', amount='10.00', fulfillment='AFN',
                                 posted='2026-10-05', posted_time='2026-10-05 11:40:56 UTC',
                                 item_code='1', sku='TESTSKU', quantity='1') + '\n')
        result = analyze_settlement(text)
        self.assertEqual(result['report_rows'], 4)
        self.assertEqual(result['filtered_rows'], 4)
        self.assertEqual(result['settlement_header_rows'], 1)
        self.assertEqual(result['rows_by_marketplace_name'], [{'marketplace_name': 'Amazon.com', 'rows': 4}])
        self.assertEqual(result['unmapped_marketplace_names'], [])
        self.assertEqual(result['skipped_rows'], {})
        self.assertEqual(result['totals_by_currency'], [{'currency': 'USD', 'amount': '26.49', 'rows': 4}])
        self.assertEqual(result['settlements'][0]['settlement_id'], '27697041521')
        self.assertEqual(result['settlements'][0]['stated_total_amount'], '1974.41')
        self.assertEqual(result['settlements'][0]['stated_currency'], 'USD')
        self.assertEqual(result['settlements'][0]['deposit_date'], '2026-10-21')
        self.assertEqual(result['settlements'][0]['filtered_rows'], 4)
        self.assertEqual(result['settlements'][0]['filtered_amount_by_currency'], {'USD': '26.49'})
        self.assertNotIn('settlement_rows_skipped', result['warnings'])
        output = json.dumps(result)
        for secret in ('111-1111111', 'SHIP1', 'TESTSKU'):
            self.assertNotIn(secret, output)

    def test_multi_settlement_inheritance_and_own_currency_wins(self):
        text = (SETTLEMENT_HEADER + '\n'
                + settlement_row('111', '2026-01-01', '2026-01-15', '2026-01-20', '100.00', 'USD') + '\n'
                + settlement_row('111', txn='Order', market='Amazon.com', amount_type='ItemPrice',
                                 description='Principal', amount='60.00', posted='2026-01-05') + '\n'
                + settlement_row('111', currency='EUR', txn='Order', market='Amazon.com',
                                 amount_type='ItemPrice', description='Principal', amount='5.00',
                                 posted='2026-01-05') + '\n'
                + settlement_row('222', '2026-01-01', '2026-01-15', '2026-01-20', '50.00', 'CAD') + '\n'
                + settlement_row('222', txn='Order', market='Amazon.ca', amount_type='ItemPrice',
                                 description='Principal', amount='50.00', posted='2026-01-05') + '\n')
        result = analyze_settlement(text)
        self.assertEqual(result['report_rows'], 3)
        self.assertEqual(result['filtered_rows'], 2)
        self.assertEqual(result['settlement_header_rows'], 2)
        self.assertEqual(result['totals_by_currency'],
                         [{'currency': 'EUR', 'amount': '5.00', 'rows': 1},
                          {'currency': 'USD', 'amount': '60.00', 'rows': 1}])
        by_id = {s['settlement_id']: s for s in result['settlements']}
        self.assertEqual(by_id['111']['filtered_rows'], 2)
        self.assertEqual(by_id['111']['stated_total_amount'], '100.00')
        self.assertEqual(by_id['111']['stated_currency'], 'USD')
        self.assertEqual(by_id['222']['filtered_rows'], 0)
        self.assertEqual(by_id['222']['stated_total_amount'], '50.00')
        self.assertEqual(by_id['222']['stated_currency'], 'CAD')

    def test_duplicate_summary_conflicts_warn_and_keep_first(self):
        text = (SETTLEMENT_HEADER + '\n'
                + settlement_row('111', '2026-01-01', '2026-01-15', '2026-01-20', '100.00', 'USD') + '\n'
                + settlement_row('111', '2026-01-01', '2026-01-15', '2026-01-21', '200.00', 'EUR') + '\n')
        result = analyze_settlement(text)
        self.assertEqual(result['settlement_header_rows'], 2)
        self.assertEqual(result['report_rows'], 0)
        self.assertEqual(result['settlements'][0]['stated_total_amount'], '100.00')
        self.assertEqual(result['settlements'][0]['stated_currency'], 'USD')
        self.assertEqual(result['settlements'][0]['deposit_date'], '2026-01-20')
        self.assertIn('settlement_total_amount_inconsistent', result['warnings'])
        self.assertIn('settlement_currency_inconsistent', result['warnings'])
        self.assertIn('settlement_deposit_date_inconsistent', result['warnings'])

    def test_transaction_before_summary_still_inherits(self):
        text = (SETTLEMENT_HEADER + '\n'
                + settlement_row('111', txn='Order', market='Amazon.com', amount_type='ItemPrice',
                                 description='Principal', amount='60.00', posted='2026-01-05') + '\n'
                + settlement_row('111', '2026-01-01', '2026-01-15', '2026-01-20', '100.00', 'USD') + '\n')
        result = analyze_settlement(text)
        self.assertEqual(result['report_rows'], 1)
        self.assertEqual(result['filtered_rows'], 1)
        self.assertEqual(result['settlement_header_rows'], 1)
        self.assertEqual(result['skipped_rows'], {})
        self.assertEqual(result['totals_by_currency'], [{'currency': 'USD', 'amount': '60.00', 'rows': 1}])


def asin_payload(granularity='PARENT'):
    payload = sales_payload()
    payload['reportSpecification']['reportOptions'] = {'dateGranularity': 'DAY', 'asinGranularity': granularity}
    payload['salesAndTrafficByAsin'] = [
        {'parentAsin': 'B0PARENT01', 'salesByAsin': {'orderedProductSales': {'amount': '10.00', 'currencyCode': 'USD'},
         'unitsOrdered': 2, 'totalOrderItems': 2},
         'trafficByAsin': {'sessions': 100, 'pageViews': 150, 'buyBoxPercentage': '90'}},
        {'parentAsin': 'B0PARENT01', 'childAsin': 'B0CHILD001', 'salesByAsin': {'orderedProductSales': {'amount': '4.00', 'currencyCode': 'USD'},
         'unitsOrdered': 1, 'totalOrderItems': 1},
         'trafficByAsin': {'sessions': 40, 'pageViews': 60, 'buyBoxPercentage': '80'}},
        {'parentAsin': 'B0PARENT02', 'childAsin': 'B0CHILD002', 'salesByAsin': {'unitsOrdered': 3},
         'trafficByAsin': {'sessions': 10, 'pageViews': 12}}]
    return payload


def analyze_asin(payload=None, context=None):
    return analyze_report(SALES_REPORT, json.dumps(payload if payload is not None else asin_payload()),
                          context or {**CONTEXT, 'sales_section': 'by_asin'})


class SalesByAsinTests(unittest.TestCase):
    def test_parent_and_child_rows_with_rollup_and_no_date_double_count(self):
        result = analyze_asin()
        self.assertEqual(result['asin_rows'], 3)
        self.assertEqual(result['asin_granularity'], 'PARENT')
        self.assertEqual(result['totals_for_observed_rows'],
                         {'units_ordered': 6, 'total_order_items': None, 'sessions': 150, 'page_views': 222})
        self.assertEqual(result['ordered_product_sales_by_currency'], [{'currency': 'USD', 'amount': '14.00'}])
        rollup = {r['parent_asin']: r for r in result['parent_rollup']}
        self.assertEqual(rollup['B0PARENT01']['asin_rows'], 2)
        self.assertEqual(rollup['B0PARENT01']['units_ordered'], 3)
        self.assertEqual(rollup['B0PARENT01']['ordered_product_sales'], {'USD': '14.00'})
        self.assertEqual(rollup['B0PARENT02']['units_ordered'], 3)
        self.assertIsNone(rollup['B0PARENT02']['total_order_items'])
        self.assertNotIn('daily', result)

    def test_child_granularity_and_identity_failures(self):
        result = analyze_asin(asin_payload('CHILD'))
        self.assertEqual(result['asin_granularity'], 'CHILD')
        payload = asin_payload()
        payload['salesAndTrafficByAsin'][0] = {'salesByAsin': {'unitsOrdered': 1}}
        with self.assertRaisesRegex(ValueError, 'invalid_asin_row'):
            analyze_asin(payload)
        payload = asin_payload()
        payload['salesAndTrafficByAsin'][1]['childAsin'] = 'B0PARENT01'
        payload['salesAndTrafficByAsin'][1].pop('parentAsin')
        with self.assertRaisesRegex(ValueError, 'duplicate_asin'):
            analyze_asin(payload)
        payload = asin_payload()
        payload['reportSpecification']['reportOptions']['asinGranularity'] = 'WEEK'
        with self.assertRaisesRegex(ValueError, 'invalid_asin_granularity'):
            analyze_asin(payload)

    def test_by_date_default_ignores_asin_section(self):
        result = analyze_sales(asin_payload())
        self.assertNotIn('asin_rows', result)
        self.assertEqual(result['totals_for_observed_rows']['units_ordered'], 5)


if __name__ == '__main__':
    unittest.main()
