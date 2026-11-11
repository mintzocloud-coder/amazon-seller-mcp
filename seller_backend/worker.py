"""Durable, lease-fenced job execution with mutation reconciliation."""
import hashlib
import json
import random
from .errors import Retryable,Rejected,UncertainWrite,Blocked


def fingerprint(attributes):
    return hashlib.sha256(json.dumps(attributes,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def matches(attributes,patches):
    for patch in patches:
        attribute=patch['path'].split('/')[-1]
        if patch['op']=='delete':
            if attribute in attributes: return False
        elif patch['op'] in {'replace','add'}:
            if attributes.get(attribute)!=patch['value']: return False
        else: return False
    return True


class Worker:
    def __init__(self,store,gateway,max_attempts=6,max_poll_attempts=120):
        self.store=store;self.gateway=gateway;self.max_attempts=max_attempts;self.max_poll_attempts=max_poll_attempts
        from .policies import Policies
        self.policies=Policies(store)
        from .listing_rules import ListingRules
        self.listing_rules=ListingRules(store)

    async def run(self,jobid=None):
        job=self.store.claim(jobid)
        if not job: return {'status':'idle'}
        status='failed';result={'code':'unsupported_job'};delay=0;phase=None;sent=False;ads_reserved=False;ads_definite=False
        subject=job['runtime']['subject'];payload=job['payload']
        prior=json.loads(job['result']) if job.get('result') else {}
        try:
            self.store.guard(job)
            if job['kind']=='family_operation':
                from .family_workflow import run_family
                def before_family():
                    nonlocal sent
                    self.store.guard(job,mark_write=True);sent=True
                status,result,delay,phase=await run_family(self.store,self.gateway,job,before_family)
            elif job['kind']=='listing_patch':
                from .gateway import validate_patch
                validate_patch(payload)
                live=await self.gateway.get_listing(subject,payload)
                attributes=live.get('attributes')
                if not isinstance(attributes,dict): raise Rejected('listing_attributes_missing')
                if job['runtime']['phase']=='reconcile':
                    if matches(attributes,payload['patches']): status='succeeded';result={'verified':True,'attributes':attributes}
                    elif job['runtime']['attempts']>=self.max_poll_attempts: status='needs_reconciliation';result={'code':'readback_not_matched'}
                    else: status='submitted';result={'code':'awaiting_readback'};delay=30;phase='reconcile'
                else:
                    if fingerprint(attributes)!=payload['expected']: raise Blocked('listing_changed_since_queued')
                    self.policies.guard_patch(subject,payload,attributes)
                    approval=None
                    if payload.get('_listing_rule'):
                        preview=await self.gateway.request(subject,'seller',payload['region'],'PATCH',self.gateway.path(subject,payload),
                            params={'marketplaceIds':payload['marketplace_id'],'mode':'VALIDATION_PREVIEW'},
                            body={'productType':payload['product_type'],'patches':payload['patches']},before_send=lambda:self.store.guard(job))
                        approval=self.listing_rules.preview_approval(subject,payload,preview)
                        self.listing_rules.guard_patch(subject,payload,attributes,approval)
                    self.store.evidence(job,'before_patch',{'attributes':attributes,'patches':payload['patches']})
                    def before_patch():
                        nonlocal sent
                        self.policies.guard_patch(subject,payload,attributes)
                        if payload.get('_listing_rule'):self.listing_rules.guard_patch(subject,payload,attributes,approval)
                        self.store.guard(job,mark_write=True)
                        sent=True
                    response=await self.gateway.patch_listing(subject,payload,before_send=before_patch)
                    if response.get('status')=='ACCEPTED':
                        status='submitted';result={'accepted':True,'submission_id':response.get('submissionId'),'verified':False};delay=30;phase='reconcile'
                    else: status='failed';result={'code':'amazon_listing_rejected','issues':response.get('issues',[])}
            elif job['kind']=='create_report':
                def before_report():
                    nonlocal sent
                    self.store.guard(job,mark_write=True);sent=True
                response=await self.gateway.create_report(subject,payload,before_send=before_report)
                if not response.get('reportId'): raise UncertainWrite('missing_report_id')
                status='succeeded';result={'report_id':response['reportId'],'meaning':'report_requested_not_ready'}
            elif job['kind']=='price_rule':
                from .policies import plan_price
                from .service import MARKETS
                saved,rule=self.policies.get(subject,payload['rule_id'])
                if saved['version']!=payload['version']:raise Blocked('price_rule_changed')
                market=MARKETS[rule.marketplace]
                target={'region':market[0],'marketplace_id':market[1],'sku':rule.sku,'product_type':rule.product_type}
                try:
                    live=await self.gateway.get_listing(subject,target)
                except Rejected as exc:
                    if str(exc)=='amazon_http_404': raise Rejected('price_rule_listing_not_found') from None
                    raise
                if not isinstance(live.get('attributes'),dict):raise Rejected('listing_attributes_missing')
                plan=plan_price(rule,live['attributes'],self.policies.cost(subject,rule))
                self.store.guard(job)
                if plan['code']=='planned':
                    target.update(patches=plan['patches'],expected=fingerprint(live['attributes']),_price_rule={'id':saved['id'],'version':saved['version']})
                    child=self.store.enqueue(subject,'listing_patch',target,'price-patch:'+job['id'],True)
                    result={'planned':True,'child_job':child,'target':plan['target'],'floor':plan['floor']}
                else:result={'planned':False,'code':plan['code']}
                status='succeeded'
            elif job['kind']=='ads_rule':
                from .ads_workflow import run_ads_rule
                status,result,delay,phase=await run_ads_rule(self.store,self.gateway,job)
                if status=='submitted' and job['runtime']['attempts']>=self.max_poll_attempts:status='needs_reconciliation';delay=0;phase=None
            elif job['kind']=='ads_budget_rule':
                from .budget_workflow import run_budget_rule
                status,result,delay,phase=await run_budget_rule(self.store,self.gateway,job)
                if status=='submitted' and job['runtime']['attempts']>=self.max_poll_attempts:status='needs_reconciliation';delay=0;phase=None
            elif job['kind']=='bulk_feed':
                from .feed_workflow import run_feed
                def before_feed():
                    nonlocal sent
                    self.store.guard(job,mark_write=True);sent=True
                status,result,delay,phase=await run_feed(self.store,self.gateway,job,before_feed)
                if status=='submitted' and job['runtime']['attempts']>=self.max_poll_attempts:status='needs_reconciliation';delay=0;phase=None
            elif job['kind'] in {'ads_portfolio_create','ads_portfolio_update'}:
                if job['runtime']['phase']=='reconcile':
                    if job['kind']=='ads_portfolio_create':
                        done=await self.gateway.ads_portfolio_verify_create(subject,payload,prior)
                        result={**prior,'verified':done}
                        status='succeeded' if done else 'submitted'
                    else:
                        accepted=prior.get('ads_outcomes',{}).get('results',[])
                        eligible=[r['index'] for r in accepted if r['status']!='rejected']
                        target={**payload,'portfolios':[payload['portfolios'][i] for i in eligible]}
                        checked=await self.gateway.ads_portfolio_verify_update(subject,target) if eligible else {'results':[]}
                        verified={eligible[r['index']] for r in checked['results'] if r['status']=='succeeded'}
                        result={**prior,'verified_indices':sorted(verified)}
                        if len(verified)==len(eligible):status='failed' if len(eligible)!=len(payload['portfolios']) else 'succeeded'
                        else:status='submitted'
                    if status=='submitted':
                        if job['runtime']['attempts']>=self.max_poll_attempts:status='needs_reconciliation'
                        else:delay=30;phase='reconcile'
                else:
                    def before_portfolio():
                        nonlocal sent
                        self.store.guard(job,mark_write=True);sent=True
                    outcomes=await (self.gateway.ads_portfolio_create(subject,payload,before_send=before_portfolio) if job['kind']=='ads_portfolio_create' else self.gateway.ads_portfolio_update(subject,payload,before_send=before_portfolio))
                    result={'ads_outcomes':outcomes,'verified':False}
                    if outcomes.get('results') and all(r['status']=='rejected' for r in outcomes['results']):
                        status='failed'
                    else:status='submitted';delay=30;phase='reconcile'
            elif job['kind'] in {'ads_update','ads_create','ads_report'}:
                if job['runtime']['phase']=='reconcile':
                    if job['kind']=='ads_create':
                        done=await self.gateway.ads_verify_create(subject,payload,prior)
                        result={**prior,'verified':done}
                        status='succeeded' if done else 'submitted'
                    else:
                        accepted=prior.get('ads_outcomes',{}).get('results',[])
                        eligible=[r['index'] for r in accepted if r['status']!='rejected']
                        target={**payload,'changes':[payload['changes'][i] for i in eligible]}
                        checked=await self.gateway.ads_verify(subject,target) if eligible else {'results':[]}
                        verified={eligible[r['index']] for r in checked['results'] if r['status']=='succeeded'}
                        result={**prior,'verified_indices':sorted(verified)}
                        if len(verified)==len(eligible):status='failed' if len(eligible)!=len(payload['changes']) else 'succeeded'
                        else:status='submitted'
                    if payload.get('_ads_rule') and status in {'succeeded','failed'} and result.get('verified_indices'):
                        from .ads_rules import AdsRules
                        AdsRules(self.store).mark_applied(subject,payload,job['id'],lease=job['lease'])
                    if payload.get('_budget_rule') and status in {'succeeded','failed'} and result.get('verified_indices'):
                        from .budget_rules import BudgetRules
                        BudgetRules(self.store).mark_applied(subject,payload,job['id'],lease=job['lease'])
                    if status=='submitted':
                        if job['runtime']['attempts']>=self.max_poll_attempts:status='needs_reconciliation'
                        else:delay=30;phase='reconcile'
                else:
                    current=[];daily_spend=None;ads_zone=None;budget_current=[]
                    if job['kind']=='ads_update':
                        current=await self.gateway.ads_snapshot(subject,payload)
                        if fingerprint(current)!=payload['expected']:raise Blocked('ads_changed_since_queued')
                        if payload.get('_ads_rule'):
                            from .ads_rules import AdsRules
                            from .ads_workflow import standing_spend
                            daily_spend=standing_spend(self.store,subject,payload)
                            from zoneinfo import ZoneInfo
                            from datetime import datetime
                            ads_zone=ZoneInfo(await self.gateway.ads_profile_timezone(subject,payload['region'],payload['profile_id']))
                            AdsRules(self.store).guard_update(subject,payload,current,job_id=job['id'],today=datetime.now(ads_zone).date(),daily_spend=daily_spend)
                        if payload.get('_budget_rule'):
                            from .budget_rules import BudgetRules
                            from .budget_workflow import current_scope,standing_budget_spend
                            from zoneinfo import ZoneInfo
                            from datetime import datetime
                            budget_rules=BudgetRules(self.store)
                            _,budget_rule=budget_rules.get(subject,payload['_budget_rule']['id'])
                            budget_current=await current_scope(self.gateway,subject,budget_rule)
                            daily_spend=standing_budget_spend(self.store,subject,payload)
                            ads_zone=ZoneInfo(await self.gateway.ads_profile_timezone(subject,payload['region'],payload['profile_id']))
                            budget_rules.guard_update(subject,payload,budget_current,job_id=job['id'],today=datetime.now(ads_zone).date(),daily_spend=daily_spend)
                    def before_ads():
                        nonlocal sent,ads_reserved
                        if payload.get('_ads_rule'):
                            rules=AdsRules(self.store)
                            rules.guard_update(subject,payload,current,job_id=job['id'],today=datetime.now(ads_zone).date(),daily_spend=daily_spend)
                            rules.reserve_update(subject,payload,job['id'],lease=job['lease']);ads_reserved=True
                        if payload.get('_budget_rule'):
                            budget_rules.guard_update(subject,payload,budget_current,job_id=job['id'],today=datetime.now(ads_zone).date(),daily_spend=daily_spend)
                            budget_rules.reserve_update(subject,payload,job['id'],lease=job['lease']);ads_reserved=True
                        self.store.guard(job,mark_write=True);sent=True
                    if job['kind']=='ads_report':
                        result=await self.gateway.ads_report(subject,payload,before_send=before_ads);status='succeeded'
                    else:
                        outcomes=await (self.gateway.ads_update(subject,payload,before_send=before_ads) if job['kind']=='ads_update' else self.gateway.ads_create(subject,payload,before_send=before_ads))
                        result={'ads_outcomes':outcomes,'verified':False}
                        if outcomes.get('results') and all(r['status']=='rejected' for r in outcomes['results']):
                            status='failed'
                            if payload.get('_ads_rule'):AdsRules(self.store).release_not_sent(subject,payload,job['id'],lease=job['lease']);ads_reserved=False
                            if payload.get('_budget_rule'):budget_rules.release_not_sent(subject,payload,job['id'],lease=job['lease']);ads_reserved=False
                        else:status='submitted';delay=30;phase='reconcile'
        except Blocked as exc:
            status='needs_reconciliation' if job['runtime']['phase']=='reconcile' else 'blocked'
            result={'code':str(exc)}
        except Retryable as exc:
            ads_definite=True
            if job['runtime']['attempts']<(self.max_poll_attempts if job['runtime']['phase']=='reconcile' else self.max_attempts):status='submitted' if job['runtime']['phase']=='reconcile' else 'queued'
            else:status='needs_reconciliation' if job['runtime']['phase']=='reconcile' else 'failed'
            result={**prior,'code':exc.code};delay=max(exc.delay,min(2**min(int(job['runtime']['attempts']),10)+random.random(),300))
        except Rejected as exc:
            ads_definite=True
            status='needs_reconciliation' if job['runtime']['phase']=='reconcile' else 'failed'
            result={'code':str(exc)}
            from .errors import ProviderRejected
            if isinstance(exc,ProviderRejected):result['provider_diagnostics']=exc.diagnostics.copy()
        except UncertainWrite as exc: status='needs_reconciliation';result={'code':str(exc)}
        except Exception:
            status='needs_reconciliation' if sent or job['runtime']['phase']=='reconcile' else 'failed';result={'code':'unexpected_execution_error'}
        if ads_reserved and (not sent or ads_definite):
            # A before-send policy failure or definite provider rejection never
            # holds a standing rule as though a bid might have been accepted.
            from .ads_rules import AdsRules
            if payload.get('_budget_rule'):
                from .budget_rules import BudgetRules
                BudgetRules(self.store).release_not_sent(subject,payload,job['id'],lease=job['lease'])
            else:AdsRules(self.store).release_not_sent(subject,payload,job['id'],lease=job['lease'])
        self.store.finish(job,status,result,delay,phase)
        return {'job_id':job['id'],'status':status,'result':result}
