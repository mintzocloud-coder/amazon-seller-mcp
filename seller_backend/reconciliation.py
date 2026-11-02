"""Explicit, read-only operator reconciliation of ambiguous provider writes."""
import json
import secrets
import time

from sqlalchemy import insert, select, update

from .admin_ops import AdminOperations, _identifier
from .store import companies, identities, job_events, jobs, outbox, runtime
from .worker import matches


class Reconciliation:
    """The subject is the authenticated operator; the job supplies its own actor.

    No provider mutation method is reachable here. Unsupported/unknown-ID work
    remains quarantined, including after an operator process crashes.
    """
    def __init__(self, store, gateway):
        self.store = store
        self.gateway = gateway

    def _authorize(self, db, subject, company):
        AdminOperations._actor(db, subject)
        if not db.scalar(select(companies.c.id).where(companies.c.id == company)):
            raise LookupError('Company unavailable')

    @staticmethod
    def _response(job_id, status, code, **evidence):
        return {'job_id': job_id, 'status': status, 'evidence': {'code': code, **evidence}}

    def _audit(self, db, subject, company, job_id, evidence):
        self.store.record(db, subject, company, 'operator_reconcile')
        db.execute(insert(job_events).values(id=secrets.token_hex(16), job_id=job_id,
            event='operator_reconcile', evidence=json.dumps(evidence), created=time.time()))

    async def reconcile(self, subject, company, job_id):
        _identifier(subject, 255, 'subject')
        _identifier(company, 100, 'company')
        _identifier(job_id, 64, 'job ID')
        with self.store.engine.begin() as db:
            if db.dialect.name == 'sqlite':
                db.exec_driver_sql('BEGIN IMMEDIATE')
            self._authorize(db, subject, company)
            row = db.execute(select(jobs).where(jobs.c.id == job_id, jobs.c.company == company)
                .with_for_update()).mappings().first()
            if row is None:
                raise LookupError('Job unavailable')
            extra = db.execute(select(runtime).where(runtime.c.job_id == job_id)
                .with_for_update()).mappings().first()
            if row['status'] != 'needs_reconciliation':
                answer = self._response(job_id, row['status'], 'job_not_quarantined')
                self._audit(db, subject, company, job_id, answer['evidence'])
                return answer
            if row['lease'] is not None or row['lease_until'] is not None:
                answer = self._response(job_id, row['status'], 'job_has_lease')
                self._audit(db, subject, company, job_id, answer['evidence'])
                return answer
            actor = None if extra is None else extra['subject']
            actor_company = db.scalar(select(identities.c.company).where(identities.c.subject == actor))
            if actor_company != company:
                answer = self._response(job_id, row['status'], 'persisted_actor_unavailable')
                self._audit(db, subject, company, job_id, answer['evidence'])
                return answer
            try:
                payload = json.loads(row['payload'])
                prior = json.loads(row['result']) if row['result'] else {}
                if not isinstance(payload, dict) or not isinstance(prior, dict):
                    raise ValueError('Invalid persisted evidence')
            except (ValueError, TypeError):
                answer = self._response(job_id, row['status'], 'durable_evidence_invalid')
                self._audit(db, subject, company, job_id, answer['evidence'])
                return answer
            code = None
            kind = row['kind']
            if payload.get('_ads_rule') and payload.get('_budget_rule'):
                code = 'ambiguous_standing_rule_marker'
            elif kind == 'bulk_feed':
                # Worker may create/upload missing documents even with a feed ID.
                # Only its complete, accepted checkpoint is safe to hand back.
                try:
                    state = self.store.saga({'id': job_id})
                except Exception:
                    state = {}
                if not (isinstance(state, dict) and isinstance(state.get('feed_id'), str) and state['feed_id']
                        and isinstance(state.get('document_id'), str) and state['document_id']
                        and state.get('uploaded') is True and state.get('submission_state') == 'accepted'):
                    code = 'durable_feed_checkpoint_unavailable'
            elif kind == 'ads_create':
                saved_outcomes = prior.get('ads_outcomes')
                outcomes = saved_outcomes.get('results') if isinstance(saved_outcomes, dict) else None
                if (not isinstance(outcomes, list) or len(outcomes) != 1
                        or not isinstance(outcomes[0], dict) or outcomes[0].get('status') != 'submitted'
                        or not isinstance(outcomes[0].get('entity_id'), str) or not outcomes[0]['entity_id']):
                    code = 'durable_created_entity_id_unavailable'
            elif kind not in {'listing_patch', 'ads_update', 'family_operation'}:
                code = 'operation_requires_external_evidence'
            if code:
                answer = self._response(job_id, row['status'], code)
                self._audit(db, subject, company, job_id, answer['evidence'])
                return answer
            lease = secrets.token_hex(16)
            changed = db.execute(update(jobs).where(jobs.c.id == job_id,
                jobs.c.company == company, jobs.c.status == 'needs_reconciliation',
                jobs.c.lease.is_(None), jobs.c.lease_until.is_(None))
                .values(status='running', lease=lease, lease_until=time.time() + 120))
            if changed.rowcount != 1:
                return self._response(job_id, 'needs_reconciliation', 'concurrent_reconciliation')
            db.execute(update(runtime).where(runtime.c.job_id == job_id)
                .values(phase='reconcile', write_started=False, attempts=0))
            job = {**dict(row), 'payload': payload, 'lease': lease,
                   'runtime': {**dict(extra), 'phase': 'reconcile', 'write_started': False}}
            self._audit(db, subject, company, job_id, {'code': 'read_reconciliation_started'})

        status = 'needs_reconciliation'
        evidence = {'code': 'readback_not_matched'}
        try:
            self.store.guard(job)
            if kind == 'bulk_feed':
                # Durable outbox generation, read-only phase, no execute retry.
                status = 'submitted'
                evidence = {'code': 'known_feed_readback_scheduled'}
            elif kind == 'family_operation':
                from .family_workflow import readback_family
                observed = await readback_family(self.store, self.gateway, actor, job_id)
                evidence = {'code': 'family_readback_observation_only', 'verified': False,
                            'observation': observed}
            elif kind == 'listing_patch':
                from .gateway import validate_patch
                validate_patch(payload)
                observed = await self.gateway.get_listing(actor, payload)
                if isinstance(observed.get('attributes'), dict) and matches(observed['attributes'], payload['patches']):
                    status = 'succeeded'
                    evidence = {'code': 'requested_state_verified', 'verified': True}
            elif kind == 'ads_update':
                # Verify every requested change, including ambiguous outcomes.
                # ACCEPTED/SUBMITTED alone is never completion evidence.
                checked = await self.gateway.ads_verify(actor, payload)
                results = checked.get('results', [])
                count = len(payload['changes'])
                verified = {r['index'] for r in results if type(r.get('index')) is int
                            and 0 <= r['index'] < count and r.get('status') == 'succeeded'}
                if count and len(results) == count and len(verified) == count:
                    status = 'succeeded'
                    evidence = {'code': 'requested_state_verified', 'verified_count': count}
                    if payload.get('_ads_rule'):
                        self.store.guard(job)
                        from .ads_rules import AdsRules
                        AdsRules(self.store).mark_applied(actor, payload, job_id, lease=lease)
                    if payload.get('_budget_rule'):
                        self.store.guard(job)
                        from .budget_rules import BudgetRules
                        BudgetRules(self.store).mark_applied(actor, payload, job_id, lease=lease)
            elif kind == 'ads_create':
                if await self.gateway.ads_verify_create(actor, payload, prior):
                    status = 'succeeded'
                    evidence = {'code': 'known_created_entity_verified', 'verified': True}
            self.store.guard(job)
        except Exception:
            status = 'needs_reconciliation'
            evidence = {'code': 'provider_read_unavailable'}

        # Finish, event, and (only for safe known feeds) next generation/outbox
        # commit atomically. Preserve durable provider IDs for future attempts.
        with self.store.engine.begin() as db:
            self._authorize(db, subject, company)
            changed = db.execute(update(jobs).where(jobs.c.id == job_id, jobs.c.company == company,
                jobs.c.status == 'running', jobs.c.lease == lease, jobs.c.lease_until >= time.time())
                .values(status=status, lease=None, lease_until=None,
                        result=json.dumps({**prior, 'operator_reconciliation': evidence})))
            if changed.rowcount != 1:
                return self._response(job_id, 'needs_reconciliation', 'reconciliation_lease_lost')
            values = {'phase': 'reconcile', 'write_started': False, 'next_at': time.time()}
            if status == 'submitted':
                values['generation'] = runtime.c.generation + 1
            db.execute(update(runtime).where(runtime.c.job_id == job_id).values(**values))
            if status == 'submitted':
                generation = db.scalar(select(runtime.c.generation).where(runtime.c.job_id == job_id))
                db.execute(insert(outbox).values(id=secrets.token_hex(16), job_id=job_id,
                    generation=generation, due=values['next_at'], status='pending'))
            self._audit(db, subject, company, job_id, evidence)
        return {'job_id': job_id, 'status': status, 'evidence': evidence}
