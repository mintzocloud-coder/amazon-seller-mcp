"""Offline fixtures, never evidence of a live Amazon account or download."""
import json
import unittest
from decimal import localcontext
from unittest.mock import patch

from seller_backend.report_analytics import analyze_report, SALES_REPORT, RETURNS_REPORT, MFN_RETURNS_REPORT, FBA_INVENTORY_REPORT, FBA_PLANNING_REPORT, FBA_REIMBURSEMENTS_REPORT, FBA_STORAGE_REPORT, FBA_REMOVAL_REPORT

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

    def test_mfn_returns_requests_reasons_statuses_money_and_no_echo(self):
        header = ('order-id\torder-date\treturn-request-date\treturn-request-status\tamazon-rma-id\t'
                  'merchant-rma-id\tlabel-type\tlabel-cost\tcurrency-code\treturn-carrier\ttracking-id\t'
                  'label-to-be-paid-by\ta-to-z-claim\tis-prime\tasin\tmerchant-sku\titem-name\treturn-quantity\t'
                  'return-reason\tin-policy\treturn-type\tresolution\tinvoice-number\treturn-delivery-date\t'
                  'order-amount\torder-quantity\tsafe-t-action-reason\tsafe-t-claim-id\tsafe-t-claim-state\t'
                  'safe-t-claim-creation-time\tsafe-t-claim-reimbursement-amount\trefunded-amount\tcategory')
        row1 = ('111-2222222-3333333\t2025-12-20\t2026-01-01\tAUTHORIZED\tRMA-SECRET-1\tM-1\tPREPAID\t5.50\t'
                'USD\tUPS\tTRACK-SECRET-1\tSELLER\tN\tY\tB0SECRETASIN\tSKU-SECRET\tSecret Widget\t2\t'
                'No longer needed\tY\tC-Return\tRefund\tINV-1\t2026-01-05\t29.99\t2\t\t\t\t\t\t19.99\tGeneral')
        row2 = ('111-2222222-3333333\t2025-12-20\t2026-01-01\tCLOSED\tRMA-SECRET-2\tM-2\tPREPAID\t\tUSD\tUPS\t'
                'TRACK-SECRET-2\tSELLER\tY\tN\tB0SECRETASIN\tSKU-SECRET\tSecret Widget\t1\tDamaged in transit\t'
                'N\tC-Return\tReplacement\tINV-1\t\t15.00\t1\t\t\t\t\t\t\tGeneral')
        row3 = ('222-2222222-3333333\t2025-12-21\t2026-01-02\tCLOSED\tRMA-SECRET-3\tM-3\tPREPAID\t2.00\tUSD\t'
                'FEDEX\tTRACK-SECRET-3\tCUSTOMER\tN\tN\tB0SECRETASIN\tSKU-SECRET\tSecret Widget\t3\t'
                '=HYPERLINK("evil")\tY\tC-Return\tRefund\tINV-2\t2026-01-06\t9.99\t3\t\t\t\t\t\t10.00\tGeneral')
        result = analyze_report(MFN_RETURNS_REPORT, header + '\n' + row1 + '\n' + row2 + '\n' + row3 + '\n', CONTEXT)
        self.assertEqual(result['report_rows'], 3)
        self.assertEqual(result['return_quantity'], 6)
        self.assertEqual(result['daily'], [{'date': '2026-01-01', 'report_rows': 2, 'return_quantity': 3},
                                           {'date': '2026-01-02', 'report_rows': 1, 'return_quantity': 3}])
        self.assertEqual(result['reasons'], [{'reason': 'Damaged in transit', 'report_rows': 1, 'return_quantity': 1},
                                             {'reason': 'No longer needed', 'report_rows': 1, 'return_quantity': 2},
                                             {'reason': 'OTHER_OR_UNRECOGNIZED', 'report_rows': 1, 'return_quantity': 3}])
        self.assertEqual(result['statuses'], [{'status': 'AUTHORIZED', 'report_rows': 1, 'return_quantity': 2},
                                              {'status': 'CLOSED', 'report_rows': 2, 'return_quantity': 4}])
        self.assertEqual(result['resolutions'], [{'resolution': 'Refund', 'report_rows': 2, 'return_quantity': 5},
                                                 {'resolution': 'Replacement', 'report_rows': 1, 'return_quantity': 1}])
        self.assertEqual(result['currency'], 'USD')
        self.assertEqual(result['refund_amount'], '29.99')
        self.assertEqual(result['refunded_by_currency'], [{'currency': 'USD', 'amount': '29.99', 'rows': 2}])
        self.assertEqual(result['rows_with_refunded_amount'], 2)
        self.assertEqual(result['rows_without_refunded_amount'], 1)
        self.assertEqual(result['label_cost_by_currency'], [{'currency': 'USD', 'amount': '7.50', 'rows': 2}])
        self.assertEqual(result['a_to_z_claims'], {'y': 1, 'n': 2, 'blank': 0, 'unrecognized': 0})
        self.assertEqual(result['distinct_orders'], 2)
        self.assertEqual(result['distinct_amazon_rma_ids'], 3)
        self.assertIn('return_requests_by_request_date', result['metric_basis'])
        output = json.dumps(result)
        for secret in ('111-2222222', 'RMA-SECRET', 'TRACK-SECRET', 'Secret Widget', 'SKU-SECRET', 'B0SECRETASIN'):
            self.assertNotIn(secret, output)

    def test_mfn_returns_header_normalization_and_strict_failures(self):
        # Underscored headers normalize to the same columns.
        header = ('order_id\treturn_request_date\treturn_quantity\treturn_reason\n'
                  '111-2222222-3333333\t2026-01-01\t1\tNo longer needed\n')
        result = analyze_report(MFN_RETURNS_REPORT, header, CONTEXT)
        self.assertEqual(result['report_rows'], 1)
        base = ('order-id\treturn-request-date\treturn-quantity\treturn-reason\n')
        good = base + '111-2222222-3333333\t2026-01-01\t1\tNo longer needed\n'
        for text in (base + '111-2222222-3333333\t2026-01-01\t1\n',
                     base + '111-2222222-3333333\t2026-01-01\t-1\tNo longer needed\n',
                     base + '111-2222222-3333333\t2025-12-31\t1\tNo longer needed\n',
                     'order-id\treturn-request-date\treturn-quantity\n'
                     '111-2222222-3333333\t2026-01-01\t1\n',
                     'order-id\torder_id\treturn-request-date\treturn-quantity\treturn-reason\n'
                     '111-2222222-3333333\tx\t2026-01-01\t1\tNo longer needed\n'):
            with self.subTest(text=text[:60]), self.assertRaises(ValueError):
                analyze_report(MFN_RETURNS_REPORT, text, CONTEXT)
        # A bad money cell is counted and skipped, not fatal.
        bad_money = (base.replace('return-reason', 'return-reason\trefunded-amount\tcurrency-code')
                     + '111-2222222-3333333\t2026-01-01\t1\tNo longer needed\tlots\tUSD\n')
        result = analyze_report(MFN_RETURNS_REPORT, bad_money, CONTEXT)
        self.assertEqual(result['money_skipped_rows'], {'refunded_amount': 1})
        self.assertEqual(result['rows_with_refunded_amount'], 0)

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


