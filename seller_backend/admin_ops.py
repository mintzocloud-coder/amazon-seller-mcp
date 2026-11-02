"""Trusted-operator controls with explicit target scope and sanitized output.

The existing identities.admin role is a globally provisioned operator role.
No method accepts a caller-selected actor, credential, or arbitrary SQL/filter.
"""
import math
import secrets
import time
from contextlib import contextmanager
from sqlalchemy import select, update, insert, func, and_, or_
from .store import identities, companies, connections, jobs, runtime, outbox, price_rules, costs, audit

_JOB_STATUSES = ('queued', 'running', 'submitted', 'succeeded', 'failed', 'blocked', 'needs_reconciliation')
_ATTENTION = ('failed', 'blocked', 'needs_reconciliation')
_KINDS = {'listing_patch', 'create_report', 'price_rule', 'bulk_feed', 'ads_update', 'ads_create', 'ads_report', 'ads_rule'}
_OUTBOX = ('pending', 'sending', 'retry', 'sent')
_RETRY_REASON = 'durable_no_send_proof_unavailable'


def _identifier(value, maximum, name):
    if not isinstance(value, str) or not 1 <= len(value) <= maximum or value.strip() != value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError('Invalid ' + name)
    return value


def _number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0:
        return value
    return None


class AdminOperations:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def _actor(db, subject):
        actor = db.execute(select(identities.c.subject, identities.c.company, identities.c.admin)
                           .where(identities.c.subject == subject).with_for_update()).mappings().first()
        if actor is None or not actor['admin']:
            raise PermissionError('Admin role required')
        return actor

    @contextmanager
    def _authorized(self, subject, company, *, lock_target=False):
        _identifier(subject, 255, 'subject')
        _identifier(company, 100, 'company')
        with self.store.engine.begin() as db:
            # Read authorization from the same transaction used for the action;
            # PostgreSQL row locking prevents a concurrent role revocation race.
            actor = self._actor(db, subject)
            query = select(companies.c.id, companies.c.enabled).where(companies.c.id == company)
            if lock_target:
                query = query.with_for_update()
            target = db.execute(query).mappings().first()
            if target is None:
                raise LookupError('Company unavailable')
            yield db, actor, target

    def list_companies(self, subject, *, limit=50, before=None):
        """Admin-only company IDs/states, descending lexical ID pagination."""
        _identifier(subject, 255, 'subject')
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError('Company limit must be between 1 and 100')
        if before is not None:
            _identifier(before, 100, 'company cursor')
        with self.store.engine.begin() as db:
            self._actor(db, subject)
            query = select(companies.c.id, companies.c.enabled)
            if before is not None:
                query = query.where(companies.c.id < before)
            rows = db.execute(query.order_by(companies.c.id.desc()).limit(limit + 1)).all()
            output = [{'id': row.id, 'enabled': bool(row.enabled)} for row in rows[:limit]]
            return {'companies': output, 'next_before': output[-1]['id'] if len(rows) > limit else None}

    @staticmethod
    def _rule_counts(db, table, company):
        return {'total': int(db.scalar(select(func.count()).select_from(table).where(table.c.company == company)) or 0),
                'enabled': int(db.scalar(select(func.count()).select_from(table).where(
                    table.c.company == company, table.c.enabled == True)) or 0)}

    @staticmethod
    def _counts(db, column, from_clause, condition, known):
        counts = {value: 0 for value in known}
        counts['other'] = 0
        # Only known labels leave storage. Arbitrary result/kind/status strings
        # are not copied into the operator surface.
        for value, count in db.execute(select(column, func.count()).select_from(from_clause)
                                       .where(condition, column.in_(known)).group_by(column)):
            counts[value] = int(count)
        counts['other'] = int(db.scalar(select(func.count()).select_from(from_clause)
                                      .where(condition, ~column.in_(known))) or 0)
        return counts

    def summary(self, subject, company):
        """Admin-only sanitized runtime counts for one explicit target company."""
        from .ads_rules import ads_rules
        from .listing_rules import listing_content_rules
        with self._authorized(subject, company) as (db, actor, target):
            job_counts = self._counts(db, jobs.c.status, jobs, jobs.c.company == company, _JOB_STATUSES)
            task_counts = self._counts(db, outbox.c.status, outbox.join(jobs, outbox.c.job_id == jobs.c.id),
                                      jobs.c.company == company, _OUTBOX)
            links = []
            rows = db.execute(select(connections.c.provider, connections.c.region, connections.c.active, func.count())
                              .where(connections.c.company == company,
                                     connections.c.provider.in_(['seller', 'ads']), connections.c.region.in_(['NA', 'EU', 'FE']))
                              .group_by(connections.c.provider, connections.c.region, connections.c.active)
                              .order_by(connections.c.provider, connections.c.region, connections.c.active)).all()
            for provider, region, active, count in rows:
                links.append({'provider': provider, 'region': region, 'active': bool(active), 'count': int(count)})
            rule_count = int(db.scalar(select(func.count()).select_from(price_rules).where(price_rules.c.company == company)) or 0)
            enabled_rules = int(db.scalar(select(func.count()).select_from(price_rules)
                                         .where(price_rules.c.company == company, price_rules.c.enabled == True)) or 0)
            cost_count = int(db.scalar(select(func.count()).select_from(costs).where(costs.c.company == company)) or 0)
            missing_runtime = int(db.scalar(select(func.count()).select_from(jobs.outerjoin(runtime, jobs.c.id == runtime.c.job_id))
                                           .where(jobs.c.company == company, runtime.c.job_id.is_(None))) or 0)
            return {'company': company, 'automation_enabled': bool(target['enabled']), 'job_counts': job_counts,
                    'attention_job_count': sum(job_counts[x] for x in _ATTENTION), 'jobs_without_runtime': missing_runtime,
                    'outbox_counts': task_counts, 'connections': links,
                    'price_rule_counts': {'total': rule_count, 'enabled': enabled_rules}, 'cost_row_count': cost_count,
                    'ads_rule_counts': self._rule_counts(db, ads_rules, company),
                    'listing_content_rule_counts': self._rule_counts(db, listing_content_rules, company),
                    'retry_available': False, 'retry_unavailable_reason': _RETRY_REASON}

    def pause_company_automation(self, subject, company):
        """Pause one company atomically with linked actor/target audit records."""
        with self._authorized(subject, company, lock_target=True) as (db, actor, target):
            changed = bool(target['enabled'])
            operation_id = secrets.token_hex(16)
            if changed:
                db.execute(update(companies).where(companies.c.id == company)
                           .values(enabled=False, policy_version=secrets.token_hex(16)))
            now = time.time()
            # The legacy audit schema has no actor_company column. Two rows
            # share an operation prefix so both immutable contexts are retained.
            db.execute(insert(audit), [
                {'id': operation_id + ':actor', 'company': actor['company'], 'subject': actor['subject'],
                 'action': 'admin.pause.actor', 'created': now},
                {'id': operation_id + ':target', 'company': company, 'subject': actor['subject'],
                 'action': 'admin.automation.paused' if changed else 'admin.automation.pause_noop', 'created': now},
            ])
            return {'company': company, 'automation_enabled': False, 'changed': changed, 'operation_id': operation_id}

    def list_attention_jobs(self, subject, company, *, limit=50, before=None):
        """Bounded failed/blocked/uncertain jobs; before is a target job-ID cursor."""
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError('Job limit must be between 1 and 100')
        if before is not None:
            _identifier(before, 64, 'job cursor')
        with self._authorized(subject, company) as (db, actor, target):
            condition = and_(jobs.c.company == company, jobs.c.status.in_(_ATTENTION))
            if before is not None:
                cursor = db.execute(select(jobs.c.created, jobs.c.id).where(
                    jobs.c.company == company, jobs.c.id == before, jobs.c.status.in_(_ATTENTION))).first()
                if cursor is None:
                    raise LookupError('Job cursor unavailable')
                condition = and_(condition, or_(jobs.c.created < cursor.created,
                                               and_(jobs.c.created == cursor.created, jobs.c.id < cursor.id)))
            rows = db.execute(select(jobs.c.id, jobs.c.kind, jobs.c.status, jobs.c.created, jobs.c.autonomous,
                                     runtime.c.attempts, runtime.c.phase, runtime.c.write_started)
                              .select_from(jobs.outerjoin(runtime, jobs.c.id == runtime.c.job_id)).where(condition)
                              .order_by(jobs.c.created.desc(), jobs.c.id.desc()).limit(limit + 1)).mappings().all()
            output = []
            for row in rows[:limit]:
                phase = row['phase'] if row['phase'] in {'execute', 'reconcile'} else 'unknown'
                output.append({'job_id': row['id'], 'kind': row['kind'] if row['kind'] in _KINDS else 'other',
                               'status': row['status'], 'created_at': _number(row['created']),
                               'autonomous': bool(row['autonomous']), 'attempts': _number(row['attempts']),
                               'phase': phase, 'write_started': row['write_started'],
                               'requires_reconciliation': row['status'] == 'needs_reconciliation' or phase == 'reconcile' or row['write_started'] is True,
                               'retry_available': False, 'retry_unavailable_reason': _RETRY_REASON})
            return {'company': company, 'jobs': output,
                    'next_before': output[-1]['job_id'] if len(rows) > limit else None}
