"""Kalshi taker fees — official formula, cited and unit-tested.

Fee schedule (official): https://kalshi.com/docs/kalshi-fee-schedule.pdf
(effective 2026-07-07, per python/kalshi_paper.py which cites the same PDF).

    taker fee = 0.07 * C * P * (1 - P)   (P in dollars, C = contracts)

rounded UP to the centicent (1/100 of a cent), reported in cents with up to
4 decimals — the same rounding the exchange applies for direct members.
"""
from __future__ import annotations

import math

FEE_COEFFICIENT = 0.07
FEE_SCHEDULE_URL = "https://kalshi.com/docs/kalshi-fee-schedule.pdf"


def taker_fee_cents(price_cents: float, contracts: int = 1) -> float:
    """Official taker fee in cents, rounded UP to the centicent."""
    p = price_cents / 100.0
    fee_dollars = FEE_COEFFICIENT * contracts * p * (1.0 - p)
    return math.ceil(fee_dollars * 10000 - 1e-9) / 100.0


def settlement_pnl_cents(side: str, entry_price_cents: float, fee_cents: float,
                         result: str) -> float:
    """Hold to settlement: the winning side pays 100c, the losing side 0.

    Entry cost and the entry fee are both sunk. `result` must be 'yes'/'no'.
    """
    if side not in ("yes", "no"):
        raise ValueError(f"unknown side {side!r}")
    if result not in ("yes", "no"):
        raise ValueError(f"unknown result {result!r}")
    payoff = 100.0 if result == side else 0.0
    return round(payoff - entry_price_cents - fee_cents, 4)
