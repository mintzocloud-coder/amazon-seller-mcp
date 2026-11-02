"""Durable provider-backed campaign budget planning; no caller metrics accepted."""
import json
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from .ads_ops import normalize_campaign_spend
from .budget_rules import BudgetRules, report_window
from .errors import Blocked


async def current_scope(gateway, subject, rule):
    result = await gateway.ads.list_campaigns(subject, rule.region, rule.profile_id,
        campaign_ids=rule.campaign_ids, max_results=100)
    if result.get('next_token') or result.get('nextToken'):
        raise Blocked('budget_campaign_snapshot_incomplete')
    return result.get('campaigns', result.get('items', []))


def standing_budget_spend(store, subject, payload):
    saved, _ = BudgetRules(store).get(subject, payload['_budget_rule']['id'])
    return json.loads(saved['evidence']).get('daily_spend') if saved.get('evidence') else None


async def run_budget_rule(store, gateway, job):
    from .worker import fingerprint
    rules = BudgetRules(store)
    subject, payload = job['runtime']['subject'], job['payload']
    saved, rule = rules.get(subject, payload['rule_id'])
    if saved['version'] != payload['version']:
        raise Blocked('budget_rule_changed')
    gateway.ads._authorized(subject, rule.region, rule.profile_id)
    zone = await gateway.ads_profile_timezone(subject, rule.region, rule.profile_id)
    today = datetime.now(ZoneInfo(zone)).date()
    start, end = report_window(rule, today)
    state = store.saga(job)
    if not state.get('campaign_report'):
        requested_at = time.time()
        report = await gateway.ads.create_report(subject, rule.region, rule.profile_id,
            start, end, report_kind='campaigns', today=today, before_send=lambda: store.guard(job))
        state.update(campaign_report=report['report_id'], start_date=start, end_date=end,
                     campaign_requested_at=requested_at, timezone=zone)
        store.checkpoint(job, state)
    if (state.get('timezone') != zone or state.get('start_date') != start or state.get('end_date') != end
            or not 0 <= time.time() - state.get('campaign_requested_at', 0) <= 86400):
        raise Blocked('budget_campaign_report_stale_or_timezone_changed')
    rules.update_report(job, state['campaign_report'], start, end,
                        requested_at=state['campaign_requested_at'])
    if not state.get('spend_report'):
        requested_at = time.time()
        report = await gateway.ads.create_report(subject, rule.region, rule.profile_id,
            today.isoformat(), today.isoformat(), report_kind='campaigns', today=today,
            before_send=lambda: store.guard(job))
        state.update(spend_report=report['report_id'], spend_day=today.isoformat(),
                     spend_requested_at=requested_at)
        store.checkpoint(job, state)
    for name in ('campaign_report', 'spend_report'):
        status = await gateway.ads.report_status(subject, rule.region, rule.profile_id, state[name])
        if status['status'] == 'FAILED':
            return 'failed', {'code': 'budget_rule_report_failed'}, 0, None
        if status['status'] != 'COMPLETED':
            return 'submitted', {'code': 'awaiting_budget_rule_report'}, 60, 'reconcile'
    rows = await gateway.ads_report_rows(subject, rule.region, rule.profile_id, state['campaign_report'])
    current = await current_scope(gateway, subject, rule)
    spend = None
    if state['spend_day'] == today.isoformat() and 0 <= time.time() - state['spend_requested_at'] <= 3600:
        spend_rows = await gateway.ads_report_rows(subject, rule.region, rule.profile_id, state['spend_report'])
        spend = normalize_campaign_spend(spend_rows, currency=rule.currency,
            day=today.isoformat(), fetched_at=time.time())
        spend['requested_at'] = state['spend_requested_at']
    store.guard(job)
    planned = rules.plan(job, rows, current, today=today, daily_spend=spend)
    if planned['code'] != 'planned':
        return 'succeeded', {'planned': False, 'code': planned['code']}, 0, None
    child = planned['payload']
    if fingerprint(await gateway.ads_snapshot(subject, child)) != child['expected']:
        raise Blocked('ads_changed_during_budget_planning')
    store.guard(job)
    ident = store.enqueue(subject, 'ads_update', child, planned['dedup'], True)
    return 'succeeded', {'planned': True, 'child_job': ident, 'report_id': state['campaign_report']}, 0, None
