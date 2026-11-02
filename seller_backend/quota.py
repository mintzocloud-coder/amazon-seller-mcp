"""Atomic quota reservations across PostgreSQL replicas."""
import math
import time
from sqlalchemy import select, update
from .store import quotas


def reserve(engine,buckets,now=None):
    now=time.time() if now is None else now
    if not buckets or not math.isfinite(now): raise ValueError('Quota configuration required')
    if len({b[0] for b in buckets})!=len(buckets): raise ValueError('Duplicate quota keys')
    if not all(key and math.isfinite(rate) and rate>0 and math.isfinite(burst) and burst>=1 for key,rate,burst in buckets):
        raise ValueError('Invalid rate or burst')
    if engine.dialect.name=='postgresql':
        from sqlalchemy.dialects.postgresql import insert
    elif engine.dialect.name=='sqlite':
        from sqlalchemy.dialects.sqlite import insert
    else: raise ValueError('Unsupported quota store')
    with engine.begin() as db:
        balances=[];delay=0
        for key,rate,burst in sorted(buckets):
            db.execute(insert(quotas).values(key=key,tokens=float(burst),updated=now).on_conflict_do_nothing(index_elements=['key']))
            row=db.execute(select(quotas).where(quotas.c.key==key).with_for_update()).mappings().one()
            available=min(burst,row['tokens']+max(0,now-row['updated'])*rate)
            delay=max(delay,max(0,(1-available)/rate))
            balances.append((key,available,max(row['updated'],now)))
        for key,available,updated_at in balances:
            db.execute(update(quotas).where(quotas.c.key==key).values(tokens=available-(1 if delay==0 else 0),updated=updated_at))
        return delay


def reserve_window(engine,key,limit=5,seconds=300,now=None):
    """Exact persisted rolling window; uncertainty never refunds a reservation."""
    import secrets
    from sqlalchemy import insert as plain_insert,delete,func
    from .store import window_events
    now=time.time() if now is None else now
    if not key or type(limit)is not int or limit<1 or seconds<=0:raise ValueError('Invalid rolling window')
    if engine.dialect.name=='postgresql':
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    anchor='window:'+key
    with engine.begin() as db:
        db.execute(insert(quotas).values(key=anchor,tokens=0,updated=now).on_conflict_do_nothing(index_elements=['key']))
        db.execute(select(quotas).where(quotas.c.key==anchor).with_for_update()).one()
        db.execute(delete(window_events).where(window_events.c.key==key,window_events.c.created<=now-seconds))
        count,oldest=db.execute(select(func.count(),func.min(window_events.c.created)).where(window_events.c.key==key)).one()
        if count>=limit:return max(.001,oldest+seconds-now)
        db.execute(plain_insert(window_events).values(id=secrets.token_hex(16),key=key,created=now))
        return 0
