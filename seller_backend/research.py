"""Pure Amazon-only research domain logic: validation, normalization, profitability, scoring.

No I/O, no provider calls, no persistence, no credentials. All money uses
Decimal. Every function fails closed: bad input raises ValueError, malformed
provider data raises Rejected, and missing evidence is reported as missing --
never silently replaced with zero or a default.
"""
import math
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .errors import Rejected

ASIN_RE = re.compile(r'[A-Z0-9]{10}')
MARKETPLACE_RE = re.compile(r'[A-Z0-9]+')
CURRENCY_RE = re.compile(r'[A-Z]{3}')
REGIONS = {'NA', 'EU', 'FE'}
CATALOG_SECTIONS = ('attributes', 'classifications', 'dimensions', 'identifiers',
                    'images', 'productTypes', 'relationships', 'salesRanks', 'summaries')
MAX_CANDIDATES = 20
MAX_COMPARE = 10
MAX_PROVIDER_ROWS = 1000
SNAPSHOT_MAX_AGE_SECONDS = 900
MONEY_MAX = Decimal('1000000000')
CENT = Decimal('0.01')

# Default scoring weights. Ads breadth is optional and excluded from the
# minimum-evidence computation; the other five sum to 0.95.
DEFAULT_WEIGHTS = {
    'demand': Decimal('0.25'),
    'competition': Decimal('0.20'),
    'price_room': Decimal('0.20'),
    'margin': Decimal('0.20'),
    'listing_quality': Decimal('0.10'),
    'ads_breadth': Decimal('0.05'),
}
NON_ADS_FACTORS = ('demand', 'competition', 'price_room', 'margin', 'listing_quality')


def _text(value, name, maximum=1024, pattern=None):
    if not isinstance(value, str) or not 1 <= len(value) <= maximum or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError('Invalid ' + name)
    if pattern is not None and not re.fullmatch(pattern, value):
        raise ValueError('Invalid ' + name)
    return value


def validate_asin(value):
    return _text(value, 'asin', 10, ASIN_RE)


def validate_marketplace_id(value):
    return _text(value, 'marketplace_id', 50, MARKETPLACE_RE)


def validate_region(value):
    if not isinstance(value, str) or value not in REGIONS:
        raise ValueError('Invalid Amazon region')
    return value


def validate_currency(value):
    return _text(value, 'currency', 3, CURRENCY_RE)


def validate_money(value, name):
    """Return a Decimal for a monetary input; reject bools, non-finite and negative values."""
    if isinstance(value, bool) or value is None or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError('Invalid monetary amount: ' + name)
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('Invalid monetary amount: ' + name) from None
    if not amount.is_finite() or amount < 0 or amount > MONEY_MAX:
        raise ValueError('Invalid monetary amount: ' + name)
    return amount


def _money_out(amount):
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def validate_keywords(value):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_CANDIDATES:
        raise ValueError('1 to 20 keywords required')
    words = [_text(word, 'keyword', 200) for word in value]
    if len(set(words)) != len(words):
        raise ValueError('Duplicate keywords')
    return words


def validate_seed_asins(value):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_CANDIDATES:
        raise ValueError('1 to 20 seed ASINs required')
    asins = [validate_asin(asin) for asin in value]
    if len(set(asins)) != len(asins):
        raise ValueError('Duplicate ASINs')
    return asins


def validate_compare_asins(value):
    if not isinstance(value, list) or not 2 <= len(value) <= MAX_COMPARE:
        raise ValueError('2 to 10 ASINs required for comparison')
    asins = [validate_asin(asin) for asin in value]
    if len(set(asins)) != len(asins):
        raise ValueError('Duplicate ASINs')
    return asins


