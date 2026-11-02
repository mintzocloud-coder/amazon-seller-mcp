"""Static mapping assembly only; does not execute application code or tests."""
import json,re
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'docs/mapping'
def load(name):return json.loads((BASE/name).read_text())
def route(method,path):
 if not method or not path:return None
 return (method.upper(),re.sub(r'\{[^}]+\}','{}',path))
def version(v):return str(v or '').removeprefix('v')
old=[]
for name in ['commerce','finance_fba','shipping_platform','other_seller','exclusions']:
 d=load(name+'.json')
 for row in d.get('rows',d.get('operations',[])):
  old.append(dict(row,audit_id=f"audit-{row['section']}-{sum(x['section']==row['section'] for x in old)+1:03d}"))
official=load('official_model_operations.json')
ops=official['operations'];used=set();joins=[]
for row in old:
 if row['status']=='vendor_excluded':continue
 candidates=[i for i,r in enumerate(ops) if route(row.get('method'),row.get('path')) is not None and route(row.get('method'),row.get('path'))==route(r['method'],r['path'])]
 kind='exact_route'
 if len(candidates)!=1:
  candidates=[i for i,r in enumerate(ops) if row['operation']==r['operation'] and version(row.get('version'))==version(r['model_version'])]
  if len(candidates)>1:
   family=row['family'].lower()
   if family=='sellers':candidates=[i for i in candidates if ops[i]['family']=='sellers-api-model']
  kind='contract_repair'
 if len(candidates)==1:
  i=candidates[0];used.add(i);joins.append({'audit_id':row['audit_id'],'official_index':i,'match':kind})
  row['official_contract']={'model':ops[i]['model'],'method':ops[i]['method'],'path':ops[i]['path'],'match':kind}
 else:row['official_contract']=None
rows=[]
for i,r in enumerate(ops):
 linked=[oldrow for oldrow in old if any(j['audit_id']==oldrow['audit_id'] and j['official_index']==i for j in joins)]
 statuses=[x['status'] for x in linked]
 status=next((s for s in ['implemented','partial','legacy_excluded','pending','unverified'] if s in statuses),'newly_mapped')
 if status=='unverified':status='pending' # Full pinned method/parameters/definitions now available; semantic review still required.
 rows.append({**r,'operation_key':r['model']+'#'+r['method']+' '+r['path'],'audit_ids':[x['audit_id'] for x in linked],
  'implementation_status':status,'contract_status':'pinned_official_model','live_access':'not_verified',
  'existing_tools':sorted({v for x in linked for v in (x.get('implemented_tools') or x.get('existing_tools') or [])}),
  'proposed_group':'seller_api_'+r['family'].replace('-api-model','').replace('-model','').replace('-','_'),
  'engineering_gate':'operation-specific authorization, request/response validation, pagination, quota, durable write/reconciliation design before enablement'})
summary={'audit_rows':len(old),'audit_status_counts':dict(Counter(r['status'] for r in old)),
 'official_models':len(official['models']),'official_operation_entries':len(rows),'official_unique_method_paths':len({route(r['method'],r['path']) for r in rows}),
 'official_family_groups':len({r['family'] for r in rows}),'official_status_counts':dict(Counter(r['implementation_status'] for r in rows)),
 'audit_nonvendor_matches':len(joins),'audit_nonvendor_unmatched':len([r for r in old if r['status']!='vendor_excluded' and not r.get('official_contract')]),
 'official_additional_entries':len(ops)-len(used),'current_mcp_tools':59,
 'counting_note':'Operation entries are not MCP tools; model presence does not imply current eligibility. Tool-group names are proposals, not installed tools.'}
result={'date':'2026-10-28','source_commit':official['commit'],'summary':summary,'audit_rows':old,'official_rows':rows}
(BASE/'MASTER_SP_API_MAP.json').write_text(json.dumps(result,indent=2)+'\n')
lines=['# Amazon Seller API coverage map','', 'Mapping snapshot: 28 October 2026. No new implementation or tests are claimed by this file.','', '## Reconciled counts','', '| Measure | Count |','|---|---:|']
for k,v in summary.items():
 if isinstance(v,int):lines.append(f'| {k} | {v} |')
lines+=['','## Old audit status','', '| Status | Operations |','|---|---:|']+[f'| {k} | {v} |' for k,v in summary['audit_status_counts'].items()]
lines+=['','## Official model implementation status','', '| Status | Entries |','|---|---:|']+[f'| {k} | {v} |' for k,v in summary['official_status_counts'].items()]
lines+=['','## Current official operations','', '| Family | Operation | Method / path | Source implementation status |','|---|---|---|---|']
for r in rows:lines.append(f"| {r['family']} | {r['operation']} | `{r['method']} {r['path']}` | {r['implementation_status']} |")
lines+=['','## Boundaries','', 'The 59 existing MCP tools include 28 local orchestration tools and 31 provider-facing tools. This is not 59 API endpoints. The old audit contains 39 vendor-only rows and explicit legacy exclusions. The current model snapshot includes older versions and specialized programs; presence is not live eligibility. Newly mapped rows still require semantic/role/region review. Ads has a separate contract inventory and is not included in the SP-API counts.','', 'Source: https://github.com/amzn/selling-partner-api-models/tree/'+official['commit']+'/models','', 'See model_review.md for audit corrections and MASTER_SP_API_MAP.json for full audit-to-contract lineage.']
(BASE/'MASTER_SP_API_MAP.md').write_text('\n'.join(lines)+'\n')
print(json.dumps(summary,indent=2))
