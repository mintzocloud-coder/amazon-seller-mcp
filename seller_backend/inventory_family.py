"""Exact nested inventory routes and provider-proven sequence preconditions."""
from copy import deepcopy
from urllib.parse import parse_qsl, urlsplit, urlencode

from .errors import Blocked, Rejected

GROUP = 'seller_api_external_fulfillment'
OPERATION = 'POST /externalFulfillment/inventory/2024-09-11/inventories'


def inventory_items(body):
    if not isinstance(body, dict) or set(body) != {'requests'}:
        raise ValueError('Inventory requests envelope required')
    rows = body['requests']
    if not isinstance(rows, list) or not 1 <= len(rows) <= 10:
        raise ValueError('One to ten inventory operations required')
    result, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'uri', 'method', 'body'}:
            raise ValueError('Exact nested inventory fields required')
        uri = row['uri']
        if not isinstance(uri, str) or len(uri) > 4096 or any(ord(c) < 32 for c in uri):
            raise ValueError('Invalid nested inventory route')
        parsed = urlsplit(uri)
        if parsed.scheme or parsed.netloc or parsed.fragment or parsed.path not in {'/inventory/fetch', '/inventory/update'}:
            raise ValueError('Nested inventory route is not permitted')
        pairs = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True, max_num_fields=2)
        query = dict(pairs)
        if len(pairs) != 2 or set(query) != {'locationId', 'skuId'} or any(not v or len(v) > 256 for v in query.values()):
            raise ValueError('Exact inventory location and SKU required')
        if any(any(ord(c) < 32 for c in v) for v in query.values()):
            raise ValueError('Invalid inventory identifier')
        update = parsed.path == '/inventory/update'
        if row['method'] not in ({'POST'} if update else {'GET', 'POST'}):
            raise ValueError('Invalid nested inventory method')
        payload = row['body']
        allowed = {'marketplaceAttributes', 'quantity', 'clientSequenceNumber'} if update else {'marketplaceAttributes'}
        if not isinstance(payload, dict) or set(payload) != allowed:
            raise ValueError('Exact inventory body fields required')
        market = payload['marketplaceAttributes']
        if (not isinstance(market, dict) or set(market) != {'marketplaceId', 'channelName'}
                or market['channelName'] not in {'FBA', 'MFN'} or not isinstance(market['marketplaceId'], str)):
            raise ValueError('Explicit seller marketplace and channel required; vendor channel is excluded')
        if update:
            if type(payload['quantity']) is not int or not 0 <= payload['quantity'] <= 1_000_000:
                raise ValueError('Bounded absolute inventory quantity required')
            if type(payload['clientSequenceNumber']) is not int or not 0 <= payload['clientSequenceNumber'] < 2**63:
                raise ValueError('Provider sequence number required')
        identity = (query['locationId'], query['skuId'], market['marketplaceId'], market['channelName'])
        if identity in seen:
            raise ValueError('Duplicate inventory resource in batch')
        seen.add(identity)
        result.append({'identity': identity, 'update': update, 'row': row, 'query': query})
    return result


async def verify_inventory_sequences(families, subject, request):
    items = inventory_items(request['body'])
    updates = [item for item in items if item['update']]
    if not updates:
        return
    fetches = [{'method': 'POST', 'uri': '/inventory/fetch?' + urlencode(item['query']),
                'body': {'marketplaceAttributes': deepcopy(item['row']['body']['marketplaceAttributes'])}}
               for item in updates]
    probe = {'group': GROUP, 'operation': OPERATION, 'region': request['region'],
             'body': {'requests': fetches}}
    result = await families.execute(subject, probe)
    responses = result.get('responses') if isinstance(result, dict) else None
    if not isinstance(responses, list) or len(responses) != len(updates):
        raise Rejected('inventory_preflight_incomplete')
    by_identity = {}
    for response in responses:
        if not isinstance(response, dict) or response.get('status', {}).get('statusCode') != 200:
            raise Rejected('inventory_resource_not_authorized_or_available')
        value = response.get('body', {})
        market = value.get('marketplaceAttributes', {})
        identity = (value.get('locationId'), value.get('skuId'), market.get('marketplaceId'), market.get('channelName'))
        if identity in by_identity or value.get('actionableErrors'):
            raise Rejected('inventory_preflight_ambiguous')
        by_identity[identity] = value
    for item in updates:
        value = by_identity.get(item['identity'])
        if value is None or type(value.get('clientSequenceNumber')) is not int:
            raise Rejected('inventory_sequence_unavailable')
        if value['clientSequenceNumber'] != item['row']['body']['clientSequenceNumber']:
            raise Blocked('inventory_changed_since_requested')
