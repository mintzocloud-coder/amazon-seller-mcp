"""Category-level research: validation, normalization, aggregation.

Pure functions only — no provider calls. Every aggregate is labelled with
its sample size, because no official API returns a category census: all
category figures here are SAMPLES of catalog-search results, never a
marketplace-wide count. Anything without an official API surface is
returned as an explicit UNAVAILABLE entry by the orchestration layer, not
as an estimate, and never filled from a sample.

Money is Decimal throughout; mixed currencies fail closed.
"""

import statistics
from decimal import Decimal

from .errors import Rejected
from . import research

DATE_RANGES = ('LAST_7_DAYS', 'LAST_30_DAYS', 'LAST_90_DAYS', 'LAST_12_MONTHS')
FULFILLMENT_MODELS = ('FBA', 'FBM', 'SUPPLIER_DIRECT', 'THIRD_PARTY_LOGISTICS')
MAX_SAMPLE = 20
MAX_KEYWORDS = 10

# Metrics with no official API surface (see CATEGORY-INSIGHTS-FEASIBILITY
# report, 3 Nov 2026). The orchestration layer returns these verbatim so a
# caller can never mistake their absence for a zero.
UNAVAILABLE_CATEGORY_METRICS = {
    'units_sold_trend': 'no_official_api_category_units_sold',
    'net_sales_trend': 'no_official_api_category_net_sales',
    'glance_views_trend': 'no_official_api_category_glance_views',
    'search_volume': 'no_official_api_search_volume_without_brand_registry',
    'popular_keywords': 'no_official_api_popular_keywords_without_brand_registry',
    'search_to_purchase_ratio': 'no_official_api_category_search_to_purchase_ratio',
    'conversion_rate_by_price_range': 'no_official_api_conversion_by_price_range',
    'return_ratio': 'no_official_api_category_return_ratio',
    'seller_count': 'no_official_api_category_seller_count',
    'brand_count': 'no_official_api_category_brand_count',
    'asin_count': 'no_official_api_category_asin_count',
    'advertisement_spend': 'no_official_api_marketplace_ad_spend_per_asin',
    'seasonal_pattern': 'no_official_api_category_seasonality',
    'category_growth': 'no_official_api_category_growth_series',
}


def validate_category_text(value, name='category'):
    return research._text(value, name, 200)


def validate_date_range(value):
    if value is None:
        return None
    if not isinstance(value, str) or value not in DATE_RANGES:
        raise ValueError('date_range must be one of ' + ', '.join(DATE_RANGES))
    return value


def validate_fulfillment_model(value):
    if value is None:
        return None
    if not isinstance(value, str) or value not in FULFILLMENT_MODELS:
        raise ValueError('fulfillment_model must be one of ' + ', '.join(FULFILLMENT_MODELS))
    return value


def validate_sample_size(value):
    if value is None:
        return 10
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_SAMPLE:
        raise ValueError('sample_size must be an integer from 1 to 20')
    return value


def validate_category_keywords(value):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_KEYWORDS:
        raise ValueError('1 to 10 keywords required')
    words = [research._text(word, 'keyword', 200) for word in value]
    if len(set(words)) != len(words):
        raise ValueError('Duplicate keywords')
    return words


def _payload(data):
    if not isinstance(data, dict):
        raise Rejected('invalid_provider_response')
    payload = data.get('payload', data)
    if not isinstance(payload, dict):
        raise Rejected('invalid_provider_response')
    return payload


def _money_out(amount):
    return str(amount.quantize(Decimal('0.01')))


def normalize_category_offers(data, asin):
    """Offer facts plus distinct seller ids. Mixed currencies fail closed.

    Reuses research.normalize_offers for prices/counts, then extracts
    SellerId values from the same payload. Seller ids are identifiers, not
    a seller census: the count is per-ASIN only.
    """
    base = research.normalize_offers(data, asin)
    payload = _payload(data)
    offers = payload.get('Offers')
    sellers = []
    if isinstance(offers, list):
        research.check_provider_rows(offers, 'offers')
        for offer in offers:
            if not isinstance(offer, dict):
                continue
            seller = offer.get('SellerId')
            if isinstance(seller, str) and seller and seller not in sellers:
                sellers.append(seller)
    return dict(base, seller_ids=sellers, seller_count=len(sellers))


def _distribution(values):
    """min/median/max over Decimals or ints, or None when empty."""
    if not values:
        return {'min': None, 'median': None, 'max': None, 'count': 0}
    ordered = sorted(values)
    return {'min': ordered[0], 'median': statistics.median(ordered),
            'max': ordered[-1], 'count': len(ordered)}


