"""Transactional storage. PostgreSQL in production; SQLite for local tests."""
import hashlib
import json
import secrets
import time
from sqlalchemy import (create_engine, MetaData, Table, Column, String, Boolean,
                        Text, Float, select, update, insert, delete, UniqueConstraint, func)
from sqlalchemy.exc import IntegrityError
from cryptography.fernet import Fernet

meta = MetaData()
identities = Table('identities', meta, Column('subject',String(255),primary_key=True),
    Column('company',String(100),nullable=False), Column('admin',Boolean,nullable=False))
companies = Table('companies',meta,Column('id',String(100),primary_key=True),
    Column('enabled',Boolean,nullable=False),Column('policy_version',String(64),nullable=False))
connections = Table('connections',meta,Column('id',String(64),primary_key=True),
    Column('company',String(100),nullable=False),Column('provider',String(20),nullable=False),
    Column('region',String(10),nullable=False),Column('external_id',String(255),nullable=False),
    Column('secret',Text,nullable=False),Column('active',Boolean,nullable=False),
    UniqueConstraint('provider','region','external_id'))
states = Table('oauth_states',meta,Column('hash',String(64),primary_key=True),
    Column('subject',String(255),nullable=False),Column('provider',String(20),nullable=False),
    Column('region',String(10),nullable=False),Column('expires',Float,nullable=False),Column('used',Boolean,nullable=False))
jobs = Table('jobs',meta,Column('id',String(64),primary_key=True),Column('company',String(100),nullable=False),
    Column('kind',String(100),nullable=False),Column('payload',Text,nullable=False),Column('dedup',String(255),nullable=False),
    Column('autonomous',Boolean,nullable=False),Column('policy_version',String(64),nullable=False),
    Column('status',String(30),nullable=False),Column('lease',String(64)),Column('lease_until',Float),
    Column('result',Text),Column('created',Float,nullable=False),UniqueConstraint('company','dedup'))
costs = Table('costs',meta,Column('id',String(64),primary_key=True),Column('company',String(100),nullable=False),
    Column('marketplace',String(10),nullable=False),Column('sku',String(255),nullable=False),
    Column('currency',String(3),nullable=False),Column('landed_cost',String(100),nullable=False),
    UniqueConstraint('company','marketplace','sku'))
audit = Table('audit',meta,Column('id',String(64),primary_key=True),Column('company',String(100),nullable=False),
    Column('subject',String(255),nullable=False),Column('action',String(100),nullable=False),Column('created',Float,nullable=False))
quotas = Table('quota_buckets',meta,Column('key',String(500),primary_key=True),
    Column('tokens',Float,nullable=False),Column('updated',Float,nullable=False))
market_cache = Table('marketplace_cache',meta,Column('id',String(64),primary_key=True),
    Column('company',String(100),nullable=False),Column('region',String(10),nullable=False),
    Column('seller_id',String(255),nullable=False),
    Column('payload',Text,nullable=False),Column('expires',Float,nullable=False),UniqueConstraint('company','region','seller_id'))
seller_marketplaces = Table('seller_marketplaces',meta,Column('company',String(100),primary_key=True),
    Column('marketplace_id',String(100),primary_key=True),
    Column('region',String(10),nullable=False),Column('seller_id',String(255),nullable=False))
worker_heartbeat = Table('worker_heartbeat',meta,Column('service',String(64),primary_key=True),
    Column('ticked_at',Float,nullable=False))
runtime = Table('job_runtime',meta,Column('job_id',String(64),primary_key=True),
    Column('subject',String(255),nullable=False),Column('attempts',Float,nullable=False),
    Column('next_at',Float,nullable=False),Column('write_started',Boolean,nullable=False),
    Column('phase',String(30),nullable=False),Column('generation',Float,nullable=False))
outbox = Table('task_outbox',meta,Column('id',String(64),primary_key=True),
    Column('job_id',String(64),nullable=False),Column('generation',Float,nullable=False),
    Column('due',Float,nullable=False),Column('status',String(30),nullable=False),
    UniqueConstraint('job_id','generation'))
