"""Authenticated remote MCP application and Amazon OAuth callbacks."""
import asyncio
import os
import time
import functools
import logging
from dataclasses import dataclass
from typing import Annotated, Literal
from urllib.parse import urlencode, quote
import httpx
import jwt
from jwt import PyJWKClient
from pydantic import AnyHttpUrl, Field
from starlette.requests import Request
from starlette.responses import JSONResponse
from mcp.server.fastmcp import FastMCP
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.transport_security import TransportSecuritySettings
from .amazon import Amazon
from .service import Service, MARKETS
from .quota import reserve
from .gateway import Gateway,validate_patch
from .worker import Worker,fingerprint
from .policies import Policies,PriceRule
from .security import install_safe_logging,SecurityMiddleware
from .errors import ProviderRejected,UnsupportedReportType


@dataclass(frozen=True)
class Config:
    base_url: str
    issuer: str
    audience: str
    jwks_url: str
    seller_id: str = ''
    seller_secret: str = ''
    application_id: str = ''
    ads_id: str = ''
    ads_secret: str = ''
    seller_public: bool = False
    seller_draft: bool = True
    ads_enabled: bool = False
    auth_mode: str = 'external'
    report_download_hosts: tuple[str,...] = ()
    ads_download_hosts: tuple[str,...] = ()

    @classmethod
    def environment(cls):
        mode=os.getenv('MCP_AUTH_MODE','hosted')
        if mode not in {'hosted','external'}:raise ValueError('MCP_AUTH_MODE must be hosted or external')
        base=os.environ['PUBLIC_BASE_URL'].rstrip('/')
        return cls(base_url=base,issuer=base if mode=='hosted' else os.environ['OAUTH_ISSUER'],
            audience=base+'/mcp' if mode=='hosted' else os.environ['OAUTH_AUDIENCE'],jwks_url='' if mode=='hosted' else os.environ['OAUTH_JWKS_URL'],
            seller_id=os.getenv('SP_CLIENT_ID',''),seller_secret=os.getenv('SP_CLIENT_SECRET',''),
            application_id=os.getenv('SP_APPLICATION_ID',''),ads_id=os.getenv('ADS_CLIENT_ID',''),
            ads_secret=os.getenv('ADS_CLIENT_SECRET',''),seller_public=os.getenv('SP_PUBLIC_ENABLED')=='true',
            seller_draft=os.getenv('SP_DRAFT','true')=='true',ads_enabled=os.getenv('ADS_APPROVED')=='true',auth_mode=mode,
            report_download_hosts=tuple(x.strip() for x in os.getenv('REPORT_DOWNLOAD_HOSTS','').split(',') if x.strip()),
            ads_download_hosts=tuple(x.strip() for x in os.getenv('ADS_REPORT_DOWNLOAD_HOSTS','').split(',') if x.strip()))


class JWTVerifier:
    def __init__(self,config):
        self.config=config
        self.keys=PyJWKClient(config.jwks_url,cache_keys=False,lifespan=300)

    async def verify_token(self,token):
        def verify():
            try:
                key=self.keys.get_signing_key_from_jwt(token)
                data=jwt.decode(token,key.key,algorithms=['RS256'],audience=self.config.audience,
                    issuer=self.config.issuer,options={'require':['exp','iat','sub','iss','aud']})
                scope=data.get('scope','')
                if not isinstance(scope,str): return None
                return AccessToken(token=token,client_id=data.get('client_id','external'),subject=data['sub'],
                    scopes=scope.split(),expires_at=data['exp'],resource=self.config.audience,claims=data)
            except Exception:
                return None
        return await asyncio.to_thread(verify)


_DOWNLOAD_PREVIEW_LIMIT = 4000


def _validate_report_request(report_type, region):
    """Fail closed before any report job is created: only backend-known report
    types, in a region that type supports. An unknown type previously passed the
    format check, created a job, reached Amazon, and failed there with a 400."""
    from .seller_ops import REPORT_TYPES as DOWNLOAD_TYPES
    from .report_analytics import REPORT_TYPES as ANALYSIS_TYPES
    if not isinstance(report_type, str) or not isinstance(region, str):
        raise UnsupportedReportType('Unknown report type for region')
    if report_type in DOWNLOAD_TYPES:
        if region not in DOWNLOAD_TYPES[report_type]['regions']:
            raise UnsupportedReportType('Unknown report type for region')
        return
    if report_type in ANALYSIS_TYPES and region in {'NA', 'EU', 'FE'}:
        return
    raise UnsupportedReportType('Unknown report type for region')


def _shape_download_result(result):
    """Shape a report download for model delivery. The result's 'content' string
    is renamed to 'content_preview': a top-level 'content' key collides with the
    MCP content-block convention and ChatGPT renders such results as {} (proven
    by the 00028 run: the server returned a valid 7290-byte response, yet the
    model showed {}). Small contents pass through whole; large ones become a
    line-bounded 4000-char preview with content_truncated=true and byte_count
    for the full size. The internal download (used by report analysis) is
    untouched; only this MCP-facing wrapper applies the shaping."""
    if not isinstance(result, dict) or not isinstance(result.get('content'), str):
        return result
    content = result['content']
    shaped = {k: v for k, v in result.items() if k != 'content'}
    if len(content) <= _DOWNLOAD_PREVIEW_LIMIT:
        shaped['content_preview'] = content
        shaped['content_truncated'] = False
        return shaped
    cut = content[:_DOWNLOAD_PREVIEW_LIMIT]
    newline = cut.rfind('\n')
    shaped['content_preview'] = cut[:newline] if newline > 0 else cut
    shaped['content_truncated'] = True
    return shaped


