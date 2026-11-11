"""Read-only company configuration and reconciliation visibility.

Counts describe stored configuration, not catalog coverage or permission to write.
No remote calls, policy evaluation, retries, or state changes occur here.
"""
from sqlalchemy import and_, func, or_, select

from .store import companies, costs, jobs, price_rules, runtime

_JOB_STATUSES = (
    'queued', 'running', 'submitted', 'succeeded', 'failed', 'blocked',
    'needs_reconciliation',
)


def automation_overview(store, subject):
    """Return all-history aggregates restricted to the authenticated company."""
    from .ads_rules import ads_rules
    from .budget_rules import budget_rules
    from .listing_rules import listing_content_rules

    company = store.identity(subject)['company']
    with store.engine.connect() as db:
        policy = db.execute(select(companies.c.enabled, companies.c.policy_version)
                            .where(companies.c.id == company)).mappings().one()
        rules = {}
        for name, table in (
            ('price', price_rules), ('listing_content', listing_content_rules),
            ('ads_bid', ads_rules), ('ads_budget', budget_rules),
        ):
            counts = dict(db.execute(select(table.c.enabled, func.count())
                                     .where(table.c.company == company)
                                     .group_by(table.c.enabled)).all())
            enabled = int(counts.get(True, 0))
            total = sum(counts.values())
            rules[name] = {
                'total': total, 'enabled': enabled, 'disabled': total - enabled,
                'configuration_state': ('configured' if enabled else
                                        'disabled_only' if total else 'no_rules'),
            }

        missing_cost = db.scalar(select(func.count()).select_from(
            price_rules.outerjoin(costs, and_(
                costs.c.company == price_rules.c.company,
                costs.c.marketplace == price_rules.c.marketplace,
                costs.c.sku == price_rules.c.sku,
            ))).where(price_rules.c.company == company,
                      price_rules.c.enabled == True, costs.c.id.is_(None)))
        cost_count = db.scalar(select(func.count()).select_from(costs)
                               .where(costs.c.company == company))
        job_counts = dict.fromkeys((*_JOB_STATUSES, 'other'), 0)
        for status, count in db.execute(select(jobs.c.status, func.count())
                                       .where(jobs.c.company == company)
                                       .group_by(jobs.c.status)):
            job_counts[status if status in _JOB_STATUSES else 'other'] += int(count)
        # Submitted means accepted, not verified. A reconcile phase also matters
        # even if a job is queued/running/blocked. Finished successes are excluded.
        pending = and_(
            jobs.c.company == company, jobs.c.status != 'succeeded',
            or_(jobs.c.status.in_(('submitted', 'needs_reconciliation')),
                runtime.c.phase == 'reconcile'),
        )
        count, oldest = db.execute(select(func.count(), func.min(jobs.c.created))
                                  .select_from(jobs.outerjoin(runtime, jobs.c.id == runtime.c.job_id))
                                  .where(pending)).one()

    blockers = []
    if not policy['enabled']:
        blockers.append('company_automation_paused')
    if not any(rule['enabled'] for rule in rules.values()):
        blockers.append('no_enabled_rules')
    if missing_cost:
        blockers.append('enabled_price_rules_missing_costs')
    if count:
        blockers.append('unverified_jobs_present')
    return {
        'enabled': policy['enabled'], 'policy_version': policy['policy_version'],
        'coverage': {
            'scope': 'stored_company_configuration',
            'production_readiness': 'not_verified',
            'catalog_coverage': 'unknown',
            'rules': rules, 'cost_row_count': int(cost_count),
            'enabled_price_rules_missing_costs': int(missing_cost),
            'blockers': blockers,
        },
        'reconciliation': {
            'scope': 'all_company_jobs',
            'job_counts': job_counts,
            'unverified_job_count': int(count),
            'oldest_unverified_job_created_at': oldest,
            'automatic_verification_guaranteed': False,
            'guidance': ('Inspect job history and reconciliation evidence before any retry; '
                         'Amazon acceptance is not verified success.'),
        },
    }
