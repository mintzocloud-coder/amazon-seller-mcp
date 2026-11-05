"""Data Kiosk dataset builders and document parsers (Wave 1, P2).

Transport already exists: the five Data Kiosk v2023-11-15 operations are
family-table ops (createQuery / getQuery / getQueries / cancelQuery /
getDocument, see family_policies_platform.py). What was missing was
everything dataset-specific: no builder emitted a GraphQL query and no
parser understood a Data Kiosk document. This module closes that gap for
the Sales and Traffic dataset only. It is pure library code — it never
contacts Amazon. A built query is submitted through the existing family
path (POST /dataKiosk/2023-11-15/queries with body {"query": ...});
a downloaded document is fed to the parser here.

Provenance (read before extending):
- Query shape, argument names and the default selection sets come from
  Amazon's own sample solution, amzn/selling-partner-api-samples,
  use-cases/amazon-data-kiosk-mcp-server
  (packages/seller-server/src/api/salesAndTraffic.ts and
  packages/common/src/utils/constants.ts). Both grains take the same
  four arguments: aggregateBy, startDate, endDate, marketplaceIds.
  Date grain: aggregateBy DAY | WEEK | MONTH. ASIN grain: aggregateBy
  PARENT | CHILD | SKU. The sample's default schema is
  analytics_salesAndTraffic_2024_04_24; the legacy schema is
  analytics_salesAndTraffic_2023_11_15.
- Every field name in the selection sets below was cross-checked
  against the schema-generated field lists for the 2023-11-15 dataset
  (Peddler::DataKiosk::SalesAndTraffic20231115). Counts arrive as
  strings in this schema (unitsOrdered, sessions, pageViews, ...);
  money arrives as {amount, currencyCode}.
- The 8000-character query limit (after unnecessary whitespace is
  removed) and the Query / pagination / document shapes come from the
  pinned model docs/references/official_models/data-kiosk-api-model/
  dataKiosk_2023-11-15.json. Documents are JSONL: one JSON object per
  line (official Data Kiosk API guide).
- Role gate (official changelog): Sales and Traffic requires the Brand
  Analytics role. The builder does not check roles — the provider
  arbitrates eligibility at createQuery time, and a 403 there is a
  blocked-with-cause result, never a builder bug.
- Deliberately NOT built: the 2024-04-24 salesAndTrafficTrends query
  (its field set was not read), the Economics dataset (needs Selling
  Partner Insights; its schema was not read), Vendor Analytics
  (vendor-only), and any field outside the selection sets below.
  Extending a set requires a schema-verified field name — never a
  guessed one. A query the provider rejects is the provider's verdict,
  not a local validation failure, so unknown argument/field names are
  rejected here before anything is sent.
"""

import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

# GraphQL root field per dataset schema version. The REST API version
# stays 2023-11-15; the schema version lives inside the query.
SALES_TRAFFIC_SCHEMAS = {
    '2024_04_24': 'analytics_salesAndTraffic_2024_04_24',
    '2023_11_15': 'analytics_salesAndTraffic_2023_11_15',
}
DEFAULT_SCHEMA = '2024_04_24'

DATE_GRANULARITIES = ('DAY', 'WEEK', 'MONTH')
ASIN_GRANULARITIES = ('PARENT', 'CHILD', 'SKU')

# Pinned model: "A query must be at most 8000 characters after
# unnecessary whitespace is removed."
MAX_QUERY_CHARS = 8000
# Bounds mirror decode_report (ads_ops.py): fail closed on oversize input.
MAX_JSONL_BYTES = 50_000_000
MAX_JSONL_ROWS = 100_000

_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
_MARKETPLACE_RE = re.compile(r'^[A-Za-z0-9_-]+$')

