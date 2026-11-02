"""Policy regression tests; provider calls are never made."""
import json
from pathlib import Path

from seller_backend.family_policies_fulfillment import POLICIES


def test_fulfillment_plan_has_explicit_complete_policy_coverage():
    plan = json.loads((Path(__file__).resolve().parents[1] / 'docs/mapping/IMPLEMENTATION_PLAN.json').read_text())
    groups = {group for group, _ in POLICIES}
    expected = {(g['name'], key) for g in plan['groups'] if g['name'] in groups for key in g['operation_keys']}
    assert set(POLICIES) == expected
    assert len(groups) == 11
    assert len(POLICIES) == 127
    for policy in POLICIES.values():
        assert isinstance(policy['read_only'], bool)
        assert policy['authority'] == 'seller'
        assert policy['response_mode'] == 'redacted'
        assert policy['sensitive_response'] is True
        assert policy['rate'] > 0 and policy['burst'] >= 1
        assert policy['quota_source']


def test_shipping_put_lookups_do_not_enqueue_mutations():
    for path in ('carrierAccounts', 'collectionForms/history', 'unmanifestedShipments'):
        assert POLICIES[('seller_api_shipping', 'PUT /shipping/v2/' + path)]['read_only']
    assert not POLICIES[('seller_api_shipping', 'PUT /shipping/v2/carrierAccounts/{carrierId}')]['read_only']


def test_generated_options_are_mutations_but_previews_are_reads():
    assert not POLICIES[('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingOptions')]['read_only']
    assert POLICIES[('seller_api_fulfillment_outbound', 'POST /fulfillment/outbound/2026-07-04/previews')]['read_only']
    assert POLICIES[('seller_api_amazon_warehousing_and_distribution', 'POST /awd/2024-05-09/inboundEligibility')]['read_only']


def test_readbacks_reference_selected_independent_read_operations():
    for (group, key), policy in POLICIES.items():
        if 'readback' not in policy:
            continue
        readback = policy['readback']
        assert not policy['read_only']
        assert readback['operation_key'] != key
        assert POLICIES[(group, readback['operation_key'])]['read_only']
        for binding in (*readback['path_bindings'].values(), *readback['query_bindings'].values()):
            assert binding.startswith(('path.', 'body.', 'response.'))


def test_mixed_inventory_batch_requires_nested_uri_authorization():
    policy = POLICIES[('seller_api_external_fulfillment', 'POST /externalFulfillment/inventory/2024-09-11/inventories')]
    assert not policy['read_only']
    assert policy['conditional_classifier'] == 'bounded_inventory_batch'
    assert 'blocked_reason' not in policy


def test_async_inbound_receipt_is_not_a_readback():
    policy = POLICIES[('seller_api_fulfillment_inbound', 'POST /inbound/fba/2024-03-20/inboundPlans')]
    assert not policy['read_only']
    assert 'readback' not in policy
    assert 'blocked_reason' not in policy
