"""Seller-authorized deterministic content maintenance, with preview fencing.

No generated copy, price changes, competitive signals, translation or inference.
This module owns its metadata; the parent application owns migration and worker
wiring. PreviewApproval is an in-process worker capability, never a tool input.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import re
import secrets
import time
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Boolean, Column, Float, MetaData, String, Table, Text, UniqueConstraint, insert, select, update, or_

from .errors import Blocked, Rejected, Retryable
from .store import companies, jobs


listing_metadata = MetaData()
listing_content_rules = Table('listing_content_rules', listing_metadata,
    Column('id', String(64), primary_key=True), Column('company', String(100), nullable=False),
    Column('subject', String(255), nullable=False), Column('region', String(10), nullable=False),
    Column('marketplace_id', String(30), nullable=False), Column('sku', String(255), nullable=False),
    Column('attribute', String(40), nullable=False), Column('language_tag', String(20), nullable=False),
    Column('body', Text, nullable=False), Column('version', String(64), nullable=False),
    Column('enabled', Boolean, nullable=False), Column('next_at', Float, nullable=False),
    # Durable dispatch reservation closes the crash gap around Store.enqueue.
    Column('pending_key', String(255)), Column('pending_payload', Text), Column('pending_job_id', String(64)),
    UniqueConstraint('company', 'marketplace_id', 'sku', 'attribute', 'language_tag'))

CONTENT_LIMITS = {'item_name': 200, 'bullet_point': 500, 'product_description': 2000}
ACTIVE_JOBS = frozenset({'queued', 'running', 'submitted', 'needs_reconciliation'})


class ListingRule(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    region: Literal['NA', 'EU', 'FE']
    marketplace_id: str = Field(min_length=1, max_length=30, pattern=r'^[A-Z0-9]+$')
    sku: str = Field(min_length=1, max_length=255)
    product_type: str = Field(pattern=r'^[A-Z0-9_]{1,100}$')
    attribute: Literal['item_name', 'bullet_point', 'product_description']
    language_tag: str = Field(pattern=r'^[a-z]{2,3}[_-][A-Z]{2}$', max_length=20)
    transform: Literal['normalize_whitespace', 'approved_replacement']
    approved_values: list[str] | None = Field(default=None, min_length=1, max_length=10)
    enabled: bool = Field(default=True, strict=True)
    interval_seconds: int = Field(default=3600, ge=300, le=86400, strict=True)

    @model_validator(mode='after')
    def check(self):
        if any(ord(c) < 32 for c in self.sku):
            raise ValueError('SKU contains control characters')
        if self.transform == 'normalize_whitespace':
            if self.approved_values is not None:
                raise ValueError('Whitespace rules cannot include replacement values')
        else:
            if not self.approved_values:
                raise ValueError('Exact seller-approved replacement values required')
            if self.attribute != 'bullet_point' and len(self.approved_values) != 1:
                raise ValueError('This attribute requires one replacement value')
            for value in self.approved_values:
                if (not value.strip() or len(value) > CONTENT_LIMITS[self.attribute]
                        or any(ord(c) < 32 and c not in '\t\r\n\f\v' for c in value)):
                    raise ValueError('Replacement violates local content bounds')
        return self


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _fingerprint(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def plan_listing(rule: ListingRule, attributes: dict) -> dict:
    """Pure plan preserving all unselected objects. No mutation or truncation."""
    if not rule.enabled:
        return {'code': 'rule_disabled'}
    if not isinstance(attributes, dict):
        return {'code': 'listing_attributes_missing'}
    values = attributes.get(rule.attribute)
    if not isinstance(values, list) or not values or len(values) > 100:
        return {'code': 'content_attribute_missing_or_oversized'}
    selected = []
    for index, value in enumerate(values):
        if not isinstance(value, dict) or not isinstance(value.get('marketplace_id'), str) or not isinstance(value.get('language_tag'), str):
            return {'code': 'ambiguous_content_selectors'}
        if value['marketplace_id'] == rule.marketplace_id and value['language_tag'] == rule.language_tag:
            if not isinstance(value.get('value'), str):
                return {'code': 'content_value_not_text'}
            selected.append(index)
    maximum = 10 if rule.attribute == 'bullet_point' else 1
    if not selected or len(selected) > maximum:
        return {'code': 'ambiguous_content_cardinality'}
    if rule.approved_values is not None and len(rule.approved_values) != len(selected):
        return {'code': 'replacement_count_mismatch'}
    changed = copy.deepcopy(values)
    for position, index in enumerate(selected):
        text = values[index]['value']
        if rule.transform == 'normalize_whitespace':
            replacement = re.sub(r'[ \t\r\n\f\v]+', ' ', text).strip(' ')
        else:
            replacement = rule.approved_values[position]
        if (not replacement.strip() or len(replacement) > CONTENT_LIMITS[rule.attribute]
                or any(ord(c) < 32 and c not in '\t\r\n\f\v' for c in replacement)):
            return {'code': 'content_outside_local_bounds'}
        changed[index]['value'] = replacement
    if changed == values:
        return {'code': 'already_matches'}
    patches = [{'op': 'replace', 'path': '/attributes/' + rule.attribute, 'value': changed}]
    try:
        if len(_json(patches).encode()) > 25000:
            return {'code': 'content_payload_too_large'}
    except (TypeError, ValueError, RecursionError):
        return {'code': 'invalid_content_json'}
    return {'code': 'planned', 'patches': patches}


@dataclass(frozen=True)
class PreviewApproval:
    company: str
    policy_version: str
    rule_id: str
    version: str
    request_digest: str
    expires_at: float
    seal: str = field(repr=False)


class ListingRules:
    def __init__(self, store):
        self.store = store
        self._preview_key = secrets.token_bytes(32)

    def _company(self, subject):
        return self.store.identity(subject)['company']

    def _connection(self, subject, region):
        active = [c for c in self.store.connections(subject)
                  if c['provider'] == 'seller' and c['region'] == region and c['active']]
        if len(active) != 1:
            raise Blocked('listing_rule_active_seller_connection_required')

    def save(self, subject: str, rule: ListingRule) -> dict:
        rule = ListingRule.model_validate(rule.model_dump() if isinstance(rule, ListingRule) else rule)
        company = self._company(subject)
        self._connection(subject, rule.region)
        with self.store.engine.begin() as db:
            db.execute(select(companies.c.id).where(companies.c.id == company).with_for_update()).one()
            old = db.execute(select(listing_content_rules).where(
                listing_content_rules.c.company == company, listing_content_rules.c.marketplace_id == rule.marketplace_id,
                listing_content_rules.c.sku == rule.sku, listing_content_rules.c.attribute == rule.attribute,
                listing_content_rules.c.language_tag == rule.language_tag).with_for_update()).mappings().first()
            ident = old['id'] if old else secrets.token_hex(16)
            version = secrets.token_hex(16)
            values = dict(subject=subject, region=rule.region, marketplace_id=rule.marketplace_id, sku=rule.sku,
                          attribute=rule.attribute, language_tag=rule.language_tag, body=rule.model_dump_json(),
                          version=version, enabled=rule.enabled, next_at=0)
            if old:
                db.execute(update(listing_content_rules).where(listing_content_rules.c.id == ident).values(**values))
            else:
                db.execute(insert(listing_content_rules).values(id=ident, company=company, **values))
            # Store.guard(mark_write=True) checks this version while holding the
            # same company lock. Fence edits occurring after the per-rule guard
            # and before the worker's final durable write-intent check.
            db.execute(update(companies).where(companies.c.id == company)
                       .values(policy_version=secrets.token_hex(16)))
            self.store.record(db, subject, company, 'listing_rule.saved')
        return {'id': ident, 'version': version, 'enabled': rule.enabled}

    def list(self, subject: str) -> list[dict]:
        company = self._company(subject)
        with self.store.engine.connect() as db:
            rows = db.execute(select(listing_content_rules).where(listing_content_rules.c.company == company)
                              .order_by(listing_content_rules.c.id).limit(1000)).mappings().all()
        # Dispatch payload stays internal; it can contain a full listing snapshot.
        return [{'id': r['id'], 'version': r['version'], 'enabled': r['enabled'], 'next_at': r['next_at'],
                 'rule': json.loads(r['body'])} for r in rows]

    def get(self, subject: str, rule_id: str):
        company = self._company(subject)
        with self.store.engine.connect() as db:
            row = db.execute(select(listing_content_rules).where(listing_content_rules.c.company == company,
                             listing_content_rules.c.id == rule_id)).mappings().first()
        if not row:
            raise LookupError('Listing rule unavailable')
        return dict(row), ListingRule.model_validate_json(row['body'])

    def set_enabled(self, subject: str, rule_id: str, enabled: bool) -> dict:
        if type(enabled) is not bool:
            raise ValueError('Boolean enabled value required')
        company = self._company(subject)
        with self.store.engine.begin() as db:
            db.execute(select(companies.c.id).where(companies.c.id == company).with_for_update()).one()
            saved = db.execute(select(listing_content_rules).where(listing_content_rules.c.id == rule_id,
                listing_content_rules.c.company == company).with_for_update()).mappings().first()
            if not saved:
                raise LookupError('Listing rule unavailable')
            rule = ListingRule.model_validate_json(saved['body']).model_copy(update={'enabled': enabled})
            version = secrets.token_hex(16)
            db.execute(update(listing_content_rules).where(listing_content_rules.c.id == rule_id)
                       .values(enabled=enabled, version=version, body=rule.model_dump_json(), next_at=0))
            db.execute(update(companies).where(companies.c.id == company)
                       .values(policy_version=secrets.token_hex(16)))
            self.store.record(db, subject, company, 'listing_rule.enabled' if enabled else 'listing_rule.stopped')
        return {'id': rule_id, 'version': version, 'enabled': enabled}

    def _state(self, subject, payload, attributes=None):
        guard = payload.get('_listing_rule')
        if not isinstance(guard, dict) or set(guard) != {'id', 'version'}:
            raise Blocked('listing_rule_guard_required')
        try:
            saved, rule = self.get(subject, guard['id'])
        except (LookupError, PermissionError, ValueError):
            raise Blocked('listing_rule_unavailable') from None
        if not saved['enabled'] or not rule.enabled or saved['version'] != guard['version']:
            raise Blocked('listing_rule_changed_or_stopped')
        self._connection(subject, rule.region)
        with self.store.engine.connect() as db:
            policy = db.execute(select(companies).where(companies.c.id == saved['company'])).mappings().one()
        if not policy['enabled']:
            raise Blocked('listing_automation_paused')
        for key, expected in {'region': rule.region, 'marketplace_id': rule.marketplace_id,
                              'sku': rule.sku, 'product_type': rule.product_type}.items():
            if payload.get(key) != expected:
                raise Blocked('listing_rule_scope_mismatch')
        if attributes is not None:
            if _fingerprint(attributes) != payload.get('expected'):
                raise Blocked('listing_changed_since_rule_planned')
            plan = plan_listing(rule, attributes)
            if plan.get('code') != 'planned' or plan['patches'] != payload.get('patches'):
                raise Blocked('listing_patch_not_authorized_by_rule')
        return saved, rule, dict(policy)

    def _seal(self, approval: PreviewApproval) -> str:
        body = [approval.company, approval.policy_version, approval.rule_id, approval.version,
                approval.request_digest, approval.expires_at]
        return hmac.new(self._preview_key, _json(body).encode(), hashlib.sha256).hexdigest()

    def preview_approval(self, subject: str, payload: dict, response: dict) -> PreviewApproval:
        """Parent calls ONLY with its direct Amazon VALIDATION_PREVIEW response."""
        saved, rule, policy = self._state(subject, payload)
        issues = response.get('issues') if isinstance(response, dict) else None
        if (not isinstance(response, dict) or response.get('status') != 'VALID' or not isinstance(issues, list)
                or any(not isinstance(i, dict) or i.get('severity') not in {'INFO', 'WARNING'} for i in issues)):
            raise Blocked('listing_rule_preview_not_valid')
        proof = PreviewApproval(saved['company'], policy['policy_version'], saved['id'], saved['version'],
                                _fingerprint(payload), time.monotonic() + 120, '')
        return PreviewApproval(proof.company, proof.policy_version, proof.rule_id, proof.version,
                               proof.request_digest, proof.expires_at, self._seal(proof))

    def guard_patch(self, subject: str, payload: dict, attributes: dict, approval: PreviewApproval | None = None) -> None:
        """Run immediately before real send, alongside Store.guard(mark_write=True)."""
        saved, rule, policy = self._state(subject, payload, attributes)
        if (not isinstance(approval, PreviewApproval) or approval.expires_at <= time.monotonic()
                or approval.company != saved['company'] or approval.policy_version != policy['policy_version']
                or approval.rule_id != saved['id'] or approval.version != saved['version']
                or approval.request_digest != _fingerprint(payload)
                or not hmac.compare_digest(approval.seal, self._seal(approval))):
            raise Blocked('fresh_worker_owned_listing_preview_required')

    def _update(self, rule_id, version, **values):
        with self.store.engine.begin() as db:
            return db.execute(update(listing_content_rules).where(listing_content_rules.c.id == rule_id,
                              listing_content_rules.c.version == version).values(**values)).rowcount

    def _dispatch(self, row):
        """Replay only local enqueue with its frozen durable dedup key, never Amazon."""
        payload = json.loads(row['pending_payload'])
        job_id = self.store.enqueue(row['subject'], 'listing_patch', payload, row['pending_key'], autonomous=True)
        with self.store.engine.begin() as db:
            db.execute(update(listing_content_rules).where(listing_content_rules.c.id == row['id'],
                listing_content_rules.c.pending_key == row['pending_key']).values(pending_job_id=job_id, pending_payload=None))
        return job_id

    async def schedule(self, gateway, limit: int = 25) -> list[str]:
        """Read fresh attributes and reserve bounded local child jobs; never write Amazon."""
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError('Scheduler limit must be 1 to 100')
        now = time.time()
        with self.store.engine.connect() as db:
            rows = db.execute(select(listing_content_rules).join(companies, companies.c.id == listing_content_rules.c.company)
                .where(listing_content_rules.c.enabled == True, companies.c.enabled == True,
                    or_(listing_content_rules.c.next_at <= now,
                        (listing_content_rules.c.pending_payload.is_not(None) & listing_content_rules.c.pending_job_id.is_(None))))
                .order_by(listing_content_rules.c.next_at, listing_content_rules.c.id).limit(limit)).mappings().all()
        result = []
        for original in rows:
            row = dict(original)
            try:
                if self._company(row['subject']) != row['company']:
                    continue
                rule = ListingRule.model_validate_json(row['body'])
                self._connection(row['subject'], rule.region)
                if row['pending_key']:
                    with self.store.engine.connect() as db:
                        pending = db.execute(select(jobs.c.id, jobs.c.status).where(jobs.c.company == row['company'],
                            jobs.c.dedup == row['pending_key'])).mappings().first()
                    if pending and pending['status'] in ACTIVE_JOBS:
                        if row['pending_payload'] and not row['pending_job_id']:
                            # Enqueue committed before dispatch linkage did. Link
                            # the existing job; do not create another child.
                            with self.store.engine.begin() as db:
                                db.execute(update(listing_content_rules).where(listing_content_rules.c.id == row['id'],
                                    listing_content_rules.c.pending_key == row['pending_key']).values(
                                    pending_job_id=pending['id'], pending_payload=None,
                                    next_at=now + rule.interval_seconds))
                            result.append(pending['id'])
                        else:
                            self._update(row['id'], row['version'], next_at=now + rule.interval_seconds)
                        continue
                    if pending is None and row['pending_payload']:
                        result.append(self._dispatch(row))
                        continue
                    if pending is None and row['pending_job_id']:
                        # A deleted/corrupt prior job cannot authorize another mutation.
                        continue
                    with self.store.engine.begin() as db:
                        cleared = db.execute(update(listing_content_rules).where(listing_content_rules.c.id == row['id'],
                            listing_content_rules.c.version == row['version'], listing_content_rules.c.pending_key == row['pending_key'])
                            .values(pending_key=None, pending_payload=None, pending_job_id=None)).rowcount
                    if not cleared:
                        continue
                target = {'region': rule.region, 'marketplace_id': rule.marketplace_id,
                          'sku': rule.sku, 'product_type': rule.product_type}
                live = await gateway.get_listing(row['subject'], target)
                attrs = live.get('attributes') if isinstance(live, dict) else None
                plan = plan_listing(rule, attrs)
                if plan.get('code') != 'planned':
                    self._update(row['id'], row['version'], next_at=now + rule.interval_seconds)
                    continue
                payload = {**target, 'patches': plan['patches'], 'expected': _fingerprint(attrs),
                           '_listing_rule': {'id': row['id'], 'version': row['version']}}
                from .gateway import validate_patch
                # Other-market values are preserved by the pure planner, but the
                # current worker forbids sending them. Never silently drop them.
                validate_patch(payload)
                encoded = _json(payload)
                if len(encoded) > 100000:
                    continue
                key = 'listing-rule:' + row['id'] + ':' + row['version'] + ':' + secrets.token_hex(8)
                with self.store.engine.begin() as db:
                    policy = db.execute(select(companies.c.enabled).where(companies.c.id == row['company'])).scalar_one()
                    if not policy:
                        continue
                    changed = db.execute(update(listing_content_rules).where(listing_content_rules.c.id == row['id'],
                        listing_content_rules.c.version == row['version'], listing_content_rules.c.enabled == True,
                        listing_content_rules.c.pending_key.is_(None), listing_content_rules.c.next_at <= now)
                        .values(pending_key=key, pending_payload=encoded, pending_job_id=None,
                                next_at=now + rule.interval_seconds)).rowcount
                if changed:
                    row.update(pending_key=key, pending_payload=encoded)
                    result.append(self._dispatch(row))
            except (Blocked, Rejected, Retryable, ValueError, PermissionError, LookupError):
                # No Amazon mutation took place; an existing reservation survives
                # for safe local enqueue recovery. Errors do not invent copy.
                continue
        return result