def validate_snapshot(snapshot, marketplace_id, region, now=None, max_age_seconds=SNAPSHOT_MAX_AGE_SECONDS):
    """Validate an internally created snapshot: same marketplace/region, fresh, not from the future.

    Caller-supplied snapshots can never reach this function: no research tool or
    orchestration method accepts a snapshot parameter, so any snapshot checked
    here was created inside the same request.
    """
    if not isinstance(snapshot, dict):
        raise ValueError('Snapshot required')
    if snapshot.get('marketplace_id') != marketplace_id or snapshot.get('region') != region:
        raise ValueError('Snapshot marketplace or region mismatch')
    raw = snapshot.get('collected_at')
    if not isinstance(raw, str):
        raise ValueError('Snapshot collection time required')
    try:
        collected = datetime.fromisoformat(raw.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('Snapshot collection time must be ISO 8601') from None
    if collected.tzinfo is None:
        raise ValueError('Snapshot collection time requires a timezone')
    current = now or datetime.now(timezone.utc)
    age = (current - collected).total_seconds()
    if age < 0:
        raise ValueError('Snapshot collection time is in the future')
    if age > max_age_seconds:
        raise ValueError('Stale snapshot')
    return snapshot


def check_provider_rows(value, name, maximum=MAX_PROVIDER_ROWS):
    if not isinstance(value, list):
        raise Rejected('invalid_' + name + '_response')
    if len(value) > maximum:
        raise ValueError('Provider result oversized: ' + name)
    return value


def _payload(data):
    if isinstance(data, dict) and isinstance(data.get('payload'), dict):
        return data['payload']
    if isinstance(data, dict):
        return data
    raise Rejected('invalid_response_shape')


def _money_from(money, currency=None):
    if not isinstance(money, dict):
        raise Rejected('invalid_money_shape')
    code = money.get('CurrencyCode')
    raw = money.get('Amount')
    if not isinstance(code, str) or not CURRENCY_RE.fullmatch(code):
        raise Rejected('invalid_money_currency')
    if currency is not None and code != currency:
        raise ValueError('Mixed currency in provider data')
    try:
        amount = Decimal(str(raw))
    except (InvalidOperation, ValueError, TypeError):
        raise Rejected('invalid_money_amount') from None
    if not amount.is_finite() or amount < 0:
        raise Rejected('invalid_money_amount')
    return code, amount


def normalize_catalog_item(item):
    """Extract evidence facts from one SP-API catalog item. Missing sections stay missing.

    Image counts are counted only; no binary image content is ever read or returned.
    """
    if not isinstance(item, dict):
        raise Rejected('invalid_catalog_item')
    item = _payload(item)
    asin = item.get('asin')
    if not isinstance(asin, str) or not ASIN_RE.fullmatch(asin):
        raise Rejected('invalid_catalog_item_asin')
    present = [section for section in CATALOG_SECTIONS if item.get(section) is not None]
    title = None
    summaries = item.get('summaries')
    if isinstance(summaries, list):
        for summary in summaries:
            if isinstance(summary, dict) and isinstance(summary.get('itemName'), str) and summary['itemName']:
                title = summary['itemName']
                break
    brand = None
    attributes = item.get('attributes')
    if isinstance(attributes, dict):
        values = attributes.get('brand')
        if isinstance(values, list):
            for entry in values:
                if isinstance(entry, dict) and isinstance(entry.get('value'), str) and entry['value']:
                    brand = entry['value']
                    break
    image_count = 0
    images = item.get('images')
    if isinstance(images, list):
        for entry in images:
            if isinstance(entry, dict) and isinstance(entry.get('images'), list):
                image_count += len(entry['images'])
    dimensions = None
    dims = item.get('dimensions')
    if isinstance(dims, list):
        for entry in dims:
            if isinstance(entry, dict):
                dimensions = entry.get('package') or entry.get('item') or None
                if isinstance(dimensions, dict):
                    break
                dimensions = None
    relationship_count = 0
    relationships = item.get('relationships')
    if isinstance(relationships, list):
        relationship_count = len([r for r in relationships if isinstance(r, dict)])
    classification_ids = []
    classifications = item.get('classifications')
    if isinstance(classifications, list):
        for entry in classifications:
            if isinstance(entry, dict) and isinstance(entry.get('classificationId'), str):
                classification_ids.append(entry['classificationId'])
    sales_ranks = []
    ranks = item.get('salesRanks')
    if isinstance(ranks, list):
        for entry in ranks:
            if not isinstance(entry, dict):
                continue
            nested = entry.get('classificationRanks')
            if isinstance(nested, list):
                for rank_entry in nested:
                    if isinstance(rank_entry, dict) and isinstance(rank_entry.get('rank'), int):
                        sales_ranks.append({'rank': rank_entry['rank'],
                                            'category': rank_entry.get('classificationId')})
            elif isinstance(entry.get('rank'), int):
                sales_ranks.append({'rank': entry['rank'], 'category': entry.get('classificationId')})
    return {'asin': asin, 'title': title, 'brand': brand, 'image_count': image_count,
            'dimensions': dimensions, 'relationship_count': relationship_count,
            'classification_ids': classification_ids, 'sales_ranks': sales_ranks,
            'present_sections': sorted(present)}


def normalize_offers(data, asin):
    """Extract offer-landscape facts. Mixed currencies fail closed."""
    payload = _payload(data)
    offers = payload.get('Offers')
    summary = payload.get('Summary') if isinstance(payload.get('Summary'), dict) else {}
    if offers is None and not isinstance(summary.get('TotalOfferCount'), int):
        raise Rejected('invalid_offers_response')
    if offers is not None and not isinstance(offers, list):
        raise Rejected('invalid_offers_response')
    prices = []
    currency = None
    for offer in (offers or []):
        if not isinstance(offer, dict):
            continue
        listing = offer.get('ListingPrice')
        money = listing.get('Money') if isinstance(listing, dict) else None
        if money is None:
            continue
        code, amount = _money_from(money, currency)
        currency = code
        prices.append(amount)
    count = len(offers) if offers is not None else summary.get('TotalOfferCount')
    if not isinstance(count, int) or count < 0:
        raise Rejected('invalid_offers_response')
    check_provider_rows(offers or [], 'offers')
    lowest = min(prices) if prices else None
    return {'asin': asin, 'offer_count': count, 'currency': currency,
            'lowest_price': lowest, 'prices': prices}


def normalize_fee_estimate(data, currency):
    """Extract the total estimated fee. Currency must match the request currency."""
    payload = _payload(data)
    result = payload.get('FeesEstimateResult')
    if not isinstance(result, dict):
        raise Rejected('invalid_fee_estimate_response')
    estimate = result.get('FeesEstimate')
    if not isinstance(estimate, dict):
        raise Rejected('invalid_fee_estimate_response')
    total = estimate.get('TotalFeesEstimate')
    money = total.get('Money') if isinstance(total, dict) else None
    if money is None:
        raise Rejected('invalid_fee_estimate_response')
    code, amount = _money_from(money, currency)
    return {'currency': code, 'estimated_fees': amount}


def calculate_profitability(price, landed_cost, inbound_cost, other_costs, fees):
    """Decimal-only profitability. Break-even is approximate: fees at the break-even
    price may differ from fees at the given price, so it is always labeled as such."""
    price = validate_money(price, 'price')
    landed = validate_money(landed_cost, 'landed_cost')
    inbound = validate_money(inbound_cost, 'inbound_cost')
    others = [validate_money(cost, 'other_cost') for cost in (other_costs or [])]
    fees = validate_money(fees, 'fees')
    if price <= 0:
        raise ValueError('Selling price must be positive for margin calculation')
    total_cost = landed + inbound + sum(others, Decimal('0'))
    contribution = price - total_cost - fees
    margin_pct = (contribution / price * Decimal('100')).quantize(CENT, rounding=ROUND_HALF_UP)
    return {'selling_price': _money_out(price), 'total_cost': _money_out(total_cost),
            'estimated_fees': _money_out(fees), 'contribution': _money_out(contribution),
            'margin_pct': margin_pct, 'break_even_price': _money_out(total_cost + fees),
            'break_even_approximate': True}


def demand_value(sales_ranks):
    """Sales-rank evidence only. Absent or ambiguous rank means missing, never zero demand."""
    if not sales_ranks:
        return None
    ranks = [entry['rank'] for entry in sales_ranks
             if isinstance(entry, dict) and isinstance(entry.get('rank'), int) and entry['rank'] > 0]
    if not ranks:
        return None
    best = min(ranks)
    if best <= 100:
        return 90.0
    if best <= 1000:
        return 75.0
    if best <= 10000:
        return 60.0
    if best <= 100000:
        return 40.0
    return 25.0


def competition_value(offer_count):
    if offer_count is None:
        return None
    if not isinstance(offer_count, int) or isinstance(offer_count, bool) or offer_count < 0:
        raise ValueError('Invalid offer count')
    if offer_count <= 1:
        return 90.0
    if offer_count <= 3:
        return 75.0
    if offer_count <= 10:
        return 55.0
    if offer_count <= 25:
        return 35.0
    return 20.0


def price_room_value(own_price, lowest_competitor_price):
    """Headroom of an own price against the lowest competitor price. Missing inputs
    mean missing, never a default room value."""
    if own_price is None or lowest_competitor_price is None:
        return None
    own = validate_money(own_price, 'own_price')
    lowest = validate_money(lowest_competitor_price, 'lowest_competitor_price')
    if lowest <= 0 or own <= 0:
        return None
    room = (lowest - own) / lowest
    if room >= Decimal('0.20'):
        return 90.0
    if room >= Decimal('0.10'):
        return 75.0
    if room >= 0:
        return 60.0
    if room >= Decimal('-0.10'):
        return 40.0
    return 25.0


def margin_value(margin_pct):
    if margin_pct is None:
        return None
    if isinstance(margin_pct, bool) or not isinstance(margin_pct, (int, float, Decimal)):
        raise ValueError('Invalid margin percent')
    margin = Decimal(str(margin_pct))
    if not margin.is_finite():
        raise ValueError('Invalid margin percent')
    if margin >= 40:
        return 90.0
    if margin >= 25:
        return 75.0
    if margin >= 15:
        return 60.0
    if margin >= 5:
        return 40.0
    if margin >= 0:
        return 25.0
    return 10.0


def listing_quality_value(image_count, title_present, dimensions_present):
    """Listing-completeness gaps lower the value. Fully unknown evidence means missing."""
    if image_count is None and title_present is None and dimensions_present is None:
        return None
    score = 100.0
    if image_count is not None:
        if image_count == 0:
            score -= 30.0
        elif image_count < 3:
            score -= 15.0
    if title_present is False:
        score -= 20.0
    if dimensions_present is False:
        score -= 15.0
    return max(10.0, score)


def ads_breadth_value(campaign_count):
    """Campaign-presence breadth for the bound Ads profile. None when Ads was not queried."""
    if campaign_count is None:
        return None
    if not isinstance(campaign_count, int) or isinstance(campaign_count, bool) or campaign_count < 0:
        raise ValueError('Invalid campaign count')
    if campaign_count >= 10:
        return 90.0
    if campaign_count >= 5:
        return 75.0
    if campaign_count >= 2:
        return 50.0
    if campaign_count == 1:
        return 25.0
    return 10.0


def _factor_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError('Invalid factor value: ' + name)
    number = float(value)
    if not math.isfinite(number) or not 0 <= number <= 100:
        raise ValueError('Factor value out of range: ' + name)
    return number


def score_opportunity(factor_values, weights=None):
    """Deterministic 0-100 score, only when minimum evidence is met.

    Requires at least three non-Ads factors and at least 50% default-weight
    coverage of the non-Ads factors. Missing factors are excluded and the
    remaining weights are renormalized; the calculation is shown in full.
    Returns score=None (never zero) with a reason when evidence is insufficient.
    """
    if not isinstance(factor_values, dict):
        raise ValueError('Factor values required')
    unknown = set(factor_values) - set(DEFAULT_WEIGHTS)
    if unknown:
        raise ValueError('Unknown scoring factors: ' + ','.join(sorted(unknown)))
    values = {name: (_factor_number(value, name) if value is not None else None)
              for name, value in factor_values.items()}
    base = dict(DEFAULT_WEIGHTS)
    if weights is not None:
        if not isinstance(weights, dict) or set(weights) - set(DEFAULT_WEIGHTS):
            raise ValueError('Invalid scoring weights')
        for name, weight in weights.items():
            if isinstance(weight, bool) or not isinstance(weight, (int, float, Decimal)):
                raise ValueError('Invalid scoring weight: ' + name)
            number = Decimal(str(weight))
            if not number.is_finite() or number < 0:
                raise ValueError('Invalid scoring weight: ' + name)
            base[name] = number
    non_ads_total = sum(base[name] for name in NON_ADS_FACTORS)
    if non_ads_total <= 0:
        raise ValueError('Scoring weights must be positive')
    present_non_ads = [name for name in NON_ADS_FACTORS if values.get(name) is not None]
    present_all = [name for name in values if values[name] is not None]
    coverage = sum(base[name] for name in present_non_ads) / non_ads_total
    missing = [name for name in DEFAULT_WEIGHTS if values.get(name) is None]
    if len(present_non_ads) < 3 or coverage < Decimal('0.50'):
        return {'score': None, 'reason': 'insufficient_evidence',
                'present_factors': sorted(present_all), 'missing_factors': sorted(missing),
                'coverage': float(coverage.quantize(Decimal('0.0001'))),
                'required_non_ads_factors': 3, 'required_coverage': 0.50}
    present_total = sum(base[name] for name in present_all)
    weights_used = {name: float((base[name] / present_total).quantize(Decimal('0.000001')))
                    for name in present_all}
    terms = []
    total = Decimal('0')
    for name in present_all:
        contribution = Decimal(str(values[name])) * (base[name] / present_total)
        total += contribution
        terms.append(f"{values[name]}x{weights_used[name]:.6f}")
    score = float(total.quantize(Decimal('0.1')))
    if coverage >= Decimal('0.80') and len(present_non_ads) >= 5:
        confidence = 'high'
    elif coverage >= Decimal('0.65'):
        confidence = 'medium'
    else:
        confidence = 'low'
    return {'score': score, 'confidence': confidence,
            'coverage': float(coverage.quantize(Decimal('0.0001'))),
            'present_factors': sorted(present_all), 'missing_factors': sorted(missing),
            'weights_used': weights_used, 'calculation': ' + '.join(terms)}


def rank_candidates(candidates):
    """Deterministic ranking: scored candidates first by score desc, then ASIN asc;
    unscored candidates last by ASIN asc. No other ordering is used."""
    if not isinstance(candidates, list):
        raise ValueError('Candidates required')
    for candidate in candidates:
        if not isinstance(candidate, dict) or not isinstance(candidate.get('asin'), str):
            raise ValueError('Candidate ASIN required')
        score = candidate.get('score')
        if score is not None and (isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score)):
            raise ValueError('Invalid candidate score')
    scored = [c for c in candidates if c.get('score') is not None]
    unscored = [c for c in candidates if c.get('score') is None]
    scored.sort(key=lambda c: (-c['score'], c['asin']))
    unscored.sort(key=lambda c: c['asin'])
    return scored + unscored


