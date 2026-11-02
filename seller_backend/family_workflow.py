"""Lease-fenced family mutations: a receipt is evidence, not verified success."""
import hashlib
import json
import time

from .errors import Blocked, Rejected, Retryable, UncertainWrite


RECEIPT_BYTES = 8000


def _receipt(response):
    """Bound the already-sanitized family service response before persistence."""
    encoded = json.dumps(response, ensure_ascii=False, allow_nan=False,
                         separators=(',', ':'), sort_keys=True).encode()
    if len(encoded) <= RECEIPT_BYTES:
        return json.loads(encoded)
    return {'receipt_omitted': True, 'reason': 'receipt_size_limit',
            'sha256': hashlib.sha256(encoded).hexdigest(), 'bytes': len(encoded)}


def _result(state):
    result = {'verified': False, 'submission_state': state['submission_state'],
              'code': 'family_operation_requires_reconciliation',
              'next_action': 'operator_reconciliation'}
    if 'receipt' in state:
        result['receipt'] = state['receipt']
    return result


async def run_family(store, gateway, job, before_send):
    """Submit once, durably remembering intent before the transport can send.

    ``families.execute`` must validate/authorize the concrete operation and call
    its synchronous before_send callback immediately before its mutation. Its
    return value must already be sanitized. Only definite rejection exceptions
    permit another attempt. There is deliberately no universal GET verifier.
    """
    payload = job['payload']
    operation = payload.get('operation', '')
    if not isinstance(operation, str) or operation.split(' ', 1)[0] not in {'POST', 'PUT', 'PATCH', 'DELETE'}:
        raise Rejected('family_job_requires_mutation')
    state = store.saga(job)
    if state.get('submission_state') in {'submitting', 'uncertain', 'accepted'}:
        return 'needs_reconciliation', _result(state), 0, None
    if job['runtime'].get('phase') == 'reconcile':
        # An operator or lease recovery may have entered reconciliation without
        # a complete checkpoint. That is never permission to replay a write.
        state['submission_state'] = 'uncertain'
        store.checkpoint(job, state)
        return 'needs_reconciliation', _result(state), 0, None
    started = False

    def guarded_send():
        nonlocal started
        if started:
            raise UncertainWrite('family_transport_attempted_replay')
        store.guard(job)
        before_send()
        state.update(submission_state='submitting', submit_intent_at=time.time())
        store.checkpoint(job, state)
        started = True
        store.guard(job)

    try:
        response = await gateway.families.execute(
            job['runtime']['subject'], payload, before_send=guarded_send)
        if not started:
            raise UncertainWrite('family_transport_missing_send_guard')
        state.update(submission_state='accepted', receipt=_receipt(response))
        store.checkpoint(job, state)
    except (Retryable, Rejected):
        if started:
            state['submission_state'] = 'not_submitted'
            store.checkpoint(job, state)
        raise
    except Exception as exc:
        if started or isinstance(exc, UncertainWrite):
            state['submission_state'] = 'uncertain'
            # Failure to persist (for example a lost lease) leaves the durable
            # pre-send intent in place, so subsequent execution cannot replay.
            try:
                store.checkpoint(job, state)
            except Exception:
                pass
            raise UncertainWrite('family_submission_requires_reconciliation') from exc
        raise
    result = _result(state)
    store.evidence(job, 'family_mutation_receipt', result)
    return 'needs_reconciliation', result, 0, None


def _readback_binding(binding, sources):
    if isinstance(binding, dict) and set(binding) == {'literal'}:
        return binding['literal']
    if not isinstance(binding, str):
        raise Blocked('family_readback_invalid_binding')
    parts = binding.split('.')
    if len(parts) < 2 or parts[0] not in sources:
        raise Blocked('family_readback_invalid_binding')
    value = sources[parts[0]]
    for part in parts[1:]:
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif isinstance(value, list) and part.isdecimal() and int(part) < len(value):
            value = value[int(part)]
        else:
            raise Blocked('family_readback_binding_unavailable')
    if value is None:
        raise Blocked('family_readback_binding_unavailable')
    return value


async def readback_family(store, gateway, subject, jobid):
    """Fetch policy-bound independent evidence without changing or replaying jobs.

    Readback is observational: even a successful response does not demonstrate
    that the requested mutation achieved its intended business outcome.
    """
    job = store.get_job(subject, jobid)
    if job.get('kind') != 'family_operation':
        raise Blocked('family_readback_requires_family_job')
    payload = job['payload']
    if isinstance(payload, str):
        payload = json.loads(payload)
    policy = gateway.families.policy(payload['group'], payload['operation'])
    readback = policy.get('readback')
    if not isinstance(readback, dict) or not readback.get('operation_key'):
        raise Blocked('family_readback_not_configured')
    operation = readback['operation_key']
    target_policy = gateway.families.policy(payload['group'], operation)
    if target_policy.get('read_only') is not True:
        raise Blocked('family_readback_requires_read_only_operation')
    state = store.saga(job)
    sources = {'path': payload.get('path_parameters', {}),
               'query': payload.get('query', {}), 'body': payload.get('body', {}),
               'response': state.get('receipt', {})}
    request = {'group': payload['group'], 'operation': operation,
               'region': payload['region']}
    if 'profile_id' in payload:
        request['profile_id'] = payload['profile_id']
    for template_key, request_key in (('path_bindings', 'path_parameters'),
                                      ('query_bindings', 'query'),
                                      ('body_bindings', 'body')):
        bindings = readback.get(template_key, {})
        if not isinstance(bindings, dict):
            raise Blocked('family_readback_invalid_binding')
        if request_key == 'body' and not bindings:
            continue
        request[request_key] = {key: _readback_binding(value, sources)
                                for key, value in bindings.items()}
    response = await gateway.families.execute(subject, request)
    return {'job_id': jobid, 'verified': False, 'operation': operation,
            'code': 'family_readback_observation_only', 'readback': response,
            'next_action': 'operator_reconciliation'}
