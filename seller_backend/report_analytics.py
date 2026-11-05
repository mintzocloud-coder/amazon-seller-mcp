"""Bounded, pure analysis of downloaded SP-API reports; never reads files or URLs."""
from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from typing import Any

SALES_REPORT = 'GET_SALES_AND_TRAFFIC_REPORT'
RETURNS_REPORT = 'GET_FBA_FULFILLMENT_CUSTOMER_RETURNS_DATA'
MFN_RETURNS_REPORT = 'GET_FLAT_FILE_RETURNS_DATA_BY_RETURN_DATE'
FBA_INVENTORY_REPORT = 'GET_AFN_INVENTORY_DATA'
FBA_PLANNING_REPORT = 'GET_FBA_INVENTORY_PLANNING_DATA'
FBA_REIMBURSEMENTS_REPORT = 'GET_FBA_REIMBURSEMENTS_DATA'
FBA_STORAGE_REPORT = 'GET_FBA_STORAGE_FEE_CHARGES_DATA'
FBA_REMOVAL_REPORT = 'GET_FBA_FULFILLMENT_REMOVAL_ORDER_DETAIL_DATA'
SNAPSHOT_REPORTS = frozenset({FBA_INVENTORY_REPORT, FBA_PLANNING_REPORT})
SETTLEMENT_REPORT_V2 = 'GET_V2_SETTLEMENT_REPORT_DATA_FLAT_FILE_V2'
SETTLEMENT_REPORT_V1 = 'GET_V2_SETTLEMENT_REPORT_DATA_FLAT_FILE'
SETTLEMENT_REPORTS = frozenset({SETTLEMENT_REPORT_V2, SETTLEMENT_REPORT_V1})
REPORT_TYPES = frozenset({SALES_REPORT, RETURNS_REPORT, MFN_RETURNS_REPORT,
                          FBA_INVENTORY_REPORT, FBA_PLANNING_REPORT, FBA_REIMBURSEMENTS_REPORT,
                          FBA_STORAGE_REPORT, FBA_REMOVAL_REPORT,
                          SETTLEMENT_REPORT_V2, SETTLEMENT_REPORT_V1})
# Settlement files carry one marketplace-name string per row, not a marketplace
# id. These are Amazon's canonical marketplace site names for the marketplace
# ids already verified in this project via SP-API participations (30-31 Oct
# 2026); a requested marketplace with no entry here fails closed instead of
# guessing. Rows whose name is absent from this map are counted, never
# attributed.
MARKETPLACE_NAMES = {
    'ATVPDKIKX0DER': 'Amazon.com', 'A2EUQ1WTGCTBG2': 'Amazon.ca',
    'A1AM78C64UM0Y8': 'Amazon.com.mx', 'A1F83G8C2ARO7P': 'Amazon.co.uk',
    'A1PA6795UKMFR9': 'Amazon.de', 'A13V1IB3VIYZZH': 'Amazon.fr',
    'APJ6JRA9NG5V4': 'Amazon.it', 'A1RKKUPIHCS9HS': 'Amazon.es',
    'A1805IZSGTT6HS': 'Amazon.nl', 'AMEN7PMS3EDWL': 'Amazon.com.be',
    'A2NODRKZP88ZB9': 'Amazon.se', 'A1C3SOZRARQ6R3': 'Amazon.pl',
    'A28R8C7NBKEWEA': 'Amazon.ie',
}
MAX_BYTES = 5_000_000
MAX_ROWS = 10_000
MAX_FIELDS = 128
MAX_FIELD_CHARS = 16_384
MAX_WINDOW_DAYS = 732
# Only these fixed labels may leave the parser. Unknown codes and free text are
# counted under OTHER_OR_UNRECOGNIZED, never echoed (including customer comments).
RETURN_REASONS = frozenset({
    'UNWANTED_ITEM', 'DEFECTIVE', 'NOT_COMPATIBLE', 'DAMAGED_BY_FC',
    'DAMAGED_BY_CARRIER', 'MISSING_PARTS', 'APPAREL_TOO_SMALL',
    'APPAREL_TOO_LARGE', 'APPAREL_STYLE', 'APPAREL_FIT', 'APPAREL_COLOR',
    'NOT_AS_DESCRIBED', 'ORDERED_WRONG_ITEM', 'SWITCHEROO',
    'MISSED_ESTIMATED_DELIVERY', 'FOUND_BETTER_PRICE', 'NO_REASON_GIVEN',
    'UNDELIVERABLE_UNKNOWN', 'UNDELIVERABLE_REFUSED', 'EXTRA_ITEM',
})


def _fail(code: str) -> None:
    raise ValueError('report_analytics_' + code)


def _number(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        _fail('invalid_number')
    raw = str(value)
    if len(raw) > 64 or not re.fullmatch(r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d{1,3})?', raw):
        _fail('invalid_number')
    try:
        result = Decimal(raw)
    except InvalidOperation:
        _fail('invalid_number')
    if not result.is_finite() or result < 0 or result > Decimal('1e18') or result.as_tuple().exponent < -12:
        _fail('number_out_of_range')
    return result


def _signed_number(value: Any) -> Decimal:
    """Like _number, but settlement amounts may be negative (refunds, fees)."""
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        _fail('invalid_number')
    raw = str(value)
    if len(raw) > 64 or not re.fullmatch(r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d{1,3})?', raw):
        _fail('invalid_number')
    try:
        result = Decimal(raw)
    except InvalidOperation:
        _fail('invalid_number')
    if not result.is_finite() or abs(result) > Decimal('1e18') or result.as_tuple().exponent < -12:
        _fail('number_out_of_range')
    return result


def _optional_number(value: Any, signed: bool = False) -> Decimal | None:
    if value is None or value == '':
        return None
    return _signed_number(value) if signed else _number(value)


def _optional_count(value: Any) -> int | None:
    if value is None or value == '':
        return None
    return _count(value)


def _label(value: Any, pattern: str, maximum: int) -> str:
    """Pattern-bounded Amazon vocabulary label (transaction/amount types and
    descriptions are Amazon-controlled codes, not customer free text). Anything
    outside the pattern is bucketed as OTHER, never echoed raw."""
    if not isinstance(value, str) or len(value) > maximum or not re.fullmatch(pattern, value):
        return 'OTHER'
    return value


def _count(value: Any) -> int | None:
    if value is None:
        return None
    number = _number(value)
    if number != number.to_integral_value():
        _fail('invalid_count')
    return int(number)


def _day(value: Any) -> date:
    if not isinstance(value, str) or len(value) > 40:
        _fail('invalid_date')
    try:
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            return date.fromisoformat(value)
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if stamp.tzinfo is None:
            _fail('date_timezone_required')
        return stamp.date()
    except ValueError:
        _fail('invalid_date')


def _context(context: Mapping[str, Any], snapshot: bool = False) -> tuple[dict, date | None, date | None]:
    if not isinstance(context, Mapping):
        _fail('invalid_context')
    region, market = context.get('region'), context.get('marketplace_id')
    if not isinstance(region, str) or region not in {'NA', 'EU', 'FE'} or not isinstance(market, str) or not re.fullmatch(r'[A-Z0-9]{8,20}', market):
        _fail('invalid_marketplace_context')
    raw_start, raw_end = context.get('data_start_time'), context.get('data_end_time')
    if snapshot and (raw_start is None or raw_end is None):
        # Snapshot reports carry no request window: a missing half means
        # no window at all, never a half-open window.
        start = end = None
    else:
        start, end = _day(raw_start), _day(raw_end)
        if start > end or (end - start).days >= MAX_WINDOW_DAYS:
            _fail('invalid_window')
    pagination = context.get('pagination_complete')
    if pagination is not None and not isinstance(pagination, bool):
        _fail('invalid_pagination_context')
    timezone = context.get('timezone')
    if timezone is not None and (not isinstance(timezone, str) or not re.fullmatch(r'[A-Za-z0-9_+./-]{1,64}', timezone)):
        _fail('invalid_timezone_context')
    section = context.get('sales_section', 'by_date')
    if section not in ('by_date', 'by_asin'):
        _fail('invalid_sales_section')
    return {'region': region, 'marketplace_id': market, 'sales_section': section,
            'requested_period': {'start': start.isoformat() if start else None,
                                 'end': end.isoformat() if end else None,
                                 'date_basis': 'snapshot' if snapshot else 'report_calendar_dates_inclusive',
                                 'timezone': timezone},
            'pagination_complete': pagination}, start, end
    pagination = context.get('pagination_complete')
    if pagination is not None and not isinstance(pagination, bool):
        _fail('invalid_pagination_context')
    timezone = context.get('timezone')
    if timezone is not None and (not isinstance(timezone, str) or not re.fullmatch(r'[A-Za-z0-9_+./-]{1,64}', timezone)):
        _fail('invalid_timezone_context')
    section = context.get('sales_section', 'by_date')
    if section not in ('by_date', 'by_asin'):
        _fail('invalid_sales_section')
    return {'region': region, 'marketplace_id': market, 'sales_section': section,
            'requested_period': {'start': start.isoformat(), 'end': end.isoformat(),
                                 'date_basis': 'report_calendar_dates_inclusive', 'timezone': timezone},
            'pagination_complete': pagination}, start, end


def _bounds(value: Any) -> None:
    stack = [(value, 0)]
    nodes = 0
    while stack:
        item, depth = stack.pop()
        nodes += 1
        if depth > 24 or nodes > 500_000:
            _fail('structure_limit')
        if isinstance(item, dict):
            if len(item) > MAX_FIELDS:
                _fail('field_limit')
            stack.extend((k, depth + 1) for k in item)
            stack.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, list):
            if len(item) > MAX_ROWS:
                _fail('row_limit')
            stack.extend((v, depth + 1) for v in item)
        elif isinstance(item, str) and len(item) > MAX_FIELD_CHARS:
            _fail('field_size_limit')