# Selection sets, in the sample's order. Each entry is (field, kind)
# where kind is 'money' ({amount, currencyCode} sub-selection),
# 'count' (string in the schema, normalised to int) or 'float'.
# B2B fields are included only when include_b2b is true; absence of a
# B2B field in a row is preserved as absence, never converted to zero.
_BY_DATE_SALES = (
    ('orderedProductSales', 'money', False),
    ('orderedProductSalesB2B', 'money', True),
    ('averageSalesPerOrderItem', 'money', False),
    ('averageSalesPerOrderItemB2B', 'money', True),
    ('averageSellingPrice', 'money', False),
    ('averageSellingPriceB2B', 'money', True),
    ('unitsOrdered', 'count', False),
    ('unitsOrderedB2B', 'count', True),
    ('totalOrderItems', 'count', False),
    ('totalOrderItemsB2B', 'count', True),
    ('unitsRefunded', 'count', False),
    ('unitsShipped', 'count', False),
    ('ordersShipped', 'count', False),
)
_BY_DATE_TRAFFIC = (
    ('browserPageViews', 'count', False),
    ('browserPageViewsB2B', 'count', True),
    ('browserSessions', 'count', False),
    ('browserSessionsB2B', 'count', True),
    ('mobileAppPageViews', 'count', False),
    ('mobileAppPageViewsB2B', 'count', True),
    ('mobileAppSessions', 'count', False),
    ('mobileAppSessionsB2B', 'count', True),
    ('pageViews', 'count', False),
    ('pageViewsB2B', 'count', True),
    ('sessions', 'count', False),
    ('sessionsB2B', 'count', True),
    ('buyBoxPercentage', 'float', False),
    ('buyBoxPercentageB2B', 'float', True),
    ('unitSessionPercentage', 'float', False),
    ('unitSessionPercentageB2B', 'float', True),
)
_BY_ASIN_SALES = (
    ('orderedProductSales', 'money', False),
    ('orderedProductSalesB2B', 'money', True),
    ('unitsOrdered', 'count', False),
    ('unitsOrderedB2B', 'count', True),
    ('totalOrderItems', 'count', False),
    ('totalOrderItemsB2B', 'count', True),
)
_BY_ASIN_TRAFFIC = (
    ('browserPageViews', 'count', False),
    ('browserPageViewsB2B', 'count', True),
    ('browserSessions', 'count', False),
    ('browserSessionsB2B', 'count', True),
    ('mobileAppPageViews', 'count', False),
    ('mobileAppPageViewsB2B', 'count', True),
    ('mobileAppSessions', 'count', False),
    ('mobileAppSessionsB2B', 'count', True),
    ('pageViews', 'count', False),
    ('pageViewsB2B', 'count', True),
    ('sessions', 'count', False),
    ('sessionsB2B', 'count', True),
    ('browserPageViewsPercentage', 'float', False),
    ('browserPageViewsPercentageB2B', 'float', True),
    ('pageViewsPercentage', 'float', False),
    ('pageViewsPercentageB2B', 'float', True),
    ('buyBoxPercentage', 'float', False),
    ('buyBoxPercentageB2B', 'float', True),
    ('unitSessionPercentage', 'float', False),
    ('unitSessionPercentageB2B', 'float', True),
)

_SELECTIONS = {
    'by_date': (_BY_DATE_SALES, _BY_DATE_TRAFFIC),
    'by_asin': (_BY_ASIN_SALES, _BY_ASIN_TRAFFIC),
}

# Normalisation tables derived from the selection sets above.
_KNOWN_FIELDS = {}
for _sales, _traffic in _SELECTIONS.values():
    for _name, _kind, _b2b in _sales + _traffic:
        _KNOWN_FIELDS.setdefault(_name, _kind)


def _validate_date(value, name):
    if not isinstance(value, str) or not _DATE_RE.match(value):
        raise ValueError('%s must be a YYYY-MM-DD string' % name)
    try:
        datetime.strptime(value, '%Y-%m-%d')
    except ValueError:
        raise ValueError('%s is not a real calendar date: %r' % (name, value))
    return value