def worker_execution_status(last_seen, now):
    """Derive honest worker liveness from the scheduler heartbeat.

    The scheduler ticks every minute, so a heartbeat older than 600s means
    the worker has not been seen recently; no heartbeat at all means it
    never reported. Returns (execution_status, seconds_ago_or_None)."""
    if last_seen is None:
        return 'worker_never_seen', None
    age = int(now - last_seen)
    if age <= 600:
        return 'worker_live', age
    return 'worker_stale', age


def build_app(config,store,verifier=None,transport=None,auth_provider=None):
    service=Service(store)
    gateway=Gateway(store,config,transport)
    worker=Worker(store,gateway)
    policies=Policies(store)
    # Clients are opened per Amazon call to avoid cross-loop reuse in job runners.
    if auth_provider is None and config.auth_mode=='hosted':
        from .oauth_server import OAuthProvider,OAuthConfig
        auth_provider=OAuthProvider(store,OAuthConfig.environment(config.base_url),transport)
    auth_kwargs=({'auth_server_provider':auth_provider,'auth':auth_provider.auth_settings()} if auth_provider else {
        'token_verifier':verifier or JWTVerifier(config),
        'auth':AuthSettings(issuer_url=AnyHttpUrl(config.issuer),required_scopes=['seller.manage'],
            resource_server_url=AnyHttpUrl(config.base_url+'/mcp'),validate_token_resource=True)})
    mcp=FastMCP('Amazon Seller',stateless_http=True,json_response=True,**auth_kwargs,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,
            allowed_hosts=[config.base_url.split('://',1)[1]],allowed_origins=[config.base_url]))
    install_safe_logging(known_secrets=(config.seller_secret,config.ads_secret))
    # Exact identity callback must precede the Amazon provider callback wildcard.
    if auth_provider is not None:
        for route in auth_provider.routes():mcp.custom_route(route.path,methods=list(route.methods))(route.endpoint)

    def safe_tool():
        def register(fn):
            if asyncio.iscoroutinefunction(fn):
                @functools.wraps(fn)
                async def wrapped(*args,**kwargs):
                    try:return await fn(*args,**kwargs)
                    except Exception as exc:raise safe_error(exc,fn.__name__) from None
            else:
                @functools.wraps(fn)
                def wrapped(*args,**kwargs):
                    try:return fn(*args,**kwargs)
                    except Exception as exc:raise safe_error(exc,fn.__name__) from None
            return mcp.tool()(wrapped)
        return register

    def safe_error(exc,tool=None):
        from mcp.server.fastmcp.exceptions import ToolError
        from .errors import Retryable,Rejected,Blocked,UncertainWrite
        if isinstance(exc,ProviderRejected):
            details=exc.diagnostics
            message='Amazon rejected the request: HTTP '+str(details['http_status'])+'; classification='+details['provider_error_classification']+'.'
            if 'amazon_request_id' in details:message+=' Amazon request ID: '+details['amazon_request_id']+'.'
            message+=' Classification is based on HTTP status; the specific cause is not established.'
        elif isinstance(exc,UnsupportedReportType):message='Local validation: unsupported_report_type for this region; no report was submitted to Amazon.'
        elif isinstance(exc,Retryable):message='Temporarily unavailable; retry after '+str(round(exc.delay,2))+' seconds.'
        elif isinstance(exc,PermissionError):message='Access denied for this account.'
        elif isinstance(exc,LookupError):message='Requested account resource is unavailable.'
        elif isinstance(exc,UncertainWrite):message='Remote write outcome is uncertain; check job history before retrying.'
        elif isinstance(exc,(Rejected,Blocked)):message='Operation blocked by provider access or account policy; check connection and job status.'
        elif isinstance(exc,ValueError):message='Request validation failed; check the supplied fields and account configuration.'
        else:message='Operation failed safely; consult the administrator and job history.'
        _tool=tool or 'unknown'
        if isinstance(exc,ProviderRejected):
            logging.getLogger(__name__).warning('provider_rejection tool=%s http_status=%s classification=%s amazon_request_id=%s',_tool,details['http_status'],details['provider_error_classification'],details.get('amazon_request_id','unavailable'))
        if isinstance(exc,(Retryable,Rejected,Blocked)):
            _code=getattr(exc,'code',None)
            if _code is None and exc.args and isinstance(exc.args[0],str):_code=exc.args[0]
            if not isinstance(_code,str) or not _code.replace('_','').replace('-','').isalnum() or len(_code)>128:_code='unparsable'
            if _code.startswith('amazon_http_') and _code[len('amazon_http_'):].isdigit():
                logging.getLogger(__name__).warning('tool_failure type=%s tool=%s http_status=%s',type(exc).__name__,_tool,_code[len('amazon_http_'):])
            else:
                logging.getLogger(__name__).warning('tool_failure type=%s tool=%s detail=%s',type(exc).__name__,_tool,_code)
        elif isinstance(exc,ValueError):
            # All ValueError messages on the tool path are constant strings
            # (verified across tool modules); cap length, never log values.
            logging.getLogger(__name__).warning('tool_failure type=%s tool=%s detail=%s',type(exc).__name__,_tool,str(exc)[:128])
        else:
            logging.getLogger(__name__).warning('tool_failure type=%s tool=%s',type(exc).__name__,_tool)
        return ToolError(message)

    def subject():
        token=get_access_token()
        if not token or not token.subject: raise PermissionError('Authenticated subject required')
        store.identity(token.subject)
        return token.subject

    async def request(provider,region,method,path,**kwargs):
        return await gateway.request(subject(),provider,region,method,path,**kwargs)

    async def ensure_market(region,marketplace_id):
        await gateway.ensure_market(subject(),region,marketplace_id)

    from .finance_tools import register_finance_tools
    from .fulfillment_tools import register_fulfillment_tools
    from .maintenance_tools import register_maintenance_tools
    from .onboarding_tools import register_onboarding_tools
    register_finance_tools(safe_tool,subject,gateway)
    register_fulfillment_tools(safe_tool,subject,gateway)
    register_maintenance_tools(safe_tool,subject,store,gateway)
    register_onboarding_tools(safe_tool,subject,store)
    from .budget_tools import register_budget_tools
    register_budget_tools(safe_tool,subject,store,gateway)
    from .family_tools import register_family_tools
    register_family_tools(safe_tool,subject,store,gateway)
    from .research_tools import register_research_tools
    register_research_tools(mcp,gateway,subject,safe_tool)
    from .category_tools import register_category_tools
    register_category_tools(mcp,gateway,subject,safe_tool)

    @safe_tool()
    def account_setup_status() -> dict:
        """Show this company's identifier, approved seller regions and next setup steps without tokens or identity-provider details."""
        from sqlalchemy import select
        from .onboarding import verified_sellers
        who=subject();identity=store.identity(who)
        with store.engine.connect() as db:
            bindings=[dict(row) for row in db.execute(select(verified_sellers.c.region,verified_sellers.c.seller_id).where(
                verified_sellers.c.company==identity['company']).order_by(verified_sellers.c.region)).mappings()]
        connections=store.connections(who)
        active={c['region'] for c in connections if c['provider']=='seller' and c['active']}
        return {'company':identity['company'],'role':'operator' if identity['admin'] else 'seller',
            'seller_public_consent_enabled':config.seller_public,'ads_approved':config.ads_enabled,
            'seller_regions':[dict(b,connected=b['region'] in active) for b in bindings],
            'connections':connections,
            'next_step':('request_operator_seller_ownership_verification' if not bindings and not active else
                'connect_approved_seller_regions' if any(b['region'] not in active for b in bindings) else
                'review_marketplaces_and_configure_costs_and_rules')}

    @safe_tool()
    def list_connections() -> dict:
        """List this company's regional seller/Ads connections without secrets."""
        return {'connections':store.connections(subject()),'ads_approved':config.ads_enabled,'public_onboarding':config.seller_public}

    @safe_tool()
    def connect_amazon(provider: str,region: str) -> dict:
        """Create an Amazon consent link. Private seller apps use secure owner provisioning."""
        who=subject()
        if provider not in {'seller','ads'} or region not in {'NA','EU','FE'}: raise ValueError('Invalid provider or region')
        if provider=='seller' and not config.seller_public:
            raise ValueError('Private app: owner refresh token must be provisioned securely; public OAuth is disabled')
        if provider=='ads' and not config.ads_enabled: raise ValueError('Ads API approval/configuration pending')
        if provider=='seller' and not config.application_id: raise ValueError('SP application ID not configured')
        state=store.issue_state(who,provider,region)
        redirect=config.base_url+'/oauth/'+provider+'/callback'
        if provider=='seller':
            host={'NA':'https://sellercentral.amazon.com','EU':'https://sellercentral.amazon.co.uk','FE':'https://sellercentral.amazon.co.jp'}[region]
            params={'application_id':config.application_id,'state':state,'redirect_uri':redirect}
            if config.seller_draft: params['version']='beta'
            url=host+'/apps/authorize/consent?'+urlencode(params)
        else:
            if not config.ads_id: raise ValueError('Ads client ID not configured')
            url='https://www.amazon.com/ap/oa?'+urlencode({'client_id':config.ads_id,'scope':'advertising::campaign_management',
                'response_type':'code','redirect_uri':redirect,'state':state})
        return {'authorization_url':url,'expires_in_seconds':600}

    @safe_tool()
    def disconnect_amazon(provider: str,region: str) -> dict:
        """Disable a regional connection and erase its stored refresh token locally."""
        if provider not in {'seller','ads'} or region not in {'NA','EU','FE'}: raise ValueError('Invalid provider or region')
        store.disconnect(subject(),provider,region)
        return {'disconnected':True,'note':'This removes local access. Amazon-side app revocation is managed in Amazon.'}

    @safe_tool()
    async def list_marketplaces(region: str) -> dict:
        """Read actual marketplace participations for the connected regional seller."""
        return await request('seller',region,'GET','/sellers/v1/marketplaceParticipations')

    @safe_tool()
    async def get_listing(region: str,marketplace_id: str,sku: str) -> dict:
        """Read a seller listing, attributes and issues."""
        await ensure_market(region,marketplace_id)
        seller_id=store.resolve_seller(subject(),region,marketplace_id)
        if seller_id is None:
            actives=[c for c in store.connections(subject()) if c['provider']=='seller' and c['region']==region and c['active']]
            if len(actives)!=1: raise LookupError('Seller for marketplace could not be resolved')
            seller_id=actives[0]['external_id']
        return await request('seller',region,'GET','/listings/2021-08-01/items/'+quote(seller_id,safe='')+'/'+quote(sku,safe=''),
            params={'marketplaceIds':marketplace_id,'includedData':'summaries,attributes,issues,offers,fulfillmentAvailability'})

    @safe_tool()
    async def inventory(region: str,marketplace_id: str,next_token: str='') -> dict:
        """Read paginated FBA inventory, scoped to one marketplace (granularityType=Marketplace); empty inventory is not assumed on API failure. Note: identical summaries across EU marketplaces do not by themselves prove a tool error — Amazon's European Fulfilment Network serves several EU marketplaces from a single inventory pool, so equal per-marketplace summaries are consistent with pooled stock; do not treat them as independent stock proof."""
        await ensure_market(region,marketplace_id)
        params={'granularityType':'Marketplace','granularityId':marketplace_id,'marketplaceIds':marketplace_id,'details':'true'}
        if next_token: params['nextToken']=next_token
        return await request('seller',region,'GET','/fba/inventory/v1/summaries',params=params)

    @safe_tool()
    async def report_status(region: str,report_id: str) -> dict:
        """Read status of an Amazon report; DONE does not itself return report contents."""
        return await request('seller',region,'GET','/reports/2021-06-30/reports/'+quote(report_id,safe=''))

    @safe_tool()
    async def advertising_profiles(region: str) -> dict:
        """List authorized Amazon Ads profiles for choosing the correct marketplace."""
        return {'verified_candidates':await gateway.discover_ads_profiles(subject(),region),'bound_profiles':store.allowed_ads_profiles(subject(),region)}

    @safe_tool()
    def automation_status() -> dict:
        """Read company rule/cost configuration and all-history reconciliation counts.
        Worker liveness and the automation switch do not prove business coverage
        or production readiness. Accepted submissions still require verification.
        """
        from .automation_status import automation_overview
        overview=automation_overview(store,subject())
        status,age=worker_execution_status(store.last_heartbeat('worker'),time.time())
        return {**overview,'execution_status':status,'worker_last_seen_seconds_ago':age,
                'worker_liveness_scope':'global_scheduler'}

    @safe_tool()
    def set_automation(enabled: bool) -> dict:
        """Enable or pause this company's automation; invalidates queued autonomous policies."""
        return service.set_automation(subject(),enabled)

    @safe_tool()
    def import_costs_csv(csv_text: str) -> dict:
        """Import validated cost rows atomically from CSV content. Required columns (exact, unique): marketplace (country code like US, CA, MX), sku, currency (must match the marketplace, e.g. USD for US), product, shipping, duty (non-negative amounts; landed cost = product+shipping+duty). No formulas execute."""
        return service.import_costs(subject(),csv_text)

    @safe_tool()
    def list_costs() -> dict:
        """Read marketplace/SKU landed costs for this company."""
        return {'costs':service.costs(subject())}

    @safe_tool()
    def list_jobs() -> dict:
        """Read this company's latest 100 background job statuses."""
        return {'jobs':store.jobs(subject())}

    @safe_tool()
    def admin_status() -> dict:
        """Admin-only aggregate company and job counts; no buyer data or credentials."""
        return service.admin_status(subject())

    @safe_tool()
    def save_price_rule(rule: dict) -> dict:
        """Set a standing automated price rule with explicit cost, fee, margin and change limits."""
        return policies.save(subject(),PriceRule.model_validate(rule))

    @safe_tool()
    def list_price_rules() -> dict:
        """List this company's saved price policies, versions and next check times."""
        import json
        return {'rules':[{**r,'body':json.loads(r['body'])} for r in policies.list(subject())]}

    @safe_tool()
    def import_costs_excel(xlsx_base64: str,sheet_name: str='') -> dict:
        """Import an XLSX cost file's encoded bytes; reject formulas and unbounded files before atomic import. The worksheet's first row must be the header with the same required columns as CSV import: marketplace (country code like US, CA, MX), sku, currency (must match the marketplace), product, shipping, duty."""
        from .imports import xlsx_costs_to_csv
        return service.import_costs(subject(),xlsx_costs_to_csv(xlsx_base64,sheet_name))

    @safe_tool()
    def job_history(job_id: str) -> dict:
        """Read before-change evidence, remote acceptance and read-back events for this company's job."""
        return {'events':store.history(subject(),job_id)}

    @safe_tool()
    def job_status(job_id: str) -> dict:
        """Read a company-scoped job. Submitted is not verified completion."""
        import json
        row=store.get_job(subject(),job_id)
        return {'id':row['id'],'status':row['status'],'result':json.loads(row['result']) if row['result'] else None}

    @safe_tool()
    async def patch_listing(region: str,marketplace_id: str,sku: str,product_type: str,patches: list[dict],idempotency_key: str) -> dict:
        """Execute an explicit top-level listing patch once, then verify asynchronously. Each patch must be {op: 'add'|'replace', path: '/attributes/<name>' (top-level attribute only — deeper paths are rejected), value: the FULL attribute value array}. Copy the current attribute array from get_listing, change only the intended fields, and send the complete array; a partial array replaces the whole attribute. product_type is the listing's product type as returned by get_listing. Reuse the same key on retries."""
        import json
        from sqlalchemy import select
        from .store import jobs
        who=subject();company=store.identity(who)['company']
        payload={'region':region,'marketplace_id':marketplace_id,'sku':sku,'product_type':product_type,'patches':patches}
        validate_patch(payload)
        with store.engine.connect() as db:
            old=db.execute(select(jobs).where(jobs.c.company==company,jobs.c.dedup==idempotency_key)).mappings().first()
        if old:
            original=json.loads(old['payload']);original.pop('expected',None)
            if old['kind']!='listing_patch' or old['autonomous'] or original!=payload:raise ValueError('Idempotency key reused with different request')
            return {'job_id':old['id'],'status':old['status'],'duplicate':True}
        current=await gateway.get_listing(who,payload)
        if not isinstance(current.get('attributes'),dict):raise ValueError('Listing attributes unavailable')
        payload['expected']=fingerprint(current['attributes'])
        job=store.enqueue(who,'listing_patch',payload,idempotency_key)
        return await worker.run(job)

    @safe_tool()
    async def request_report(region: str,marketplace_id: str,report_type: str,idempotency_key: str) -> dict:
        """Request a report once; report_type must be a backend-known SP-API type for the region. Completion here means request accepted, not report data ready."""
        who=subject()
        _validate_report_request(report_type, region)
        job=store.enqueue(who,'create_report',{'region':region,'marketplace_id':marketplace_id,'report_type':report_type},idempotency_key)
        result=await worker.run(job)
        if result['status']=='idle':return job_status(job)
        return result

    @safe_tool()
    async def seller_data(operation: str,payload: dict) -> dict:
        """Read scoped orders, catalog, pricing, fees or reports. Payloads use snake_case and always require region ('NA', 'EU' or 'FE') and marketplace_id. Operation must be one of: search_orders (requires exactly one of created_after/updated_after), get_order (requires order_id), search_catalog (requires exactly one of keywords/identifiers), get_catalog_item (requires asin), get_item_offers (requires asin), estimate_fees (requires asin, currency, price, amazon_fulfilled, identifier), list_reports, get_report (requires report_id), get_report_document (requires report_id of a DONE report), download_report (requires report_id of a DONE report; returns content_preview — full content when small, 4000-char line-bounded preview when large — with content_truncated and byte_count for the full size)."""
        methods={name:getattr(gateway.seller,name) for name in ['search_orders','get_order','search_catalog','get_catalog_item','get_item_offers','estimate_fees','list_reports','get_report','get_report_document','download_report']}
        if operation not in methods:raise ValueError('Unsupported seller data operation')
        result = await methods[operation](subject(),payload)
        if operation == 'download_report':
            result = _shape_download_result(result)
        return result

    @safe_tool()
    async def all_marketplaces() -> dict:
        """Discover all active regional seller connections, reporting partial failures explicitly."""
        who=subject();output=[]
        for connection in store.connections(who):
            if connection['provider']!='seller' or not connection['active']:continue
            region=connection['region']
            try:output.append({'region':region,'data':await gateway.request(who,'seller',region,'GET','/sellers/v1/marketplaceParticipations')})
            except Exception:output.append({'region':region,'error':'region_unavailable_or_throttled'})
        return {'regions':output}

    @safe_tool()
    async def bind_advertising_profile(region: str,profile_id: str) -> dict:
        """Bind an Ads profile only after matching its Amazon merchant, country and currency to this company."""
        return await gateway.bind_ads(subject(),region,profile_id)

    @safe_tool()
    async def advertising_data(entity: str,region: str,profile_id: str,options: Annotated[dict, Field(description="Options keys must match the target list method exactly, in snake_case; any other key fails before reaching Amazon. Sponsored Products: campaigns takes campaign_ids (list of 1-100 numeric ids, optional), adGroups takes ad_group_ids, keywords takes keyword_ids, targets takes target_ids, each with max_results (integer 1-100, default 100) and next_token (the exact token from the previous page, same max_results, no added filters). portfolios takes portfolio_ids (optional list); portfolio_budget_usage requires portfolio_ids. report_status takes report_id; report_download takes report_id with optional offset (default 0) and limit (default 1000, max 5000). Never pass camelCase keys such as nextToken, and never pass filter keys the method does not accept.")]) -> dict:
        """Read campaigns, adGroups, keywords, targets, portfolios, portfolio budget usage or a report from a verified company profile. Sponsored Brands and Sponsored Display reads are also available (sb_*/sd_*); SB/SD mutations are adapter-level only and are not exposed as tools here. Options keys must match the target list method exactly, in snake_case (campaign_ids/ad_group_ids/keyword_ids/target_ids, max_results 1-100, next_token verbatim from the previous page); any other key fails before reaching Amazon."""
        methods={'campaigns':gateway.ads.list_campaigns,'adGroups':gateway.ads.list_ad_groups,'keywords':gateway.ads.list_keywords,'targets':gateway.ads.list_targets,'portfolios':gateway.ads.list_portfolios,'portfolio_budget_usage':gateway.ads.portfolio_budget_usage,
                 'sb_campaigns':gateway.sb.list_campaigns,'sb_ad_groups':gateway.sb.list_ad_groups,'sb_ads':gateway.sb.list_ads,'sb_ad_creatives':gateway.sb.list_ad_creatives,
                 'sd_campaigns':gateway.sd.list_campaigns,'sd_ad_groups':gateway.sd.list_ad_groups,'sd_product_ads':gateway.sd.list_product_ads,'sd_targets':gateway.sd.list_targets,'sd_negative_targets':gateway.sd.list_negative_targets,'sd_creatives':gateway.sd.list_creatives,'sd_locations':gateway.sd.list_locations,'sd_optimization_rules':gateway.sd.list_optimization_rules,'sd_budget_rules':gateway.sd.list_budget_rules}
        if entity=='report_status':return await gateway.ads.report_status(subject(),region,profile_id,**options)
        if entity=='report_download':return await gateway.ads_report_download(subject(),region,profile_id,**options)
        if entity not in methods:raise ValueError('Unsupported Ads read')
        if entity=='portfolio_budget_usage' and not options.get('portfolio_ids'):raise ValueError('Portfolio IDs required')
        return await methods[entity](subject(),region,profile_id,**options)

    @safe_tool()
    async def update_advertising(entity: Annotated[Literal['campaigns', 'adGroups', 'keywords', 'targets'], Field(description="Entity to update, exactly one of: 'campaigns' (change key campaignId), 'adGroups' (adGroupId), 'keywords' (keywordId), 'targets' (targetId). Singular or snake_case spellings such as 'campaign', 'adGroup' or 'ad_group' are NOT valid and fail validation.")],region: str,profile_id: str,changes: Annotated[list[dict], Field(description="One or more changes (bounded batch). Each change must contain its entity id key plus at least one mutable field, and no other keys. campaigns: {campaignId, budget (daily budget number, min 1.00) and/or state (ENABLED or PAUSED) and/or dynamicBidding}. adGroups: {adGroupId, defaultBid (min 0.02) and/or state}. keywords: {keywordId, bid (min 0.02) and/or state}. targets: {targetId, bid (min 0.02) and/or state}. Amounts are currency values with at most two decimals; a change with only the id key, an unknown key, or a below-floor amount fails validation.")],idempotency_key: str) -> dict:
        """Queue a bounded Sponsored Products budget/bid/status update once and verify each entity after submission. Entity must be exactly 'campaigns', 'adGroups', 'keywords' or 'targets' (singular/snake_case spellings fail). Each change carries its entity id key plus at least one mutable field: campaigns {campaignId, budget min 1.00, state ENABLED|PAUSED, dynamicBidding}, adGroups {adGroupId, defaultBid min 0.02, state}, keywords {keywordId, bid min 0.02, state}, targets {targetId, bid min 0.02, state}; no other keys. Budgets start at 1.00 and bids at 0.02 (Amazon's universal marketplace floors); campaigns also accept dynamicBidding with shopperCohortBidding audience boosts and placementBidding placement boosts. Sponsored Brands/Display/DSP are not covered."""
        from sqlalchemy import select
        import json
        from .store import jobs
        from .ads_ops import ENTITIES
        who=subject();company=store.identity(who)['company']
        if entity not in ENTITIES:raise ValueError('Unsupported Ads entity')
        gateway.ads._authorized(who,region,profile_id);gateway.ads._changes(entity,changes)
        payload={'entity':entity,'region':region,'profile_id':profile_id,'changes':changes}
        with store.engine.connect() as db:old=db.execute(select(jobs).where(jobs.c.company==company,jobs.c.dedup==idempotency_key)).mappings().first()
        if old:
            original=json.loads(old['payload']);original.pop('expected',None)
            if old['kind']!='ads_update' or original!=payload:raise ValueError('Idempotency request mismatch')
            return {'job_id':old['id'],'status':old['status'],'duplicate':True}
        payload['expected']=fingerprint(await gateway.ads_snapshot(who,payload))
        job=store.enqueue(who,'ads_update',payload,idempotency_key)
        return await worker.run(job)

    @safe_tool()
    async def create_advertising_campaign(region: str,profile_id: str,campaign: Annotated[dict, Field(description="Exact keys only: name (string, 1-128 characters, no control characters), daily_budget (number, min 1.00), targeting_type (AUTO or MANUAL), start_date (YYYY-MM-DD), plus optional dynamic_bidding (shopperCohortBidding audience boosts and/or placementBidding placement boosts). Do NOT include state or any other key: every campaign is created PAUSED by the backend, and any extra key fails validation with 'Campaign fields required'. Use snake_case keys exactly as listed; camelCase keys such as dailyBudget or targetingType are not accepted.")],idempotency_key: str) -> dict:
        """Create one initially paused Sponsored Products campaign once, then verify its ID and budget by read-back. Campaign carries exactly: name (1-128 chars), daily_budget (min 1.00, Amazon's universal marketplace floor), targeting_type AUTO or MANUAL, start_date YYYY-MM-DD, plus optional dynamic_bidding (shopperCohortBidding audience boosts and/or placementBidding placement boosts). Do NOT include state or any other key: every campaign is created PAUSED by the backend, and any extra key fails validation."""
        from .ads_ops import validate_create_campaign_keys
        validate_create_campaign_keys(campaign)
        who=subject();gateway.ads._authorized(who,region,profile_id)
        job=store.enqueue(who,'ads_create',{'region':region,'profile_id':profile_id,'campaign':campaign},idempotency_key)
        result=await worker.run(job)
        return job_status(job) if result['status']=='idle' else result

    @safe_tool()
    async def create_advertising_portfolios(region: str,profile_id: str,portfolios: list[dict],idempotency_key: str) -> dict:
        """Create Sponsored Products portfolios once, then verify each new portfolio by read-back. Each portfolio needs a name and may carry a budget (amount, currencyCode, policy DATE_RANGE with startDate and endDate, NO_CAP, or monthlyRecurring as spelled in Amazon's guide). A campaign belongs to one portfolio at a time; associating campaigns is not part of this tool. Portfolios created after 20 June 2025 share unspent campaign budget by default; change that only via update_advertising_portfolios."""
        who=subject();gateway.ads._authorized(who,region,profile_id)
        from .ads_ops import _validate_portfolios
        _validate_portfolios(portfolios)
        job=store.enqueue(who,'ads_portfolio_create',{'region':region,'profile_id':profile_id,'portfolios':portfolios},idempotency_key)
        result=await worker.run(job)
        return job_status(job) if result['status']=='idle' else result

    @safe_tool()
    async def update_advertising_portfolios(region: str,profile_id: str,portfolios: list[dict],idempotency_key: str) -> dict:
        """Update Sponsored Products portfolios once, then verify each portfolio by read-back. Each entry needs portfolioId plus the fields to change: name, state ENABLED or PAUSED, budget, or budgetControls campaignUnspentBudgetSharing ENABLED/DISABLED."""
        who=subject();gateway.ads._authorized(who,region,profile_id)
        from .ads_ops import _validate_portfolios
        _validate_portfolios(portfolios,for_update=True)
        job=store.enqueue(who,'ads_portfolio_update',{'region':region,'profile_id':profile_id,'portfolios':portfolios},idempotency_key)
        result=await worker.run(job)
        return job_status(job) if result['status']=='idle' else result

    @safe_tool()
    async def request_advertising_report(region: str,profile_id: str,start_date: str,end_date: str,idempotency_key: str,report_kind: str='campaigns') -> dict:
        """Request a sponsored-products campaign report; request acceptance is separate from readiness. Kinds: campaigns, keywords, audiences (bid-boost segments)."""
        who=subject();gateway.ads._authorized(who,region,profile_id)
        if report_kind not in {'campaigns','keywords','audiences'}:raise ValueError('Unsupported report kind')
        job=store.enqueue(who,'ads_report',{'region':region,'profile_id':profile_id,'start_date':start_date,'end_date':end_date,'report_kind':report_kind},idempotency_key)
        result=await worker.run(job)
        return job_status(job) if result['status']=='idle' else result

    @safe_tool()
    def bulk_update_listings(region: str,marketplace_id: str,messages: list[dict],idempotency_key: str) -> dict:
        """Queue PATCH-only JSON listing feeds in bounded batches, with provider preview and per-SKU verification."""
        from .bulk_ops import _validate_messages
        import json
        who=subject();_validate_messages(messages,marketplace_id)
        if any(m['operationType']!='PATCH' for m in messages):raise ValueError('This worker accepts PATCH messages only')
        if len(idempotency_key)>180 or len(json.dumps(messages,allow_nan=False))>3_000_000:raise ValueError('Bulk request exceeds local bounds')
        queued=[]
        for offset in range(0,len(messages),25):
            payload={'region':region,'marketplace_id':marketplace_id,'messages':messages[offset:offset+25]}
            queued.append(store.enqueue(who,'bulk_feed',payload,idempotency_key+':'+str(offset//25)))
        return {'status':'queued','job_ids':queued,'messages':len(messages),'business_mutations_require_remote_preview':True}

    @safe_tool()
    def save_advertising_rule(rule: Annotated[dict, Field(description="Required keys: region (NA, EU or FE), profile_id (numeric string), currency (USD, GBP, INR, CAD, MXN or EUR), keyword_ids (list of 1-25 unique numeric ids), target_acos (number greater than 0 and at most 1), min_clicks (integer, at least 20), min_spend (number greater than 0), min_bid and max_bid (numbers with at most two decimals, min_bid at most max_bid, and max_bid at most the backend bid ceiling), max_daily_spend (number greater than 0). Optional keys with defaults: max_step (default 0.05, greater than 0 and at most 0.10), cooldown_seconds (default 86400, 86400-2592000), reporting_window_days (default 14, 14-31), reporting_lag_days (default 15, 15-60, and window plus lag at most 95), interval_seconds (default 3600, 3600-86400), enabled (default true). No other keys are accepted. A scoped rule targets one or a few keyword ids; the worker only ever applies a rule to provider-proven paused campaigns.")]) -> dict:
        """Save a standing keyword bid rule with mature reports, bid bounds, cooldown and observed-spend guard. Required: region (NA|EU|FE), profile_id (numeric string), currency, keyword_ids (1-25 unique numeric ids), target_acos (0 < acos <= 1), min_clicks (int >= 20), min_spend (> 0), min_bid and max_bid (cents, min <= max, max <= backend bid ceiling), max_daily_spend (> 0). Optional: max_step (default 0.05), cooldown_seconds (default 86400), reporting_window_days (default 14), reporting_lag_days (default 15, window + lag <= 95), interval_seconds (default 3600), enabled (default true). No other keys. The worker applies rules only to provider-proven paused campaigns."""
        from .ads_rules import AdsRules,AdsRule
        who=subject();parsed=AdsRule.model_validate(rule)
        gateway.ads._authorized(who,parsed.region,parsed.profile_id)
        if parsed.max_bid>gateway.ads.limits.max_bid:raise ValueError('Rule exceeds configured backend bid ceiling')
        return AdsRules(store).save(who,parsed)

    @safe_tool()
    def list_advertising_rules() -> dict:
        """Show this company's standing Ads rules, cooldown and pending reconciliation state."""
        from .ads_rules import AdsRules
        return {'rules':AdsRules(store).list(subject())}

    @safe_tool()
    def save_listing_rule(rule: dict) -> dict:
        """Save an approved deterministic listing-content rule; remote preview is required before writes."""
        from .listing_rules import ListingRules,ListingRule
        return ListingRules(store).save(subject(),ListingRule.model_validate(rule))

    @safe_tool()
    def list_listing_rules() -> dict:
        """Show this company's approved listing-content rules and their versions."""
        from .listing_rules import ListingRules
        return {'rules':ListingRules(store).list(subject())}

    @safe_tool()
    def set_listing_rule(rule_id: str,enabled: bool) -> dict:
        """Enable or pause one approved listing-content rule."""
        from .listing_rules import ListingRules
        return ListingRules(store).set_enabled(subject(),rule_id,enabled)

    @safe_tool()
    def admin_companies(limit: int=50,before: str='') -> dict:
        """Operator-admin only: discover bounded company IDs and automation state without credentials or buyer data."""
        from .admin_ops import AdminOperations
        return AdminOperations(store).list_companies(subject(),limit=limit,before=before or None)

    @safe_tool()
    def admin_company_summary(company: str) -> dict:
        """Operator-admin only: sanitized runtime summary for one explicit company."""
        from .admin_ops import AdminOperations
        return AdminOperations(store).summary(subject(),company)

    @safe_tool()
    def admin_pause_company(company: str) -> dict:
        """Operator-admin only: stop new autonomous writes for one explicit company and audit it."""
        from .admin_ops import AdminOperations
        return AdminOperations(store).pause_company_automation(subject(),company)

    @safe_tool()
    def admin_attention_jobs(company: str,limit: int=50,before: str='') -> dict:
        """Operator-admin only: bounded sanitized failed or uncertain jobs; never replays mutations."""
        from .admin_ops import AdminOperations
        return AdminOperations(store).list_attention_jobs(subject(),company,limit=limit,before=before or None)

    @mcp.custom_route('/health',methods=['GET'])
    async def health(request: Request):
        return JSONResponse({'status':'ok','service':'Amazon Seller','live_acceptance':False})

    @mcp.custom_route('/oauth/{provider}/callback',methods=['GET'])
    async def callback(request: Request):
        provider=request.path_params['provider']
        headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'}
        try:
            if provider not in {'seller','ads'}: raise ValueError('Invalid provider')
            if provider=='seller' and not config.seller_public: raise ValueError('Public seller OAuth disabled')
            if provider=='ads' and not config.ads_enabled: raise ValueError('Ads not enabled')
            state=store.consume_state(request.query_params.get('state',''),provider)
            code=request.query_params.get('spapi_oauth_code' if provider=='seller' else 'code','')
            if not code: raise ValueError('Missing code')
            external=request.query_params.get('selling_partner_id','') if provider=='seller' else 'company:'+store.identity(state['subject'])['company']
            if provider=='seller':
                from .onboarding import CompanyOnboarding
                CompanyOnboarding(store).require_seller(state['subject'],state['region'],external)
            proven_markets=[]
            async with httpx.AsyncClient(timeout=30,follow_redirects=False,trust_env=False,transport=transport) as client:
                api=Amazon(client,config.seller_id,config.seller_secret,config.ads_id,config.ads_secret)
                data=await api.exchange(provider,code,config.base_url+'/oauth/'+provider+'/callback')
                if provider=='seller':
                    proven_markets=await CompanyOnboarding(store).verify_seller_token(state['subject'],state['region'],external,data['refresh_token'],api)
            store.connect(state['subject'],provider,state['region'],external,data['refresh_token'])
            if provider=='seller':
                store.record_seller_marketplaces(state['subject'],state['region'],external,proven_markets)
            return JSONResponse({'connected':True,'message':'Return to ChatGPT and list your connections.'},headers=headers)
        except Exception as exc:
            _step = {
                'Public seller OAuth disabled': 'public_disabled',
                'Ads not enabled': 'ads_disabled',
                'Invalid provider': 'invalid_provider',
                'Missing code': 'missing_code',
                'Invalid, expired or used state': 'state_invalid',
                'State already consumed': 'state_consumed',
                'Seller company ownership has not been verified': 'require_seller',
                'amazon_code_exchange_rejected': 'exchange_rejected',
                'amazon_code_exchange_invalid_response': 'exchange_invalid',
                'token_endpoint_unavailable': 'exchange_unavailable',
                'Seller token authorization could not be verified': 'verify_token',
            }.get(str(exc), 'unknown')
            logging.getLogger(__name__).warning(
                'oauth_callback_failed provider=%s step=%s type=%s',
                provider, _step, type(exc).__name__)
            return JSONResponse({'connected':False,'error':'Authorization failed. Start a new connection from ChatGPT.'},status_code=400,headers=headers)

    if auth_provider is not None:
        from .oauth_server import OAuthBoundary
        return SecurityMiddleware(OAuthBoundary(mcp.streamable_http_app(),auth_provider.config))
    return SecurityMiddleware(mcp.streamable_http_app())
