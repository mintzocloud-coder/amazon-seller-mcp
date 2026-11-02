"""One fixed operation-enum MCP interface per selected API family."""
import re
from typing import Literal

from . import contract_catalog
from .family_workflow import readback_family

# Per-group description suffixes, surfaced in the tool docstring (and therefore
# in authenticated MCP discovery / docs/IMPLEMENTED_TOOLS.json on regen).
# Module 16 scope-mark (31 Oct 2026): Finance Remittance is vendor-only by
# API design — payout submission via this surface is out of seller scope.
_GROUP_DOC_SUFFIX = {
    'seller_api_finance_remittance': (
        ' SCOPE NOTE: Finance Remittance is vendor-only by API design. '
        'For seller accounts, payout submission via this surface is OUT OF '
        'SCOPE (Amazon returns 403; no role fixes this). Seller payout needs '
        'are covered via Seller Central payout settings plus Finance reads '
        '(seller_api_finances, live-verified).'
    ),
}


def register_family_tools(safe_tool, subject, store, gateway):
    def create(group):
        async def family(operation: str, region: Literal['NA', 'EU', 'FE'],
                         payload: dict | None = None, profile_id: str | None = None,
                         request_id: str | None = None,
                         mode: Literal['execute', 'describe', 'readback'] = 'execute',
                         job_id: str | None = None) -> dict:
            who = subject()
            if operation not in contract_catalog.operations(group):
                raise ValueError('Unknown family operation')
            if mode == 'describe':
                return gateway.families.describe(group, operation)
            if mode == 'readback':
                if not isinstance(job_id, str) or not re.fullmatch(r'[a-f0-9]{32}', job_id):
                    raise ValueError('Existing family job identifier required')
                original = store.get_job(who, job_id)
                import json
                original_payload = original['payload']
                if isinstance(original_payload, str):original_payload = json.loads(original_payload)
                if (original_payload.get('group'), original_payload.get('operation'), original_payload.get('region')) != (group, operation, region):
                    raise ValueError('Readback must select the original operation and region')
                return await readback_family(store, gateway, who, job_id)
            if mode != 'execute':
                raise ValueError('Invalid family mode')
            if payload is None:payload = {}
            if not isinstance(payload, dict) or set(payload) & {'group', 'operation', 'region', 'profile_id'}:
                raise ValueError('Invalid operation payload envelope')
            request = dict(payload, group=group, operation=operation, region=region)
            if profile_id is not None:request['profile_id'] = profile_id
            entry, policy, _, _ = gateway.families.prepare(request)
            await gateway.families.authorize(who, request, entry, policy)
            if policy['read_only']:
                return {'operation': operation, 'data': await gateway.families.execute(who, request),
                        'one_page_only': True, 'live_verified': False}
            if not isinstance(request_id, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{8,128}', request_id):
                raise ValueError('Stable request_id of 8 to 128 characters required for a mutation')
            job = store.enqueue(who, 'family_operation', request, 'family:' + request_id, False)
            return {'job_id': job, 'status': 'queued', 'verified': False,
                    'next_step': 'Use job status; do not submit a new request_id to retry an uncertain write.'}

        family.__name__ = group
        family.__qualname__ = group
        family.__annotations__['operation'] = Literal[tuple(contract_catalog.operations(group))]
        family.__doc__ = (
            'Execute a pinned ' + group.replace('_', ' ') + ' operation. '
            'Use mode=describe first for exact path_parameters/query/body/request_headers schemas '
            'and operation restrictions. One page per read. Writes require a stable request_id '
            'and run as durable jobs; acceptance is not verified completion. '
            'Use mode=readback with original operation and job_id for independent evidence. '
            'For Ads provide the bound profile_id. Payload fields are limited to the pinned '
            'operation schema; describe lists the required fields and restrictions.'
            + _GROUP_DOC_SUFFIX.get(group, '')
        )
        safe_tool()(family)

    for group in contract_catalog.groups():
        create(group)