def comparison_row(asin, catalog, offers, fee_estimate=None):
    """One normalized comparison row plus its missing-field list."""
    asin = validate_asin(asin)
    if catalog is None:
        row = {'asin': asin, 'title': None, 'brand': None, 'image_count': None,
               'offer_count': None, 'lowest_price': None, 'currency': None,
               'best_sales_rank': None, 'fee_estimate': None}
    else:
        ranks = [entry['rank'] for entry in catalog.get('sales_ranks', [])
                 if isinstance(entry, dict) and isinstance(entry.get('rank'), int)]
        row = {'asin': asin, 'title': catalog.get('title'), 'brand': catalog.get('brand'),
               'image_count': catalog.get('image_count'),
               'offer_count': offers.get('offer_count') if offers else None,
               'lowest_price': offers.get('lowest_price') if offers else None,
               'currency': offers.get('currency') if offers else None,
               'best_sales_rank': min(ranks) if ranks else None,
               'fee_estimate': fee_estimate}
    comparable = ('title', 'brand', 'image_count', 'offer_count', 'lowest_price', 'best_sales_rank')
    row['missing_fields'] = sorted(field for field in comparable if row[field] is None)
    return row


def missing_data_matrix(rows, fields):
    """Per-ASIN presence map over comparable fields."""
    if not isinstance(rows, list):
        raise ValueError('Comparison rows required')
    matrix = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('asin'), str):
            raise ValueError('Comparison row ASIN required')
        matrix[row['asin']] = {field: row.get(field) is not None for field in fields}
    return matrix


def serialize(value):
    """Convert Decimal/datetime values to JSON-safe strings, recursively."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: serialize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize(item) for item in value]
    return value
