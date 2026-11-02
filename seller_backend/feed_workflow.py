"""Checkpointed, bounded PATCH-only feed workflow and per-SKU read-back."""
import hashlib
import json
import time
from .bulk_ops import BulkFeeds,BoundedFeedStorage,PreparedFeed,FeedDocument,UploadedFeed,FeedSubmission
from .gateway import validate_patch
from .errors import Blocked,Rejected,Retryable,UncertainWrite
from .quota import reserve_window


DOCUMENT_LIFETIME = 2 * 24 * 60 * 60 - 60
UPLOAD_URL_LIFETIME = 5 * 60 - 30
REPORT_EVIDENCE_BYTES = 8000


def _bounded_report(processed):
    """Keep actionable evidence below the operation vault's 16 KB default.

    SKU is derived from immutable job payload; duplicating 25 Unicode SKUs can
    itself exceed the vault budget. Never retain the arbitrary provider report.
    """
    saved = {'outcomes': [{'message_id': o.message_id, 'state': o.state,
                          'next_action': o.next_action, 'issues': []}
                         for o in processed.outcomes],
             'report_summary': {k: processed.summary[k] for k in (
                 'errors', 'warnings', 'messagesProcessed', 'messagesAccepted', 'messagesInvalid'
             ) if k in processed.summary}, 'feed_issues': [], 'report_evidence_truncated': False}
    def append_issue(target, issue):
        compact = {}
        for key, limit in (('severity', 10), ('code', 64), ('message', 160), ('attributeName', 64)):
            value = issue.get(key)
            if isinstance(value, str):
                encoded = value.encode('utf-8')
                compact[key] = encoded[:limit].decode('utf-8', errors='ignore')
                if len(encoded) > limit:
                    saved['report_evidence_truncated'] = True
        if len(target) >= 3:
            saved['report_evidence_truncated'] = True
            return
        target.append(compact)
        if len(json.dumps(saved, separators=(',', ':')).encode()) > REPORT_EVIDENCE_BYTES:
            target.pop()
            saved['report_evidence_truncated'] = True
    # One issue per SKU first, so a noisy first item cannot consume all evidence.
    for index in range(3):
        for original, outcome in zip(processed.outcomes, saved['outcomes']):
            if len(original.issues) > index:
                append_issue(outcome['issues'], original.issues[index])
            if len(original.issues) > 3:
                saved['report_evidence_truncated'] = True
    for issue in processed.feed_issues[:3]:
        append_issue(saved['feed_issues'], issue)
    if len(processed.feed_issues)>3:
        saved['report_evidence_truncated']=True
    return saved


