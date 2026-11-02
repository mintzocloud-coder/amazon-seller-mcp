"""Compile checked-in official Swagger/OAS snapshots; never fetch remote schemas."""
import hashlib
import json
from pathlib import Path
import yaml  # Build-time only: runtime loads the compiled JSON.

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'seller_backend' / 'contract_data'

def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()

def main():
    plan = json.loads((ROOT / 'docs/mapping/IMPLEMENTATION_PLAN.json').read_text())
    OUT.mkdir(exist_ok=True)
    documents, entries, sources = {}, [], {}
    for row in plan['operations']:
        if not row.get('needs_implementation') or row.get('internal_only') or row.get('rollout_exclusion'):
            continue
        provider = 'ads' if row['provider'] == 'Ads' else 'seller'
        model = row['model']
        if provider == 'seller':
            source = ROOT / 'docs/references/official_models' / model.removeprefix('models/')
        else:
            candidates = [ROOT / 'docs/references/official_ads_models' / (model + ext) for ext in ('.json', '.yaml', '.yml')]
            source = next((p for p in candidates if p.exists()), None)
            if source is None:
                raise ValueError('Missing pinned model: ' + model)
        if source not in sources:
            document = yaml.safe_load(source.read_text()) if source.suffix != '.json' else json.loads(source.read_text())
            sources[source] = (document, encode(document))
        document, data = sources[source]
        operation = document['paths'][row['path']][row['method'].lower()]
        if operation.get('operationId') != row['operation']:
            raise ValueError('Operation identity mismatch: ' + row['operation'])
        digest = hashlib.sha256(data).hexdigest()
        document_id = provider + '-' + digest
        if document_id not in documents:
            (OUT / (document_id + '.json')).write_bytes(data)
            documents[document_id] = {'sha256': digest, 'source': str(source.relative_to(ROOT)), 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest()}
        entries.append({'group': row['target_tool'], 'key': row['method'] + ' ' + row['path'], 'provider': provider, 'method': row['method'], 'path': row['path'], 'operation': row['operation'], 'model': model, 'document_id': document_id})
    keys = [(e['group'], e['key']) for e in entries]
    if len(keys) != len(set(keys)):
        raise ValueError('Duplicate catalog selection')
    manifest = encode({'version': 1, 'documents': documents, 'entries': entries})
    (OUT / 'catalog.json').write_bytes(manifest)
    (OUT / 'catalog.sha256').write_text(hashlib.sha256(manifest).hexdigest() + '\n')
    print(f'Compiled {len(entries)} operations in {len(set(e["group"] for e in entries))} groups from {len(documents)} documents')

if __name__ == '__main__':
    main()
