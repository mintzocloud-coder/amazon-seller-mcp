"""Report metadata inspection; never reconciles or resubmits a job."""
import json
import re
from datetime import datetime, timezone
from urllib.parse import quote

from sqlalchemy import select

from .store import runtime


GROUP = 'seller_api_reports'
CREATE = 'POST /reports/2021-06-30/reports'
_ID = re.compile(r'[A-Za-z0-9_-]{1,255}')
_DOCUMENT = re.compile(r'[A-Za-z0-9_.:-]{1,500}')


class _Unavailable(Exception):
    pass


def _object(value):
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict):
        raise ValueError('Object required')
    return value


def _markets(value):
    if (not isinstance(value, list) or not 1 <= len(value) <= 25
            or any(not isinstance(x, str) or not _ID.fullmatch(x) for x in value)
            or len(set(value)) != len(value)):
        raise ValueError('Marketplace evidence required')
    return set(value)


def _instant(value):
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError('Date evidence required')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Timezone evidence required')
    return parsed.astimezone(timezone.utc)


def _answer(job, state, code, **observed):
    return {'job_id': job['id'], 'job_status': job['status'],
            'verification_state': state, 'code': code,
            'job_status_changed': False, 'job_completion_verified': False,
            'historical_seller_binding': 'unavailable_in_legacy_checkpoint',
            'verification_scope': 'current_authorized_seller_report_metadata',
            'provider_generation_complete': False, 'contents_verified': False,
            'next_action': 'Keep quarantine; establish original seller evidence before reconciliation. Do not resubmit.',
            **observed}


def _snapshot(store, subject, job_id):
    job = store.get_job(subject, job_id)  # Unknown/foreign IDs never disclose job metadata.
    if job['kind'] != 'family_operation':
        raise _Unavailable('not_a_report_request_job')
    try:
        payload = _object(job['payload'])
        if (payload.get('group'), payload.get('operation')) != (GROUP, CREATE):
            raise _Unavailable('not_a_report_request_job')
        if job['status'] != 'needs_reconciliation' or job['lease'] is not None or job['lease_until'] is not None:
            raise _Unavailable('report_job_not_quarantined_or_has_lease')
        if payload.get('region') not in {'NA', 'EU', 'FE'}:
            raise ValueError('Region evidence required')
        body = _object(payload.get('body'))
        markets = _markets(body.get('marketplaceIds'))
        report_type = body.get('reportType')
        if not isinstance(report_type, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,127}', report_type):
            raise ValueError('Report type evidence required')
        for name in ('dataStartTime', 'dataEndTime'):
            if name in body:
                _instant(body[name])
        state = _object(store.saga(job))
        receipt = _object(state.get('receipt'))
        if state.get('submission_state') != 'accepted':
            raise ValueError('Accepted receipt required')
        report_id = receipt.get('reportId')
        if not isinstance(report_id, str) or not _ID.fullmatch(report_id):
            raise ValueError('Report ID evidence required')
    except (ValueError, TypeError, KeyError):
        raise _Unavailable('durable_report_evidence_invalid') from None
    except _Unavailable:
        raise
    except Exception:
        raise _Unavailable('durable_report_evidence_unavailable') from None
    with store.engine.connect() as db:
        row = db.execute(select(runtime).where(runtime.c.job_id == job_id)).mappings().first()
    if row is None:
        raise _Unavailable('persisted_actor_unavailable')
    actor = row['subject']
    try:
        if store.identity(actor)['company'] != job['company']:
            raise _Unavailable('persisted_actor_unavailable')
    except PermissionError:
        raise _Unavailable('persisted_actor_unavailable') from None
    sellers = {store.resolve_seller(actor, payload['region'], market) for market in markets}
    if None in sellers or len(sellers) != 1:
        raise _Unavailable('current_seller_binding_unavailable')
    seller = sellers.pop()
    active = [x for x in store.connections(actor) if x['provider'] == 'seller'
              and x['region'] == payload['region'] and x['external_id'] == seller and x['active']]
    if len(active) != 1:
        raise _Unavailable('current_seller_connection_unavailable')
    return {'job': job, 'runtime': dict(row), 'state': state, 'actor': actor,
            'seller': seller, 'connection': active[0], 'payload': payload,
            'body': body, 'markets': markets, 'report_id': report_id}


