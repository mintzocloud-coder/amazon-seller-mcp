"""Describe source configuration without executing tools, adapters or tests."""
import ast
from collections import Counter
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'seller_backend'


def assignment(tree, name):
    return next(node.value for node in tree.body if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == name for target in node.targets))


def main():
    catalog = json.loads((BASE / 'contract_data/catalog.json').read_text())
    policies = {}
    creative_tree = ast.parse((BASE / 'ads_creative_workflow.py').read_text())
    creative_preflights = ast.literal_eval(assignment(creative_tree, 'CREATIVE_PREFLIGHT_KEYS').args[0])
    negative_tree = ast.parse((BASE / 'ads_negative_workflow.py').read_text())
    creative_preflights |= ast.literal_eval(assignment(negative_tree, 'NEGATIVE_PREFLIGHT_KEYS').args[0])
    workflow_preflights = set(creative_preflights)
    for filename, constant in (
        ('ads_budget_family_workflow.py', 'BUDGET_PREFLIGHT_KEYS'),
        ('ads_location_workflow.py', 'LOCATION_PREFLIGHT_KEYS'),
        ('ads_optimization_workflow.py', 'OPTIMIZATION_PREFLIGHT_KEYS'),
        ('ads_promotion_workflow.py', 'PROMOTION_PREFLIGHT_KEYS'),
    ):
        tree = ast.parse((BASE / filename).read_text())
        workflow_preflights |= ast.literal_eval(assignment(tree, constant).args[0])
    bounded_workflows = set()
    for filename, constant in (
        ('ads_budget_family_workflow.py', 'BUDGET_WORKFLOW_KEYS'),
        ('ads_migration_workflow.py', 'MIGRATION_SAFE_KEYS'),
    ):
        tree = ast.parse((BASE / filename).read_text())
        node = assignment(tree, constant)
        if isinstance(node, ast.BinOp):
            # BUDGET_WORKFLOW_KEYS is the union of two named sets.
            names = {part.id for part in ast.walk(node) if isinstance(part, ast.Name)}
            for name in names:
                bounded_workflows |= ast.literal_eval(assignment(tree, name).args[0])
        else:
            bounded_workflows |= ast.literal_eval(node.args[0])
    for path in sorted(BASE.glob('family_policies_*.py')):
        tree = ast.parse(path.read_text())
        node = assignment(tree, 'POLICIES')
        if path.name == 'family_policies_ads.py':
            for key, value in zip(node.keys, node.values):
                policies[ast.literal_eval(key)] = {kw.arg: ast.literal_eval(kw.value)
                                                  for kw in value.keywords}
            reducing = ast.literal_eval(assignment(tree, '_SPEND_REDUCING_KEYS').args[0])
            entity_routes = ast.literal_eval(assignment(tree, '_ENTITY_WRITES'))
            negative_enables = ast.literal_eval(assignment(tree, '_NEGATIVE_ENABLE_WRITES'))
            detached_rules = ast.literal_eval(assignment(tree, '_DETACHED_BUDGET_RULE_WRITES').args[0])
            inactive_rules = ast.literal_eval(assignment(tree, '_INACTIVE_OPTIMIZATION_WRITES').args[0])
        else:
            policies.update(ast.literal_eval(node))
    rows = []
    for entry in catalog['entries']:
        policy = policies[entry['group'], entry['key']]
        if policy.get('blocked_reason'):
            state = 'blocked_security_integration'
        elif policy.get('read_only'):
            state = 'read_path_wired_untested'
        elif policy.get('spend_mutation'):
            if entry['key'] in workflow_preflights:
                state = 'provider_preflight_mutation_subset_wired_untested'
            elif entry['key'] in reducing:
                state = 'bounded_mutation_wired_untested'
            elif ((entry['path'] in entity_routes and entry['method'] in {'POST', 'PUT'})
                  or entry['key'] == 'PUT /v2/profiles' or entry['key'] in negative_enables
                  or entry['key'] in detached_rules or entry['key'] in inactive_rules
                  or entry['key'] in bounded_workflows):
                state = 'bounded_mutation_subset_wired_untested'
            else:
                state = 'blocked_effective_exposure_workflow'
        else:
            state = 'durable_mutation_wired_untested'
        rows.append({'group': entry['group'], 'operation': entry['key'], 'state': state,
                     'blocked_reason': policy.get('blocked_reason'),
                     'has_independent_readback_template': bool(policy.get('readback')),
                     'runtime_verified': False, 'tests_run': False, 'live_verified': False})
    groups = sorted({entry['group'] for entry in catalog['entries']})
    ledger = {'date': '2026-10-29', 'evidence': 'Static source configuration only; no tools or tests executed.',
              'existing_baseline_tools': 59, 'configured_family_interfaces': len(groups),
              'configured_total_names': 59 + len(groups), 'selected_operation_entries': len(rows),
              'operation_states': dict(Counter(row['state'] for row in rows)),
              'independent_readback_templates': sum(row['has_independent_readback_template'] for row in rows),
              'groups': [{'name': group, 'operation_states': dict(Counter(row['state'] for row in rows if row['group'] == group))}
                         for group in groups], 'operations': rows}
    output = ROOT / 'docs/mapping/FAMILY_SOURCE_STATUS.json'
    output.write_text(json.dumps(ledger, indent=2) + '\n')
    print(json.dumps({key: value for key, value in ledger.items() if key not in {'groups', 'operations'}}, indent=2))


if __name__ == '__main__':
    main()