price_rules = Table('price_rules',meta,Column('id',String(64),primary_key=True),
    Column('company',String(100),nullable=False),Column('subject',String(255),nullable=False),
    Column('marketplace',String(10),nullable=False),Column('sku',String(255),nullable=False),
    Column('body',Text,nullable=False),Column('version',String(64),nullable=False),
    Column('next_at',Float,nullable=False),Column('enabled',Boolean,nullable=False),
    UniqueConstraint('company','marketplace','sku'))
job_events = Table('job_events',meta,Column('id',String(64),primary_key=True),
    Column('job_id',String(64),nullable=False),Column('event',String(50),nullable=False),
    Column('evidence',Text,nullable=False),Column('created',Float,nullable=False))
ads_bindings = Table('ads_profile_bindings',meta,Column('id',String(64),primary_key=True),
    Column('company',String(100),nullable=False),Column('region',String(10),nullable=False),
    Column('profile_id',String(100),nullable=False),Column('marketplace_id',String(100),nullable=False),
    Column('currency',String(3),nullable=False),Column('seller_id',String(255),nullable=False),
    UniqueConstraint('region','profile_id'))
operation_state = Table('operation_state',meta,Column('job_id',String(64),primary_key=True),Column('secret',Text,nullable=False))
window_events = Table('window_events',meta,Column('id',String(64),primary_key=True),Column('key',String(500),nullable=False,index=True),Column('created',Float,nullable=False))