def _object_pairs(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            _fail('duplicate_json_key')
        result[key] = value
    return result


def _reject_constant(_: str) -> None:
    _fail('nonfinite_number')


def _sales_document(text: str) -> dict:
    try:
        payload = json.loads(text, parse_float=_number, parse_int=lambda x: int(_number(x)),
                             parse_constant=_reject_constant, object_pairs_hook=_object_pairs)
    except (json.JSONDecodeError, RecursionError):
        _fail('invalid_json')
    _bounds(payload)
    if not isinstance(payload, dict):
        _fail('invalid_sales_schema')
    return payload


def _sales_spec(payload: dict, context: dict, start: date, end: date) -> dict:
    spec = payload.get('reportSpecification')
    if not isinstance(spec, dict) or spec.get('reportType') != SALES_REPORT:
        _fail('invalid_sales_specification')
    if spec.get('marketplaceIds') != [context['marketplace_id']]:
        _fail('marketplace_mismatch_or_combined_report')
    if _day(spec.get('dataStartTime')) != start or _day(spec.get('dataEndTime')) != end:
        _fail('period_mismatch')
    options = spec.get('reportOptions')
    if not isinstance(options, dict) or options.get('dateGranularity', 'DAY') != 'DAY':
        _fail('daily_granularity_required')
    return options


def _sales_money(sales: dict) -> tuple[Decimal | None, str | None]:
    money = sales.get('orderedProductSales')
    if money is None:
        return None, None
    if not isinstance(money, dict) or not re.fullmatch(r'[A-Z]{3}', str(money.get('currencyCode', ''))):
        _fail('invalid_currency')
    return _number(money.get('amount')), money['currencyCode']


def _sales(text: str, context: dict, start: date, end: date) -> dict:
    payload = _sales_document(text)
    _sales_spec(payload, context, start, end)
    rows = payload.get('salesAndTrafficByDate')
    if not isinstance(rows, list):
        _fail('invalid_sales_rows')
    seen, daily, currencies = set(), [], {}
    for row in rows:
        if not isinstance(row, dict):
            _fail('invalid_sales_row')
        day = _day(row.get('date'))
        if not start <= day <= end:
            _fail('row_outside_period')
        if day in seen:
            _fail('duplicate_date')
        seen.add(day)
        sales, traffic = row.get('salesByDate', {}), row.get('trafficByDate', {})
        if not isinstance(sales, dict) or not isinstance(traffic, dict):
            _fail('invalid_sales_metrics')
        money = sales.get('orderedProductSales')
        amount, currency = None, None
        if money is not None:
            amount, currency = _sales_money(sales)
            # Up to 10,000 values, each <= 1e18 with 12 fractional places.
            # Isolate exact monetary sums from the caller's Decimal context.
            with localcontext() as decimal_context:
                decimal_context.prec = 40
                currencies[currency] = currencies.get(currency, Decimal(0)) + amount
        box = traffic.get('buyBoxPercentage')
        if box is not None:
            box = _number(box)
            if box > 100:
                _fail('percentage_out_of_range')
        daily.append({'date': day.isoformat(),
                      'ordered_product_sales': None if amount is None else format(amount, 'f'),
                      'currency': currency, 'units_ordered': _count(sales.get('unitsOrdered')),
                      'total_order_items': _count(sales.get('totalOrderItems')),
                      'sessions': _count(traffic.get('sessions')), 'page_views': _count(traffic.get('pageViews')),
                      'buy_box_percentage': None if box is None else format(box, 'f')})
    daily.sort(key=lambda r: r['date'])
    expected = {start + timedelta(days=i) for i in range((end - start).days + 1)}
    missing = sorted(d.isoformat() for d in expected - seen)
    totals = {}
    for key in ('units_ordered', 'total_order_items', 'sessions', 'page_views'):
        values = [row[key] for row in daily]
        totals[key] = sum(values) if values and all(v is not None for v in values) else None
    return {'daily': daily, 'totals_for_observed_rows': totals,
            'ordered_product_sales_by_currency': [{'currency': k, 'amount': format(v, 'f')}
                                                  for k, v in sorted(currencies.items())],
            'money_coverage_complete': bool(daily) and all(row['currency'] is not None for row in daily),
            'coverage': {'observed_dates': sorted(d.isoformat() for d in seen), 'missing_dates': missing,
                         'date_coverage_complete': not missing},
            'metric_basis': 'ordered_product_sales_and_order_date; order_items_are_not_order_count',
            'buy_box_aggregation': 'daily_source_values_only; no_unweighted_period_average',
            'organic_vs_ads': 'unavailable_from_this_report'}


def _sales_by_asin(text: str, context: dict, start: date, end: date) -> dict:
    """Per-ASIN section of the same sales/traffic document (Detail Page views:
    By Parent Item, By Child Item, and by SKU are separate requests that differ
    only in reportOptions.asinGranularity). Metric fields mirror the by-date
    section; the by-date parser deliberately ignores this array, so the two
    sections never double-count. Live shape note: by-ASIN rows are unit-tested
    against the documented structure (salesAndTrafficByAsin / salesByAsin /
    trafficByAsin, asinGranularity PARENT/CHILD/SKU); first live document
    verification is still pending, like the by-date parser was before use."""
    payload = _sales_document(text)
    options = _sales_spec(payload, context, start, end)
    granularity = options.get('asinGranularity', 'PARENT')
    if granularity not in ('PARENT', 'CHILD', 'SKU'):
        _fail('invalid_asin_granularity')
    rows = payload.get('salesAndTrafficByAsin')
    if not isinstance(rows, list):
        _fail('invalid_asin_rows')
    if len(rows) > MAX_ROWS:
        _fail('row_limit')
    seen, parsed, currencies = set(), [], {}
    for row in rows:
        if not isinstance(row, dict):
            _fail('invalid_asin_row')
        parent = row.get('parentAsin')
        child = row.get('childAsin')
        single = row.get('asin')
        sku = row.get('sku')
        # Row identity: a child row carries childAsin, a parent-granularity row
        # carries only parentAsin, a SKU-granularity row may carry only sku.
        identity = child if child is not None else (single if single is not None else parent)
        if parent is not None and (not isinstance(parent, str) or not re.fullmatch(r'[A-Z0-9]{10}', parent)):
            _fail('invalid_asin_row')
        if identity is not None and (not isinstance(identity, str) or not re.fullmatch(r'[A-Z0-9]{10}', identity)):
            _fail('invalid_asin_row')
        if sku is not None and (not isinstance(sku, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _.\-]{0,39}', sku)):
            _fail('invalid_asin_row')
        if identity is None and sku is None:
            _fail('invalid_asin_row')
        key = identity if identity is not None else ('SKU:' + sku)
        if key in seen:
            _fail('duplicate_asin')
        seen.add(key)
        sales, traffic = row.get('salesByAsin', {}), row.get('trafficByAsin', {})
        if not isinstance(sales, dict) or not isinstance(traffic, dict):
            _fail('invalid_asin_metrics')
        amount, currency = None, None
        if sales.get('orderedProductSales') is not None:
            amount, currency = _sales_money(sales)
            with localcontext() as decimal_context:
                decimal_context.prec = 40
                currencies[currency] = currencies.get(currency, Decimal(0)) + amount
        box = traffic.get('buyBoxPercentage')
        if box is not None:
            box = _number(box)
            if box > 100:
                _fail('percentage_out_of_range')
        parsed.append({'asin': identity, 'parent_asin': parent, 'sku': sku,
                       'ordered_product_sales': None if amount is None else format(amount, 'f'),
                       'currency': currency, 'units_ordered': _count(sales.get('unitsOrdered')),
                       'total_order_items': _count(sales.get('totalOrderItems')),
                       'sessions': _count(traffic.get('sessions')),
                       'page_views': _count(traffic.get('pageViews')),
                       'buy_box_percentage': None if box is None else format(box, 'f')})
    parsed.sort(key=lambda r: (r['parent_asin'] or '', r['asin'] or '', r['sku'] or ''))
    totals = {}
    for key in ('units_ordered', 'total_order_items', 'sessions', 'page_views'):
        values = [row[key] for row in parsed]
        totals[key] = sum(values) if values and all(v is not None for v in values) else None
    rollup: dict[str, dict] = {}
    for row in parsed:
        group = row['parent_asin'] or row['asin'] or row['sku']
        bucket = rollup.setdefault(group, {'parent_asin': group, 'asin_rows': 0,
                                           'units_ordered': 0, 'total_order_items': 0,
                                           'sessions': 0, 'page_views': 0,
                                           'ordered_product_sales': {}})
        bucket['asin_rows'] += 1
        for key in ('units_ordered', 'total_order_items', 'sessions', 'page_views'):
            if row[key] is None:
                bucket[key] = None
            elif bucket[key] is not None:
                bucket[key] += row[key]
        if row['ordered_product_sales'] is not None:
            with localcontext() as decimal_context:
                decimal_context.prec = 40
                bucket['ordered_product_sales'][row['currency']] = format(
                    Decimal(bucket['ordered_product_sales'].get(row['currency'], '0'))
                    + Decimal(row['ordered_product_sales']), 'f')
    return {'asin_rows': len(parsed), 'rows': parsed, 'totals_for_observed_rows': totals,
            'ordered_product_sales_by_currency': [{'currency': k, 'amount': format(v, 'f')}
                                                  for k, v in sorted(currencies.items())],
            'money_coverage_complete': bool(parsed) and all(row['currency'] is not None for row in parsed),
            'asin_granularity': granularity,
            'parent_rollup': [rollup[k] for k in sorted(rollup)],
            'coverage': {'observed_asins': len(parsed), 'date_coverage_complete': None,
                         'reason': 'asin_rows_have_no_dates; period_coverage_comes_from_by_date_section'},
            'metric_basis': 'asin_level_ordered_product_sales_and_traffic; period_totals_are_sums_of_asin_rows'}


def _returns(text: str, context: dict, start: date, end: date) -> dict:
    reader = csv.reader(io.StringIO(text, newline=''), delimiter='\t', strict=True)
    try:
        header = next(reader)
    except (StopIteration, csv.Error):
        _fail('invalid_returns_header')
    if not header or len(header) > MAX_FIELDS or len(set(header)) != len(header):
        _fail('invalid_returns_header')
    if any(len(field) > MAX_FIELD_CHARS for field in header):
        _fail('field_size_limit')
    required = {'return-date', 'quantity', 'reason'}
    if not required <= set(header):
        _fail('missing_returns_columns')
    reasons, daily = {}, {}
    row_count = 0
    try:
        for values in reader:
            if not values:
                continue
            row_count += 1
            if row_count > MAX_ROWS:
                _fail('row_limit')
            if len(values) != len(header):
                _fail('returns_row_width')
            if any(len(v) > MAX_FIELD_CHARS for v in values):
                _fail('field_size_limit')
            row = dict(zip(header, values))
            day = _day(row['return-date'])
            if not start <= day <= end:
                _fail('row_outside_period')
            quantity = _count(row['quantity'])
            code = row['reason'] if row['reason'] in RETURN_REASONS else 'OTHER_OR_UNRECOGNIZED'
            for group, key in ((reasons, code), (daily, day.isoformat())):
                bucket = group.setdefault(key, {'report_rows': 0, 'quantity_received': 0})
                bucket['report_rows'] += 1
                bucket['quantity_received'] += quantity
    except csv.Error:
        _fail('invalid_tsv')
    return {'report_rows': row_count, 'quantity_received': sum(v['quantity_received'] for v in daily.values()),
            'daily': [{'date': k, **v} for k, v in sorted(daily.items())],
            'reasons': [{'reason': k, **v} for k, v in sorted(reasons.items())],
            'currency': None, 'refund_amount': None,
            'metric_basis': 'customer_returned_items_received_at_fulfillment_center; not_refunds_or_return_requests',
            'distinct_returns_or_orders': None,
            'coverage': {'observed_dates': sorted(daily), 'date_coverage_complete': None,
                         'reason': 'event_report_has_no_zero_event_days; coverage_cannot_be_proven_from_rows'},
            'marketplace_attribution': 'trusted_single_marketplace_download_context; no_marketplace_column_in_report'}


# MFN (seller-fulfilled) returns, GET_FLAT_FILE_RETURNS_DATA_BY_RETURN_DATE.
# Field set evidenced jointly by Funnel's Returns field list (Aug 2026)
# and the positional ReturnFBMOrderRow mapping in the C# SP-API library
# (33 tab-separated columns, header row skipped): order, order date,
# return request date/status, Amazon/merchant RMA ids, label type/cost,
# currency, carrier, tracking, label payer, A-to-Z flag, Prime flag,
# ASIN, merchant SKU, item name, return quantity, return reason,
# in-policy flag, return type, resolution, invoice number, return
# delivery date, order amount/quantity, Safe-T claim fields, refunded
# amount, category. FBA returns are NOT in this file (and MFN returns
# are NOT in the FBA file) — the two parsers must never be mixed.
# Header spellings are matched NORMALISED (lowercased, hyphens/
# underscores/spaces removed) because flat-file header spellings vary
# by download path; the field set above is what is asserted, not one
# guessed hyphenation. Only the columns the analysis needs are
# required. No identifier, product name, tracking id, RMA id, invoice
# number or Safe-T claim id is ever echoed — aggregations and counts
# only. Date basis is the RETURN REQUEST date: a row is a return
# REQUEST in the window, not a received return and not a refund.
# Request windows are capped at 60 days per report request by the
# provider (callers chunk); the parser enforces the caller's window,
# not the 60-day cap. Money cells that fail to parse are counted under
# money_skipped and excluded from money totals, never zero-filled.
_MFN_HEADER_ALIASES = {
    'orderid': 'order_id', 'orderdate': 'order_date',
    'returnrequestdate': 'return_request_date',
    'returnrequeststatus': 'return_request_status',
    'amazonrmaid': 'amazon_rma_id', 'merchantrmaid': 'merchant_rma_id',
    'labeltype': 'label_type', 'labelcost': 'label_cost',
    'currencycode': 'currency_code', 'returncarrier': 'return_carrier',
    'trackingid': 'tracking_id', 'labeltobepaidby': 'label_to_be_paid_by',
    'atozclaim': 'a_to_z_claim', 'isprime': 'is_prime', 'asin': 'asin',
    'merchantsku': 'merchant_sku', 'itemname': 'item_name',
    'returnquantity': 'return_quantity', 'returnreason': 'return_reason',
    'inpolicy': 'in_policy', 'returntype': 'return_type',
    'resolution': 'resolution', 'invoicenumber': 'invoice_number',
    'returndeliverydate': 'return_delivery_date',
    'orderamount': 'order_amount', 'orderquantity': 'order_quantity',
    'safetactionreason': 'safe_t_action_reason',
    'safetclaimid': 'safe_t_claim_id',
    'safetclaimstate': 'safe_t_claim_state',
    'safetclaimcreationtime': 'safe_t_claim_creation_time',
    'safetclaimreimbursementamount': 'safe_t_claim_reimbursement_amount',
    'refundedamount': 'refunded_amount', 'category': 'category',
}
_MFN_REQUIRED = {'return_request_date', 'return_quantity', 'return_reason'}
_MFN_CODE_PATTERN = r'[A-Za-z0-9 _\-]{1,64}'
_MFN_SHORT_CODE_PATTERN = r'[A-Za-z0-9 _\-]{1,32}'


def _mfn_code(value, pattern):
    """Pattern-bounded vocabulary label; anything else buckets, never echoes."""
    if isinstance(value, str) and re.fullmatch(pattern, value):
        return value
    return 'OTHER_OR_UNRECOGNIZED'


def _mfn_flag(counts, value):
    if value == 'Y':
        counts['y'] += 1
    elif value == 'N':
        counts['n'] += 1
    elif value == '':
        counts['blank'] += 1
    else:
        counts['unrecognized'] += 1


def _mfn_returns(text: str, context: dict, start: date, end: date) -> dict:
    reader = csv.reader(io.StringIO(text, newline=''), delimiter='\t', strict=True)
    try:
        header = next(reader)
    except (StopIteration, csv.Error):
        _fail('invalid_mfn_returns_header')
    if not header or len(header) > MAX_FIELDS:
        _fail('invalid_mfn_returns_header')
    if any(len(field) > MAX_FIELD_CHARS for field in header):
        _fail('field_size_limit')
    columns = {}
    for field in header:
        key = re.sub(r'[\s_\-]+', '', field.strip().lower())
        canonical = _MFN_HEADER_ALIASES.get(key)
        if canonical is None:
            continue
        if canonical in columns:
            _fail('invalid_mfn_returns_header')
        columns[canonical] = field
    if not _MFN_REQUIRED <= set(columns):
        _fail('missing_mfn_returns_columns')
    daily, reasons, statuses, resolutions, types = {}, {}, {}, {}, {}
    flags = {name: {'y': 0, 'n': 0, 'blank': 0, 'unrecognized': 0}
             for name in ('a_to_z_claim', 'in_policy', 'is_prime')}
    money: dict[str, dict[str, dict]] = {}
    money_skipped: dict[str, int] = {}
    seen_orders: set = set()
    seen_rma: set = set()
    rows_with_refund = 0
    row_count = 0
    quantity_total = 0
    try:
        for values in reader:
            if not values:
                continue
            row_count += 1
            if row_count > MAX_ROWS:
                _fail('row_limit')
            if len(values) != len(header):
                _fail('mfn_returns_row_width')
            if any(len(v) > MAX_FIELD_CHARS for v in values):
                _fail('field_size_limit')
            row = dict(zip(header, values))
            get = lambda name: row.get(columns[name], '') if name in columns else ''
            day = _day(get('return_request_date'))
            if not start <= day <= end:
                _fail('row_outside_period')
            quantity = _count(get('return_quantity'))
            if get('return_delivery_date'):
                _day(get('return_delivery_date'))
            for group, key in (
                    (daily, day.isoformat()),
                    (reasons, _mfn_code(get('return_reason'), _MFN_CODE_PATTERN)),
                    (statuses, _mfn_code(get('return_request_status'), _MFN_SHORT_CODE_PATTERN)),
                    (resolutions, _mfn_code(get('resolution'), _MFN_SHORT_CODE_PATTERN)),
                    (types, _mfn_code(get('return_type'), _MFN_SHORT_CODE_PATTERN))):
                bucket = group.setdefault(key, {'report_rows': 0, 'return_quantity': 0})
                bucket['report_rows'] += 1
                bucket['return_quantity'] += quantity
            quantity_total += quantity
            for flag in flags:
                _mfn_flag(flags[flag], get(flag))
            if 'order_id' in columns and get('order_id'):
                seen_orders.add(get('order_id'))
            if 'amazon_rma_id' in columns and get('amazon_rma_id'):
                seen_rma.add(get('amazon_rma_id'))
            for field, bucket_name in (
                    ('refunded_amount', 'refunded'), ('label_cost', 'label_cost'),
                    ('order_amount', 'order_amount'),
                    ('safe_t_claim_reimbursement_amount', 'safe_t_reimbursement')):
                raw = get(field)
                if raw == '':
                    continue
                try:
                    amount = _optional_number(raw)
                except ValueError:
                    money_skipped[field] = money_skipped.get(field, 0) + 1
                    continue
                if amount is None:
                    continue
                currency = get('currency_code')
                currency = currency if re.fullmatch(r'[A-Z]{3}', currency or '') else 'OTHER'
                bucket = money.setdefault(bucket_name, {}).setdefault(
                    currency, {'amount': Decimal(0), 'rows': 0})
                bucket['amount'] += amount
                bucket['rows'] += 1
                if field == 'refunded_amount':
                    rows_with_refund += 1
    except csv.Error:
        _fail('invalid_tsv')
    refunded = money.get('refunded', {})
    single_currency = None
    refund_total = None
    if len(refunded) == 1:
        single_currency, entry = next(iter(refunded.items()))
        refund_total = format(entry['amount'], 'f')

    def _money_list(bucket_name):
        return [{'currency': currency, 'amount': format(entry['amount'], 'f'),
                 'rows': entry['rows']}
                for currency, entry in sorted(money.get(bucket_name, {}).items())]

    return {'report_rows': row_count, 'return_quantity': quantity_total,
            'daily': [{'date': k, **v} for k, v in sorted(daily.items())],
            'reasons': [{'reason': k, **v} for k, v in sorted(reasons.items())],
            'statuses': [{'status': k, **v} for k, v in sorted(statuses.items())],
            'resolutions': [{'resolution': k, **v} for k, v in sorted(resolutions.items())],
            'return_types': [{'return_type': k, **v} for k, v in sorted(types.items())],
            'a_to_z_claims': flags['a_to_z_claim'],
            'in_policy': flags['in_policy'],
            'is_prime': flags['is_prime'],
            'currency': single_currency, 'refund_amount': refund_total,
            'refunded_by_currency': _money_list('refunded'),
            'rows_with_refunded_amount': rows_with_refund,
            'rows_without_refunded_amount': row_count - rows_with_refund,
            'label_cost_by_currency': _money_list('label_cost'),
            'order_amount_by_currency': _money_list('order_amount'),
            'safe_t_reimbursement_by_currency': _money_list('safe_t_reimbursement'),
            'money_skipped_rows': money_skipped,
            'distinct_orders': len(seen_orders) if 'order_id' in columns else None,
            'distinct_amazon_rma_ids': len(seen_rma) if 'amazon_rma_id' in columns else None,
            'metric_basis': 'seller_fulfilled_return_requests_by_request_date; '
                            'a_request_is_not_a_received_return_or_a_refund; '
                            'refunded_totals_cover_only_rows_carrying_a_refunded_amount; '
                            'order_amount_sums_are_per_return_row_not_per_order',
            'coverage': {'observed_request_dates': sorted(daily),
                         'date_coverage_complete': None,
                         'reason': 'event_report_has_no_zero_event_days; coverage_cannot_be_proven_from_rows'},
            'marketplace_attribution': 'trusted_single_marketplace_download_context; no_marketplace_column_in_report'}


def _normalised_columns(header, aliases, required, header_fail, missing_fail):
    """Map raw TSV headers to canonical names (MFN-style normalisation).

    Matching ignores case and hyphens/underscores/spaces, so a file is
    not rejected for a header-spelling variant. Unknown columns are
    ignored; only the required set is enforced. Duplicate canonical
    columns fail.
    """
    if not header or len(header) > MAX_FIELDS:
        _fail(header_fail)
    if any(len(field) > MAX_FIELD_CHARS for field in header):
        _fail('field_size_limit')
    columns = {}
    for field in header:
        key = re.sub(r'[\s_\-]+', '', field.strip().lower())
        canonical = aliases.get(key)
        if canonical is None:
            continue
        if canonical in columns:
            _fail(header_fail)
        columns[canonical] = field
    if not required <= set(columns):
        _fail(missing_fail)
    return columns


def _tsv_rows(text, header_fail, width_fail):
    """Read a TSV document into (header, [row dicts]) with hard bounds."""
    reader = csv.reader(io.StringIO(text, newline=''), delimiter='\t', strict=True)
    try:
        header = next(reader)
    except (StopIteration, csv.Error):
        _fail(header_fail)
    rows = []
    try:
        for values in reader:
            if not values:
                continue
            if len(values) != len(header):
                _fail(width_fail)
            if any(len(v) > MAX_FIELD_CHARS for v in values):
                _fail('field_size_limit')
            rows.append(dict(zip(header, values)))
            if len(rows) > MAX_ROWS:
                _fail('row_limit')
    except csv.Error:
        _fail('invalid_tsv')
    return header, rows


def _opt_count(raw):
    """Blank -> None (legitimate absence); otherwise a strict count."""
    if raw == '':
        return None
    return _count(raw)


def _opt_money(raw):
    """Blank -> None; otherwise a strict non-negative amount."""
    if raw == '':
        return None
    return _optional_number(raw)


def _money_add(money, bucket_name, currency_raw, amount):
    currency = currency_raw if re.fullmatch(r'[A-Z]{3}', currency_raw or '') else 'OTHER'
    bucket = money.setdefault(bucket_name, {}).setdefault(
        currency, {'amount': Decimal(0), 'rows': 0})
    bucket['amount'] += amount
    bucket['rows'] += 1


def _money_list(money, bucket_name):
    return [{'currency': currency, 'amount': format(entry['amount'], 'f'),
             'rows': entry['rows']}
            for currency, entry in sorted(money.get(bucket_name, {}).items())]


def _code_count(groups, key, quantity):
    bucket = groups.setdefault(key, {'report_rows': 0})
    bucket['report_rows'] += 1
    if quantity is not None:
        bucket['quantity'] = bucket.get('quantity', 0) + quantity
    return bucket


# FBA detail reports (Wave 1, P2). Column evidence: the C# SP-API
# library's ReportGeneration parsers — ProductAFNInventoryReport
# (positional: seller-sku, fnsku, asin, condition-type,
# warehouse-condition-code, quantity-available),
# InventoryPlanningDataReport (header-driven GetString calls, exact
# hyphenated names used below) and ReimbursementsOrderReport
# (positional: approval-date, reimbursement-id, case-id,
# amazon-order-id, reason, sku, fnsku, asin, product-name, condition,
# currency-unit, amount-per-unit, amount-total,
# quantity-reimbursed-cash, quantity-reimbursed-inventory,
# quantity-reimbursed-total, original-reimbursement-id,
# original-reimbursement-type). Per-unit prices (your-price,
# sales-price, lowest-price-*, recommended-sales-price,
# featuredoffer-price, amount-per-unit) are NEVER summed — summing a
# unit price across SKUs is meaningless. No SKU, ASIN, order id,
# reimbursement id or case id is ever echoed; only aggregates and
# distinct-value counts. Storage-fee and removal-detail reports are
# NOT in this pass: no verified file-header source was found for
# either (a third-party warehouse schema is not file headers), so they
# stay open rather than being built on guessed columns.
_FBA_INVENTORY_ALIASES = {
    'sellersku': 'seller_sku', 'fnsku': 'fnsku', 'asin': 'asin',
    'conditiontype': 'condition_type',
    'warehouseconditioncode': 'warehouse_condition_code',
    'quantityavailable': 'quantity_available',
}
_FBA_PLANNING_ALIASES = {
    'snapshotdate': 'snapshot_date', 'sku': 'sku', 'fnsku': 'fnsku',
    'asin': 'asin', 'productname': 'product_name',
    'condition': 'condition', 'available': 'available',
    'pendingremovalquantity': 'pending_removal_quantity',
    'invage0to30days': 'inv_age_0_to_30_days',
    'invage31to60days': 'inv_age_31_to_60_days',
    'invage61to90days': 'inv_age_61_to_90_days',
    'invage0to90days': 'inv_age_0_to_90_days',
    'invage91to180days': 'inv_age_91_to_180_days',
    'invage181to270days': 'inv_age_181_to_270_days',
    'invage271to365days': 'inv_age_271_to_365_days',
    'invage181to330days': 'inv_age_181_to_330_days',
    'invage331to365days': 'inv_age_331_to_365_days',
    'invage365plusdays': 'inv_age_365_plus_days',
    'currency': 'currency',
    'qtytobechargedltsf12mo': 'qty_to_be_charged_ltsf_12_mo',
    'qtytobechargedltsf11mo': 'qty_to_be_charged_ltsf_11_mo',
    'projectedltsf11mo': 'projected_ltsf_11_mo',
    'estimatedltsfnextcharge': 'estimated_ltsf_next_charge',
    'unitsshippedt7': 'units_shipped_t7',
    'unitsshippedt30': 'units_shipped_t30',
    'unitsshippedt60': 'units_shipped_t60',
    'unitsshippedt90': 'units_shipped_t90',
    'alert': 'alert', 'yourprice': 'your_price',
    'salesprice': 'sales_price',
    'lowestpricenewplusshipping': 'lowest_price_new_plus_shipping',
    'lowestpriceused': 'lowest_price_used',
    'recommendedaction': 'recommended_action',
    'healthyinventorylevel': 'healthy_inventory_level',
    'recommendedsalesprice': 'recommended_sales_price',
    'recommendedsaledurationdays': 'recommended_sale_duration_days',
    'recommendedremovalquantity': 'recommended_removal_quantity',
    'estimatedcostsavingsofrecommendedactions': 'estimated_cost_savings',
    'sellthrough': 'sell_through', 'itemvolume': 'item_volume',
    'volumeunitmeasurement': 'volume_unit_measurement',
    'storagetype': 'storage_type', 'storagevolume': 'storage_volume',
    'marketplace': 'marketplace', 'productgroup': 'product_group',
    'salesrank': 'sales_rank', 'daysofsupply': 'days_of_supply',
    'estimatedexcessquantity': 'estimated_excess_quantity',
    'weeksofcovert30': 'weeks_of_cover_t30',
    'weeksofcovert90': 'weeks_of_cover_t90',
    'featuredofferprice': 'featured_offer_price',
    'salesshippedlast7days': 'sales_shipped_last_7_days',
    'salesshippedlast30days': 'sales_shipped_last_30_days',
    'salesshippedlast60days': 'sales_shipped_last_60_days',
    'salesshippedlast90days': 'sales_shipped_last_90_days',
    'estimatedstoragecostnextmonth': 'estimated_storage_cost_next_month',
    'inboundquantity': 'inbound_quantity',
    'inboundworking': 'inbound_working',
    'inboundshipped': 'inbound_shipped',
    'inboundreceived': 'inbound_received',
    'nosalelast6months': 'no_sale_last_6_months',
    'reservedquantity': 'reserved_quantity',
    'totalreservedquantity': 'reserved_quantity',
    'unfulfillablequantity': 'unfulfillable_quantity',
}
_FBA_REIMBURSEMENT_ALIASES = {
    'approvaldate': 'approval_date',
    'reimbursementid': 'reimbursement_id', 'caseid': 'case_id',
    'amazonorderid': 'amazon_order_id', 'reason': 'reason', 'sku': 'sku',
    'fnsku': 'fnsku', 'asin': 'asin', 'productname': 'product_name',
    'condition': 'condition', 'currencyunit': 'currency_unit',
    'amountperunit': 'amount_per_unit', 'amounttotal': 'amount_total',
    'quantityreimbursedcash': 'quantity_reimbursed_cash',
    'quantityreimbursedinventory': 'quantity_reimbursed_inventory',
    'quantityreimbursedtotal': 'quantity_reimbursed_total',
    'originalreimbursementid': 'original_reimbursement_id',
    'originalreimbursementtype': 'original_reimbursement_type',
}
_FBA_PLANNING_COUNT_FIELDS = (
    'available', 'reserved_quantity', 'unfulfillable_quantity',
    'pending_removal_quantity', 'recommended_removal_quantity',
    'estimated_excess_quantity', 'inbound_quantity', 'inbound_working',
    'inbound_shipped', 'inbound_received', 'units_shipped_t7',
    'units_shipped_t30', 'units_shipped_t60', 'units_shipped_t90',
    'healthy_inventory_level', 'inv_age_0_to_30_days',
    'inv_age_31_to_60_days', 'inv_age_61_to_90_days',
    'inv_age_0_to_90_days', 'inv_age_91_to_180_days',
    'inv_age_181_to_270_days', 'inv_age_271_to_365_days',
    'inv_age_181_to_330_days', 'inv_age_331_to_365_days',
    'inv_age_365_plus_days', 'qty_to_be_charged_ltsf_12_mo',
    'qty_to_be_charged_ltsf_11_mo',
)
_FBA_PLANNING_MONEY_FIELDS = (
    'estimated_storage_cost_next_month', 'estimated_cost_savings',
    'sales_shipped_last_7_days', 'sales_shipped_last_30_days',
    'sales_shipped_last_60_days', 'sales_shipped_last_90_days',
)


def _fba_inventory(text: str, context: dict) -> dict:
    """AFN inventory snapshot: totals by condition, nothing per-SKU.

    The file carries no date column, so there is no window to enforce
    and no date coverage to claim — it is an as-of snapshot.
    """
    header, rows = _tsv_rows(text, 'invalid_fba_inventory_header', 'fba_inventory_row_width')
    columns = _normalised_columns(header, _FBA_INVENTORY_ALIASES,
                                  {'seller_sku', 'quantity_available'},
                                  'invalid_fba_inventory_header', 'missing_fba_inventory_columns')
    total = 0
    by_condition: dict[str, dict] = {}
    by_warehouse: dict[str, dict] = {}
    for row in rows:
        get = lambda name: row.get(columns[name], '') if name in columns else ''
        quantity = _opt_count(get('quantity_available'))
        if quantity is not None:
            total += quantity
        for groups, key in (
                (by_condition, _mfn_code(get('condition_type'), _MFN_SHORT_CODE_PATTERN)),
                (by_warehouse, _mfn_code(get('warehouse_condition_code'), _MFN_SHORT_CODE_PATTERN))):
            bucket = groups.setdefault(key, {'report_rows': 0, 'quantity_available': 0})
            bucket['report_rows'] += 1
            if quantity is not None:
                bucket['quantity_available'] += quantity
    return {'report_rows': len(rows), 'quantity_available': total,
            'by_condition_type': [{'condition_type': k, **v} for k, v in sorted(by_condition.items())],
            'by_warehouse_condition': [{'warehouse_condition_code': k, **v}
                                       for k, v in sorted(by_warehouse.items())],
            'metric_basis': 'fba_inventory_snapshot_as_of_download; quantity_sums_cover_only_rows_carrying_a_quantity',
            'coverage': {'date_coverage_complete': None,
                         'reason': 'snapshot_report_carries_no_date_column'},
            'marketplace_attribution': 'trusted_single_marketplace_download_context; no_marketplace_column_in_report'}


def _fba_planning(text: str, context: dict) -> dict:
    """Inventory planning snapshot: age/excess/inbound aggregates.

    Snapshot-date values are collected (not per-row echoed); coverage
    is complete only when every row shares one snapshot date. Unit
    prices are read for validation only and never summed.
    """
    header, rows = _tsv_rows(text, 'invalid_fba_planning_header', 'fba_planning_row_width')
    columns = _normalised_columns(header, _FBA_PLANNING_ALIASES,
                                  {'snapshot_date'},
                                  'invalid_fba_planning_header', 'missing_fba_planning_columns')
    sums: dict[str, int] = {}
    money: dict[str, dict[str, dict]] = {}
    by_alert: dict[str, dict] = {}
    by_action: dict[str, dict] = {}
    by_marketplace: dict[str, dict] = {}
    by_condition: dict[str, dict] = {}
    snapshot_dates: set = set()
    no_sale_rows = 0
    removal_rows = 0
    zero_available_rows = 0
    for row in rows:
        get = lambda name: row.get(columns[name], '') if name in columns else ''
        if get('snapshot_date'):
            snapshot_dates.add(_day(get('snapshot_date')).isoformat())
        for field in _FBA_PLANNING_COUNT_FIELDS:
            value = _opt_count(get(field))
            if value is not None:
                sums[field] = sums.get(field, 0) + value
        for field in _FBA_PLANNING_MONEY_FIELDS:
            amount = _opt_money(get(field))
            if amount is not None:
                _money_add(money, field, get('currency'), amount)
        # Unit prices are validated as numbers when present, never summed.
        for field in ('your_price', 'sales_price', 'lowest_price_new_plus_shipping',
                      'lowest_price_used', 'recommended_sales_price', 'featured_offer_price'):
            if get(field):
                _optional_number(get(field))
        for groups, key in (
                (by_alert, _mfn_code(get('alert'), _MFN_SHORT_CODE_PATTERN)),
                (by_action, _mfn_code(get('recommended_action'), _MFN_CODE_PATTERN)),
                (by_marketplace, _mfn_code(get('marketplace'), _MFN_SHORT_CODE_PATTERN)),
                (by_condition, _mfn_code(get('condition'), _MFN_SHORT_CODE_PATTERN))):
            groups.setdefault(key, {'report_rows': 0})['report_rows'] += 1
        if get('no_sale_last_6_months') == 'Y':
            no_sale_rows += 1
        recommended = _opt_count(get('recommended_removal_quantity'))
        if recommended is not None and recommended > 0:
            removal_rows += 1
        available = _opt_count(get('available'))
        if available is not None and available == 0:
            zero_available_rows += 1
    single_snapshot = len(snapshot_dates) == 1
    return {'report_rows': len(rows),
            'snapshot_dates': sorted(snapshot_dates),
            'sums': sums,
            'money_by_currency': {field: _money_list(money, field)
                                  for field in _FBA_PLANNING_MONEY_FIELDS if field in money},
            'by_alert': [{'alert': k, **v} for k, v in sorted(by_alert.items())],
            'by_recommended_action': [{'recommended_action': k, **v} for k, v in sorted(by_action.items())],
            'by_marketplace': [{'marketplace': k, **v} for k, v in sorted(by_marketplace.items())],
            'by_condition': [{'condition': k, **v} for k, v in sorted(by_condition.items())],
            'rows_with_no_sale_last_6_months': no_sale_rows,
            'rows_with_recommended_removal': removal_rows,
            'rows_with_zero_available': zero_available_rows,
            'metric_basis': 'inventory_planning_snapshot; count_sums_cover_only_rows_carrying_a_value; '
                            'unit_prices_validated_never_summed',
            'coverage': {'snapshot_dates': sorted(snapshot_dates),
                         'date_coverage_complete': True if single_snapshot else None,
                         'reason': 'snapshot_report_single_as_of_date' if single_snapshot
                                   else 'snapshot_rows_carry_multiple_dates'},
            'marketplace_attribution': 'trusted_single_marketplace_download_context; file_carries_a_marketplace_column_counted_not_trusted'}


def _fba_reimbursements(text: str, context: dict, start: date, end: date) -> dict:
    """FBA reimbursements by approval date: money back, by reason/currency.

    Date basis is the approval date; rows outside the requested window
    fail, mirroring the returns parsers. Per-unit amounts are validated
    but never summed.
    """
    header, rows = _tsv_rows(text, 'invalid_fba_reimbursements_header', 'fba_reimbursements_row_width')
    columns = _normalised_columns(header, _FBA_REIMBURSEMENT_ALIASES,
                                  {'approval_date', 'amount_total', 'currency_unit',
                                   'quantity_reimbursed_total'},
                                  'invalid_fba_reimbursements_header',
                                  'missing_fba_reimbursements_columns')
    money: dict[str, dict[str, dict]] = {}
    by_reason: dict[str, dict] = {}
    by_condition: dict[str, dict] = {}
    quantities = {'quantity_reimbursed_cash': 0, 'quantity_reimbursed_inventory': 0,
                  'quantity_reimbursed_total': 0}
    seen_ids: set = set()
    for row in rows:
        get = lambda name: row.get(columns[name], '') if name in columns else ''
        day = _day(get('approval_date'))
        if not start <= day <= end:
            _fail('row_outside_period')
        amount = _number(get('amount_total'))
        _money_add(money, 'amount_total', get('currency_unit'), amount)
        if get('amount_per_unit'):
            _optional_number(get('amount_per_unit'))
        for field in quantities:
            value = _opt_count(get(field))
            if value is not None:
                quantities[field] += value
        for groups, key in (
                (by_reason, _mfn_code(get('reason'), _MFN_CODE_PATTERN)),
                (by_condition, _mfn_code(get('condition'), _MFN_SHORT_CODE_PATTERN))):
            bucket = groups.setdefault(key, {'report_rows': 0, 'quantity_reimbursed_total': 0})
            bucket['report_rows'] += 1
            total = _opt_count(get('quantity_reimbursed_total'))
            if total is not None:
                bucket['quantity_reimbursed_total'] += total
        if 'reimbursement_id' in columns and get('reimbursement_id'):
            seen_ids.add(get('reimbursement_id'))
    return {'report_rows': len(rows),
            'amount_total_by_currency': _money_list(money, 'amount_total'),
            'quantities': quantities,
            'by_reason': [{'reason': k, **v} for k, v in sorted(by_reason.items())],
            'by_condition': [{'condition': k, **v} for k, v in sorted(by_condition.items())],
            'distinct_reimbursement_ids': len(seen_ids) if 'reimbursement_id' in columns else None,
            'metric_basis': 'fba_reimbursements_by_approval_date; per_unit_amounts_validated_never_summed',
            'coverage': {'observed_approval_dates': None,
                         'date_coverage_complete': None,
                         'reason': 'event_report_has_no_zero_event_days; coverage_cannot_be_proven_from_rows'},
            'marketplace_attribution': 'trusted_single_marketplace_download_context; no_marketplace_column_in_report'}


def _month(value):
    """Parse a month-of-charge label ('YYYY-MM' or 'YYYY-MM-DD') to (year, month)."""
    match = re.fullmatch(r'(\d{4})-(\d{2})(?:-\d{2})?', value or '')
    if not match or not 1 <= int(match.group(2)) <= 12:
        _fail('invalid_month_label')
    return int(match.group(1)), int(match.group(2))


# Storage-fee and removal-detail columns are OFFICIAL-PAGE evidence
# (developer-docs.amazon/sp-api/docs/report-type-values-fba, updated
# 2026-10-13), corroborated by Seller Labs' warehouse column lists
# and, for removal, Gorilla ROI's datapoint list and an Odoo
# connector doc's consumed-column list. Two corrections to the
# previous pass fall out of the same page: the planning file's
# reserved column is 'Total Reserved Quantity' in the current list
# (aliased above alongside the older 'reserved-quantity'), and the
# official roles are Pricing + Amazon Fulfillment for storage,
# removal, reimbursements and FBA returns, but Amazon Fulfillment
# ONLY for inventory planning — SEEANS has Pricing configured, not
# Amazon Fulfillment, so planning live calls will 403 with cause
# until the SPP role lands, while storage/removal live calls ride
# the configured Pricing role (provider arbitrates either way).
_FBA_STORAGE_ALIASES = {
    'asin': 'asin', 'fnsku': 'fnsku', 'productname': 'product_name',
    'fulfillmentcenter': 'fulfillment_center', 'countrycode': 'country_code',
    'longestside': 'longest_side', 'medianside': 'median_side',
    'shortestside': 'shortest_side', 'measurementunits': 'measurement_units',
    'weight': 'weight', 'weightunits': 'weight_units',
    'itemvolume': 'item_volume', 'volumeunits': 'volume_units',
    'productsizetier': 'product_size_tier',
    'averagequantityonhand': 'average_quantity_on_hand',
    'averagequantitypendingremoval': 'average_quantity_pending_removal',
    'estimatedtotalitemvolume': 'estimated_total_item_volume',
    'monthofcharge': 'month_of_charge', 'storagerate': 'storage_rate',
    'storageutilizationratio': 'storage_utilization_ratio',
    'storageutilizationratiounits': 'storage_utilization_ratio_units',
    'baserate': 'base_rate',
    'utilizationsurchargerate': 'utilization_surcharge_rate',
    'avgqtyforsus': 'avg_qty_for_sus', 'estvolforsus': 'est_vol_for_sus',
    'estbasemsf': 'est_base_msf', 'estsus': 'est_sus',
    'currency': 'currency',
    'estimatedmonthlystoragefee': 'estimated_monthly_storage_fee',
    'dangerousgoodsstoragetype': 'dangerous_goods_storage_type',
    'eligibleforinventorydiscount': 'eligible_for_inventory_discount',
    'qualifiesforinventorydiscount': 'qualifies_for_inventory_discount',
    'totalincentivefeeamount': 'total_incentive_fee_amount',
    'breakdownincentivefeeamount': 'breakdown_incentive_fee_amount',
    'averagequantitycustomerorders': 'average_quantity_customer_orders',
}
_FBA_STORAGE_MONEY_FIELDS = (
    'estimated_monthly_storage_fee', 'total_incentive_fee_amount',
    'breakdown_incentive_fee_amount', 'est_base_msf', 'est_sus',
)
_FBA_STORAGE_DECIMAL_FIELDS = (
    'average_quantity_on_hand', 'average_quantity_pending_removal',
    'average_quantity_customer_orders', 'estimated_total_item_volume',
)
_FBA_REMOVAL_ALIASES = {
    'requestdate': 'request_date', 'orderid': 'order_id',
    'ordersource': 'order_source', 'ordertype': 'order_type',
    'servicespeed': 'service_speed', 'orderstatus': 'order_status',
    'lastupdateddate': 'last_updated_date', 'sku': 'sku', 'fnsku': 'fnsku',
    'disposition': 'disposition',
    'requestedquantity': 'requested_quantity',
    'cancelledquantity': 'cancelled_quantity',
    'disposedquantity': 'disposed_quantity',
    'shippedquantity': 'shipped_quantity',
    'inprocessquantity': 'in_process_quantity',
    'removalfee': 'removal_fee', 'currency': 'currency',
}
_FBA_REMOVAL_QUANTITY_FIELDS = (
    'requested_quantity', 'cancelled_quantity', 'disposed_quantity',
    'shipped_quantity', 'in_process_quantity',
)


def _fba_storage(text: str, context: dict, start: date, end: date) -> dict:
    """Monthly FBA storage fees by month of charge, at month grain.

    The file has no SKU column (official list: asin + fnsku only) and
    its date column is a month, not a day, so the requested day window
    is enforced at month grain: a row's month must fall inside the
    window's months. Per-unit rates (storage_rate, base_rate,
    utilization_surcharge_rate) are validated, never summed; average
    quantities and volumes are Decimal sums, not counts.
    """
    header, rows = _tsv_rows(text, 'invalid_fba_storage_header', 'fba_storage_row_width')
    columns = _normalised_columns(header, _FBA_STORAGE_ALIASES,
                                  {'month_of_charge', 'estimated_monthly_storage_fee', 'currency'},
                                  'invalid_fba_storage_header', 'missing_fba_storage_columns')
    start_month, end_month = (start.year, start.month), (end.year, end.month)
    money: dict[str, dict[str, dict]] = {}
    decimal_sums: dict[str, dict] = {}
    by_center: dict[str, dict] = {}
    by_tier: dict[str, dict] = {}
    by_country: dict[str, dict] = {}
    months: set = set()
    for row in rows:
        get = lambda name: row.get(columns[name], '') if name in columns else ''
        month = _month(get('month_of_charge'))
        if not start_month <= month <= end_month:
            _fail('row_outside_period')
        months.add('%04d-%02d' % month)
        for field in _FBA_STORAGE_MONEY_FIELDS:
            amount = _opt_money(get(field))
            if amount is not None:
                _money_add(money, field, get('currency'), amount)
        for field in _FBA_STORAGE_DECIMAL_FIELDS:
            value = _opt_money(get(field))
            if value is not None:
                bucket = decimal_sums.setdefault(field, {'total': Decimal(0), 'rows': 0})
                bucket['total'] += value
                bucket['rows'] += 1
        for field in ('storage_rate', 'base_rate', 'utilization_surcharge_rate'):
            if get(field):
                _optional_number(get(field))
        fee = _opt_money(get('estimated_monthly_storage_fee'))
        center = _mfn_code(get('fulfillment_center'), _MFN_SHORT_CODE_PATTERN)
        bucket = by_center.setdefault(center, {'report_rows': 0, 'fee_money': {}})
        bucket['report_rows'] += 1
        if fee is not None:
            _money_add(bucket['fee_money'], 'estimated_monthly_storage_fee', get('currency'), fee)
        for groups, key in (
                (by_tier, _mfn_code(get('product_size_tier'), _MFN_SHORT_CODE_PATTERN)),
                (by_country, _mfn_code(get('country_code'), _MFN_SHORT_CODE_PATTERN))):
            groups.setdefault(key, {'report_rows': 0})['report_rows'] += 1
    return {'report_rows': len(rows),
            'months': sorted(months),
            'money_by_currency': {field: _money_list(money, field)
                                  for field in _FBA_STORAGE_MONEY_FIELDS if field in money},
            'decimal_sums': {field: {'total': format(bucket['total'], 'f'), 'rows': bucket['rows']}
                             for field, bucket in sorted(decimal_sums.items())},
            'by_fulfillment_center': [{'fulfillment_center': k, 'report_rows': v['report_rows'],
                                       'estimated_monthly_storage_fee_by_currency':
                                           _money_list(v['fee_money'], 'estimated_monthly_storage_fee')}
                                      for k, v in sorted(by_center.items())],
            'by_product_size_tier': [{'product_size_tier': k, **v} for k, v in sorted(by_tier.items())],
            'by_country_code': [{'country_code': k, **v} for k, v in sorted(by_country.items())],
            'metric_basis': 'monthly_storage_fees_by_month_of_charge; day_window_enforced_at_month_grain; '
                            'per_unit_rates_validated_never_summed; averages_are_decimal_sums_not_counts',
            'coverage': {'months': sorted(months),
                         'date_coverage_complete': None,
                         'reason': 'monthly_file_cannot_prove_day_coverage'},
            'marketplace_attribution': 'trusted_single_marketplace_download_context; no_marketplace_column_in_report'}


def _fba_removal(text: str, context: dict, start: date, end: date) -> dict:
    """Removal-order detail by request date: requested vs outcomes.

    Rows are removal-order lines; shipped/disposed/cancelled/in-process
    are outcomes within the line, not separate orders. No order id,
    SKU or FNSKU is ever echoed — only aggregates and a distinct-order
    count.
    """
    header, rows = _tsv_rows(text, 'invalid_fba_removal_header', 'fba_removal_row_width')
    columns = _normalised_columns(header, _FBA_REMOVAL_ALIASES,
                                  {'request_date', 'requested_quantity'},
                                  'invalid_fba_removal_header', 'missing_fba_removal_columns')
    money: dict[str, dict[str, dict]] = {}
    quantities = {field: 0 for field in _FBA_REMOVAL_QUANTITY_FIELDS}
    by_status: dict[str, dict] = {}
    by_type: dict[str, dict] = {}
    by_disposition: dict[str, dict] = {}
    seen_orders: set = set()
    for row in rows:
        get = lambda name: row.get(columns[name], '') if name in columns else ''
        day = _day(get('request_date'))
        if not start <= day <= end:
            _fail('row_outside_period')
        fee = _opt_money(get('removal_fee'))
        if fee is not None:
            _money_add(money, 'removal_fee', get('currency'), fee)
        line = {}
        for field in _FBA_REMOVAL_QUANTITY_FIELDS:
            value = _opt_count(get(field))
            line[field] = value
            if value is not None:
                quantities[field] += value
        for groups, key in (
                (by_status, _mfn_code(get('order_status'), _MFN_SHORT_CODE_PATTERN)),
                (by_type, _mfn_code(get('order_type'), _MFN_SHORT_CODE_PATTERN)),
                (by_disposition, _mfn_code(get('disposition'), _MFN_SHORT_CODE_PATTERN))):
            bucket = groups.setdefault(key, {'report_rows': 0,
                                             'requested_quantity': 0, 'shipped_quantity': 0})
            bucket['report_rows'] += 1
            if line['requested_quantity'] is not None:
                bucket['requested_quantity'] += line['requested_quantity']
            if line['shipped_quantity'] is not None:
                bucket['shipped_quantity'] += line['shipped_quantity']
        if 'order_id' in columns and get('order_id'):
            seen_orders.add(get('order_id'))
    return {'report_rows': len(rows),
            'quantities': quantities,
            'removal_fee_by_currency': _money_list(money, 'removal_fee'),
            'by_order_status': [{'order_status': k, **v} for k, v in sorted(by_status.items())],
            'by_order_type': [{'order_type': k, **v} for k, v in sorted(by_type.items())],
            'by_disposition': [{'disposition': k, **v} for k, v in sorted(by_disposition.items())],
            'distinct_order_ids': len(seen_orders) if 'order_id' in columns else None,
            'metric_basis': 'removal_order_lines_by_request_date; outcomes_are_within_line_not_separate_orders',
            'coverage': {'observed_request_dates': None,
                         'date_coverage_complete': None,
                         'reason': 'event_report_has_no_zero_event_days; coverage_cannot_be_proven_from_rows'},
            'marketplace_attribution': 'trusted_single_marketplace_download_context; no_marketplace_column_in_report'}


def _settlement(text: str, context: dict, start: date, end: date) -> dict:
    """Flat File V2 settlement rows (V1 shares the condensed triple design via
    the same gate; the parser accepts either type's file when its header
    carries the required columns). Column names are grounded in real Amazon
    settlement files: settlement-id, settlement-start-date,
    settlement-end-date, deposit-date, total-amount, currency,
    transaction-type, order-id, merchant-order-id, adjustment-id, shipment-id,
    marketplace-name, amount-type, amount-description, amount, fulfillment-id,
    posted-date, posted-date-time, order-item-code, merchant-order-item-id,
    merchant-adjustment-item-id, sku, quantity-purchased, with promotion-id
    present only when the period had promotion sales. Only the columns the
    parser needs are required, so a period without promotion sales (or any
    future column omission) does not fail the file. Settlement files are
    multi-marketplace by construction: the reportSpecification list holds
    every marketplace in the account, so rows are filtered here by the
    marketplace-name column instead of by report metadata. Stated
    total-amount values cover ALL marketplaces in the file and are reported
    as reference only, never compared to the filtered sum. Order, shipment,
    adjustment, and item ids are never echoed. Real V2 shape (proven
    31 Oct 2026 from file 89580020745): each settlement opens with a SUMMARY
    row carrying settlement-id, dates, total-amount and currency and blanks
    everywhere else (including marketplace-name); every TRANSACTION row
    under it carries blanks in the five settlement-level fields, so its
    currency is inherited from its settlement's summary row — a row's own
    currency wins when present and valid, otherwise the inherited currency
    applies, otherwise the row is SKIPPED and counted (skipped_rows, with
    warning settlement_rows_skipped). Summary rows are headers, not
    transactions: they are counted separately (settlement_header_rows),
    never counted in report_rows and never lumped into OTHER. Header/spec
    validation stays strict. Marketplace names outside the label pattern
    are counted under OTHER in rows_by_marketplace_name and broken out
    distinctly (when short and printable) in unmapped_marketplace_names,
    so the next analysis reveals what OTHER actually contains."""
    expected_name = MARKETPLACE_NAMES.get(context['marketplace_id'])
    if expected_name is None:
        _fail('settlement_marketplace_name_unknown')
    reader = csv.reader(io.StringIO(text, newline=''), delimiter='\t', strict=True)
    try:
        header = next(reader)
    except (StopIteration, csv.Error):
        _fail('invalid_settlement_header')
    if not header or len(header) > MAX_FIELDS or len(set(header)) != len(header):
        _fail('invalid_settlement_header')
    if any(len(field) > MAX_FIELD_CHARS for field in header):
        _fail('field_size_limit')
    required = {'settlement-id', 'deposit-date', 'total-amount', 'currency', 'transaction-type',
                'marketplace-name', 'amount-type', 'amount-description', 'amount'}
    if not required <= set(header):
        _fail('missing_settlement_columns')
    by_name: dict[str, int] = {}
    unmapped: dict[str, int] = {}
    skipped_rows: dict[str, int] = {}
    groups: dict[tuple, dict] = {}
    settlements: dict[str, dict] = {}
    headers: dict[str, dict] = {}
    warnings_extra: list[str] = []
    report_rows = filtered_rows = skipped_headers = rows_missing_amount = 0
    settlement_header_rows = 0
    seen = 0
    posted_days: list[date] = []
    has_posted = 'posted-date' in header
    deferred: list[dict] = []

    def process_transaction(row: dict, currency: str) -> None:
        nonlocal filtered_rows, rows_missing_amount
        try:
            amount = _optional_number(row['amount'], signed=True)
            total = _optional_number(row.get('total-amount'), signed=True)
        except ValueError:
            skipped_rows['invalid_amount'] = skipped_rows.get('invalid_amount', 0) + 1
            return
        filtered_rows += 1
        settlement_id = row['settlement-id']
        if not re.fullmatch(r'[0-9]{1,20}', settlement_id):
            _fail('invalid_settlement_id')
        if amount is None:
            rows_missing_amount += 1
        transaction = _label(row['transaction-type'], r'[A-Za-z]{1,32}', 32)
        amount_type = _label(row['amount-type'], r'[A-Za-z]{1,32}', 32)
        description = _label(row['amount-description'], r'[A-Za-z0-9 _.\-]{1,64}', 64)
        _optional_count(row.get('quantity-purchased'))
        if has_posted and row.get('posted-date'):
            posted_days.append(_day(row['posted-date']))
        group = groups.setdefault((transaction, amount_type, description, currency),
                                  {'transaction_type': transaction, 'amount_type': amount_type,
                                   'amount_description': description, 'currency': currency,
                                   'rows': 0, 'amount': Decimal(0), 'amounts_present': 0})
        group['rows'] += 1
        if amount is not None:
            with localcontext() as decimal_context:
                decimal_context.prec = 40
                group['amount'] += amount
            group['amounts_present'] += 1
        batch = settlements.setdefault(settlement_id, {'settlement_id': settlement_id,
                                                       'deposit_date': None, 'stated_total_amount': None,
                                                       'stated_currency': None, 'filtered_rows': 0,
                                                       'filtered_amount_by_currency': {}})
        batch['filtered_rows'] += 1
        if amount is not None:
            with localcontext() as decimal_context:
                decimal_context.prec = 40
                batch['filtered_amount_by_currency'][currency] = format(
                    Decimal(batch['filtered_amount_by_currency'].get(currency, '0')) + amount, 'f')
        deposit = row.get('deposit-date')
        if deposit:
            day = _day(deposit).isoformat()
            if batch['deposit_date'] is None:
                batch['deposit_date'] = day
            elif batch['deposit_date'] != day:
                warnings_extra.append('settlement_deposit_date_inconsistent')
        if total is not None:
            if batch['stated_total_amount'] is None:
                batch['stated_total_amount'] = format(total, 'f')
                batch['stated_currency'] = currency
            elif batch['stated_total_amount'] != format(total, 'f'):
                warnings_extra.append('settlement_total_amount_inconsistent')

    try:
        for values in reader:
            if not values:
                continue
            if values == header:
                skipped_headers += 1
                continue
            seen += 1
            if seen > MAX_ROWS:
                _fail('row_limit')
            if len(values) != len(header):
                _fail('settlement_row_width')
            if any(len(v) > MAX_FIELD_CHARS for v in values):
                _fail('field_size_limit')
            row = dict(zip(header, values))
            if row['transaction-type'] == '' and row['marketplace-name'] == '':
                settlement_id = row['settlement-id']
                if not re.fullmatch(r'[0-9]{1,20}', settlement_id):
                    _fail('invalid_settlement_id')
                settlement_header_rows += 1
                currency = row['currency'] if re.fullmatch(r'[A-Z]{3}', row['currency']) else None
                try:
                    total = _optional_number(row['total-amount'], signed=True)
                except ValueError:
                    total = None
                deposit = None
                raw_deposit = row['deposit-date']
                if isinstance(raw_deposit, str) and raw_deposit.strip():
                    candidate = raw_deposit.strip()
                    date_part = candidate[:10] if re.fullmatch(r'\d{4}-\d{2}-\d{2}', candidate[:10]) \
                        else candidate
                    try:
                        deposit = _day(date_part).isoformat()
                    except ValueError:
                        deposit = None
                prior = headers.get(settlement_id)
                if prior is None:
                    headers[settlement_id] = {'currency': currency,
                                              'total': format(total, 'f') if total is not None else None,
                                              'deposit': deposit}
                else:
                    if currency is not None:
                        if prior['currency'] is None:
                            prior['currency'] = currency
                        elif prior['currency'] != currency:
                            warnings_extra.append('settlement_currency_inconsistent')
                    if total is not None:
                        formatted = format(total, 'f')
                        if prior['total'] is None:
                            prior['total'] = formatted
                        elif prior['total'] != formatted:
                            warnings_extra.append('settlement_total_amount_inconsistent')
                    if deposit is not None:
                        if prior['deposit'] is None:
                            prior['deposit'] = deposit
                        elif prior['deposit'] != deposit:
                            warnings_extra.append('settlement_deposit_date_inconsistent')
                continue
            report_rows += 1
            name = _label(row['marketplace-name'], r'[A-Za-z0-9 .\-]{1,50}', 50)
            by_name[name] = by_name.get(name, 0) + 1
            if name == 'OTHER':
                raw = row['marketplace-name']
                key = raw if isinstance(raw, str) and len(raw) <= 50 and raw.isprintable() \
                    else 'OTHER_UNPRINTABLE'
                unmapped[key] = unmapped.get(key, 0) + 1
            if name != expected_name:
                continue
            settlement_id = row['settlement-id']
            own = row['currency']
            if re.fullmatch(r'[A-Z]{3}', own):
                process_transaction(row, own)
            else:
                inherited = headers.get(settlement_id, {}).get('currency')
                if isinstance(inherited, str) and re.fullmatch(r'[A-Z]{3}', inherited):
                    process_transaction(row, inherited)
                elif settlement_id in headers:
                    skipped_rows['invalid_currency'] = skipped_rows.get('invalid_currency', 0) + 1
                else:
                    deferred.append(row)
    except csv.Error:
        _fail('invalid_tsv')
    for row in deferred:
        inherited = headers.get(row['settlement-id'], {}).get('currency')
        if isinstance(inherited, str) and re.fullmatch(r'[A-Z]{3}', inherited):
            process_transaction(row, inherited)
        else:
            skipped_rows['invalid_currency'] = skipped_rows.get('invalid_currency', 0) + 1
    for settlement_id, header_entry in headers.items():
        batch = settlements.setdefault(settlement_id, {'settlement_id': settlement_id,
                                                       'deposit_date': None, 'stated_total_amount': None,
                                                       'stated_currency': None, 'filtered_rows': 0,
                                                       'filtered_amount_by_currency': {}})
        if header_entry['currency'] is not None:
            if batch['stated_currency'] is None:
                batch['stated_currency'] = header_entry['currency']
            elif batch['stated_currency'] != header_entry['currency']:
                warnings_extra.append('settlement_currency_inconsistent')
                batch['stated_currency'] = header_entry['currency']
        if header_entry['total'] is not None:
            if batch['stated_total_amount'] is None:
                batch['stated_total_amount'] = header_entry['total']
            elif batch['stated_total_amount'] != header_entry['total']:
                warnings_extra.append('settlement_total_amount_inconsistent')
                batch['stated_total_amount'] = header_entry['total']
        if header_entry['deposit'] is not None:
            if batch['deposit_date'] is None:
                batch['deposit_date'] = header_entry['deposit']
            elif batch['deposit_date'] != header_entry['deposit']:
                warnings_extra.append('settlement_deposit_date_inconsistent')
                batch['deposit_date'] = header_entry['deposit']
    if filtered_rows < report_rows:
        warnings_extra.append('settlement_file_multi_marketplace_rows_filtered')
    if skipped_rows:
        warnings_extra.append('settlement_rows_skipped')
    totals_by_currency: dict[str, dict] = {}
    for group in groups.values():
        bucket = totals_by_currency.setdefault(group['currency'], {'currency': group['currency'],
                                                                  'amount': Decimal(0), 'rows': 0})
        with localcontext() as decimal_context:
            decimal_context.prec = 40
            bucket['amount'] += group['amount']
        bucket['rows'] += group['rows']
    return {'report_rows': report_rows, 'filtered_rows': filtered_rows,
            'settlement_header_rows': settlement_header_rows,
            'skipped_rows': skipped_rows, 'skipped_row_count': sum(skipped_rows.values()),
            'skipped_header_rows': skipped_headers, 'rows_missing_amount': rows_missing_amount,
            'rows_by_marketplace_name': [{'marketplace_name': k, 'rows': v}
                                         for k, v in sorted(by_name.items())],
            'unmapped_marketplace_names': [{'marketplace_name': k, 'rows': v}
                                           for k, v in sorted(unmapped.items())],
            'settlements': [settlements[k] for k in sorted(settlements)],
            'totals_by_transaction': [{'transaction_type': g['transaction_type'],
                                       'amount_type': g['amount_type'],
                                       'amount_description': g['amount_description'],
                                       'currency': g['currency'], 'amount': format(g['amount'], 'f'),
                                       'rows': g['rows'], 'amounts_present': g['amounts_present']}
                                      for g in sorted(groups.values(),
                                                      key=lambda g: (g['transaction_type'], g['amount_type'],
                                                                       g['amount_description'], g['currency']))],
            'totals_by_currency': [{'currency': b['currency'], 'amount': format(b['amount'], 'f'),
                                    'rows': b['rows']} for b in sorted(totals_by_currency.values(),
                                                                       key=lambda b: b['currency'])],
            'observed_posted_dates': {'min': min(posted_days).isoformat() if posted_days else None,
                                      'max': max(posted_days).isoformat() if posted_days else None},
            'coverage': {'observed_settlements': len(settlements), 'date_coverage_complete': None,
                         'reason': 'event_rows_have_no_daily_series; coverage_cannot_be_proven_from_rows'},
            'marketplace_attribution': 'row_level_marketplace_name_filter; file_is_multi_marketplace',
            'metric_basis': 'settlement_flat_file_rows_filtered_to_requested_marketplace; stated_totals_cover_all_marketplaces_in_file',
            'warnings_extra': sorted(set(warnings_extra))}


def analyze_report(report_type: str, text: str, context: Mapping[str, Any]) -> dict[str, Any]:
    """Analyze backend-downloaded content with server-trusted single-market context.

    Required context: region, marketplace_id, data_start_time, data_end_time.
    Snapshot reports (AFN inventory, inventory planning) carry no request
    window: for them data_start_time/data_end_time may both be omitted.
    Optional context: pagination_complete (bool), timezone (label). No network,
    filesystem, code execution, or caller-provided expressions are supported.
    Raises ValueError with fixed, non-PII error codes on malformed/unbounded input.
    """
    if not isinstance(report_type, str) or report_type not in REPORT_TYPES:
        _fail('unsupported_report_type')
    if not isinstance(text, str) or len(text) > MAX_BYTES:
        _fail('text_size_limit')
    try:
        if len(text.encode('utf-8')) > MAX_BYTES:
            _fail('text_size_limit')
    except UnicodeEncodeError:
        _fail('invalid_text_encoding')
    trusted, start, end = _context(context, snapshot=report_type in SNAPSHOT_REPORTS)
    if report_type in SETTLEMENT_REPORTS:
        result = _settlement(text.lstrip('\ufeff'), trusted, start, end)
    elif report_type == SALES_REPORT:
        result = (_sales_by_asin if trusted['sales_section'] == 'by_asin' else _sales)(
            text.lstrip('\ufeff'), trusted, start, end)
    elif report_type == RETURNS_REPORT:
        result = _returns(text.lstrip('\ufeff'), trusted, start, end)
    elif report_type == MFN_RETURNS_REPORT:
        result = _mfn_returns(text.lstrip('\ufeff'), trusted, start, end)
    elif report_type == FBA_INVENTORY_REPORT:
        result = _fba_inventory(text.lstrip('\ufeff'), trusted)
    elif report_type == FBA_PLANNING_REPORT:
        result = _fba_planning(text.lstrip('\ufeff'), trusted)
    elif report_type == FBA_REIMBURSEMENTS_REPORT:
        result = _fba_reimbursements(text.lstrip('\ufeff'), trusted, start, end)
    elif report_type == FBA_STORAGE_REPORT:
        result = _fba_storage(text.lstrip('\ufeff'), trusted, start, end)
    elif report_type == FBA_REMOVAL_REPORT:
        result = _fba_removal(text.lstrip('\ufeff'), trusted, start, end)
    else:
        _fail('unsupported_report_type')
    warnings = []
    if trusted['pagination_complete'] is not True:
        warnings.append('report_discovery_pagination_incomplete_or_unverified')
    if result['coverage']['date_coverage_complete'] is not True:
        warnings.append('date_coverage_incomplete_or_unverifiable')
    if trusted['requested_period']['timezone'] is None:
        warnings.append('marketplace_timezone_not_provided')
    if report_type == SALES_REPORT and not result['money_coverage_complete']:
        warnings.append('ordered_product_sales_missing_for_observed_rows')
    warnings.extend(result.pop('warnings_extra', []))
    return {'source': {'provider': 'amazon_sp_api', 'report_type': report_type,
                       'format': 'json' if report_type == SALES_REPORT else 'tsv',
                       'status': 'downloaded_content_analyzed', 'live_account_verified': False,
                       'data_freshness_and_finality': 'not_verified_by_parser'},
            **trusted, **result, 'warnings': warnings}