async def inspect_report_job(store, gateway, subject, job_id):
    """Inspect only an accepted Reports create job; all durable job state stays intact."""
    if not isinstance(job_id, str) or not re.fullmatch(r'[a-f0-9]{32}', job_id):
        raise ValueError('Existing report job identifier required')
    job = store.get_job(subject, job_id)
    try:
        saved = _snapshot(store, subject, job_id)
    except _Unavailable as exc:
        return _answer(job, 'unverifiable', str(exc))
    try:
        report = await gateway.request(saved['actor'], 'seller', saved['payload']['region'],
            'GET', '/reports/2021-06-30/reports/' + quote(saved['report_id'], safe=''),
            seller_id=saved['seller'])
    except Exception:
        # Do not expose provider messages, credentials or response bodies.
        current_job = store.get_job(subject, job_id)  # Recheck ownership before disclosure.
        return _answer(current_job, 'unverifiable', 'provider_report_read_unavailable')
    # A concurrent actor/tenant/connection/job change invalidates this observation.
    try:
        current = _snapshot(store, subject, job_id)
    except _Unavailable:
        return _answer(store.get_job(subject, job_id), 'unverifiable', 'report_evidence_changed_during_read')
    if current != saved:
        return _answer(current['job'], 'unverifiable', 'report_evidence_changed_during_read')
    try:
        if (not isinstance(report, dict) or report.get('reportId') != saved['report_id']
                or report.get('reportType') != saved['body']['reportType']
                or _markets(report.get('marketplaceIds')) != saved['markets']):
            raise ValueError('Report evidence mismatch')
        for name in ('dataStartTime', 'dataEndTime'):
            if name in saved['body'] and _instant(report.get(name)) != _instant(saved['body'][name]):
                raise ValueError('Date evidence mismatch')
        status = report.get('processingStatus')
        if status not in {'DONE', 'IN_QUEUE', 'IN_PROGRESS', 'FATAL', 'CANCELLED'}:
            raise ValueError('Unknown report status')
    except (ValueError, TypeError):
        return _answer(job, 'unverifiable', 'provider_report_metadata_mismatch')
    observed = {'report_id': saved['report_id'], 'report_type': saved['body']['reportType'],
                'marketplace_ids': sorted(saved['markets']), 'region': saved['payload']['region'],
                'observed_seller_id': saved['seller'], 'processing_status': status}
    if status == 'DONE':
        document = report.get('reportDocumentId')
        if not isinstance(document, str) or not _DOCUMENT.fullmatch(document):
            return _answer(job, 'unverifiable', 'done_report_document_unavailable', **observed)
        return _answer(job, 'completed_observed', 'report_done_historical_seller_unverified',
                       **observed, report_document_id=document, provider_generation_complete=True)
    if status == 'CANCELLED':
        return _answer(job, 'cancelled_observed', 'report_cancelled_may_have_no_data', **observed)
    if status == 'FATAL':
        return _answer(job, 'failed_observed', 'report_processing_failed', **observed)
    return _answer(job, 'pending_observed', 'report_processing_pending', **observed)


def register_report_verification_tool(safe_tool, subject, store, gateway):
    from mcp.types import ToolAnnotations

    @safe_tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                          idempotentHint=True, openWorldHint=True))
    async def verify_report_job(job_id: str) -> dict:
        """Read report metadata for one quarantined Reports create job in this company.
        GET-only provider inspection: never submits/cancels a report, downloads data,
        changes job status, or reconciles listing operations. Historical seller identity
        is unavailable for legacy receipts, so DONE does not verify the original job.
        """
        return await inspect_report_job(store, gateway, subject(), job_id)
