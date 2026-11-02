"""Policy coverage and safety semantics; authored for the combined test run."""
import json
from pathlib import Path

from seller_backend.family_policies_platform import POLICIES


GROUPS = {
    'seller_api_' + name for name in (
        'application_integrations application_management data_kiosk finance_remittance '
        'finances invoices messaging notifications seller_wallet services '
        'shipment_invoicing solicitations support uploads'
    ).split()
}


def test_platform_plan_coverage_is_exact():
    plan = json.loads((Path(__file__).parents[1] / 'docs/mapping/IMPLEMENTATION_PLAN.json').read_text())
    expected = {(g['name'], k) for g in plan['groups'] if g['name'] in GROUPS for k in g['operation_keys']}
    assert set(POLICIES) == expected
    for policy in POLICIES.values():
        assert isinstance(policy['read_only'], bool)
        assert policy['rate'] > 0 and policy['burst'] >= 1
        assert policy['quota_source']
        assert policy['response_mode'] == 'redacted'
        assert policy['authority'] in {'seller', 'operator'}


def test_post_searches_are_read_only_but_side_effects_are_not():
    for group, key in [
        ('support', 'POST /support/2025-02-01/cases'),
        ('services', 'POST /service/v1/serviceResources/{resourceId}/capacity/range'),
        ('services', 'POST /service/v1/serviceResources/{resourceId}/capacity/fixed'),
    ]:
        assert POLICIES['seller_api_' + group, key]['read_only'] is True
    assert not POLICIES['seller_api_data_kiosk', 'POST /dataKiosk/2023-11-15/queries']['read_only']
    assert not POLICIES['seller_api_uploads', 'POST /uploads/2020-11-01/uploadDestinations/{resource}']['read_only']


def test_grantless_resources_require_operator_authority():
    for (group, key), policy in POLICIES.items():
        if group == 'seller_api_notifications' and ('/destinations' in key or '/{subscriptionId}' in key):
            assert policy['authority'] == 'operator'
            assert policy['grantless'] is True


def test_communications_and_money_are_explicit():
    for (group, key), policy in POLICIES.items():
        if group in {'seller_api_messaging', 'seller_api_solicitations'} and not policy['read_only']:
            assert policy['communication'] is True
        if group == 'seller_api_seller_wallet' and not policy['read_only']:
            assert policy['money_movement'] is True
    payout = POLICIES['seller_api_finances', 'POST /finances/transfers/2024-06-01/payouts']
    assert payout['money_movement'] is True
    assert 'blocked_reason' not in payout
    assert 'readback' not in payout  # Financial event group ID is not a payoutId.


def test_readback_targets_are_real_read_operations():
    for (group, key), policy in POLICIES.items():
        if 'readback' in policy:
            target = POLICIES[group, policy['readback']['operation_key']]
            assert target['read_only'] is True
    query = POLICIES['seller_api_data_kiosk', 'DELETE /dataKiosk/2023-11-15/queries/{queryId}']
    assert query['readback']['path_bindings'] == {'queryId': 'path.queryId'}


def test_only_unsupported_secret_or_signature_lifecycle_is_blocked():
    blocked = {(g, k) for (g, k), p in POLICIES.items() if p.get('blocked_reason')}
    assert len(blocked) == 4
    assert ('seller_api_application_management', 'POST /applications/2023-11-30/clientSecret') in blocked
    for g, k in blocked:
        assert g in {'seller_api_application_management', 'seller_api_seller_wallet'}


def test_grantless_scopes_are_operation_specific():
    for (group, key), policy in POLICIES.items():
        if policy.get('grantless'):
            expected = ('sellingpartnerapi::notifications' if group == 'seller_api_notifications'
                        else 'sellingpartnerapi::client_credential:rotation')
            assert policy['grantless_scope'] == expected
