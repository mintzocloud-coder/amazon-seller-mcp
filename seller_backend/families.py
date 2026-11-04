"""Selected family operations: schema validation, tenant scope and bounded output.

Only the compiled catalog can choose routes. This is not a caller-controlled
HTTP proxy. Mutation entry requires the durable worker's synchronous send fence.
"""
from copy import deepcopy
import asyncio
from functools import lru_cache
import hashlib
import json
import re

from . import contract_catalog
from .contracts import ContractError, _bounded
from .errors import Blocked, Rejected, Retryable, UncertainWrite

_AUTH_HEADERS = ('Authorization', 'x-amz-access-token', 'Amazon-Advertising-API-ClientId',
                 'Amazon-Advertising-API-Scope')
_FIELDS = {'group', 'operation', 'region', 'path_parameters', 'query', 'body',
           'profile_id', 'request_headers', 'content_type', 'authorization'}
_SECRET_KEYS = {'accesstoken', 'refreshtoken', 'restrictedDataToken'.lower(), 'clientsecret',
                'secretaccesskey', 'sessiontoken', 'authorization', 'privatekey',
                'destaccountdigitalsignature', 'amountdigitalsignature', 'bankaccountnumber'}
_REDACT_KEYS = _SECRET_KEYS | {'encryptiondetails', 'initializationvector', 'key',
    'labeldata', 'documentdata', 'filecontents', 'filecontentsbase64', 'base64encodedcontent'}


def _key(value):
    return re.sub(r'[^a-z0-9]', '', value.lower())


@lru_cache(maxsize=1)
def _policies():
    from .family_policies_commerce import POLICIES as commerce
    from .family_policies_fulfillment import POLICIES as fulfillment
    from .family_policies_platform import POLICIES as platform
    from .family_policies_ads import POLICIES as ads
    merged = {}
    for source in (commerce, fulfillment, platform, ads):
        if merged.keys() & source.keys():
            raise RuntimeError('Duplicate family policy')
        merged.update(source)
    selected = {(group, op) for group in contract_catalog.groups()
                for op in contract_catalog.operations(group)}
    if set(merged) != selected:
        raise RuntimeError('Family policy coverage does not match selected catalog')
    return merged


@lru_cache(maxsize=64)
def _contract(group, operation):
    return contract_catalog.contract(contract_catalog.get(group, operation))


def redact(value, depth=0):
    """Do not expose bearer download URLs, credentials or binary documents."""
    if depth > 48:
        raise Rejected('family_response_nesting_limit')
    if isinstance(value, dict):
        return {k: ('[redacted]' if _key(k) in _REDACT_KEYS else redact(v, depth + 1))
                for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v, depth + 1) for v in value]
    if isinstance(value, str):
        if re.search(r'https?://|\bBearer\s', value, re.IGNORECASE):
            return '[redacted URL or bearer credential]'
        if len(value) > 32768:
            return '[omitted oversized field]'
    return value


def _walk(value):
    if isinstance(value, dict):
        for name, item in value.items():
            yield _key(name), item
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


