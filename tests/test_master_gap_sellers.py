"""Master-task gap fix 2: Sellers getMarketplaceParticipations wiring (no remote calls).

Official Sellers API v1 operation, present in the pinned sellers model file
but previously absent from the catalog/policy/plan triple. The triple must
stay in exact parity or the family dispatch refuses the operation.
"""

from seller_backend import contract_catalog
from seller_backend.family_policies_commerce import POLICIES
from seller_backend.family_policies_fulfillment import POLICIES as FULFILLMENT_POLICIES

KEY = 'GET /sellers/v1/marketplaceParticipations'
GROUP = 'seller_api_sellers'


def test_marketplace_participations_catalog_entry():
    entry = contract_catalog.get(GROUP, KEY)
    assert entry['operation'] == 'getMarketplaceParticipations'
    assert entry['method'] == 'GET'
    assert entry['path'] == '/sellers/v1/marketplaceParticipations'
    # Builds against the pinned sellers model document; raises on any
    # document/catalog mismatch.
    contract = contract_catalog.contract(entry)
    assert contract is not None


def test_marketplace_participations_policy_matches_official_usage_plan():
    policy = POLICIES[GROUP, KEY]
    assert policy['read_only'] is True
    assert policy['rate'] == 0.016
    assert policy['burst'] == 15
    assert 'sellers-api-model/sellers.json#getMarketplaceParticipations' in policy['quota_source']
    assert policy['authority'] == 'seller'


CATALOG_KEY = 'GET /catalog/2022-04-01/items/{asin}'
CATALOG_GROUP = 'seller_api_catalog_items'


def test_get_catalog_item_catalog_entry():
    entry = contract_catalog.get(CATALOG_GROUP, CATALOG_KEY)
    assert entry['operation'] == 'getCatalogItem'
    assert entry['method'] == 'GET'
    assert entry['path'] == '/catalog/2022-04-01/items/{asin}'
    # Builds against the pinned 2022-04-01 catalog model document.
    assert contract_catalog.contract(entry) is not None


def test_get_catalog_item_policy_matches_official_usage_plan():
    policy = POLICIES[CATALOG_GROUP, CATALOG_KEY]
    assert policy['read_only'] is True
    assert policy['rate'] == 2.0
    assert policy['burst'] == 2
    assert 'catalog-items-api-model/catalogItems_2022-04-01.json#getCatalogItem' in policy['quota_source']
    assert policy['authority'] == 'seller'


PRICING_KEY = 'GET /products/pricing/v0/items/{Asin}/offers'
PRICING_GROUP = 'seller_api_product_pricing'


def test_get_item_offers_catalog_entry():
    entry = contract_catalog.get(PRICING_GROUP, PRICING_KEY)
    assert entry['operation'] == 'getItemOffers'
    assert entry['method'] == 'GET'
    assert entry['path'] == '/products/pricing/v0/items/{Asin}/offers'
    # Builds against the pinned v0 pricing model document.
    assert contract_catalog.contract(entry) is not None


def test_get_item_offers_policy_matches_official_usage_plan():
    policy = POLICIES[PRICING_GROUP, PRICING_KEY]
    assert policy['read_only'] is True
    assert policy['rate'] == 0.5
    assert policy['burst'] == 1
    assert 'product-pricing-api-model/productPricingV0.json#getItemOffers' in policy['quota_source']
    assert policy['authority'] == 'seller'


INVENTORY_KEY = 'GET /fba/inventory/v1/summaries'
INVENTORY_GROUP = 'seller_api_fba_inventory'


def test_get_inventory_summaries_catalog_entry():
    entry = contract_catalog.get(INVENTORY_GROUP, INVENTORY_KEY)
    assert entry['operation'] == 'getInventorySummaries'
    assert entry['method'] == 'GET'
    assert entry['path'] == '/fba/inventory/v1/summaries'
    # Builds against the newly pinned fbaInventory model document.
    assert contract_catalog.contract(entry) is not None


