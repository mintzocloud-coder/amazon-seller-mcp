"""Freeze operation-to-tool planning without implementing or executing endpoints."""
from pathlib import Path
from collections import Counter,defaultdict
import json
ROOT=Path(__file__).resolve().parents[1];b=ROOT/'docs/mapping'
sp=json.loads((b/'MASTER_SP_API_MAP.json').read_text());ads=json.loads((b/'ads_contract_review.json').read_text())
rows=[];groups=defaultdict(list)
for r in sp['official_rows']:
 model=json.loads((ROOT/'docs/references/official_models'/r['model'].removeprefix('models/')).read_text())
 op=model['paths'][r['path']][r['method'].lower()]
 status=r['implementation_status'];exclusion=None
 if status=='legacy_excluded':exclusion='legacy_outside_rollout'
 elif r['model'].endswith(('catalogItems_2020-12-01.json','listingsItems_2020-09-01.json')):exclusion='superseded_version_outside_rollout'
 elif op.get('deprecated'):exclusion='provider_marked_deprecated'
 elif 'sandbox' in op.get('operationId','').lower() or 'sandbox-only' in op.get('description','').lower():exclusion='sandbox_only_not_live_seller_tool'
 name=r['proposed_group'];internal=r['family']=='tokens-api-model'
 item={'provider':'SP-API','operation':r['operation'],'method':r['method'],'path':r['path'],'model':r['model'],
  'implementation_status':status,'rollout_exclusion':exclusion,'target_tool':None if exclusion or internal else (r['existing_tools'][0] if status=='implemented' and r['existing_tools'] else name),
  'internal_only':internal,'needs_implementation':status!='implemented' and not exclusion,
  'needs_contract_semantic_review':status!='implemented','live_verified':False}
 rows.append(item)
 if item['needs_implementation'] and not internal:groups[name].append(item)
local_pairs={(r['method'],r['path']) for r in json.loads((b/'ads.json').read_text())['implemented_endpoint_mappings']}
selected={'SponsoredProducts_prod_3p':'ads_api_sponsored_products','sponsored-brands_4-0_openapi':'ads_api_sponsored_brands','sponsored-display_3-0_openapi':'ads_api_sponsored_display','profiles_3-0_openapi':'ads_api_profiles','OfflineReport_prod_3p':'ads_api_reporting'}
for r in ads['operations']:
 if r['source_id'] not in selected:continue
 name=selected[r['source_id']]
 item={'provider':'Ads','operation':r['operation_id'],'method':r['method'],'path':r['path'],'model':r['source_id'],
 'implementation_status':'partial' if (r['method'],r['path']) in local_pairs else 'pending','rollout_exclusion':'provider_marked_deprecated' if r.get('deprecated') else None,
 'target_tool':name,'needs_implementation':not r.get('deprecated'),'internal_only':False,'needs_contract_semantic_review':True,'live_verified':False}
 rows.append(item)
 if item['needs_implementation']:groups[name].append(item)
# Determine actual existing coverage from the saved local endpoint map rather than model availability.
local=json.loads((b/'ads.json').read_text())['implemented_endpoint_mappings']
print('local mapping sample',str(local[0])[:250])
summary={'existing_mcp_tools':59,'planned_new_group_tools':len(groups),'planned_total_mcp_tools':59+len(groups),
 'SP_API_operation_entries':sum(r['provider']=='SP-API' for r in rows),'Ads_operation_entries':sum(r['provider']=='Ads' for r in rows),
 'excluded_operation_entries':sum(bool(r['rollout_exclusion']) for r in rows),'implementation_operation_entries':sum(bool(r['needs_implementation']) for r in rows),
 'excluded_breakdown':dict(Counter(r['rollout_exclusion'] for r in rows if r['rollout_exclusion']))}
plan={'date':'2026-10-28','sequence':['mapping','complete_implementation_batch','combined_tests','fixes_and_retest','live_acceptance'],
 'summary':summary,'tool_design':'One bounded operation-enum tool per missing API family; existing 59 tools retained. Group names are planned interfaces, not implemented tools. No generic arbitrary URL/path proxy is permitted.',
 'groups':[{'name':name,'operations':len(rs),'status':'not_implemented','operation_keys':[r['method']+' '+r['path'] for r in rs],
 'requirements':['company/profile/region authorization','exact pinned schema validation and bounded pagination','account/application rate control','write idempotency, lease guards and operation-specific readback','no token/secret exposure','no real messages or financial actions during implementation']} for name,rs in sorted(groups.items())],
 'operations':rows,'outside_selected_scope':['39 vendor-only old audit rows','20 old non-vendor rows not matched in current snapshot; see model_review.md','105 unified Ads v1 paths require product-applicability review; DSP/other products not silently enabled']}
(b/'IMPLEMENTATION_PLAN.json').write_text(json.dumps(plan,indent=2)+'\n')
lines=['# Amazon Seller — frozen implementation checklist','', '28 October 2026. Planning only; new adapters are not implemented by this document.','', '## Tool design','',f"Existing: **59**. Planned new family tools: **{len(groups)}**. Planned total: **{59+len(groups)}**. A family tool accepts only a fixed operation enum; it is not an arbitrary URL proxy. Existing narrow tools remain available.",'', '## Required order','', '1. Finish and retain endpoint mapping and exclusions.','2. Implement the full selected batch and operation-specific guards/readback.','3. Run combined tests only after that implementation phase.','4. Fix failures and rerun affected checks.','5. Complete credential-dependent live acceptance.','', '## Proposed tool list','', '| Tool | Mapped operations needing work | State |','|---|---:|---|']
lines += [f"| `{name}` | {len(rs)} | Not implemented |" for name,rs in sorted(groups.items())]
lines+=['','## Counting and access boundaries','',f"The selected source inventory has 342 SP-API and 216 Ads records. {summary['excluded_operation_entries']} records are marked legacy, deprecated or sandbox-only for the live seller rollout. Tokens remain internal. Vendor and mixed-product unified Ads scopes are recorded separately. A source model is not evidence of account eligibility or live acceptance.",'','Do not claim the planned total as available tools. Current implementation is still 59. No new implementation tests were run during mapping.']
(b/'IMPLEMENTATION_PLAN.md').write_text('\n'.join(lines)+'\n');print(json.dumps(summary,indent=2))