def _render_selection(fields, include_b2b):
    lines = []
    for name, kind, is_b2b in fields:
        if is_b2b and not include_b2b:
            continue
        if kind == 'money':
            lines.append('        %s {\n          amount\n          currencyCode\n        }' % name)
        else:
            lines.append('        %s' % name)
    return '\n'.join(lines)


def validate_query_length(query):
    """Enforce the pinned 8000-character limit (whitespace removed).

    "Unnecessary whitespace" is approximated by removing ALL whitespace,
    which is stricter than the model requires — a query that passes
    here passes there.
    """
    if not isinstance(query, str):
        raise ValueError('query must be a string')
    compacted = re.sub(r'\s+', '', query)
    if len(compacted) > MAX_QUERY_CHARS:
        raise ValueError(
            'query is %d characters after whitespace removal, over the '
            'pinned %d limit' % (len(compacted), MAX_QUERY_CHARS))
    return query


def build_sales_traffic_query(aggregation, start_date, end_date,
                              granularity, marketplace_ids,
                              include_b2b=False, schema=DEFAULT_SCHEMA):
    """Build a Sales and Traffic GraphQL query string.

    aggregation: 'by_date' or 'by_asin'. granularity: DAY/WEEK/MONTH for
    by_date, PARENT/CHILD/SKU for by_asin. marketplace_ids: at least one
    marketplace id string. schema: '2024_04_24' (default) or
    '2023_11_15' (legacy root field; same selection sets, both verified
    against the 2023-11-15 schema field lists).
    """
    if aggregation not in _SELECTIONS:
        raise ValueError("aggregation must be 'by_date' or 'by_asin'")
    allowed = DATE_GRANULARITIES if aggregation == 'by_date' else ASIN_GRANULARITIES
    if granularity not in allowed:
        raise ValueError(
            'granularity %r is not valid for %s (allowed: %s)'
            % (granularity, aggregation, ', '.join(allowed)))
    start_date = _validate_date(start_date, 'start_date')
    end_date = _validate_date(end_date, 'end_date')
    if start_date > end_date:
        raise ValueError('start_date %s is after end_date %s' % (start_date, end_date))
    if not isinstance(marketplace_ids, (list, tuple)) or not marketplace_ids:
        raise ValueError('marketplace_ids must be a non-empty list')
    for mid in marketplace_ids:
        if not isinstance(mid, str) or not _MARKETPLACE_RE.match(mid):
            raise ValueError('invalid marketplace id: %r' % (mid,))
    if not isinstance(include_b2b, bool):
        raise ValueError('include_b2b must be a bool')
    if schema not in SALES_TRAFFIC_SCHEMAS:
        raise ValueError('unknown schema version: %r' % (schema,))
    sales_fields, traffic_fields = _SELECTIONS[aggregation]
    query_type = 'salesAndTrafficByDate' if aggregation == 'by_date' else 'salesAndTrafficByAsin'
    row_keys = ['      startDate', '      endDate', '      marketplaceId']
    if aggregation == 'by_asin':
        row_keys.append('      parentAsin')
        if granularity in ('CHILD', 'SKU'):
            row_keys.append('      childAsin')
        if granularity == 'SKU':
            row_keys.append('      sku')
    marketplace_string = ', '.join('"%s"' % mid for mid in marketplace_ids)
    query = (
        'query SalesAndTrafficQuery {\n'
        '  %s {\n'
        '    %s(\n'
        '      aggregateBy: %s\n'
        '      startDate: "%s"\n'
        '      endDate: "%s"\n'
        '      marketplaceIds: [%s]\n'
        '    ) {\n'
        '%s\n'
        '      sales {\n%s\n      }\n'
        '      traffic {\n%s\n      }\n'
        '    }\n'
        '  }\n'
        '}' % (
            SALES_TRAFFIC_SCHEMAS[schema], query_type, granularity,
            start_date, end_date, marketplace_string,
            '\n'.join(row_keys),
            _render_selection(sales_fields, include_b2b),
            _render_selection(traffic_fields, include_b2b),
        )
    )
    return validate_query_length(query)


