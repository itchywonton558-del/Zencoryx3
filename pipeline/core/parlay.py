"""Parlay pricing.

The naive price of a parlay is the product of leg probabilities. That is only correct if
the legs are independent, which they never are: same-game legs share pace, blowout risk,
officiating and the same quarterback. Correlated legs are *positively* correlated far more
often than not, which makes the naive product **understate** the true hit rate — a parlay
that looks like +EV on the product is frequently -EV once ρ is priced in.

So every parlay this repository publishes carries both numbers:

* ``naive_prob``      = Π p_i                (what an independence assumption gives)
* ``correlated_prob`` = the same product under a measured correlation matrix
* ``rho_source``      = which measured ρ was used (and its sample size), or ``unmeasured``

A parlay whose only support is the naive product is not a bet, it is arithmetic.
"""

from __future__ import annotations

import math
import random
from typing import Sequence

from .stats import bivariate_normal_cdf, norm_ppf, shrinkage_rho

DEFAULT_RHO = 0.0


def naive_product(ps: Sequence[float]) -> float:
    p = 1.0
    for x in ps:
        p *= x
    return p


def _cholesky(corr: list[list[float]]) -> list[list[float]]:
    n = len(corr)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = corr[i][j] - sum(L[i][k] * L[j][k] for k in range(j))
            if i == j:
                L[i][j] = math.sqrt(max(s, 1e-12))
            else:
                L[i][j] = s / L[j][j] if L[j][j] > 1e-12 else 0.0
    return L


def parlay_prob_2leg(p1: float, p2: float, rho: float) -> float:
    """Exact 2-leg probability under a Gaussian copula.

    P(both) = Φ2(z1, z2; ρ) with z_i = Φ⁻¹(p_i) — the copula keeps each leg's marginal
    exactly p_i and only changes their joint behaviour.
    """
    z1, z2 = norm_ppf(min(max(p1, 1e-9), 1 - 1e-9)), norm_ppf(min(max(p2, 1e-9), 1 - 1e-9))
    return bivariate_normal_cdf(z1, z2, rho)


def parlay_prob_mc(ps: Sequence[float], corr: list[list[float]] | float,
                   n: int = 40000, seed: int = 7) -> float:
    """Monte-Carlo Gaussian-copula probability for k legs with a full correlation matrix."""
    k = len(ps)
    if k == 0:
        return 1.0
    if k == 1:
        return ps[0]
    if isinstance(corr, (int, float)):
        corr = [[1.0 if i == j else float(corr) for j in range(k)] for i in range(k)]
    # keep the matrix positive definite after shrinkage
    mat = [[max(-0.99, min(0.99, corr[i][j])) if i != j else 1.0 for j in range(k)]
           for i in range(k)]
    L = _cholesky(mat)
    zs = [norm_ppf(min(max(p, 1e-9), 1 - 1e-9)) for p in ps]
    rng = random.Random(seed)
    hits = 0
    for _ in range(n):
        z = [rng.gauss(0.0, 1.0) for _ in range(k)]
        ok = True
        for i in range(k):
            xi = sum(L[i][j] * z[j] for j in range(i + 1))
            if xi > zs[i]:
                ok = False
                break
        if ok:
            hits += 1
    return hits / n


def estimate_rho(pair_rows: Sequence[tuple[int, int]], prior: float = DEFAULT_RHO,
                 strength: float = 30.0) -> dict[str, object]:
    """ρ from observed co-outcomes.

    ``pair_rows`` is a list of (leg_a_hit, leg_b_hit) 0/1 observations. The raw phi
    coefficient is shrunken toward ``prior`` by n/(n+strength) so that a 9-of-10 sample
    cannot hand you ρ = 0.8.
    """
    n11 = sum(1 for a, b in pair_rows if a and b)
    n10 = sum(1 for a, b in pair_rows if a and not b)
    n01 = sum(1 for a, b in pair_rows if b and not a)
    n00 = sum(1 for a, b in pair_rows if not a and not b)
    n = n11 + n10 + n01 + n00
    den = math.sqrt((n11 + n10) * (n01 + n00) * (n11 + n01) * (n10 + n00))
    raw = 0.0 if den == 0 else (n11 * n00 - n10 * n01) / den
    return {
        "n": n,
        "raw_rho": raw,
        "rho": shrinkage_rho(raw, n, prior, strength),
        "prior": prior,
        "cells": {"n11": n11, "n10": n10, "n01": n01, "n00": n00},
    }


def price_parlay(ps: Sequence[float], *, corr: list[list[float]] | float | None = None,
                 price: float | None = None, fee_per_contract: float = 0.0,
                 rho_source: str = "unmeasured", n: int = 40000, seed: int = 7
                 ) -> dict[str, object]:
    """Price a parlay both ways and show the difference.

    ``price`` is the total cost of one parlay contract paying 1. If it is omitted, the
    function still returns the probabilities so the *projection* surface can publish
    without touching a price (the surfaces are never mixed).
    """
    ps = [min(max(float(p), 1e-9), 1 - 1e-9) for p in ps]
    naive = naive_product(ps)
    if len(ps) == 1:
        correlated = ps[0]
    elif len(ps) == 2 and isinstance(corr, (int, float)):
        correlated = parlay_prob_2leg(ps[0], ps[1], float(corr))
    else:
        correlated = parlay_prob_mc(ps, corr if corr is not None else 0.0, n=n, seed=seed)

    out: dict[str, object] = {
        "legs": len(ps),
        "leg_probs": [round(p, 6) for p in ps],
        "naive_prob": round(naive, 6),
        "correlated_prob": round(correlated, 6),
        "naive_vs_correlated": round(count := (correlated - naive), 6),
        "relative_shift_pct": None if naive == 0 else round(100.0 * (correlated - naive) / naive, 2),
        "rho_source": rho_source,
        "method": "gaussian copula" if len(ps) > 1 else "single leg",
    }
    if price is not None:
        be = price + fee_per_contract
        out.update({
            "price": price,
            "breakeven_prob": round(be, 6),
            "edge_naive": round(naive - be, 6),
            "edge_correlated": round(correlated - be, 6),
            "ev_naive": round(naive - be, 6),
            "ev_correlated": round(correlated - be, 6),
            "flag": (
                "BOTH_CLEAR" if (naive > be and correlated > be) else
                "CORRELATED_ONLY" if correlated > be else
                "NAIVE_ONLY" if naive > be else
                "NEITHER_CLEARS"
            ),
        })
    return out
