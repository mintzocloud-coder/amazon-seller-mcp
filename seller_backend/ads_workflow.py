"""Backend report provenance and durable planning for standing keyword bid rules."""
import time
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from .errors import Blocked


async def observed_spend(store,gateway,subject,payload,*,today=None):
    """Use a completed scoped report; generation age cannot be reset by downloading."""
    from .ads_ops import normalize_campaign_spend
    proof=payload.get('_ads_spend_report')
    if not isinstance(proof,dict):return None
    today=today or datetime.now(timezone.utc).date()
    today=today.isoformat()
    if proof.get('day')!=today or not isinstance(proof.get('requested_at'),(int,float)) or not 0<=time.time()-proof['requested_at']<=3600:return None
    rows=await gateway.ads_report_rows(subject,payload['region'],payload['profile_id'],proof['report_id'])
    return normalize_campaign_spend(rows,currency=proof['currency'],day=today,fetched_at=proof['requested_at'])


def standing_spend(store,subject,payload):
    """Immutable backend evidence; the final rule guard verifies digest and age."""
    from .ads_rules import AdsRules
    saved,_=AdsRules(store).get(subject,payload['_ads_rule']['id'])
    return json.loads(saved['evidence']).get('daily_spend') if saved.get('evidence') else None


async def run_ads_rule(store,gateway,job):
    from .ads_rules import AdsRules,report_window
    from .worker import fingerprint
    rules=AdsRules(store);subject=job['runtime']['subject'];payload=job['payload']
    saved,rule=rules.get(subject,payload['rule_id'])
    if saved['version']!=payload['version']:raise Blocked('ads_rule_changed')
    gateway.ads._authorized(subject,rule.region,rule.profile_id)
    state=store.saga(job)
    advertiser_timezone=await gateway.ads_profile_timezone(subject,rule.region,rule.profile_id)
    today=datetime.now(ZoneInfo(advertiser_timezone)).date()
    start,end=report_window(rule,today=today)
    start,end=str(start),str(end)
    # Report generation is analytic work, not a bid mutation. A crash before its
    # identifier checkpoint can create an unused extra report, never a bid write.
    if not state.get('keyword_report'):
        requested_at=time.time()
        result=await gateway.ads.create_report(subject,rule.region,rule.profile_id,start,end,report_kind='keywords',today=today,before_send=lambda:store.guard(job))
        state['keyword_report']=result['report_id'];state['start_date']=start;state['end_date']=end;state['keyword_requested_at']=requested_at;state['timezone']=advertiser_timezone
        store.checkpoint(job,state)
    if state.get('timezone')!=advertiser_timezone or not 0<=time.time()-state.get('keyword_requested_at',0)<=86400:raise Blocked('ads_keyword_report_stale_or_timezone_changed')
    rules.update_report(job,state['keyword_report'],state['start_date'],state['end_date'],requested_at=state['keyword_requested_at'])
    if not state.get('spend_report'):
        requested_at=time.time()
        result=await gateway.ads.create_report(subject,rule.region,rule.profile_id,today.isoformat(),today.isoformat(),report_kind='campaigns',today=today,before_send=lambda:store.guard(job))
        state.update(spend_report=result['report_id'],spend_day=today.isoformat(),spend_requested_at=requested_at)
        store.checkpoint(job,state)
    for key in ['keyword_report','spend_report']:
        status=await gateway.ads.report_status(subject,rule.region,rule.profile_id,state[key])
        if status['status']=='FAILED':return 'failed',{'code':'ads_rule_report_failed','report_id':state[key]},0,None
        if status['status']!='COMPLETED':return 'submitted',{'code':'awaiting_ads_rule_report','report_id':state[key]},60,'reconcile'
    from .ads_ops import normalize_keyword_report
    rows=normalize_keyword_report(await gateway.ads_report_rows(subject,rule.region,rule.profile_id,state['keyword_report']),keyword_ids=rule.keyword_ids,currency=rule.currency,start_date=state['start_date'],end_date=state['end_date'])
    current=await gateway.ads.list_keywords(subject,rule.region,rule.profile_id,keyword_ids=rule.keyword_ids,max_results=100)
    if current.get('next_token') or current.get('nextToken'):raise Blocked('ads_keyword_snapshot_incomplete')
    # Adapter uses its own stable result wrapper; only rows are planning input.
    keywords=current.get('items',current.get('keywords',[]))
    spend_proof={'report_id':state['spend_report'],'requested_at':state['spend_requested_at'],'day':state['spend_day'],'currency':rule.currency}
    target={'region':rule.region,'profile_id':rule.profile_id,'_ads_spend_report':spend_proof}
    spend=await observed_spend(store,gateway,subject,target,today=today)
    store.guard(job)
    planned=rules.plan(job,rows,keywords,today=today,daily_spend=spend)
    if planned.get('code')!='planned' or 'payload' not in planned:
        return 'succeeded',{'planned':False,'code':planned.get('code','held_by_ads_rule')},0,None
    child=planned['payload']
    if child['expected']!=fingerprint(await gateway.ads_snapshot(subject,child)):raise Blocked('ads_changed_during_rule_planning')
    store.guard(job)
    ident=store.enqueue(subject,'ads_update',child,planned['dedup'],True)
    return 'succeeded',{'planned':True,'child_job':ident,'report_id':state['keyword_report']},0,None