async def run_feed(store,gateway,job,before_send):
    from .worker import fingerprint,matches
    payload=job['payload'];subject=job['runtime']['subject'];region=payload['region'];market=payload['marketplace_id'];messages=payload['messages']
    if not isinstance(messages,list) or not 1<=len(messages)<=25:raise ValueError('Worker feed batches require 1 to 25 messages')
    state=store.saga(job)
    if not state.get('feed_id') and state.get('submission_state') in {'submitting','uncertain'}:
        raise Blocked('bulk_submission_requires_reconciliation')
    async def eligible(actor,r,m,items):
        valid=state.setdefault('validated',{})
        for message in items:
            if message.get('operationType')!='PATCH':raise Blocked('bulk_worker_supports_patch_only')
            target={'region':r,'marketplace_id':m,'sku':message['sku'],'product_type':message['productType'],'patches':message['patches']}
            validate_patch(target)
            key=fingerprint(message)
            if valid.get(key,0)>time.time():continue
            response=await gateway.request(actor,'seller',r,'PATCH',gateway.path(actor,target),
                params={'marketplaceIds':m,'mode':'VALIDATION_PREVIEW'},body={'productType':message['productType'],'patches':message['patches']},
                before_send=lambda:store.guard(job))
            if response.get('status')!='VALID' or any(i.get('severity')=='ERROR' for i in response.get('issues',[])):
                store.evidence(job,'bulk_validation_failed',{'message_id':message['messageId'],'sku':message['sku'],'issues':response.get('issues',[])})
                raise Rejected('bulk_message_validation_failed')
            valid[key]=time.time()+900
            store.checkpoint(job,state)
        return True
    def validated(message,m):
        return message.get('operationType')=='PATCH' and state.get('validated',{}).get(fingerprint(message),0)>time.time()
    api=BulkFeeds(gateway,BoundedFeedStorage(transport=gateway.transport),eligibility=eligible,validate_item=validated)
    if state.get('feed_id'):
        seller_id=store.resolve_seller(subject,region,market)
        if seller_id is None:
            actives=[c for c in store.connections(subject) if c['provider']=='seller' and c['region']==region and c['active']]
            if len(actives)!=1: raise LookupError('Seller for marketplace could not be resolved')
            seller_id=actives[0]['external_id']
        envelope={'header':{'sellerId':seller_id,'version':'2.0','report':{'includedData':['issues'],'apiVersion':'2021-08-01'}},'messages':messages}
        content=json.dumps(envelope,ensure_ascii=False,allow_nan=False,separators=(',',':'),sort_keys=True).encode()
        feed=PreparedFeed(store.identity(subject)['company'],region,market,seller_id,content,hashlib.sha256(content).hexdigest(),tuple((m['messageId'],m['sku']) for m in messages))
    else:feed=await api.prepare(subject,region,market,messages)
    if not state.get('feed_id') and state.get('document_id'):
        now=time.time()
        # Missing legacy timestamps are treated as stale. Only unsubmitted work
        # can renew a document; a durable submit intent above blocks replay.
        expiry=state.get('document_expires_at')
        url_expiry=state.get('upload_url_expires_at')
        stale=(not isinstance(expiry,(int,float)) or expiry<=now or
               (not state.get('uploaded') and (not isinstance(url_expiry,(int,float)) or url_expiry<=now)))
        if stale:
            for key in ('document_id','url','uploaded','document_created_at','document_expires_at','upload_url_expires_at'):
                state.pop(key,None)
            store.checkpoint(job,state)
    if not state.get('document_id'):
        created_started_at=time.time()
        doc=await api.create_document(subject,feed,before_send=lambda:store.guard(job))
        state.update(document_id=doc.document_id,url=doc.url,sha256=feed.sha256,
                     document_created_at=created_started_at,document_expires_at=created_started_at+DOCUMENT_LIFETIME,
                     upload_url_expires_at=created_started_at+UPLOAD_URL_LIFETIME,submission_state='not_submitted')
        store.checkpoint(job,state)
    if not state.get('uploaded'):
        await api.upload(subject,feed,FeedDocument(state['document_id'],feed.sha256,state['url']))
        state['uploaded']=True;store.checkpoint(job,state)
    if not state.get('feed_id'):
        submit_started=False
        def submit_guard():
            nonlocal submit_started
            store.guard(job)
            if state['document_expires_at']<=time.time():raise Retryable('bulk_document_expired_before_submit',1)
            wait=reserve_window(store.engine,'JSON_LISTINGS_FEED:company:'+feed.company)
            if wait:raise Retryable('json_feed_rolling_window',wait)
            before_send()
            state.update(submission_state='submitting',submit_intent_at=time.time())
            store.checkpoint(job,state)
            submit_started=True
        try:
            submitted=await api.submit(subject,feed,UploadedFeed(state['document_id'],feed.sha256),before_send=submit_guard)
        except (Retryable,Rejected):
            # Only the gateway's definite rejection class can clear an intent.
            if submit_started:
                state['submission_state']='not_submitted'
                store.checkpoint(job,state)
            raise
        except UncertainWrite:
            if submit_started:
                state['submission_state']='uncertain'
                store.checkpoint(job,state)
            raise
        state.update(feed_id=submitted.feed_id,submission_state='accepted')
        state.pop('url',None);state.pop('validated',None)
        store.checkpoint(job,state)
        return 'submitted',{'feed_id':submitted.feed_id,'verified':False},30,'reconcile'
    submission=FeedSubmission(state['feed_id'],state['document_id'],feed.sha256)
    status=await api.get_status(subject,feed,submission)
    if not status.terminal:return 'submitted',{'feed_id':submission.feed_id,'processing_status':status.processing_status},60,'reconcile'
    if 'outcomes' not in state:
        processed=await api.get_result(subject,feed,submission,status)
        state.update(_bounded_report(processed))
        store.checkpoint(job,state)
    verified=state.setdefault('verified',[])
    by_id={m['messageId']:m for m in messages}
    for outcome in state['outcomes']:
        if outcome['state']!='accepted' or outcome['message_id'] in verified:continue
        message=by_id[outcome['message_id']]
        live=await gateway.get_listing(subject,{'region':region,'marketplace_id':market,'sku':message['sku']})
        if matches(live.get('attributes',{}),message['patches']):
            verified.append(outcome['message_id']);store.checkpoint(job,state)
    outcomes=[{**o,'sku':by_id[o['message_id']]['sku'],
               'state':'verified' if o['message_id'] in verified else o['state'],
               'next_action':'none' if o['message_id'] in verified else o.get('next_action','reconcile')}
              for o in state['outcomes']]
    result={'feed_id':submission.feed_id,'outcomes':outcomes,'retry_message_ids':[o['message_id'] for o in outcomes if o['state']=='invalid'],
            'verified_count':len(verified),'summary':state.get('report_summary',{}),'feed_issues':state.get('feed_issues',[]),
            'report_evidence_truncated':state.get('report_evidence_truncated',False)}
    if any(o['state']=='unknown' for o in outcomes):return 'needs_reconciliation',result,0,None
    if any(o['state']=='accepted' for o in outcomes):return 'submitted',result,30,'reconcile'
    return ('failed' if any(o['state']=='invalid' for o in outcomes) else 'succeeded'),result,0,None
