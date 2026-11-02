"""Offline policy decisions. Does not authorize or execute Amazon writes."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR


@dataclass(frozen=True)
class Snapshot:
    company: str
    marketplace: str
    sku: str
    currency: str
    observed_at: datetime
    current_price: Decimal
    landed_cost: Decimal | None
    current_bid: Decimal


@dataclass(frozen=True)
class Policy:
    company: str
    marketplace: str
    currency: str
    enabled: bool
    min_price: Decimal | None
    max_price: Decimal | None
    price_step: Decimal
    bid_step: Decimal
    max_bid: Decimal | None


@dataclass(frozen=True)
class Decision:
    price: Decimal | None = None
    bid: Decimal | None = None
    reasons: tuple[str, ...] = ()


def _valid(value: Decimal) -> bool:
    return isinstance(value, Decimal) and value.is_finite() and value >= 0


def _bounded(target, lower, upper, current, quantum):
    lower = lower.quantize(quantum, rounding=ROUND_CEILING)
    upper = upper.quantize(quantum, rounding=ROUND_FLOOR)
    if lower > upper:
        return None
    result = max(lower, min(upper, target.quantize(quantum, rounding=ROUND_FLOOR)))
    return result if result != current else None


def decide(snapshot: Snapshot, policy: Policy, now: datetime, *,
           price: Decimal | None = None, bid: Decimal | None = None) -> Decision:
    """Bound proposed values; execution additionally needs fresh auth/job checks.

    This core handles two-decimal currencies only. Other currencies fail closed.
    Bid decisions require a separate worker check of budget, maturity and cooldown.
    """
    s, p = snapshot, policy
    if (s.company, s.marketplace, s.currency) != (p.company, p.marketplace, p.currency):
        raise ValueError('Company, marketplace and currency must match')
    if s.currency not in {'USD', 'GBP', 'INR', 'CAD', 'MXN', 'EUR'}:
        raise ValueError('Currency precision is not configured')
    if any(x.tzinfo is None or x.utcoffset() is None for x in (now, s.observed_at)):
        raise ValueError('Timezone-aware timestamps required')
    values = [s.current_price, s.current_bid, p.price_step, p.bid_step]
    values += [v for v in (s.landed_cost, p.min_price, p.max_price, p.max_bid, price, bid) if v is not None]
    if not all(_valid(v) for v in values) or s.current_price == 0:
        raise ValueError('Money must be finite nonnegative Decimal; current price must be positive')
    if p.price_step > 1 or p.bid_step > 1:
        raise ValueError('Step fractions must be between zero and one')
    if p.min_price is not None and p.max_price is not None and p.min_price > p.max_price:
        raise ValueError('Minimum price exceeds maximum price')
    if not p.enabled:
        return Decision(reasons=('paused',))
    if not timedelta(0) <= now - s.observed_at <= timedelta(hours=2):
        return Decision(reasons=('stale_or_future_data',))
    reasons = []
    new_price = new_bid = None
    quantum = Decimal('0.01')
    if price is not None:
        if s.landed_cost is None:
            reasons.append('missing_cost')
        elif p.min_price is None or p.max_price is None:
            reasons.append('missing_price_limits')
        else:
            lower = max(p.min_price, s.landed_cost, s.current_price * (1-p.price_step))
            upper = min(p.max_price, s.current_price * (1+p.price_step))
            new_price = _bounded(price, lower, upper, s.current_price, quantum)
            if new_price is None:
                reasons.append('no_permitted_price_change')
    if bid is not None:
        if p.max_bid is None:
            reasons.append('missing_bid_limit')
        else:
            new_bid = _bounded(bid, s.current_bid * (1-p.bid_step),
                               min(p.max_bid, s.current_bid * (1+p.bid_step)),
                               s.current_bid, quantum)
            if new_bid is None:
                reasons.append('no_permitted_bid_change')
    return Decision(new_price, new_bid, tuple(reasons))