def test_get_inventory_summaries_policy_matches_official_usage_plan():
    policy = FULFILLMENT_POLICIES[INVENTORY_GROUP, INVENTORY_KEY]
    assert policy['read_only'] is True
    assert policy['rate'] == 2.0
    assert policy['burst'] == 2
    assert 'fba-inventory-api-model/fbaInventory.json#getInventorySummaries' in policy['quota_source']
    assert policy['authority'] == 'seller'
    # Fulfillment policies are all sensitive + redacted by test contract.
    assert policy['sensitive_response'] is True
    assert policy['response_mode'] == 'redacted'


INBOUND_GROUP = 'seller_api_fulfillment_inbound'
INBOUND_READS = [
    ('GET /inbound/fba/2024-03-20/inboundPlans', 'listInboundPlans', 2.0, 6),
    ('GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}', 'getInboundPlan', 2.0, 6),
    ('GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/items', 'listInboundPlanItems', 2.0, 6),
    ('GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}', 'getShipment', 2.0, 6),
    ('GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/items', 'listShipmentItems', 2.0, 30),
    ('GET /inbound/fba/2024-03-20/operations/{operationId}', 'getInboundOperationStatus', 2.0, 6),
]


def test_fulfillment_inbound_read_completeness():
    # Every read op in the pinned 2024-03-20 model must be dispatchable:
    # catalog entry builds, policy matches the official usage plan.
    for key, operation, rate, burst in INBOUND_READS:
        entry = contract_catalog.get(INBOUND_GROUP, key)
        assert entry['operation'] == operation
        assert entry['method'] == 'GET'
        assert contract_catalog.contract(entry) is not None
        policy = FULFILLMENT_POLICIES[INBOUND_GROUP, key]
        assert policy['read_only'] is True
        assert policy['rate'] == rate
        assert policy['burst'] == burst
        assert f'fulfillmentInbound_2024-03-20.json#{operation}' in policy['quota_source']
        assert policy['authority'] == 'seller'
        assert policy['sensitive_response'] is True
        assert policy['response_mode'] == 'redacted'


OUTBOUND_GROUP = 'seller_api_fulfillment_outbound'
OUTBOUND_READS = [
    ('GET /fulfillment/outbound/2026-07-04/orders', 'listOrders', 2.0, 30),
    ('GET /fulfillment/outbound/2026-07-04/orders/{orderId}', 'getOrder', 2.0, 30),
]


def test_fulfillment_outbound_read_surface():
    # Read/list surface on the tree-pinned 2026-07-04 document (the
    # 2020-07-01 model file is an unpinned reference, not a contract
    # source; X-AMZN-API-SANDBOX entries are sandbox markers, not ops,
    # and are never wired).
    for key, operation, rate, burst in OUTBOUND_READS:
        entry = contract_catalog.get(OUTBOUND_GROUP, key)
        assert entry['operation'] == operation
        assert entry['method'] == 'GET'
        assert contract_catalog.contract(entry) is not None
        policy = FULFILLMENT_POLICIES[OUTBOUND_GROUP, key]
        assert policy['read_only'] is True
        assert policy['rate'] == rate
        assert policy['burst'] == burst
        assert f'fulfillmentOutbound_2026-07-04.json#{operation}' in policy['quota_source']
        assert policy['authority'] == 'seller'
        assert policy['sensitive_response'] is True
        assert policy['response_mode'] == 'redacted'


OUTBOUND_WRITES = [
    ('PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/status', 'updateOrderStatus', 2.0, 30),
    ('PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/packages/{packageId}', 'updatePackage', 2.0, 30),
]