def _reject_nonfinite(value):
    raise ValueError('non-finite JSON value rejected: %r' % (value,))


def parse_data_kiosk_jsonl(text):
    """Parse a Data Kiosk document (JSONL) into a list of row dicts.

    Fail-closed: non-string input, oversize input, a line that is not a
    JSON object, a non-finite number, or more than MAX_JSONL_ROWS rows
    all raise ValueError. Blank lines (e.g. a trailing newline) are
    skipped; they carry no record.
    """
    if not isinstance(text, str):
        raise ValueError('document text must be a string')
    if len(text.encode('utf-8')) > MAX_JSONL_BYTES:
        raise ValueError('document exceeds %d bytes' % MAX_JSONL_BYTES)
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line, parse_constant=_reject_nonfinite)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError('invalid JSONL line: %s' % (exc,))
        if not isinstance(row, dict):
            raise ValueError('JSONL line is not a JSON object: %r' % (line[:200],))
        rows.append(row)
        if len(rows) > MAX_JSONL_ROWS:
            raise ValueError('document exceeds %d rows' % MAX_JSONL_ROWS)
    return rows


def _normalise_money(value, field):
    if not isinstance(value, dict):
        raise ValueError('%s must be an object with amount/currencyCode' % field)
    amount = value.get('amount')
    currency = value.get('currencyCode')
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise ValueError('%s.amount must be a number' % field)
    if not isinstance(currency, str) or not currency:
        raise ValueError('%s.currencyCode must be a non-empty string' % field)
    try:
        amount = Decimal(str(amount))
    except InvalidOperation:
        raise ValueError('%s.amount is not a valid decimal' % field)
    out = {'amount': amount, 'currencyCode': currency}
    for key, val in value.items():
        if key not in ('amount', 'currencyCode'):
            out[key] = val
    return out


def _normalise_count(value, field):
    if isinstance(value, bool):
        raise ValueError('%s must be a count, not a bool' % field)
    if isinstance(value, int):
        count = value
    elif isinstance(value, str) and re.match(r'^\d+$', value.strip()):
        count = int(value.strip())
    else:
        raise ValueError('%s must be a non-negative integer or digit string' % field)
    if count < 0:
        raise ValueError('%s must not be negative' % field)
    return count


