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
SETTLEMENT_REPORT_V2 = 'GET_V2_SETTLEMENT_REPORT_DATA_FLAT_FILE_V2'
SETTLEMENT_REPORT_V1 = 'GET_V2_SETTLEMENT_REPORT_DATA_FLAT_FILE'
SETTLEMENT_REPORTS = frozenset({SETTLEMENT_REPORT_V2, SETTLEMENT_REPORT_V1})
REPORT_TYPES = frozenset({SALES_REPORT, RETURNS_REPORT, SETTLEMENT_REPORT_V2, SETTLEMENT_REPORT_V1})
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


def _context(context: Mapping[str, Any]) -> tuple[dict, date, date]:
    if not isinstance(context, Mapping):
        _fail('invalid_context')
    region, market = context.get('region'), context.get('marketplace_id')
    if not isinstance(region, str) or region not in {'NA', 'EU', 'FE'} or not isinstance(market, str) or not re.fullmatch(r'[A-Z0-9]{8,20}', market):
        _fail('invalid_marketplace_context')
    start, end = _day(context.get('data_start_time')), _day(context.get('data_end_time'))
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
    trusted, start, end = _context(context)
    if report_type in SETTLEMENT_REPORTS:
        result = _settlement(text.lstrip('\ufeff'), trusted, start, end)
    elif report_type == SALES_REPORT:
        result = (_sales_by_asin if trusted['sales_section'] == 'by_asin' else _sales)(
            text.lstrip('\ufeff'), trusted, start, end)
    else:
        result = _returns(text.lstrip('\ufeff'), trusted, start, end)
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
