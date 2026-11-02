"""Transactional outbox publisher; deterministic Cloud Tasks task names."""
import base64
import json
import logging
import re
import time
from datetime import datetime,timezone
from urllib.parse import urlsplit
from sqlalchemy import select,update,or_,and_
from .store import outbox


class Dispatcher:
    def __init__(self,store,sender):self.store=store;self.sender=sender

    async def run(self,limit=50):
        result={'sent':0,'retry':0}
        for _ in range(limit):
            now=time.time()
            with self.store.engine.begin() as db:
                ready=or_(outbox.c.status=='pending',and_(outbox.c.status.in_(['sending','retry']),outbox.c.due<=now))
                row=db.execute(select(outbox).where(ready).order_by(outbox.c.due).limit(1).with_for_update(skip_locked=True)).mappings().first()
                if not row:break
                changed=db.execute(update(outbox).where(outbox.c.id==row['id'],outbox.c.status==row['status'],outbox.c.due==row['due']).values(status='sending',due=now+60))
                if changed.rowcount!=1:continue
                item=dict(row)
            try:await self.sender.send(item);state='sent';result['sent']+=1
            except Exception as exc:
                state='retry';result['retry']+=1
                status = getattr(getattr(exc, 'response', None), 'status_code', None)
                logging.getLogger(__name__).warning('outbox_send_failed job=%s generation=%s error=%s status=%s',item['job_id'],item['generation'],type(exc).__name__,status)
            with self.store.engine.begin() as db:
                db.execute(update(outbox).where(outbox.c.id==item['id'],outbox.c.status=='sending',outbox.c.due==now+60).values(status=state,due=now+30))
        if result['sent'] or result['retry']:
            logging.getLogger(__name__).warning('outbox_dispatch sent=%s retry=%s',result['sent'],result['retry'])
        return result


class CloudTasksSender:
    def __init__(self,client,project,region,queue,worker_url,service_account):
        if not all(re.fullmatch(r'[a-zA-Z0-9_-]+',v) for v in [project,region,queue]):raise ValueError('Invalid Cloud Tasks resource name')
        url=urlsplit(worker_url)
        if url.scheme!='https' or not url.hostname or url.username or url.password or url.query or url.fragment or url.path not in {'','/'}:raise ValueError('Worker base HTTPS URL required')
        if not service_account.endswith('.iam.gserviceaccount.com'):raise ValueError('Dedicated service account required')
        self.client=client;self.parent=f'projects/{project}/locations/{region}/queues/{queue}'
        self.worker=worker_url.rstrip('/');self.account=service_account

    async def send(self,row):
        # Fixed metadata endpoint: never accept a caller-supplied token-source URL.
        try:
            token=await self.client.get('http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token',headers={'Metadata-Flavor':'Google'})
        except Exception as exc:
            _st = getattr(getattr(exc, 'response', None), 'status_code', None)
            logging.getLogger(__name__).warning('outbox_send_step_failed step=metadata status=%s error=%s', _st, type(exc).__name__)
            raise
        try:
            token.raise_for_status();access=token.json()['access_token']
            name=self.parent+'/tasks/job-'+row['job_id']+'-g'+str(int(row['generation']))
            data={'task':{'name':name,'scheduleTime':datetime.fromtimestamp(max(time.time(),row['due']),timezone.utc).isoformat(),
              'httpRequest':{'httpMethod':'POST','url':self.worker+'/tasks/run','headers':{'Content-Type':'application/json'},
                'body':base64.b64encode(json.dumps({'job_id':row['job_id']}).encode()).decode(),
                'oidcToken':{'serviceAccountEmail':self.account,'audience':self.worker}}}}
            response=await self.client.post('https://cloudtasks.googleapis.com/v2/'+self.parent+'/tasks',headers={'Authorization':'Bearer '+access},json=data)
            if response.status_code!=409:response.raise_for_status()
        except Exception as exc:
            _st = getattr(getattr(exc, 'response', None), 'status_code', None)
            _body = ''
            try:
                _body = getattr(exc, 'response', None).text[:300] if getattr(exc, 'response', None) is not None else ''
            except Exception:
                _body = ''
            logging.getLogger(__name__).warning('outbox_send_step_failed step=cloudtasks status=%s error=%s body=%s', _st, type(exc).__name__, _body)
            raise