class Store:
    def __init__(self, url, encryption_key=None, *, vault=None):
        self.engine=create_engine(url, pool_pre_ping=True)
        self.cipher=vault if vault is not None else Fernet(encryption_key)

    @classmethod
    def from_environment(cls):
        import os
        from .security import token_vault_from_environment
        return cls(os.environ['DATABASE_URL'],vault=token_vault_from_environment())

    def initialize(self):
        from .migrations import upgrade
        upgrade(self.engine)

    def provision(self, subject, company, admin=False):
        if not subject or not company: raise ValueError('Subject and company required')
        with self.engine.begin() as db:
            old=db.execute(select(identities).where(identities.c.subject==subject)).mappings().first()
            if old:
                if old['company']!=company or old['admin']!=admin: raise ValueError('Identity already provisioned')
                return
            if not db.execute(select(companies).where(companies.c.id==company)).first():
                db.execute(insert(companies).values(id=company,enabled=True,policy_version=secrets.token_hex(16)))
            db.execute(insert(identities).values(subject=subject,company=company,admin=admin))

    def identity(self, subject):
        with self.engine.connect() as db:
            row=db.execute(select(identities).where(identities.c.subject==subject)).mappings().first()
        if not row: raise PermissionError('Identity is not provisioned')
        return dict(row)

    def record(self, db, subject, company, action):
        db.execute(insert(audit).values(id=secrets.token_hex(16),subject=subject,company=company,action=action,created=time.time()))

    def connect(self, subject, provider, region, external_id, refresh):
        who=self.identity(subject)
        if provider not in {'seller','ads'} or region not in {'NA','EU','FE'}: raise ValueError('Invalid connection')
        if not external_id or not refresh: raise ValueError('Empty connection data')
        company=who['company']
        with self.engine.begin() as db:
            old=db.execute(select(connections).where(connections.c.company==company,connections.c.provider==provider,connections.c.region==region,connections.c.external_id==external_id)).mappings().first()
            values=dict(external_id=external_id,secret=self.cipher.encrypt(refresh.encode()).decode(),active=True)
            if old: db.execute(update(connections).where(connections.c.id==old['id']).values(**values))
            else: db.execute(insert(connections).values(id=secrets.token_hex(16),company=company,provider=provider,region=region,**values))
            self.record(db,subject,company,'connection.saved')
            db.execute(delete(market_cache).where(market_cache.c.company==company,market_cache.c.region==region,market_cache.c.seller_id==external_id))

    def connections(self, subject):
        company=self.identity(subject)['company']
        with self.engine.connect() as db:
            return [dict(r) for r in db.execute(select(connections.c.provider,connections.c.region,connections.c.external_id,connections.c.active).where(connections.c.company==company)).mappings()]

    def token(self, subject, provider, region, seller_id=None):
        company=self.identity(subject)['company']
        with self.engine.connect() as db:
            query=select(connections.c.secret).where(connections.c.company==company,connections.c.provider==provider,connections.c.region==region,connections.c.active==True)
            if seller_id is not None: query=query.where(connections.c.external_id==seller_id)
            rows=db.execute(query).all()
        if not rows: raise LookupError('Connection unavailable; connect or reconnect')
        if len(rows)>1: raise LookupError('Multiple active connections; seller selection required')
        return self.cipher.decrypt(rows[0][0].encode()).decode()

    def disconnect(self, subject, provider, region, seller_id=None):
        company=self.identity(subject)['company']
        with self.engine.begin() as db:
            query=select(connections.c.id,connections.c.external_id).where(connections.c.company==company,connections.c.provider==provider,connections.c.region==region)
            if seller_id is not None: query=query.where(connections.c.external_id==seller_id)
            rows=db.execute(query).all()
            if len(rows)!=1: raise LookupError('Connection unavailable; connect or reconnect' if not rows else 'Multiple active connections; seller selection required')
            db.execute(update(connections).where(connections.c.id==rows[0][0]).values(active=False,secret=''))
            self.record(db,subject,company,'connection.disconnected')
            db.execute(delete(market_cache).where(market_cache.c.company==company,market_cache.c.region==region,market_cache.c.seller_id==rows[0][1]))

    def _cache_seller(self,db,company,region,seller_id):
        if seller_id is not None:
            row=db.execute(select(connections.c.external_id).where(connections.c.company==company,connections.c.provider=='seller',connections.c.region==region,connections.c.external_id==seller_id,connections.c.active==True)).first()
            if not row: raise LookupError('Seller connection inactive')
            return seller_id
        rows=db.execute(select(connections.c.external_id).where(connections.c.company==company,connections.c.provider=='seller',connections.c.region==region,connections.c.active==True)).all()
        if len(rows)!=1: raise LookupError('Seller connection inactive' if not rows else 'Multiple active sellers; seller selection required')
        return rows[0][0]

    def cached_marketplaces(self,subject,region,seller_id=None):
        company=self.identity(subject)['company']
        with self.engine.connect() as db:
            try: seller=self._cache_seller(db,company,region,seller_id)
            except LookupError: return None
            row=db.execute(select(market_cache.c.payload).where(market_cache.c.company==company,market_cache.c.region==region,market_cache.c.seller_id==seller,market_cache.c.expires>time.time())).first()
            return json.loads(row[0]) if row else None

    def cache_marketplaces(self,subject,region,marketplace_ids,seller_id=None):
        company=self.identity(subject)['company']
        with self.engine.begin() as db:
            seller=self._cache_seller(db,company,region,seller_id)
            db.execute(delete(market_cache).where(market_cache.c.company==company,market_cache.c.region==region,market_cache.c.seller_id==seller))
            db.execute(insert(market_cache).values(id=secrets.token_hex(16),company=company,region=region,seller_id=seller,payload=json.dumps(marketplace_ids),expires=time.time()+300))

    def record_seller_marketplaces(self,subject,region,seller_id,marketplace_ids):
        company=self.identity(subject)['company']
        if region not in {'NA','EU','FE'} or not isinstance(seller_id,str) or not seller_id: raise ValueError('Invalid seller marketplace mapping')
        clean=[]
        for m in marketplace_ids:
            if not isinstance(m,str) or not m or len(m)>100: raise ValueError('Invalid marketplace identifier')
            clean.append(m)
        with self.engine.begin() as db:
            active=db.execute(select(connections.c.id).where(connections.c.company==company,connections.c.provider=='seller',connections.c.region==region,connections.c.external_id==seller_id,connections.c.active==True)).first()
            if not active: raise LookupError('Seller connection inactive')
            db.execute(delete(seller_marketplaces).where(seller_marketplaces.c.company==company,seller_marketplaces.c.region==region,seller_marketplaces.c.seller_id==seller_id))
            for m in clean:
                db.execute(insert(seller_marketplaces).values(company=company,region=region,seller_id=seller_id,marketplace_id=m))

    def resolve_seller(self,subject,region,marketplace_id):
        company=self.identity(subject)['company']
        with self.engine.connect() as db:
            row=db.execute(select(seller_marketplaces.c.seller_id).where(seller_marketplaces.c.company==company,seller_marketplaces.c.region==region,seller_marketplaces.c.marketplace_id==marketplace_id)).first()
        return row[0] if row else None

    def heartbeat(self,service='worker'):
        with self.engine.begin() as db:
            db.execute(delete(worker_heartbeat).where(worker_heartbeat.c.service==service))
            db.execute(insert(worker_heartbeat).values(service=service,ticked_at=time.time()))

    def last_heartbeat(self,service='worker'):
        with self.engine.connect() as db:
            row=db.execute(select(worker_heartbeat.c.ticked_at).where(worker_heartbeat.c.service==service)).first()
        return row[0] if row else None

    def issue_state(self,subject,provider,region):
        from .quota import reserve
        from .errors import Retryable
        if (not isinstance(provider,str) or provider not in {'seller','ads'} or
                not isinstance(region,str) or region not in {'NA','EU','FE'}):
            raise ValueError('Invalid connection scope')
        company=self.identity(subject)['company']
        now=time.time()
        company_key=hashlib.sha256(company.encode()).hexdigest()
        delay=reserve(self.engine,[
            (f'seller-oauth-state:company:{company_key}:{provider}',1/30,5),
            ('seller-oauth-state:app',1,60)],now)
        if delay>0:raise Retryable('seller_oauth_state_rate_limited',delay)
        state=secrets.token_urlsafe(32)
        with self.engine.begin() as db:
            expired=list(db.scalars(select(states.c.hash).where(states.c.subject==subject,states.c.expires<=now)
                .order_by(states.c.expires,states.c.hash).limit(100).with_for_update(skip_locked=True)))
            if expired:
                db.execute(delete(states).where(states.c.hash.in_(expired),states.c.subject==subject,states.c.expires<=now))
            db.execute(insert(states).values(hash=hashlib.sha256(state.encode()).hexdigest(),subject=subject,provider=provider,region=region,expires=now+600,used=False))
        return state

    def consume_state(self,state,provider):
        key=hashlib.sha256(state.encode()).hexdigest()
        with self.engine.begin() as db:
            row=db.execute(select(states).where(states.c.hash==key,states.c.provider==provider,states.c.used==False,states.c.expires>time.time()).with_for_update()).mappings().first()
            if not row: raise ValueError('Invalid, expired or used state')
            changed=db.execute(update(states).where(states.c.hash==key,states.c.used==False).values(used=True))
            if changed.rowcount!=1: raise ValueError('State already consumed')
            return dict(row)

    def set_enabled(self,subject,enabled):
        company=self.identity(subject)['company']
        with self.engine.begin() as db:
            db.execute(update(companies).where(companies.c.id==company).values(enabled=enabled,policy_version=secrets.token_hex(16)))
            self.record(db,subject,company,'automation.enabled' if enabled else 'automation.paused')

    def enqueue(self,subject,kind,payload,dedup,autonomous=False):
        company=self.identity(subject)['company']
        body=json.dumps(payload,sort_keys=True,separators=(',',':'),allow_nan=False)
        if not dedup or len(dedup)>255 or len(body)>100000: raise ValueError('Invalid job')
        def existing(db):
            old=db.execute(select(jobs).where(jobs.c.company==company,jobs.c.dedup==dedup)).mappings().first()
            if old:
                if old['payload']!=body or old['kind']!=kind or old['autonomous']!=autonomous: raise ValueError('Idempotency key reused with different request')
                return old['id']
        try:
            with self.engine.begin() as db:
                prior=existing(db)
                if prior: return prior
                policy=db.execute(select(companies).where(companies.c.id==company).with_for_update()).mappings().one()
                if autonomous and not policy['enabled']: raise ValueError('Automation paused')
                jobid=secrets.token_hex(16)
                db.execute(insert(jobs).values(id=jobid,company=company,kind=kind,payload=body,dedup=dedup,autonomous=autonomous,policy_version=policy['policy_version'],status='queued',created=time.time()))
                db.execute(insert(runtime).values(job_id=jobid,subject=subject,attempts=0,next_at=0,write_started=False,phase='execute',generation=0))
                db.execute(insert(outbox).values(id=secrets.token_hex(16),job_id=jobid,generation=0,due=time.time(),status='pending'))
                self.record(db,subject,company,'job.queued')
                return jobid
        except IntegrityError:
            with self.engine.connect() as db:
                prior=existing(db)
                if prior: return prior
            raise

    def jobs(self,subject):
        company=self.identity(subject)['company']
        with self.engine.connect() as db:
            return [dict(r) for r in db.execute(select(jobs.c.id,jobs.c.kind,jobs.c.status,jobs.c.result,jobs.c.created).where(jobs.c.company==company).order_by(jobs.c.created.desc()).limit(100)).mappings()]

    def claim(self,jobid=None):
        self.recover_expired()
        with self.engine.begin() as db:
            query=select(jobs).join(runtime,runtime.c.job_id==jobs.c.id).where(jobs.c.status.in_(['queued','submitted']),runtime.c.next_at<=time.time())
            if jobid is not None: query=query.where(jobs.c.id==jobid)
            rows=db.execute(query.order_by(jobs.c.created).limit(100).with_for_update(skip_locked=True)).mappings().all()
            for row in rows:
                policy=db.execute(select(companies).where(companies.c.id==row['company']).with_for_update()).mappings().one()
                phase=db.scalar(select(runtime.c.phase).where(runtime.c.job_id==row['id']))
                if row['autonomous'] and phase!='reconcile' and (not policy['enabled'] or policy['policy_version']!=row['policy_version']):
                    db.execute(update(jobs).where(jobs.c.id==row['id']).values(status='blocked'))
                    continue
                lease=secrets.token_hex(16)
                changed=db.execute(update(jobs).where(jobs.c.id==row['id'],jobs.c.status==row['status']).values(status='running',lease=lease,lease_until=time.time()+120))
                if changed.rowcount==1:
                    db.execute(update(runtime).where(runtime.c.job_id==row['id']).values(attempts=runtime.c.attempts+1,write_started=False))
                    extra=db.execute(select(runtime).where(runtime.c.job_id==row['id'])).mappings().one()
                    return {**dict(row),'payload':json.loads(row['payload']),'lease':lease,'runtime':dict(extra)}
        return None

    def recover_expired(self):
        now=time.time();count=0
        with self.engine.begin() as db:
            rows=db.execute(select(jobs.c.id,jobs.c.kind,runtime.c.write_started,runtime.c.phase,runtime.c.attempts).join(runtime,runtime.c.job_id==jobs.c.id).where(jobs.c.status=='running',jobs.c.lease_until<now).with_for_update(skip_locked=True)).mappings().all()
            for row in rows:
                phase=row['phase']
                known_feed=False
                if row['write_started'] and row['kind']=='bulk_feed':
                    secret=db.scalar(select(operation_state.c.secret).where(operation_state.c.job_id==row['id']))
                    try:
                        saved=json.loads(self.cipher.decrypt(secret.encode())) if secret else {}
                        known_feed=(saved.get('submission_state')=='accepted' and isinstance(saved.get('feed_id'),str) and bool(saved['feed_id']))
                    except Exception:
                        known_feed=False  # Corrupt/unknown saga never permits another mutation.
                    if known_feed:phase='reconcile'
                if known_feed:status='submitted' if row['attempts']<120 else 'needs_reconciliation'
                elif row['write_started']:status='needs_reconciliation'
                elif row['attempts']>=(120 if row['phase']=='reconcile' else 6):status='needs_reconciliation' if row['phase']=='reconcile' else 'failed'
                else:status='submitted' if row['phase']=='reconcile' else 'queued'
                changed=db.execute(update(jobs).where(jobs.c.id==row['id'],jobs.c.status=='running',jobs.c.lease_until<now).values(status=status,lease=None,lease_until=None))
                if changed.rowcount!=1:continue
                count+=1
                if status in {'queued','submitted'}:
                    db.execute(update(runtime).where(runtime.c.job_id==row['id']).values(next_at=now,generation=runtime.c.generation+1,write_started=False,phase=phase))
                    generation=db.scalar(select(runtime.c.generation).where(runtime.c.job_id==row['id']))
                    db.execute(insert(outbox).values(id=secrets.token_hex(16),job_id=row['id'],generation=generation,due=now,status='pending'))
                db.execute(insert(job_events).values(id=secrets.token_hex(16),job_id=row['id'],event='lease_recovered',evidence=json.dumps({'status':status}),created=now))
        return count

    def complete(self,jobid,lease,result):
        with self.engine.begin() as db:
            changed=db.execute(update(jobs).where(jobs.c.id==jobid,jobs.c.lease==lease,jobs.c.status=='running',jobs.c.lease_until>=time.time()).values(status='succeeded',result=json.dumps(result,allow_nan=False)))
            if changed.rowcount!=1: raise ValueError('Invalid or expired lease')

    def get_job(self,subject,jobid):
        company=self.identity(subject)['company']
        with self.engine.connect() as db:
            row=db.execute(select(jobs).where(jobs.c.id==jobid,jobs.c.company==company)).mappings().first()
        if not row: raise LookupError('Job unavailable')
        return dict(row)

    def guard(self,job,mark_write=False):
        from .errors import Blocked
        with self.engine.begin() as db:
            row=db.execute(select(jobs).where(jobs.c.id==job['id'],jobs.c.lease==job['lease'],jobs.c.status=='running',jobs.c.lease_until>=time.time()).with_for_update()).mappings().first()
            if not row: raise Blocked('lease_expired')
            actor=db.execute(select(identities).where(identities.c.subject==job['runtime']['subject'],identities.c.company==row['company'])).first()
            if not actor: raise Blocked('identity_revoked')
            company=db.execute(select(companies).where(companies.c.id==row['company']).with_for_update()).mappings().one()
            reconciling=(job['runtime']['phase']=='reconcile' and row['kind'] in {'listing_patch','bulk_feed','ads_update','ads_create'})
            if row['autonomous'] and not reconciling and (not company['enabled'] or company['policy_version']!=row['policy_version']): raise Blocked('policy_changed_or_paused')
            provider='ads' if row['kind'].startswith('ads_') else 'seller'
            if row['kind']=='family_operation':
                from .contract_catalog import get as family_entry
                provider=family_entry(job['payload'].get('group'),job['payload'].get('operation'))['provider']
            grantless=False
            if row['kind']=='family_operation':
                from .grantless_family import job_is_grantless
                grantless=job_is_grantless(job['payload'])
            if grantless:
                if not actor.admin: raise Blocked('operator_authority_revoked')
            else:
                connection=db.execute(select(connections).where(connections.c.company==row['company'],connections.c.provider==provider,connections.c.region==job['payload'].get('region'),connections.c.active==True)).first()
                if not connection: raise Blocked('connection_revoked')
            if mark_write: db.execute(update(runtime).where(runtime.c.job_id==job['id']).values(write_started=True))

    def finish(self,job,status,result,delay=0,phase=None):
        if status not in {'succeeded','submitted','queued','failed','blocked','needs_reconciliation'}: raise ValueError('Invalid job state')
        with self.engine.begin() as db:
            changed=db.execute(update(jobs).where(jobs.c.id==job['id'],jobs.c.lease==job['lease'],jobs.c.status=='running',jobs.c.lease_until>=time.time()).values(status=status,result=json.dumps(result,allow_nan=False),lease=None,lease_until=None))
            if changed.rowcount!=1: raise ValueError('Invalid or expired lease')
            db.execute(insert(job_events).values(id=secrets.token_hex(16),job_id=job['id'],event=status,evidence=json.dumps(result,allow_nan=False),created=time.time()))
            values={'next_at':time.time()+max(0,delay),'write_started':False}
            if phase is not None: values['phase']=phase
            if status in {'submitted','queued'}:
                values['generation']=runtime.c.generation+1
            db.execute(update(runtime).where(runtime.c.job_id==job['id']).values(**values))
            if status in {'submitted','queued'}:
                generation=db.scalar(select(runtime.c.generation).where(runtime.c.job_id==job['id']))
                db.execute(insert(outbox).values(id=secrets.token_hex(16),job_id=job['id'],generation=generation,due=values['next_at'],status='pending'))

    def evidence(self,job,event,details):
        with self.engine.begin() as db:
            active=db.execute(select(jobs.c.id).where(jobs.c.id==job['id'],jobs.c.status=='running',jobs.c.lease==job['lease'],jobs.c.lease_until>=time.time())).first()
            if not active:raise ValueError('Invalid or expired lease')
            db.execute(insert(job_events).values(id=secrets.token_hex(16),job_id=job['id'],event=event,evidence=json.dumps(details,allow_nan=False),created=time.time()))

    def history(self,subject,jobid):
        self.get_job(subject,jobid)
        with self.engine.connect() as db:
            return [{**dict(r),'evidence':json.loads(r['evidence'])} for r in db.execute(select(job_events).where(job_events.c.job_id==jobid).order_by(job_events.c.created).limit(100)).mappings()]

    def allowed_ads_profiles(self,subject,region):
        company=self.identity(subject)['company']
        with self.engine.connect() as db:
            active=set(db.scalars(select(connections.c.external_id).where(connections.c.company==company,connections.c.provider=='seller',connections.c.region==region,connections.c.active==True)))
            rows=db.execute(select(ads_bindings).where(ads_bindings.c.company==company,ads_bindings.c.region==region)).mappings().all()
        return {r['profile_id']:dict(r) for r in rows if r['seller_id'] in active}

    def bind_ads_profile(self,subject,region,profile_id,marketplace_id,currency,seller_id):
        company=self.identity(subject)['company']
        with self.engine.begin() as db:
            active=db.execute(select(connections).where(connections.c.company==company,connections.c.provider=='seller',connections.c.region==region,connections.c.external_id==seller_id,connections.c.active==True)).first()
            if not active:raise PermissionError('Matching seller connection required')
            old=db.execute(select(ads_bindings).where(ads_bindings.c.region==region,ads_bindings.c.profile_id==str(profile_id))).mappings().first()
            if old:
                if (old['company'],old['marketplace_id'],old['currency'],old['seller_id'])!=(company,marketplace_id,currency,seller_id):raise PermissionError('Profile already mapped to a different account')
                return
            db.execute(insert(ads_bindings).values(id=secrets.token_hex(16),company=company,region=region,profile_id=str(profile_id),marketplace_id=marketplace_id,currency=currency,seller_id=seller_id))
            self.record(db,subject,company,'ads_profile.verified_and_bound')

    def saga(self,job):
        with self.engine.connect() as db:row=db.execute(select(operation_state.c.secret).where(operation_state.c.job_id==job['id'])).first()
        return json.loads(self.cipher.decrypt(row[0].encode())) if row else {}

    def checkpoint(self,job,state):
        secret=self.cipher.encrypt(json.dumps(state,allow_nan=False).encode()).decode()
        with self.engine.begin() as db:
            valid=db.execute(select(jobs.c.id).where(jobs.c.id==job['id'],jobs.c.lease==job['lease'],jobs.c.status=='running',jobs.c.lease_until>=time.time()).with_for_update()).first()
            if not valid:raise ValueError('Invalid lease')
            old=db.execute(select(operation_state).where(operation_state.c.job_id==job['id'])).first()
            if old:db.execute(update(operation_state).where(operation_state.c.job_id==job['id']).values(secret=secret))
            else:db.execute(insert(operation_state).values(job_id=job['id'],secret=secret))
