"""Kalshi taker-fee arithmetic from the pinned official fee evidence.

Source: https://kalshi.com/docs/kalshi-fee-schedule.pdf (effective 2026-07-07).
The multiplier is explicit per call; no universal series multiplier is assumed.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_CEILING

FEE_SCHEDULE_URL = "https://kalshi.com/docs/kalshi-fee-schedule.pdf"
COEFFICIENT = Decimal("0.07")
CENTICENT_DOLLARS = Decimal("0.0001")


def _decimal(value: object, label: str) -> Decimal:
    if value is None or isinstance(value, bool):
        raise ValueError(f"{label} must be numeric")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not result.is_finite():
        raise ValueError(f"{label} must be finite")
    return result


def _contracts(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("contracts must be a positive integer")
    return value


def taker_fee_cents(price_cents: Decimal | str | float | int,
                    contracts: int = 1, *, multiplier: Decimal | str | float | int) -> Decimal:
    """Return exact fee cents using combined positionCost+fee centicent rounding.

    In dollars, raw_fee = M*0.07*C*P*(1-P), positionCost = C*P, and
    rounded_total = ceil((positionCost+raw_fee)/0.0001)*0.0001.
    The returned fee is rounded_total-positionCost, multiplied by 100 for cents.
    """
    count = _contracts(contracts)
    price = _decimal(price_cents, "price_cents")
    if not Decimal("0") < price < Decimal("100"):
        raise ValueError("price_cents must be strictly between 0 and 100")
    mult = _decimal(multiplier, "multiplier")
    if mult < 0:
        raise ValueError("multiplier must be non-negative")
    p = price / Decimal("100")
    position_cost = Decimal(count) * p
    raw_fee = mult * COEFFICIENT * Decimal(count) * p * (Decimal("1") - p)
    rounded_total = ((position_cost + raw_fee) / CENTICENT_DOLLARS).to_integral_value(
        rounding=ROUND_CEILING
    ) * CENTICENT_DOLLARS
    return (rounded_total - position_cost) * Decimal("100")


def settlement_pnl_cents(side: str, entry_price_cents: Decimal | str | float | int,
                         fee_cents: Decimal | str | float | int, result: str,
                         contracts: int = 1) -> Decimal:
    """Net PnL in cents for a long binary contract held to settlement."""
    if side not in ("yes", "no"):
        raise ValueError("unknown side")
    if result not in ("yes", "no"):
        raise ValueError("unknown result")
    count = _contracts(contracts)
    price = _decimal(entry_price_cents, "entry_price_cents")
    fee = _decimal(fee_cents, "fee_cents")
    if not Decimal("0") < price < Decimal("100") or fee < 0:
        raise ValueError("invalid entry price or fee")
    payoff = Decimal("100") * Decimal(count) if result == side else Decimal("0")
    cost = price * Decimal(count) + fee
    return payoff - cost
