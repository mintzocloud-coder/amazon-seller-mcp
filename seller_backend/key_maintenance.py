"""Operator-only, bounded same-mode token re-encryption.

Never expose this function through MCP or an end-user HTTP route. Authorization
belongs to the separately authenticated maintenance job/CLI and its database IAM.
No plaintext is returned, logged, compared in SQL, or included in error messages.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import case,func,select,update
from sqlalchemy.engine import Engine

from .oauth_server import oauth_flows
from .security import EnvelopeTokenVault,RotatingFernetVault
from .store import connections,operation_state


class KeyMaintenanceError(ValueError):
    """Constant-message operator error without SQL, parameters or vault details."""


@dataclass(frozen=True)
class BatchResult:
    target: str
    scanned: int
    rotated: int
    conflicts: int
    rejected: int
    next_cursor: str | None
    exhausted: bool


_TARGETS={
    'connections':(connections,connections.c.id,connections.c.secret),
    'oauth_flows':(oauth_flows,oauth_flows.c.hash,oauth_flows.c.verifier),
    'operation_state':(operation_state,operation_state.c.job_id,operation_state.c.secret),
}


def rotate_batch(engine: Engine,vault,*,mode: str,target: str,limit: int=100,
                 after: str | None=None,max_ciphertext_bytes: int=65536) -> BatchResult:
    """Rotate at most one page of one fixed encrypted column, using current vault.

    A lexical primary-key cursor bounds work. Empty/NULL values are excluded;
    corrupt, cross-mode and oversized values count as rejected and remain intact.
    Each replacement commits separately with a primary-key+old-ciphertext CAS;
    conflicts are skipped, never retried using a stale snapshot. Reads and vault
    calls hold no database transaction/row lock across KMS network calls.

    `exhausted` only reports the observed page boundary, not a stable global scan.
    New rows before the cursor can be missed during concurrent writes. Keep all
    readers/writers on the new compatible key set and repeat a complete sweep.
    This helper neither deletes data nor retires keys and does not migrate modes.
    """
    expected={'fernet':RotatingFernetVault,'kms':EnvelopeTokenVault}
    if (not isinstance(mode,str) or mode not in expected or not isinstance(vault,expected[mode])
            or not isinstance(target,str) or target not in _TARGETS
            or type(limit) is not int or not 1 <= limit <= 1000
            or type(max_ciphertext_bytes) is not int or not 128 <= max_ciphertext_bytes <= 4194304
            or (after is not None and (not isinstance(after,str) or not 1 <= len(after) <= 64
                                      or not after.isascii() or not after.isalnum()))):
        raise KeyMaintenanceError('Invalid token maintenance configuration')
    # SQLAlchemy SQL/result logging can reveal ciphertext or row identity before
    # our exception boundary sees it. Reject echo/INFO engines instead of changing
    # shared engine/global logger settings. Use an isolated quiet maintenance job.
    if not isinstance(engine,Engine) or engine.echo or engine.logger.isEnabledFor(20):
        raise KeyMaintenanceError('A quiet maintenance database engine is required')
    table,primary,ciphertext=_TARGETS[target]
    # Bound the entire materialized page, not only each individual TEXT value.
    # Ciphertext is ASCII; malformed Unicode rows can use at most 4x this storage.
    page_limit=min(limit,8388608//max_ciphertext_bytes)
    # Do not materialize an unbounded TEXT column even for a malformed database
    # row. ASCII ciphertext is normal; enforce its actual byte size again below.
    length=func.length(ciphertext)
    query=select(primary,case((length<=max_ciphertext_bytes,ciphertext),else_=None),length).where(
        ciphertext.is_not(None),ciphertext!='').order_by(primary).limit(page_limit)
    if after is not None:query=query.where(primary>after)
    try:
        with engine.connect() as db:rows=db.execute(query).all()
    except Exception:
        raise KeyMaintenanceError('Token maintenance storage unavailable') from None
    rotated=conflicts=rejected=0
    for row_id,old,old_length in rows:
        # Keep corrupt/overlong identities out of results/cursors. A violation is
        # a schema/integrity problem requiring an operator repair, not log output.
        if not isinstance(row_id,str) or not 1 <= len(row_id) <= 64 or not row_id.isascii() or not row_id.isalnum():
            raise KeyMaintenanceError('Token maintenance row identity rejected')
        try:
            if not isinstance(old,str) or old_length>max_ciphertext_bytes:
                raise ValueError()
            original=old.encode('ascii')
            if len(original)>max_ciphertext_bytes or (original.startswith(b'kms1:') != (mode=='kms')):
                raise ValueError()
            replacement=vault.rotate(original)
            if (not isinstance(replacement,bytes) or not replacement
                    or len(replacement)>max_ciphertext_bytes
                    or (replacement.startswith(b'kms1:') != (mode=='kms'))):
                raise ValueError()
            replacement_text=replacement.decode('ascii')
        except Exception:
            # This includes tampering, unavailable decrypt keys/KMS permissions,
            # wrong context, bad envelopes and size errors. Return no raw details.
            rejected+=1
            continue
        try:
            with engine.begin() as db:
                changed=db.execute(update(table).where(primary==row_id,ciphertext==old).values(
                    {ciphertext.name:replacement_text})).rowcount
                if changed not in (0,1):raise KeyMaintenanceError('Token maintenance write outcome rejected')
        except Exception:
            # Prior rows may already have committed. Re-running a page is safe;
            # never claim a batch-wide rollback or return database error details.
            raise KeyMaintenanceError('Token maintenance storage unavailable') from None
        if changed==1:rotated+=1
        else:conflicts+=1
    exhausted=len(rows)<page_limit
    return BatchResult(target=target,scanned=len(rows),rotated=rotated,conflicts=conflicts,
                       rejected=rejected,next_cursor=None if exhausted else rows[-1][0],exhausted=exhausted)
