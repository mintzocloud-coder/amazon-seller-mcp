"""Backend-owned, integrity-checked selection of compiled official contracts."""
from copy import deepcopy
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from .contracts import ContractError, OperationContract

_DATA = Path(__file__).with_name('contract_data')

@lru_cache(maxsize=1)
def _catalog():
    raw = (_DATA / 'catalog.json').read_bytes()
    expected = (_DATA / 'catalog.sha256').read_text().strip()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ContractError('Pinned catalog integrity failure')
    data = json.loads(raw)
    return data, {(e['group'], e['key']): e for e in data['entries']}

def groups():
    return tuple(sorted({group for group, _ in _catalog()[1]}))

def operations(group):
    if group not in groups():
        raise ContractError('Unknown operation group')
    return tuple(key for (name, key) in _catalog()[1] if name == group)

def get(group, operation_key):
    try:
        return deepcopy(_catalog()[1][group, operation_key])
    except (KeyError, TypeError):
        raise ContractError('Unknown catalog operation') from None

@lru_cache(maxsize=64)
def _document(document_id):
    metadata = _catalog()[0]['documents'].get(document_id)
    if metadata is None:
        raise ContractError('Unknown pinned document')
    # Only catalog-owned identifiers are used as filenames.
    raw = (_DATA / (document_id + '.json')).read_bytes()
    if hashlib.sha256(raw).hexdigest() != metadata['sha256']:
        raise ContractError('Pinned document integrity failure')
    return json.loads(raw)

def contract(entry):
    if not isinstance(entry, dict):
        raise ContractError('Catalog entry required')
    selected = get(entry.get('group'), entry.get('key'))
    if entry != selected:
        raise ContractError('Catalog entry mismatch')
    return OperationContract(_document(selected['document_id']), selected['method'], selected['path'],
                             allow_deprecated=bool(selected.get('allow_deprecated')))