class FbaDetailAnalyticsTests(unittest.TestCase):
    SNAPSHOT_CONTEXT = {'region': 'NA', 'marketplace_id': MARKET,
                        'timezone': 'America/Los_Angeles', 'pagination_complete': True}

    def test_afn_inventory_snapshot_aggregates(self):
        header = ('seller-sku\tfnsku\tasin\tcondition-type\twarehouse-condition-code\tquantity-available\n')
        rows = ('SKU-SECRET-1\tFNSKU-SECRET-1\tB0SECRETASIN1\tNew\tSELLABLE\t10\n'
                'SKU-SECRET-2\tFNSKU-SECRET-2\tB0SECRETASIN2\tUsed\tSELLABLE\t4\n'
                'SKU-SECRET-3\tFNSKU-SECRET-3\tB0SECRETASIN3\tNew\tUNSELLABLE\t2\n')
        result = analyze_report(FBA_INVENTORY_REPORT, header + rows, self.SNAPSHOT_CONTEXT)
        self.assertEqual(result['report_rows'], 3)
        self.assertEqual(result['quantity_available'], 16)
        self.assertEqual(result['by_condition_type'],
                         [{'condition_type': 'New', 'report_rows': 2, 'quantity_available': 12},
                          {'condition_type': 'Used', 'report_rows': 1, 'quantity_available': 4}])
        self.assertEqual(result['by_warehouse_condition'],
                         [{'warehouse_condition_code': 'SELLABLE', 'report_rows': 2, 'quantity_available': 14},
                          {'warehouse_condition_code': 'UNSELLABLE', 'report_rows': 1, 'quantity_available': 2}])
        self.assertIsNone(result['coverage']['date_coverage_complete'])
        self.assertEqual(result['requested_period']['date_basis'], 'snapshot')
        output = json.dumps(result)
        for secret in ('SKU-SECRET', 'FNSKU-SECRET', 'B0SECRETASIN'):
            self.assertNotIn(secret, output)

    def test_afn_inventory_strict_failures(self):
        base = 'seller-sku\tquantity-available\n'
        for text in (base + 'SKU-SECRET\t-1\n',
                     base + 'SKU-SECRET\tlots\n',
                     'seller-sku\nSKU-SECRET\n'):
            with self.subTest(text=text[:40]), self.assertRaises(ValueError):
                analyze_report(FBA_INVENTORY_REPORT, text, self.SNAPSHOT_CONTEXT)
        # A period report still needs its window: missing dates fail.
        with self.assertRaises(ValueError):
            analyze_report(SALES_REPORT, '{}', self.SNAPSHOT_CONTEXT)

    def test_inventory_planning_snapshot_aggregates(self):
        header = ('snapshot-date\tsku\tfnsku\tasin\tproduct-name\tcondition\tavailable\t'
                  'pending-removal-quantity\tinv-age-0-to-30-days\tinv-age-365-plus-days\tcurrency\t'
                  'estimated-storage-cost-next-month\trecommended-removal-quantity\talert\t'
                  'recommended-action\tmarketplace\tno-sale-last-6-months\treserved-quantity\t'
                  'unfulfillable-quantity\tyour-price\n')
        rows = ('2026-01-01\tSKU-SECRET-1\tFNSKU-SECRET-1\tB0SECRETASIN1\tSecret Widget\tNew\t50\t'
                '0\t40\t5\tUSD\t12.50\t0\tEXCESS\tLOWER_PRICE\tATVPDKIKX0DER\tN\t5\t1\t19.99\n'
                '2026-01-01\tSKU-SECRET-2\tFNSKU-SECRET-2\tB0SECRETASIN2\tSecret Gadget\tNew\t0\t'
                '3\t0\t20\tUSD\t8.25\t3\tLOW\tREMOVE\tATVPDKIKX0DER\tY\t0\t2\t9.99\n')
        result = analyze_report(FBA_PLANNING_REPORT, header + rows, self.SNAPSHOT_CONTEXT)
        self.assertEqual(result['report_rows'], 2)
        self.assertEqual(result['snapshot_dates'], ['2026-01-01'])
        self.assertTrue(result['coverage']['date_coverage_complete'])
        self.assertEqual(result['sums']['available'], 50)
        self.assertEqual(result['sums']['inv_age_0_to_30_days'], 40)
        self.assertEqual(result['sums']['inv_age_365_plus_days'], 25)
        self.assertEqual(result['sums']['recommended_removal_quantity'], 3)
        self.assertEqual(result['money_by_currency']['estimated_storage_cost_next_month'],
                         [{'currency': 'USD', 'amount': '20.75', 'rows': 2}])
        self.assertEqual(result['by_alert'],
                         [{'alert': 'EXCESS', 'report_rows': 1}, {'alert': 'LOW', 'report_rows': 1}])
        self.assertEqual(result['rows_with_no_sale_last_6_months'], 1)
        self.assertEqual(result['rows_with_recommended_removal'], 1)
        self.assertEqual(result['rows_with_zero_available'], 1)
        output = json.dumps(result)
        for secret in ('SKU-SECRET', 'FNSKU-SECRET', 'B0SECRETASIN', 'Secret Widget', 'Secret Gadget'):
            self.assertNotIn(secret, output)
        # Mixed snapshot dates leave coverage unproven, not complete.
        mixed = header + rows.replace('2026-01-01\tSKU-SECRET-2', '2026-01-02\tSKU-SECRET-2', 1)
        result = analyze_report(FBA_PLANNING_REPORT, mixed, self.SNAPSHOT_CONTEXT)
        self.assertIsNone(result['coverage']['date_coverage_complete'])
        self.assertEqual(result['snapshot_dates'], ['2026-01-01', '2026-01-02'])
        # Missing snapshot-date column fails.
        with self.assertRaises(ValueError):
            analyze_report(FBA_PLANNING_REPORT, 'sku\tavailable\nSKU-SECRET\t5\n', self.SNAPSHOT_CONTEXT)

    def test_fba_reimbursements_by_approval_date(self):
        header = ('approval-date\treimbursement-id\tcase-id\tamazon-order-id\treason\tsku\tfnsku\tasin\t'
                  'product-name\tcondition\tcurrency-unit\tamount-per-unit\tamount-total\t'
                  'quantity-reimbursed-cash\tquantity-reimbursed-inventory\tquantity-reimbursed-total\t'
                  'original-reimbursement-id\toriginal-reimbursement-type\n')
        rows = ('2026-01-01\tREIMB-SECRET-1\tCASE-SECRET-1\t111-2222222-3333333\tDamaged\t'
                'SKU-SECRET-1\tFNSKU-SECRET-1\tB0SECRETASIN1\tSecret Widget\tNew\tUSD\t9.99\t19.98\t'
                '2\t0\t2\t\t\n'
                '2026-01-02\tREIMB-SECRET-2\tCASE-SECRET-2\t111-2222222-4444444\tLost\t'
                'SKU-SECRET-2\tFNSKU-SECRET-2\tB0SECRETASIN2\tSecret Gadget\tNew\tUSD\t5.00\t5.00\t'
                '0\t1\t1\t\t\n')
        result = analyze_report(FBA_REIMBURSEMENTS_REPORT, header + rows, CONTEXT)
        self.assertEqual(result['report_rows'], 2)
        self.assertEqual(result['amount_total_by_currency'],
                         [{'currency': 'USD', 'amount': '24.98', 'rows': 2}])
        self.assertEqual(result['quantities'], {'quantity_reimbursed_cash': 2,
                                                'quantity_reimbursed_inventory': 1,
                                                'quantity_reimbursed_total': 3})
        self.assertEqual(result['by_reason'],
                         [{'reason': 'Damaged', 'report_rows': 1, 'quantity_reimbursed_total': 2},
                          {'reason': 'Lost', 'report_rows': 1, 'quantity_reimbursed_total': 1}])
        self.assertEqual(result['distinct_reimbursement_ids'], 2)
        output = json.dumps(result)
        for secret in ('REIMB-SECRET', 'CASE-SECRET', '111-2222222', 'SKU-SECRET', 'B0SECRETASIN'):
            self.assertNotIn(secret, output)
        # A row outside the requested window fails, like the returns parsers.
        outside = header + rows + ('2025-12-31\tREIMB-SECRET-3\tCASE-SECRET-3\t111-2222222-5555555\t'
                                   'Damaged\tSKU-SECRET-3\tFNSKU-SECRET-3\tB0SECRETASIN3\tSecret Thing\tNew\t'
                                   'USD\t1.00\t1.00\t1\t0\t1\t\t\n')
        with self.assertRaises(ValueError):
            analyze_report(FBA_REIMBURSEMENTS_REPORT, outside, CONTEXT)

    def test_fba_storage_monthly_fees(self):
        header = ('asin\tfnsku\tproduct_name\tfulfillment_center\tcountry_code\tlongest_side\t'
                  'median_side\tshortest_side\tmeasurement_units\tweight\tweight_units\titem_volume\t'
                  'volume_units\tproduct_size_tier\taverage_quantity_on_hand\taverage_quantity_pending_removal\t'
                  'estimated_total_item_volume\tmonth_of_charge\tstorage_rate\tstorage_utilization_ratio\t'
                  'storage_utilization_ratio_units\tbase_rate\tutilization_surcharge_rate\tavg_qty_for_sus\t'
                  'est_vol_for_sus\test_base_msf\test_sus\tcurrency\testimated_monthly_storage_fee\t'
                  'dangerous_goods_storage_type\teligible_for_inventory_discount\t'
                  'qualifies_for_inventory_discount\ttotal_incentive_fee_amount\t'
                  'breakdown_incentive_fee_amount\taverage_quantity_customer_orders\n')
        rows = ('B0SECRETASIN1\tFNSKU-SECRET-1\tSecret Widget\tFC-SECRET-1\tUS\t10\t8\t2\tinches\t1.5\t'
                'pounds\t160\tcubic-inches\tSmall standard\t20.5\t1.0\t3280\t2026-01-01\t0.50\t1.0\t'
                'ratio\t0.40\t0.10\t0\t0\t0\t0\tUSD\t12.50\t\tY\tY\t0\t0\t15.0\n'
                'B0SECRETASIN2\tFNSKU-SECRET-2\tSecret Gadget\tFC-SECRET-2\tUS\t12\t9\t3\tinches\t2.0\t'
                'pounds\t324\tcubic-inches\tLarge standard\t10.0\t0\t3240\t2026-01\t0.60\t1.0\t'
                'ratio\t0.50\t0.10\t0\t0\t0\t0\tUSD\t8.25\t\tN\tN\t1.00\t0.50\t8.0\n')
        result = analyze_report(FBA_STORAGE_REPORT, header + rows, CONTEXT)
        self.assertEqual(result['report_rows'], 2)
        self.assertEqual(result['months'], ['2026-01'])
        self.assertEqual(result['money_by_currency']['estimated_monthly_storage_fee'],
                         [{'currency': 'USD', 'amount': '20.75', 'rows': 2}])
        self.assertEqual(result['money_by_currency']['total_incentive_fee_amount'],
                         [{'currency': 'USD', 'amount': '1.00', 'rows': 2}])
        self.assertEqual(result['decimal_sums']['average_quantity_on_hand'],
                         {'total': '30.5', 'rows': 2})
        self.assertEqual(result['by_fulfillment_center'],
                         [{'fulfillment_center': 'FC-SECRET-1', 'report_rows': 1,
                           'estimated_monthly_storage_fee_by_currency':
                               [{'currency': 'USD', 'amount': '12.50', 'rows': 1}]},
                          {'fulfillment_center': 'FC-SECRET-2', 'report_rows': 1,
                           'estimated_monthly_storage_fee_by_currency':
                               [{'currency': 'USD', 'amount': '8.25', 'rows': 1}]}])
        self.assertIsNone(result['coverage']['date_coverage_complete'])
        output = json.dumps(result)
        for secret in ('B0SECRETASIN', 'FNSKU-SECRET', 'Secret Widget', 'Secret Gadget'):
            self.assertNotIn(secret, output)
        # A row from another month, and a non-month label, both fail.
        for bad_month in ('2025-12-01', 'Jan-2026'):
            bad = header + rows.replace('2026-01-01', bad_month, 1)
            with self.subTest(bad_month=bad_month), self.assertRaises(ValueError):
                analyze_report(FBA_STORAGE_REPORT, bad, CONTEXT)
        # The file has no SKU column: a minimal file without one must pass.
        minimal = ('month_of_charge\testimated_monthly_storage_fee\tcurrency\n'
                   '2026-01\t5.00\tUSD\n')
        result = analyze_report(FBA_STORAGE_REPORT, minimal, CONTEXT)
        self.assertEqual(result['report_rows'], 1)
        self.assertEqual(result['months'], ['2026-01'])

    def test_fba_removal_order_detail(self):
        header = ('request-date\torder-id\torder-source\torder-type\tservice-speed\torder-status\t'
                  'last-updated-date\tsku\tfnsku\tdisposition\trequested-quantity\tcancelled-quantity\t'
                  'disposed-quantity\tshipped-quantity\tin-process-quantity\tremoval-fee\tcurrency\n')
        rows = ('2026-01-01\tORDER-SECRET-1\tSELLER\tDisposal\tStandard\tCompleted\t2026-01-02\t'
                'SKU-SECRET-1\tFNSKU-SECRET-1\tUnsellable\t10\t0\t10\t0\t0\t2.50\tUSD\n'
                '2026-01-02\tORDER-SECRET-2\tSELLER\tReturn\tStandard\tPending\t2026-01-02\t'
                'SKU-SECRET-2\tFNSKU-SECRET-2\tSellable\t5\t1\t0\t2\t2\t1.75\tUSD\n')
        result = analyze_report(FBA_REMOVAL_REPORT, header + rows, CONTEXT)
        self.assertEqual(result['report_rows'], 2)
        self.assertEqual(result['quantities'], {'requested_quantity': 15, 'cancelled_quantity': 1,
                                                'disposed_quantity': 10, 'shipped_quantity': 2,
                                                'in_process_quantity': 2})
        self.assertEqual(result['removal_fee_by_currency'],
                         [{'currency': 'USD', 'amount': '4.25', 'rows': 2}])
        self.assertEqual(result['by_order_status'],
                         [{'order_status': 'Completed', 'report_rows': 1,
                           'requested_quantity': 10, 'shipped_quantity': 0},
                          {'order_status': 'Pending', 'report_rows': 1,
                           'requested_quantity': 5, 'shipped_quantity': 2}])
        self.assertEqual(result['distinct_order_ids'], 2)
        output = json.dumps(result)
        for secret in ('ORDER-SECRET', 'SKU-SECRET', 'FNSKU-SECRET'):
            self.assertNotIn(secret, output)
        outside = header + rows + ('2025-12-31\tORDER-SECRET-3\tSELLER\tDisposal\tStandard\t'
                                   'Completed\t2026-01-01\tSKU-SECRET-3\tFNSKU-SECRET-3\tUnsellable\t'
                                   '1\t0\t1\t0\t0\t0.50\tUSD\n')
        with self.assertRaises(ValueError):
            analyze_report(FBA_REMOVAL_REPORT, outside, CONTEXT)
        with self.assertRaises(ValueError):
            analyze_report(FBA_REMOVAL_REPORT, 'requested-quantity\n1\n', CONTEXT)

    def test_planning_reserved_quantity_current_header(self):
        # The current official planning list names the column
        # 'Total Reserved Quantity', not the older 'reserved-quantity'.
        header = 'snapshot-date\tsku\tTotal Reserved Quantity\tavailable\n'
        rows = '2026-01-01\tSKU-SECRET\t7\t50\n'
        result = analyze_report(FBA_PLANNING_REPORT, header + rows, self.SNAPSHOT_CONTEXT)
        self.assertEqual(result['sums']['reserved_quantity'], 7)
        self.assertEqual(result['sums']['available'], 50)


if __name__ == '__main__':
    unittest.main()
