"""Commerce policy coverage and semantic regression checks (no remote calls)."""
import json
from pathlib import Path

from seller_backend.family_policies_commerce import POLICIES

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    'seller_api_' + name for name in (
        'catalog_items', 'listings_items', 'listings_restrictions', 'orders',
        'product_fees', 'product_pricing', 'product_type_definitions', 'reports',
        'feeds', 'sales', 'sellers', 'aplus_content', 'customer_feedback',
        'promotions', 'replenishment', 'vehicles',
    )
}


def test_commerce_policies_cover_exact_planned_operations():
    plan = json.loads((ROOT / 'docs/mapping/IMPLEMENTATION_PLAN.json').read_text())
    expected = {(g['name'], key) for g in plan['groups'] if g['name'] in GROUPS
                for key in g['operation_keys']}
    assert set(POLICIES) == expected


def test_post_queries_are_read_only_and_submissions_are_writes():
    for (group, key), policy in POLICIES.items():
        if group in {'seller_api_product_fees', 'seller_api_product_pricing',
                     'seller_api_replenishment'}:
            assert policy['read_only'] is True
        if key == 'POST /aplus/2020-11-01/contentAsinValidations':
            assert policy['read_only'] is True
        if key in {'POST /feeds/2021-06-30/feeds', 'POST /reports/2021-06-30/reports',
                   'POST /feeds/2021-06-30/documents'}:
            assert policy['read_only'] is False


def test_readbacks_target_read_operations_and_known_identifiers():
    for (group, _), policy in POLICIES.items():
        if 'readback' not in policy:
            continue
        readback = policy['readback']
        assert POLICIES[group, readback['operation_key']]['read_only'] is True
        for expression in readback['path_bindings'].values():
            assert expression.startswith(('path.', 'body.', 'response.'))
    create = POLICIES['seller_api_reports', 'POST /reports/2021-06-30/reports']
    assert create['readback']['path_bindings'] == {'reportId': 'response.reportId'}
    aplus = POLICIES['seller_api_aplus_content', 'POST /aplus/2020-11-01/contentDocuments']
    assert aplus['readback']['query_bindings']['includedDataSet'] == {
        'literal': ['CONTENTS', 'METADATA']}


def test_bearer_document_capabilities_are_sensitive_and_redacted():
    endpoints = [
        ('seller_api_feeds', 'POST /feeds/2021-06-30/documents'),
        ('seller_api_feeds', 'GET /feeds/2021-06-30/documents/{feedDocumentId}'),
        ('seller_api_reports', 'GET /reports/2021-06-30/documents/{reportDocumentId}'),
        ('seller_api_product_type_definitions',
         'GET /definitions/2020-09-01/productTypes/{productType}'),
    ]
    for endpoint in endpoints:
        assert POLICIES[endpoint]['sensitive_response'] is True
        assert POLICIES[endpoint]['response_mode'] == 'redacted'
        assert 'internal' in POLICIES[endpoint]['notes']


def test_rates_are_documented_and_slow_order_search_not_accelerated():
    for policy in POLICIES.values():
        assert policy['rate'] > 0 and policy['burst'] >= 1
        assert 'official_models/' in policy['quota_source']
        assert policy['authority'] == 'seller'
    search = POLICIES['seller_api_orders', 'GET /orders/2026-01-01/orders']
    assert search['rate'] == 0.0056
    assert search['burst'] == 20
