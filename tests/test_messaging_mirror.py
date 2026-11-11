"""Group C (329): Messaging v1 mirror-sourced operations.

The two operations are ABSENT from the current official Messaging v1
model (messaging.json, 11 paths). They are wired from a clearly-labelled
mirror fragment reconstructed from SDKs generated from an earlier v1
spec revision. These tests pin the fragment's provenance labelling, the
contract resolution, and the policy flags. They do NOT prove the
operations exist in the current Amazon API — only a live call does,
and live use is blocked on the Buyer Communication role.
"""
import hashlib
import json
from pathlib import Path

from seller_backend import contract_catalog
from seller_backend.family_policies_platform import POLICIES

ROOT = Path(__file__).parents[1]
FRAG = ROOT / 'docs/references/official_models/messaging-api-model/messaging_mirror_v1_fragment.json'
OPS = {
    'POST /messaging/v1/orders/{amazonOrderId}/messages/amazonMotors': 'createAmazonMotors',
    'POST /messaging/v1/orders/{amazonOrderId}/messages/negativeFeedbackRemoval': 'createNegativeFeedbackRemoval',
}


def _fragment():
    return json.loads(FRAG.read_text())


def test_fragment_is_labelled_mirror_not_official():
    frag = _fragment()
    assert frag['x-mirror-sourced'] is True
    assert 'NOT an official pinned model' in frag['info']['title']
    assert 'PROVENANCE' in frag['info']['description']
    # The fragment must never be mistaken for the official model.
    assert FRAG.name != 'messaging.json'


def test_fragment_paths_methods_and_operation_ids():
    frag = _fragment()
    for key, op_id in OPS.items():
        method, path = key.split(' ', 1)
        op = frag['paths'][path][method.lower()]
        assert op['operationId'] == op_id
        params = {(p['name'], p['in']) for p in op['parameters']}
        assert ('amazonOrderId', 'path') in params
        assert ('marketplaceIds', 'query') in params


def test_fragment_body_shapes_follow_sdk_signatures():
    frag = _fragment()
    motors = frag['paths']['/messaging/v1/orders/{amazonOrderId}/messages/amazonMotors']['post']
    bodies = [p for p in motors['parameters'] if p['in'] == 'body']
    assert len(bodies) == 1
    assert bodies[0]['schema']['$ref'] == '#/definitions/CreateAmazonMotorsRequest'
    req = frag['definitions']['CreateAmazonMotorsRequest']
    assert req['properties']['attachments']['items']['$ref'] == '#/definitions/Attachment'
    att = frag['definitions']['Attachment']
    assert set(att['properties']) == {'uploadDestinationId', 'fileName'}
    # Negative feedback removal takes NO body (C# signature: order id only).
    nfr = frag['paths']['/messaging/v1/orders/{amazonOrderId}/messages/negativeFeedbackRemoval']['post']
    assert not [p for p in nfr['parameters'] if p['in'] == 'body']


def test_catalog_entries_resolve_to_fragment_contracts():
    for key, op_id in OPS.items():
        entry = contract_catalog.get('seller_api_messaging', key)
        assert entry['operation'] == op_id
        assert entry['model'].endswith('messaging_mirror_v1_fragment.json')
        contract = contract_catalog.contract(entry)
        assert contract.method == 'POST'
        assert contract.path == key.split(' ', 1)[1]


def test_fragment_compiled_document_matches_catalog():
    catalog = json.loads((ROOT / 'seller_backend/contract_data/catalog.json').read_text())
    doc_ids = {e['document_id'] for e in catalog['entries'] if e['group'] == 'seller_api_messaging'
               and 'mirror' in e['model']}
    assert len(doc_ids) == 1
    doc_id = doc_ids.pop()
    meta = catalog['documents'][doc_id]
    raw = (ROOT / 'seller_backend/contract_data' / (doc_id + '.json')).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == meta['sha256']
    assert hashlib.sha256(FRAG.read_bytes()).hexdigest() == meta['source_sha256']
    encoded = json.dumps(_fragment(), sort_keys=True, separators=(',', ':')).encode()
    assert raw == encoded


def test_mirror_policies_are_guarded_writes():
    for key in OPS:
        pol = POLICIES[('seller_api_messaging', key)]
        assert pol['read_only'] is False
        assert pol['communication'] is True
        assert pol['response_mode'] == 'redacted'
        assert pol['rate'] == 1.0 and pol['burst'] == 5
        assert 'mirror-sourced' in pol['quota_source']
        assert 'MIRROR-SOURCED' in pol['notes']


def test_plan_messaging_group_counts_mirror_ops():
    plan = json.loads((ROOT / 'docs/mapping/IMPLEMENTATION_PLAN.json').read_text())
    group = next(g for g in plan['groups'] if g['name'] == 'seller_api_messaging')
    assert group['operations'] == 13
    assert set(OPS) <= set(group['operation_keys'])
    rows = [r for r in plan['operations'] if r['target_tool'] == 'seller_api_messaging']
    assert len(rows) == 13
    assert {r['operation'] for r in rows} >= set(OPS.values())
    assert all(r['live_verified'] is False for r in rows if r['operation'] in OPS.values())
