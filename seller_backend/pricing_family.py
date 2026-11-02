"""Read-only nested routes for the four selected pricing batch operations."""
import re
from urllib.parse import quote, unquote

_ROUTES = {
    'POST /batches/products/pricing/v0/itemOffers': r'/products/pricing/v0/items/[A-Z0-9]{10}/offers',
    # Listing segment: one path segment, no '/', '?', '#', backslash, controls or
    # space. A '%' is allowed ONLY as part of a valid %XX escape, so a bare '%'
    # or a malformed escape is still rejected. This matters because the fence
    # must accept the encoded form the normalizer produces on a second prepare
    # of the same payload (prepare runs twice for one tool call: once by the
    # tool handler, once by the gateway's re-derivation check).
    'POST /batches/products/pricing/v0/listingOffers':
        r'/products/pricing/v0/listings/(?:[^/%?#\\\x00-\x20]|%[0-9A-Fa-f]{2}){1,255}/offers',
    'POST /batches/products/pricing/2022-05-01/offer/featuredOfferExpectedPrice':
        r'/products/pricing/2022-05-01/offer/featuredOfferExpectedPrice',
    'POST /batches/products/pricing/2022-05-01/items/competitiveSummary':
        r'/products/pricing/2022-05-01/items/competitiveSummary',
}

_LISTING_OFFERS = re.compile(
    r'^/products/pricing/v0/listings/(?P<segment>(?:[^/%?#\\\x00-\x20]|%[0-9A-Fa-f]{2}){1,255})/offers$')


def validate_pricing_batch(operation, body):
    pattern = _ROUTES.get(operation)
    if pattern is None:
        return
    if not isinstance(body, dict) or set(body) != {'requests'}:
        raise ValueError('Exact pricing batch envelope required')
    rows = body['requests']
    if not isinstance(rows, list) or not 1 <= len(rows) <= 20:
        raise ValueError('Pricing batch must contain 1 to 20 reads')
    for row in rows:
        if (not isinstance(row, dict) or row.get('method') != 'GET'
                or not isinstance(row.get('uri'), str) or not re.fullmatch(pattern, row['uri'])):
            raise ValueError('Only the exact read-only nested pricing route is permitted')
        if row.get('headers') or row.get('body'):
            raise ValueError('Nested pricing credentials, headers and HTTP bodies are not accepted')


def normalize_pricing_batch(operation, body):
    """Percent-encode listingOffers SKU segments before they reach Amazon.

    Why: a raw '"' in a SKU (e.g. COTTON_9_BLOUSE_BLACK_36") passed the old
    validator, but Amazon's batch service rejects a raw '"' inside a nested
    URI, surfacing as a ClientError — while the encoded form (%22) was itself
    rejected by the old validator, so neither form worked. The normalizer
    decodes first (unquote, never unquote_plus, so '+' is preserved) and then
    quotes with safe='' (the codebase's own path-segment convention, as in
    contracts.prepare), making it idempotent: an already-encoded segment
    normalizes to itself, so the gateway's second prepare of the same payload
    yields the same body. The fence itself is unchanged: still exactly one
    segment, still no '/', '?', '#', backslash, control, space or bare '%'.
    Non-listingOffers operations and non-matching rows pass through untouched.
    Returns a new body dict; the caller's body is not mutated.
    """
    if operation != 'POST /batches/products/pricing/v0/listingOffers':
        return body
    if not isinstance(body, dict) or not isinstance(body.get('requests'), list):
        return body
    rows = []
    for row in body['requests']:
        if not isinstance(row, dict) or not isinstance(row.get('uri'), str):
            rows.append(row)
            continue
        match = _LISTING_OFFERS.match(row['uri'])
        if match is None:
            rows.append(row)
            continue
        segment = quote(unquote(match.group('segment')), safe='')
        new_row = dict(row)
        new_row['uri'] = '/products/pricing/v0/listings/' + segment + '/offers'
        rows.append(new_row)
    return {'requests': rows}