def test_fulfillment_outbound_write_surface():
    # 329 group A, Wave 1: the two 2026-07-04 PUTs were wired-model-but-
    # uncatalogued. Catalog + policy + readback now exist in the dev
    # branch (same triple as the reads); no adapter method and no MCP
    # tool are added, so dispatch runs only through the family path
    # with its authorization gate, and live use still needs the Amazon
    # Fulfillment role plus per-action approval. Both PUTs answer 204
    # with no content, so the readback (getOrder) is observation only.
    from seller_backend.fulfillment_ops import operation_descriptor
    for key, operation, rate, burst in OUTBOUND_WRITES:
        entry = contract_catalog.get(OUTBOUND_GROUP, key)
        assert entry['operation'] == operation
        assert entry['method'] == 'PUT'
        assert contract_catalog.contract(entry) is not None
        policy = FULFILLMENT_POLICIES[OUTBOUND_GROUP, key]
        assert policy['read_only'] is False
        assert policy['rate'] == rate
        assert policy['burst'] == burst
        assert f'fulfillmentOutbound_2026-07-04.json#{operation}' in policy['quota_source']
        assert policy['authority'] == 'seller'
        assert policy['sensitive_response'] is True
        assert policy['response_mode'] == 'redacted'
        readback = policy['readback']
        assert readback['operation_key'] == 'GET /fulfillment/outbound/2026-07-04/orders/{orderId}'
        assert readback['path_bindings'] == {'orderId': 'path.orderId'}
        concrete = key.split(' ', 1)[1].replace('{orderId}', 'ORDER-1').replace('{packageId}', 'PKG-1')
        descriptor = operation_descriptor('PUT', concrete)
        assert descriptor is not None
        assert descriptor['operation'] == operation
        assert descriptor['read_only'] is False


def test_fulfillment_outbound_write_status_enums_enforced_before_send():
    # The pinned model states both status enums in prose only, so
    # contract validation alone accepts a bogus status (verified by
    # direct prepare probe during this fix). The family prepare gate
    # must reject it before any Amazon call; a pinned value with an
    # empty authorization dict prepares cleanly (no communication or
    # money-movement flags on these policies).
    import pytest
    from types import SimpleNamespace
    from seller_backend.errors import Rejected
    from seller_backend.families import FamilyOperations
    operations = FamilyOperations(SimpleNamespace(store=None))
    status_payload = {'group': OUTBOUND_GROUP,
                      'operation': 'PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/status',
                      'region': 'NA', 'path_parameters': {'orderId': 'ORDER-1'},
                      'body': {'status': 'BOGUS'}, 'authorization': {}}
    with pytest.raises(Rejected):
        operations.prepare(status_payload)
    status_payload['body'] = {'status': 'PROCESSING'}
    operations.prepare(status_payload)
    package_payload = {'group': OUTBOUND_GROUP,
                       'operation': 'PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/packages/{packageId}',
                       'region': 'NA', 'path_parameters': {'orderId': 'ORDER-1', 'packageId': 'PKG-1'},
                       'body': {'status': 'BOGUS'}, 'authorization': {}}
    with pytest.raises(Rejected):
        operations.prepare(package_payload)
    package_payload['body'] = {'status': 'DELIVERED', 'deliveryTime': '2025-04-21T12:34:56Z',
                               'tracking': {'carrier': {'trackingNumber': '1Z1', 'carrierCode': 'UPS'}}}
    operations.prepare(package_payload)


FEES_GROUP = 'seller_api_product_fees'
FEES_ASIN_KEY = 'POST /products/fees/v0/items/{Asin}/feesEstimate'


def test_product_fees_asin_estimate_catalog_entry():
    # 329-reconciliation fix 8: getMyFeesEstimateForASIN was present in
    # the pinned productFeesV0 model and as a seller_ops convenience
    # method, but absent from the family catalog/policy/plan triple.
    # The family op is a read-only POST (estimate query), like its SKU
    # and batch siblings, so it is read_only in the commerce policies.
    entry = contract_catalog.get(FEES_GROUP, FEES_ASIN_KEY)
    assert entry['operation'] == 'getMyFeesEstimateForASIN'
    assert entry['method'] == 'POST'
    assert entry['path'] == '/products/fees/v0/items/{Asin}/feesEstimate'
    assert contract_catalog.contract(entry) is not None


def test_product_fees_asin_estimate_policy_matches_sibling_plan():
    policy = POLICIES[FEES_GROUP, FEES_ASIN_KEY]
    assert policy['read_only'] is True
    assert policy['rate'] == 1.0
    assert policy['burst'] == 2
    assert 'product-fees-api-model/productFeesV0.json#getMyFeesEstimateForASIN' in policy['quota_source']
    assert policy['authority'] == 'seller'
    assert policy['sensitive_response'] is False
    assert policy['response_mode'] == 'redacted'
