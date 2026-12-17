"""Fee model — explicitly *unverified* against Kalshi's published schedule.

Kalshi's trading fee for standard markets is documented as

    fee = ceil(0.07 × contracts × price × (1 − price))     [in dollars/cents]

with a different coefficient (0.035) on some series. This module implements it with the
coefficient as a parameter and labels every use ``fee_model_verified: false`` so the site can
show fee-sensitivity instead of asserting a number it cannot check from this sandbox.

``tests/test_fees.py`` checks the arithmetic (monotonicity, ceiling, symmetry at p and 1-p),
not the coefficient.
"""

from __future__ import annotations

import math

STANDARD_COEFFICIENT = 0.07
REDUCED_COEFFICIENT = 0.035


def trade_fee_usd(contracts: int, price: float, coefficient: float = STANDARD_COEFFICIENT,
                  minimum_cents: int = 1) -> float:
    """Total fee in dollars, rounded up to the next whole cent (as documented)."""
    if contracts <= 0 or not 0.0 <= price <= 1.0 or coefficient <= 0:
        return 0.0
    raw_cents = 100.0 * coefficient * contracts * price * (1.0 - price)
    cents = max(math.ceil(raw_cents - 1e-9), minimum_cents if contracts > 0 else 0)
    return cents / 100.0


def fee_per_contract(price: float, coefficient: float = STANDARD_COEFFICIENT) -> float:
    return trade_fee_usd(1, price, coefficient)


def fee_curve(coefficient: float = STANDARD_COEFFICIENT) -> list[dict[str, float]]:
    """Fee per contract across the price grid — the curve is hump-shaped, peaking at 0.50."""
    return [{"price": p / 100, "fee_per_contract": fee_per_contract(p / 100, coefficient)}
            for p in range(5, 100, 5)]


def fee_sensitivity(price: float, payoff: float = 1.0) -> list[dict[str, float]]:
    """Break-even probability under the standard, the reduced, and a zero-fee assumption."""
    rows = []
    for label, coef in (("standard_0.07", STANDARD_COEFFICIENT),
                        ("reduced_0.035", REDUCED_COEFFICIENT),
                        ("assumed_zero", 0.0)):
        fee = fee_per_contract(price, coef)
        rows.append({"assumption": label, "fee_per_contract": fee,
                     "breakeven_prob": round(price + fee, 4)})
    return rows
