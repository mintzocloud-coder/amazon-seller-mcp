"""Operator-only, bounded retention. No network calls or secret decryption."""
from dataclasses import asdict, dataclass
import hashlib
import json
import math
import time

from sqlalchemy import (Column, Float, MetaData, String, Table, and_, delete,
                        exists, insert, or_, select, update)

from .store import jobs, runtime, outbox, job_events, operation_state
from .ads_rules import ads_rules
from .listing_rules import listing_content_rules
from .oauth_server import oauth_flows, oauth_families, oauth_tokens

retention_metadata = MetaData()
retention_tombstones = Table('retention_tombstones', retention_metadata,
    Column('job_id', String(64), primary_key=True),
    Column('scrubbed_at', Float, nullable=False),
    Column('payload_sha256', String(64), nullable=False))
REDACTED = '{"retention":"redacted"}'
TERMINAL = ('succeeded', 'failed', 'blocked')


@dataclass(frozen=True)
class RetentionPolicy:
    job_seconds: float = 90 * 86400
    oauth_seconds: float = 86400

    def __post_init__(self):
        for value in (self.job_seconds, self.oauth_seconds):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 86400:
                raise ValueError('Retention windows must be finite and at least one day')


@dataclass
class RetentionResult:
    dry_run: bool
    jobs: int = 0
    events: int = 0
    outbox: int = 0
    operation_states: int = 0
    oauth_flows: int = 0
    oauth_tokens: int = 0
    oauth_families: int = 0

    def to_dict(self):
        return asdict(self)


def _bounded_rows(db, table, condition, limit):
    key = list(table.primary_key.columns)[0]
    return list(db.scalars(select(key).where(condition).order_by(key).limit(limit)))