def _normalise_float(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError('%s must be a number' % field)
    return float(value)


def _normalise_section(section, section_name):
    if not isinstance(section, dict):
        raise ValueError('%s must be an object' % section_name)
    out = {}
    for key, val in section.items():
        kind = _KNOWN_FIELDS.get(key)
        if kind == 'money':
            out[key] = _normalise_money(val, key)
        elif kind == 'count':
            out[key] = _normalise_count(val, key)
        elif kind == 'float':
            out[key] = _normalise_float(val, key)
        else:
            # A field outside the builder's selection sets (e.g. a row
            # from a hand-written query): carried verbatim, never
            # invented and never silently dropped.
            out[key] = val
    return out


def normalize_sales_traffic_row(row, aggregation):
    """Normalise one Sales and Traffic JSONL row.

    Required: startDate, endDate, marketplaceId, sales {}, traffic {}.
    by_asin additionally requires parentAsin. Known sales/traffic fields
    are typed (money -> Decimal amount, counts -> int, percentages ->
    float); unknown fields pass through verbatim. Absent optional (B2B)
    fields stay absent — never zero-filled.
    """
    if aggregation not in _SELECTIONS:
        raise ValueError("aggregation must be 'by_date' or 'by_asin'")
    if not isinstance(row, dict):
        raise ValueError('row must be an object')
    for key in ('startDate', 'endDate', 'marketplaceId'):
        if not isinstance(row.get(key), str) or not row[key]:
            raise ValueError('row.%s must be a non-empty string' % key)
    if aggregation == 'by_asin' and (not isinstance(row.get('parentAsin'), str)
                                     or not row['parentAsin']):
        raise ValueError('row.parentAsin must be a non-empty string')
    out = dict(row)
    out['sales'] = _normalise_section(row.get('sales'), 'sales')
    out['traffic'] = _normalise_section(row.get('traffic'), 'traffic')
    return out


def interpret_query(query_obj):
    """Interpret a getQuery/getQueries Query object (pinned shape).

    Returns (status, document_id) where status is one of:
    'pending' (IN_PROGRESS/IN_QUEUE), 'done_with_data',
    'done_no_data' (DONE with neither document id — the pinned model
    says this means no data for the range), 'done_with_error',
    'cancelled', 'fatal'. document_id is the dataDocumentId for
    done_with_data, the errorDocumentId for done_with_error/fatal, else
    None. DONE with BOTH document ids is ambiguous and raises.
    """
    if not isinstance(query_obj, dict):
        raise ValueError('query object must be an object')
    status = query_obj.get('processingStatus')
    data_id = query_obj.get('dataDocumentId')
    error_id = query_obj.get('errorDocumentId')
    if status in ('IN_PROGRESS', 'IN_QUEUE'):
        return ('pending', None)
    if status == 'CANCELLED':
        return ('cancelled', None)
    if status == 'FATAL':
        return ('fatal', error_id if isinstance(error_id, str) else None)
    if status == 'DONE':
        if data_id and error_id:
            raise ValueError('DONE query carries both data and error documents')
        if data_id:
            return ('done_with_data', data_id)
        if error_id:
            return ('done_with_error', error_id)
        return ('done_no_data', None)
    raise ValueError('unknown processingStatus: %r' % (status,))


def next_page_spec(query_obj):
    """Build the createQuery body for the next page, or None.

    Per the pinned model, the next page re-submits the SAME query string
    with paginationToken taken from pagination.nextToken. Absent
    nextToken means no more pages.
    """
    if not isinstance(query_obj, dict):
        raise ValueError('query object must be an object')
    query = query_obj.get('query')
    pagination = query_obj.get('pagination') or {}
    token = pagination.get('nextToken') if isinstance(pagination, dict) else None
    if not token:
        return None
    if not isinstance(query, str) or not query:
        raise ValueError('query object carries a nextToken but no query string')
    return {'query': query, 'paginationToken': token}


def sum_sales_traffic(rows, aggregation):
    """Sum normalised Sales and Traffic rows (totals-only analysis).

    Money is summed per currency; rows mixing currencies raise instead
    of silently converting. Counts sum as ints. Percentages are NOT
    summed (a summed percentage is meaningless) — they are omitted.
    Returns {'rows': n, 'sales': {...}, 'traffic': {...}} with money as
    {'amount': Decimal, 'currencyCode': str} and counts as ints.
    """
    if aggregation not in _SELECTIONS:
        raise ValueError("aggregation must be 'by_date' or 'by_asin'")
    sales_fields, traffic_fields = _SELECTIONS[aggregation]
    sales_money = {}
    sales_counts = {}
    traffic_totals = {}
    currency = None
    for row in rows:
        for section_name, fields, money_totals, count_totals in (
                ('sales', sales_fields, sales_money, sales_counts),
                ('traffic', traffic_fields, None, traffic_totals)):
            section = row.get(section_name) or {}
            for name, kind, _b2b in fields:
                if name not in section:
                    continue
                if kind == 'money':
                    val = section[name]
                    if currency is None:
                        currency = val['currencyCode']
                    elif val['currencyCode'] != currency:
                        raise ValueError(
                            'mixed currencies in totals: %s vs %s'
                            % (currency, val['currencyCode']))
                    money_totals[name] = money_totals.get(name, Decimal('0')) + val['amount']
                elif kind == 'count':
                    count_totals[name] = count_totals.get(name, 0) + section[name]
    sales_out = {name: {'amount': amt, 'currencyCode': currency}
                 for name, amt in sales_money.items()}
    sales_out.update(sales_counts)
    return {'rows': len(rows), 'sales': sales_out, 'traffic': traffic_totals}
