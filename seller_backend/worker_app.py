"""Private Cloud Run endpoint for service-account-authenticated tasks and ticks."""
import os
import re
import time
import httpx
from sqlalchemy import select
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.responses import JSONResponse
from .worker import Worker
from .policies import Policies
from .dispatch import Dispatcher,CloudTasksSender
from .store import Store,jobs,runtime


def build_worker_app(store,gateway,verifier,service_account,sender=None):
    worker=Worker(store,gateway);policies=Policies(store)
    from .ads_rules import AdsRules
    from .listing_rules import ListingRules
    from .budget_rules import BudgetRules
    budget_rules=BudgetRules(store)
    ads_rules=AdsRules(store);listing_rules=ListingRules(store)
    async def authenticate(request):
        header=request.headers.get('authorization','')
        if not header.startswith('Bearer '):return JSONResponse({'error':'authentication_required'},status_code=401)
        token=await verifier.verify_token(header[7:])
        if not token:return JSONResponse({'error':'invalid_token'},status_code=401)
        claims=token.claims or {}
        if claims.get('email')!=service_account or claims.get('email_verified') is not True:
            return JSONResponse({'error':'wrong_service_identity'},status_code=403)
        return None

    async def run_task(request):
        denied=await authenticate(request)
        if denied is not None:return denied
        if int(request.headers.get('content-length','0'))>4096:return JSONResponse({'error':'request_too_large'},status_code=413)
        try:
            data=await request.json()
            if not isinstance(data,dict) or set(data)!={'job_id'} or not isinstance(data['job_id'],str) or not re.fullmatch(r'[a-f0-9]{32}',data['job_id']):raise ValueError()
        except Exception:return JSONResponse({'error':'invalid_task'},status_code=400)
        result=await worker.run(data['job_id'])
        if result['status']=='idle':
            with store.engine.connect() as db:
                waiting=db.execute(select(jobs.c.status,runtime.c.next_at).join(runtime,runtime.c.job_id==jobs.c.id).where(jobs.c.id==data['job_id'])).first()
            if waiting and waiting[0] in {'queued','submitted'} and waiting[1]>time.time():
                return JSONResponse({'status':'not_due'},status_code=503)
        if sender is not None:await Dispatcher(store,sender).run()
        return JSONResponse(result)

    async def tick(request):
        denied=await authenticate(request)
        if denied is not None:return denied
        store.heartbeat('worker')
        recovered=store.recover_expired()
        planned=policies.schedule()+ads_rules.schedule()+budget_rules.schedule()
        planned+=await listing_rules.schedule(gateway,limit=5)
        published=await Dispatcher(store,sender).run() if sender is not None else {'configured':False}
        return JSONResponse({'planned':len(planned),'recovered':recovered,'dispatch':published})

    from .security import SecurityMiddleware,install_safe_logging
    install_safe_logging()
    return SecurityMiddleware(Starlette(routes=[Route('/tasks/run',run_task,methods=['POST']),Route('/scheduler/tick',tick,methods=['POST'])]))


def create_app():
    from .app import Config,JWTVerifier
    from .gateway import Gateway
    config=Config.environment();store=Store.from_environment()
    worker_url=os.environ['WORKER_BASE_URL'].rstrip('/')
    account=os.environ['TASK_SERVICE_ACCOUNT']
    auth=Config(base_url=worker_url,issuer='https://accounts.google.com',audience=worker_url,jwks_url='https://www.googleapis.com/oauth2/v3/certs')
    class Sender:
        async def send(self,row):
            async with httpx.AsyncClient(timeout=20,trust_env=False) as client:
                sender=CloudTasksSender(client,os.environ['GCP_PROJECT_ID'],os.environ['GCP_REGION'],os.environ['TASK_QUEUE'],worker_url,account)
                await sender.send(row)
    return build_worker_app(store,Gateway(store,config),JWTVerifier(auth),account,Sender())