class FamilyOperations:
    def __init__(self, gateway):
        self.gateway = gateway
        self.store = gateway.store

    @staticmethod
    def policy(group, operation):
        contract_catalog.get(group, operation)
        policy = deepcopy(_policies()[(group, operation)])
        if group.startswith('ads_api_') and policy.get('spend_mutation'):
            from .ads_creative_workflow import CREATIVE_PREFLIGHT_KEYS
            from .ads_negative_workflow import NEGATIVE_PREFLIGHT_KEYS
            from .ads_budget_family_workflow import BUDGET_PREFLIGHT_KEYS, BUDGET_WORKFLOW_KEYS
            from .ads_location_workflow import LOCATION_PREFLIGHT_KEYS
            from .ads_optimization_workflow import OPTIMIZATION_PREFLIGHT_KEYS
            from .ads_promotion_workflow import PROMOTION_PREFLIGHT_KEYS
            from .ads_migration_workflow import MIGRATION_SAFE_KEYS
            from .family_policies_ads import (_SPEND_REDUCING_KEYS, _ENTITY_WRITES,
                _NEGATIVE_ENABLE_WRITES, _DETACHED_BUDGET_RULE_WRITES, _INACTIVE_OPTIMIZATION_WRITES)
            method, path = operation.split(' ', 1)
            if operation in BUDGET_PREFLIGHT_KEYS:
                policy['mutation_scope'] = 'provider_paused_campaign_required'
                policy['preflight'] = 'budget_parent_pause'
            elif operation in LOCATION_PREFLIGHT_KEYS:
                policy['mutation_scope'] = 'provider_inactive_parent_required'
                policy['preflight'] = 'location_safety'
            elif operation in OPTIMIZATION_PREFLIGHT_KEYS:
                policy['mutation_scope'] = 'provider_paused_parent_required'
                policy['preflight'] = 'optimization_parent_pause'
            elif operation in PROMOTION_PREFLIGHT_KEYS:
                policy['mutation_scope'] = 'provider_paused_campaign_and_ad_group_required'
                policy['preflight'] = 'promotion_parent_pause'
            elif operation in NEGATIVE_PREFLIGHT_KEYS:
                policy['mutation_scope'] = 'provider_paused_parent_required'
                policy['preflight'] = 'negative_parent_pause'
            elif operation in CREATIVE_PREFLIGHT_KEYS:
                policy['mutation_scope'] = 'provider_paused_ad_or_ad_group_required'
                policy['preflight'] = 'creative_pause'
            elif operation in _SPEND_REDUCING_KEYS:
                policy['mutation_scope'] = 'explicit_spend_reducing_operation'
            elif (operation in _NEGATIVE_ENABLE_WRITES or operation in _DETACHED_BUDGET_RULE_WRITES
                  or operation in _INACTIVE_OPTIMIZATION_WRITES or operation == 'PUT /v2/profiles'
                  or operation in BUDGET_WORKFLOW_KEYS or operation in MIGRATION_SAFE_KEYS
                  or (path in _ENTITY_WRITES and method in {'POST', 'PUT'})):
                policy['mutation_scope'] = 'bounded_subset_only; consult validation constraints'
            else:
                policy['blocked_reason'] = 'Operation-specific effective-exposure workflow is not implemented.'
        return policy

    def describe(self, group, operation):
        entry = contract_catalog.get(group, operation)
        policy = self.policy(group, operation)
        contract = _contract(group, operation)
        return {'group': group, 'operation': operation, 'provider': entry['provider'],
                'policy': policy, 'contract': contract.describe(),
                'live_verified': False, 'automatic_pagination': False,
                'mutation_result': 'queued; receipt is not verified completion',
                'payload_fields': ['path_parameters', 'query', 'body', 'request_headers',
                                   'content_type', 'authorization'],
                'response_redaction': 'Credentials, bearer URLs and binary document fields are omitted.'}

    def prepare(self, payload):
        _bounded(payload, limit=95000)
        if not isinstance(payload, dict) or set(payload) - _FIELDS:
            raise ValueError('Unknown family request fields')
        if payload.get('region') not in {'NA', 'EU', 'FE'}:
            raise ValueError('Amazon region required')
        entry = contract_catalog.get(payload.get('group'), payload.get('operation'))
        policy = self.policy(entry['group'], entry['key'])
        if entry['group'] == 'seller_api_product_pricing':
            from .pricing_family import normalize_pricing_batch, validate_pricing_batch
            validate_pricing_batch(entry['key'], payload.get('body'))
            # Encode listingOffers SKU segments (e.g. a '"' in a SKU becomes
            # %22) before the body reaches Amazon's batch service; the raw
            # form passes validation but Amazon rejects it. Idempotent, so the
            # gateway's second prepare of the same payload yields the same body.
            if payload.get('body') is not None:
                payload['body'] = normalize_pricing_batch(entry['key'], payload.get('body'))
        if entry['group'] == 'seller_api_feeds' and entry['key'] == 'GET /feeds/2021-06-30/feeds':
            # getFeeds requires feedTypes or nextToken (pinned Feeds model
            # description: "Either feedTypes or nextToken is required"). Both
            # are flagged required:false, so contract validation passes a bare
            # call through and Amazon answers 400. Reject bare calls here,
            # before any Amazon call, naming the missing parameter. A lone
            # nextToken page must also carry no other query parameter, per
            # the same documented contract. marketplaceIds, createdSince,
            # createdUntil and processingStatuses stay optional companions
            # and are not gated here.
            raw_query = payload.get('query')
            query = raw_query if isinstance(raw_query, dict) else {}
            feed_types = query.get('feedTypes')
            if isinstance(feed_types, str):
                feed_types = [feed_types]
            feed_types_ok = (isinstance(feed_types, list) and 1 <= len(feed_types) <= 10
                             and all(isinstance(v, str) and v for v in feed_types))
            next_token = query.get('nextToken')
            next_token_ok = isinstance(next_token, str) and bool(next_token)
            if next_token_ok and len(query) > 1:
                raise Rejected('getfeeds_nexttoken_must_be_sole_query_parameter')
            if not (feed_types_ok or next_token_ok):
                raise Rejected('getfeeds_requires_feedtypes_or_nexttoken')
        if entry['group'] == 'seller_api_reports' and entry['key'] == 'GET /reports/2021-06-30/reports':
            # getReports requires reportTypes or nextToken (pinned Reports
            # model summary: "For a fresh list include reportTypes (or
            # nextToken when paging); a call with neither is rejected by
            # Amazon with 400"). All are flagged required:false, so contract
            # validation passes a bare call through and Amazon answers 400.
            # Reject bare calls here, before any Amazon call, naming the
            # missing parameter — same pattern as the getFeeds gate above.
            # Deliberately bare-only: unlike feeds, no documented
            # nextToken-exclusivity rule exists for reports, so companion
            # parameters are not gated here.
            raw_query = payload.get('query')
            query = raw_query if isinstance(raw_query, dict) else {}
            report_types = query.get('reportTypes')
            if isinstance(report_types, str):
                report_types = [report_types]
            report_types_ok = (isinstance(report_types, list) and 1 <= len(report_types) <= 10
                               and all(isinstance(v, str) and v for v in report_types))
            report_token = query.get('nextToken')
            report_token_ok = isinstance(report_token, str) and bool(report_token)
            if not (report_types_ok or report_token_ok):
                raise Rejected('getreports_requires_reporttypes_or_nexttoken')
        if entry['group'] == 'seller_api_fulfillment_outbound' and entry['key'] in (
                'PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/status',
                'PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/packages/{packageId}'):
            # 329 group A: the pinned 2026-07-04 model states both status
            # enums in prose only (OrderStatus, ShipmentPackageStatus),
            # with no JSON-schema enum for contract validation to enforce,
            # so a bogus status would sail through prepare and die as a
            # provider 400. Enforce the pinned value sets locally, before
            # any Amazon call. deliveryTime/tracking shapes stay
            # provider-validated beyond these local type checks.
            body = payload.get('body')
            if not isinstance(body, dict):
                raise Rejected('outbound_write_requires_body')
            if entry['key'].endswith('/status'):
                if body.get('status') not in {'PROCESSING', 'COMPLETE', 'COMPLETE_PARTIAL',
                                              'CANCELLED', 'UNFULFILLABLE', 'INVALID'}:
                    raise Rejected('outbound_status_invalid')
            else:
                if body.get('status') not in {'PROCESSING', 'IN_TRANSIT', 'DELAYED',
                                              'OUT_FOR_DELIVERY', 'DELIVERED', 'UNDELIVERABLE', 'EXPIRED'}:
                    raise Rejected('outbound_package_status_invalid')
                if 'deliveryTime' in body and not isinstance(body['deliveryTime'], str):
                    raise Rejected('outbound_package_delivery_time_invalid')
                if 'tracking' in body and not isinstance(body['tracking'], dict):
                    raise Rejected('outbound_package_tracking_invalid')
        if policy.get('conditional_classifier') == 'bounded_inventory_batch':
            from .inventory_family import inventory_items
            policy['read_only'] = not any(item['update'] for item in inventory_items(payload.get('body')))
        if policy.get('blocked_reason'):
            raise Blocked('family_requires_isolated_security_integration')
        for name, value in _walk({k: payload[k] for k in ('path_parameters', 'query', 'body', 'request_headers') if k in payload}):
            if name in _SECRET_KEYS:
                raise ValueError('Credentials and signing material must be backend-owned')
        contract = _contract(entry['group'], entry['key'])
        prepared = contract.prepare(path_parameters=payload.get('path_parameters'),
            query=payload.get('query'), body=payload.get('body'),
            headers=payload.get('request_headers'), content_type=payload.get('content_type'),
            injected_headers=_AUTH_HEADERS)
        if not policy['read_only']:
            authorization = payload.get('authorization', {})
            if not isinstance(authorization, dict) or set(authorization) - {'communication', 'money_movement', 'full_balance_payout'}:
                raise ValueError('Invalid action authorization fields')
            if policy.get('communication') and authorization.get('communication') != 'explicit_user_request':
                raise Blocked('communication_requires_explicit_user_request')
            if policy.get('money_movement'):
                if authorization.get('money_movement') != 'explicit_user_request':
                    raise Blocked('money_movement_requires_explicit_user_request')
                if entry['group'] == 'seller_api_finance_remittance' and authorization.get('full_balance_payout') is not True:
                    raise Blocked('full_balance_payout_requires_explicit_user_request')
            if entry['provider'] == 'ads':
                from .family_policies_ads import validate_ads_mutation
                validate_ads_mutation(entry, policy, payload.get('body'), self.gateway.ads.limits,
                                      profile_id=payload.get('profile_id'),
                                      path_parameters=payload.get('path_parameters'),
                                      content_type=payload.get('content_type'))
        return entry, policy, contract, prepared

    async def authorize(self, subject, payload, entry, policy):
        identity = self.store.identity(subject)
        if policy['authority'] == 'operator' and not identity['admin']:
            raise PermissionError('Application operator required')
        from .grantless_family import is_grantless, authorize as authorize_grantless
        if is_grantless(policy):
            return authorize_grantless(self.store, self.gateway.config, subject,
                                       payload, entry, policy)
        provider, region = entry['provider'], payload['region']
        if provider == 'ads' and not self.gateway.config.ads_enabled:
            raise Blocked('ads_approval_pending')
        connections = self.store.connections(subject)
        profile = payload.get('profile_id')
        if provider == 'ads' and policy['authority'] != 'ads_discovery':
            if not isinstance(profile, str) or profile not in self.store.allowed_ads_profiles(subject, region):
                raise PermissionError('Bound company Ads profile required')
        elif profile is not None:
            raise ValueError('Profile is not accepted for this operation')
        markets = set()
        seller_ids = set()
        request = {k: payload[k] for k in ('path_parameters', 'query', 'body') if k in payload}
        for name, value in _walk(request):
            if name in {'sellerid', 'sellingpartnerid', 'merchantid'}:
                seller_ids.add(str(value))
            if provider == 'ads' and name in {'profileid', 'profileids'}:
                items = value if isinstance(value, list) else [value]
                if any(str(v) != profile for v in items):
                    raise PermissionError('Cross-profile operation forbidden')
            if name in {'marketplaceid', 'marketplaceids', 'marketplaceidsfilter'}:
                items = value if isinstance(value, list) else [value]
                if any(not isinstance(v, str) for v in items):
                    raise ValueError('Marketplace identifiers required')
                markets.update(items)
        if len(markets) > 30:
            raise ValueError('Marketplace scope limit exceeded')
        # Seller selection is marketplace-driven (multi-seller): ensure_market
        # proves each market and records which seller participates in it.
        for market in sorted(markets):
            await self.gateway.ensure_market(subject, region, market)
        if provider == 'seller':
            mapped = {self.store.resolve_seller(subject, region, m) for m in markets}
            mapped.discard(None)
            if len(mapped) > 1:
                raise PermissionError('Cross-seller operation forbidden')
            if len(mapped) == 1:
                seller = mapped.pop()
            else:
                actives = [c['external_id'] for c in connections
                           if c['provider'] == 'seller' and c['region'] == region and c['active']]
                if len(actives) != 1:
                    raise Blocked('active_regional_connection_required')
                seller = actives[0]
            if seller_ids and seller_ids != {seller}:
                raise PermissionError('Cross-seller operation forbidden')
            connection = next((c for c in connections if c['provider'] == 'seller'
                               and c['region'] == region and c['external_id'] == seller
                               and c['active']), None)
        else:
            seller = next((c['external_id'] for c in connections if c['provider'] == 'seller'
                           and c['region'] == region and c['active']), None)
            if seller_ids and seller_ids != {seller}:
                raise PermissionError('Cross-seller operation forbidden')
            connection = next((c for c in connections if c['provider'] == provider
                               and c['region'] == region and c['active']), None)
        if connection is None:
            raise Blocked('active_regional_connection_required')
        return connection

    async def execute(self, subject, payload, before_send=None):
        entry, policy, contract, prepared = self.prepare(payload)
        await self.authorize(subject, payload, entry, policy)
        if not policy['read_only'] and before_send is None:
            raise Blocked('durable_family_job_required')
        if policy.get('preflight') == 'creative_pause':
            from .ads_creative_workflow import verify_creative_pause
            freshness_guard = await verify_creative_pause(self, subject, payload)
            original_send = before_send
            def guarded_send():
                freshness_guard()
                original_send()
            before_send = guarded_send
        elif policy.get('preflight') == 'negative_parent_pause':
            from .ads_negative_workflow import verify_negative_parent_pause
            freshness_guard = await verify_negative_parent_pause(self, subject, payload)
            original_send = before_send
            def guarded_send():
                freshness_guard()
                original_send()
            before_send = guarded_send
        elif policy.get('preflight') == 'budget_parent_pause':
            from .ads_budget_family_workflow import verify_budget_parent_pause
            freshness_guard = await verify_budget_parent_pause(self, subject, payload)
            original_send = before_send
            def guarded_send():
                freshness_guard()
                original_send()
            before_send = guarded_send
        elif policy.get('preflight') == 'location_safety':
            from .ads_location_workflow import verify_location_safety
            freshness_guard = await verify_location_safety(self, subject, payload)
            original_send = before_send
            def guarded_send():
                freshness_guard()
                original_send()
            before_send = guarded_send
        elif policy.get('preflight') == 'optimization_parent_pause':
            from .ads_optimization_workflow import verify_optimization_pause
            freshness_guard = await verify_optimization_pause(self, subject, payload)
            original_send = before_send
            def guarded_send():
                freshness_guard()
                original_send()
            before_send = guarded_send
        elif policy.get('preflight') == 'promotion_parent_pause':
            from .ads_promotion_workflow import verify_promotion_pause
            freshness_guard = await verify_promotion_pause(self, subject, payload)
            original_send = before_send
            def guarded_send():
                freshness_guard()
                original_send()
            before_send = guarded_send
        if policy.get('conditional_classifier') == 'bounded_inventory_batch' and not policy['read_only']:
            from .inventory_family import verify_inventory_sequences
            await verify_inventory_sequences(self, subject, payload)
        if policy['authority'] == 'ads_discovery':
            # Advertising credentials may span unrelated sellers. Discovery must
            # retain the existing seller/marketplace proof, never return all.
            if entry['key'] != 'GET /v2/profiles':
                raise Blocked('unsupported_profile_discovery')
            if payload.get('query'):
                raise ValueError('Use verified profile discovery without unverified filters')
            return {'profiles': await self.gateway.discover_ads_profiles(subject, payload['region'])}
        try:
            response = await self.gateway.family_request(subject, payload, entry, policy, prepared,
                                                         before_send=before_send)
        except Retryable as exc:
            # Inventory's independent read and conditional update share a quota.
            # Wait only for a locally denied reservation, before any write was sent.
            if (exc.code != 'local_quota' or exc.delay > 30 or policy['read_only']
                    or policy.get('conditional_classifier') != 'bounded_inventory_batch'):
                raise
            await asyncio.sleep(exc.delay)
            response = await self.gateway.family_request(subject, payload, entry, policy, prepared,
                                                         before_send=before_send)
        try:
            contract.validate_response(response['data'], status=response['status_code'],
                                       content_type=response.get('content_type'))
        except (ContractError, ValueError):
            if policy['read_only']:
                raise Rejected('family_response_contract_mismatch') from None
            raise UncertainWrite('family_write_response_contract_mismatch') from None
        data = redact(response['data'])
        wire = json.dumps(data, allow_nan=False, separators=(',', ':')).encode()
        if len(wire) > 256000:
            # No silent truncation and no automatic unbounded page traversal.
            if policy['read_only']:
                raise Rejected('family_response_requires_smaller_page')
            return {'receipt_omitted': True, 'sha256': hashlib.sha256(wire).hexdigest(),
                    'bytes': len(wire), 'verified': False}
        return data