def summarize_sample_rows(rows):
    """Aggregate per-ASIN rows into labelled sample distributions.

    Rows carry: asin, brand, best_sales_rank, offer_count, seller_count,
    lowest_price (Decimal or None), currency. Currency mixing across rows
    fails closed: a sample price distribution is meaningless otherwise.
    """
    if not isinstance(rows, list):
        raise Rejected('invalid_sample_rows')
    currencies = {row.get('currency') for row in rows if row.get('currency') is not None}
    if len(currencies) > 1:
        raise ValueError('Mixed currency in sample rows')
    ranks = [row['best_sales_rank'] for row in rows
             if isinstance(row.get('best_sales_rank'), int)]
    offers = [row['offer_count'] for row in rows if isinstance(row.get('offer_count'), int)]
    sellers = [row['seller_count'] for row in rows if isinstance(row.get('seller_count'), int)]
    prices = [row['lowest_price'] for row in rows if isinstance(row.get('lowest_price'), Decimal)]
    rank_dist = _distribution(ranks)
    price_dist = _distribution(prices)
    if price_dist['min'] is not None:
        price_dist = {key: (_money_out(value) if isinstance(value, Decimal) else value)
                      for key, value in price_dist.items()}
    brands = [row['brand'] for row in rows if isinstance(row.get('brand'), str) and row['brand']]
    brand_counts = {}
    for brand in brands:
        brand_counts[brand] = brand_counts.get(brand, 0) + 1
    top_brand = max(brand_counts.items(), key=lambda item: item[1]) if brand_counts else None
    return {
        'sample_size': len(rows),
        'sample_basis': 'catalog search first page; sample only, not a category census',
        'sales_rank': rank_dist,
        'offer_count': _distribution(offers),
        'seller_count_per_asin': _distribution(sellers),
        'lowest_price': dict(price_dist, currency=next(iter(currencies)) if currencies else None),
        'brands': {'distinct_brands_in_sample': len(brand_counts),
                   'top_brand': top_brand[0] if top_brand else None,
                   'top_brand_sample_share': (top_brand[1] / len(rows) if top_brand else None)},
    }


def normalize_feedback_topics(data, kind):
    """Normalize one Customer Feedback API browse-node response.

    kind is 'returns' or 'reviews'. Topic names and provider metrics are
    passed through opaquely: metrics are evidence, not interpreted into
    percentages or ratios this layer does not understand. A 204/empty
    body (no topics) normalizes to an empty list, not an error.
    """
    if data is None:
        return []
    payload = _payload(data)
    if kind == 'returns':
        raw = payload.get('topics')
        if raw is None:
            return []
        if not isinstance(raw, list):
            raise Rejected('invalid_feedback_response')
        topics = []
        for entry in raw:
            if not isinstance(entry, dict) or not isinstance(entry.get('topic'), str):
                continue
            topics.append({'topic': entry['topic'],
                           'metrics': entry.get('browseNodeMetrics') if isinstance(entry.get('browseNodeMetrics'), dict) else None})
        return topics
    if kind == 'reviews':
        raw = payload.get('topics')
        if raw is None:
            return {'positive_topics': [], 'negative_topics': []}
        if not isinstance(raw, dict):
            raise Rejected('invalid_feedback_response')
        out = {}
        for key, label in (('positiveTopics', 'positive_topics'), ('negativeTopics', 'negative_topics')):
            entries = raw.get(key)
            if entries is None:
                out[label] = []
                continue
            if not isinstance(entries, list):
                raise Rejected('invalid_feedback_response')
            topics = []
            for entry in entries:
                if not isinstance(entry, dict) or not isinstance(entry.get('topic'), str):
                    continue
                topics.append({'topic': entry['topic']})
            out[label] = topics
        return out
    raise ValueError('Unknown feedback kind')


def normalize_feedback_trends(data):
    """Return-trend points passed through opaquely per topic."""
    if data is None:
        return []
    payload = _payload(data)
    raw = payload.get('returnTrends')
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise Rejected('invalid_feedback_response')
    trends = []
    for entry in raw:
        if not isinstance(entry, dict) or not isinstance(entry.get('topic'), str):
            continue
        points = entry.get('trendMetrics')
        trends.append({'topic': entry['topic'],
                       'points': points if isinstance(points, list) else []})
    return trends


def normalize_browse_node(data):
    payload = _payload(data)
    node = payload.get('browseNodeId')
    if not isinstance(node, str) or not node:
        raise Rejected('invalid_feedback_response')
    return {'browse_node_id': node,
            'display_name': payload.get('displayName') if isinstance(payload.get('displayName'), str) else None}


def unavailable_entries(*names):
    return [{'metric': name, 'status': 'UNAVAILABLE',
             'reason': UNAVAILABLE_CATEGORY_METRICS[name]} for name in names]


def base_envelope(snapshot, context):
    return {'marketplace_id': snapshot['marketplace_id'], 'region': snapshot['region'],
            'collected_at': snapshot['collected_at'],
            'source': 'amazon_sp_api_official_only',
            'freshness': 'live provider read at collected_at; category aggregates are sample-based',
            'context': context, 'warnings': [], 'unavailable': []}