def purge_batch(store, *, policy=None, dry_run=True, limit=100, now=None, company=None, operator_subject=None):
    """Scrub old terminal evidence and remove expired OAuth rows.

    Counters describe proposed changes for dry runs, committed changes otherwise.
    Each counter is bounded by ``limit``. No initialization is performed here;
    application migrations must create ``retention_metadata`` beforehand.
    ``company`` limits job maintenance and disables global OAuth maintenance.
    """
    policy = RetentionPolicy() if policy is None else policy
    if not isinstance(policy, RetentionPolicy):
        raise ValueError('Invalid retention policy')
    if type(dry_run) is not bool or type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError('Invalid retention batch options')
    now = time.time() if now is None else now
    if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
        raise ValueError('Invalid retention clock')
    if company is not None and (not isinstance(company, str) or not company or len(company) > 100):
        raise ValueError('Invalid company')
    if not dry_run and operator_subject is None:
        raise PermissionError('Operator subject required for retention purge')
    result = RetentionResult(dry_run=dry_run)
    cutoff = now - policy.job_seconds
    with store.engine.begin() as db:
        # SQLite has no row locks. Take its write reservation before selecting,
        # preventing stale read-to-write promotion and concurrent scrubbers.
        if db.dialect.name == 'sqlite':
            db.exec_driver_sql('BEGIN IMMEDIATE')
        if operator_subject is not None:
            from .admin_ops import AdminOperations, _identifier
            from .store import companies
            _identifier(operator_subject, 255, 'subject')
            actor = AdminOperations._actor(db, operator_subject)
            if company is not None:
                _identifier(company, 100, 'company')
                if db.scalar(select(companies.c.id).where(companies.c.id == company)) is None:
                    raise LookupError('Company unavailable')
        remaining = or_(~exists(select(retention_tombstones.c.job_id).where(retention_tombstones.c.job_id == jobs.c.id)),
            *[exists(select(t.c.job_id).where(t.c.job_id == jobs.c.id)) for t in (job_events, outbox, operation_state)])
        conditions = [jobs.c.status.in_(TERMINAL), jobs.c.created < cutoff,
            or_(jobs.c.lease_until.is_(None), jobs.c.lease_until < cutoff), remaining,
            ~exists(select(job_events.c.id).where(job_events.c.job_id == jobs.c.id, job_events.c.created >= cutoff))]
        if company is not None:
            conditions.append(jobs.c.company == company)
        rows = db.execute(select(jobs).where(*conditions).order_by(jobs.c.created, jobs.c.id)
            .limit(limit).with_for_update(skip_locked=True)).mappings().all()
        for row in rows:
            # Match worker lock order: job, runtime, rule. Never acquire company
            # locks, which avoids inversion with provisioning and rule updates.
            run = db.execute(select(runtime).where(runtime.c.job_id == row['id']).with_for_update()).mappings().first()
            if run is None or run['write_started'] or run['phase'] == 'reconcile':
                continue
            try:
                payload = json.loads(row['payload'])
                if not isinstance(payload, dict):
                    continue
            except (ValueError, TypeError):
                continue
            # Budget rules were introduced alongside this module. Keep their
            # complete evidence until a dedicated rule-aware retention policy
            # exists, including disabled rules and completed planner jobs.
            if row['kind'] == 'ads_budget_rule' or '_budget_rule' in payload:
                continue
            listing_ref = payload.get('_listing_rule')
            ads_ref = payload.get('_ads_rule')
            listing_id = listing_ref.get('id') if isinstance(listing_ref, dict) else None
            ads_id = ads_ref.get('id') if isinstance(ads_ref, dict) else None
            if row['kind'] == 'ads_rule':
                ads_id = payload.get('rule_id')
            listing = db.execute(select(listing_content_rules.c.id).where(
                listing_content_rules.c.company == row['company'], or_(
                    listing_content_rules.c.pending_job_id == row['id'],
                    listing_content_rules.c.pending_key == row['dedup'],
                    and_(listing_content_rules.c.id == listing_id, listing_content_rules.c.enabled.is_(True))))
                .with_for_update()).first()
            ads = db.execute(select(ads_rules.c.id).where(ads_rules.c.company == row['company'], or_(
                ads_rules.c.pending_job == row['id'],
                and_(ads_rules.c.id == ads_id, ads_rules.c.enabled.is_(True))))
                .with_for_update()).first()
            if listing or ads:
                continue
            marker = db.execute(select(retention_tombstones.c.job_id).where(retention_tombstones.c.job_id == row['id'])).first()
            if not marker:
                if not dry_run:
                    changed = db.execute(update(jobs).where(jobs.c.id == row['id'], jobs.c.status == row['status'],
                        jobs.c.payload == row['payload'], or_(jobs.c.lease_until.is_(None), jobs.c.lease_until < cutoff),
                        exists(select(runtime.c.job_id).where(runtime.c.job_id == row['id'], runtime.c.generation == run['generation'],
                            runtime.c.write_started.is_(False), runtime.c.phase == run['phase'])))
                        .values(payload=REDACTED, result=REDACTED, lease=None, lease_until=None))
                    if changed.rowcount != 1:
                        continue
                    db.execute(insert(retention_tombstones).values(job_id=row['id'], scrubbed_at=now,
                        payload_sha256=hashlib.sha256(row['payload'].encode()).hexdigest()))
                result.jobs += 1
            for table, name in ((job_events, 'events'), (outbox, 'outbox'), (operation_state, 'operation_states')):
                budget = limit - getattr(result, name)
                ids = _bounded_rows(db, table, table.c.job_id == row['id'], budget)
                if ids and not dry_run:
                    db.execute(delete(table).where(list(table.primary_key.columns)[0].in_(ids)))
                setattr(result, name, getattr(result, name) + len(ids))
        if company is None:
            expiry = now - policy.oauth_seconds
            flows = _bounded_rows(db, oauth_flows, oauth_flows.c.expires <= expiry, limit)
            result.oauth_flows = len(flows)
            if flows and not dry_run:
                db.execute(delete(oauth_flows).where(oauth_flows.c.hash.in_(flows), oauth_flows.c.expires <= expiry))
            # Provider exchange locks family before tokens. Expired access tokens
            # in a live family remain replay evidence, including revoked families.
            families = list(db.scalars(select(oauth_families.c.id).where(oauth_families.c.expires <= expiry)
                .order_by(oauth_families.c.expires, oauth_families.c.id).limit(limit).with_for_update(skip_locked=True)))
            for family in families:
                tokens = _bounded_rows(db, oauth_tokens, oauth_tokens.c.family == family, limit - result.oauth_tokens)
                result.oauth_tokens += len(tokens)
                if tokens and not dry_run:
                    db.execute(delete(oauth_tokens).where(oauth_tokens.c.hash.in_(tokens), oauth_tokens.c.family == family))
                remains = db.scalar(select(oauth_tokens.c.hash).where(oauth_tokens.c.family == family).limit(1))
                if dry_run:
                    remains = db.scalar(select(oauth_tokens.c.hash).where(oauth_tokens.c.family == family,
                        oauth_tokens.c.hash.not_in(tokens)).limit(1))
                if remains is None:
                    result.oauth_families += 1
                    if not dry_run:
                        db.execute(delete(oauth_families).where(oauth_families.c.id == family, oauth_families.c.expires <= expiry))
        if operator_subject is not None:
            action = 'operator_retention_preview' if dry_run else 'operator_retention_purge'
            store.record(db, operator_subject, company if company is not None else actor['company'],
                         action if company is not None else action + '_global')
    return result
