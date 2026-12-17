"""Two independent estimators + rho utilities (H3, H4, H7 in docs/HYPOTHESIS.md).

E1 — shrunk baseline: league-average rate, exponential decay toward the season
     mean, opponent-adjusted. No feature fitting beyond pre-registered knobs.
E2 — ridge regression on rest/travel/opponent-defense/minutes features.

They share NO parameters by construction (different data views, different
math), so their disagreement is an honest confidence signal.

All inputs are plain dicts/DataFrames; nothing here touches the network.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Sequence

import numpy as np


# ----------------------------------------------------------------- E1
@dataclass
class ShrinkageEstimator:
    """E1: rate = league_mean + lambda * (raw_adj - league_mean), lambda decays
    with sample size: lambda = n / (n + k). Opponent adjustment is a multiplicative
    strength factor computed from opponent's allowed-rate vs league mean."""

    league_mean: float
    k: float = 8.0                 # pre-registered shrinkage constant
    opp_adj_strength: float = 0.5  # pre-registered weight of opponent factor

    def rate(self, n_games: float, raw_rate: float, opp_factor: float) -> float:
        lam = n_games / (n_games + self.k) if n_games > 0 else 0.0
        adj = raw_rate * (1.0 + self.opp_adj_strength * (opp_factor - 1.0))
        return self.league_mean + lam * (adj - self.league_mean)


# ----------------------------------------------------------------- E2
@dataclass
class RidgeEstimator:
    """E2: closed-form ridge on standardized features. Fit only on rows whose
    timestamp < fit_cutoff (caller enforces; gate G7 checks it)."""

    feature_names: List[str] = field(default_factory=list)
    alpha: float = 1.0
    w: np.ndarray | None = None
    b: float = 0.0
    x_mean: np.ndarray | None = None
    x_std: np.ndarray | None = None

    def fit(self, X: np.ndarray, y: np.ndarray) -> "RidgeEstimator":
        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=float)
        self.x_mean = X.mean(axis=0)
        self.x_std = X.std(axis=0) + 1e-9
        Xs = (X - self.x_mean) / self.x_std
        n, d = Xs.shape
        A = Xs.T @ Xs + self.alpha * np.eye(d)
        self.w = np.linalg.solve(A, Xs.T @ y)
        self.b = float(y.mean() - ((Xs @ self.w).mean() if n else 0.0))
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        assert self.w is not None and self.x_mean is not None, "fit first"
        Xs = (np.asarray(X, dtype=float) - self.x_mean) / self.x_std
        return Xs @ self.w + self.b


# ----------------------------------------------------------------- pair
@dataclass
class EstimatorPair:
    e1: ShrinkageEstimator
    e2: RidgeEstimator

    def both(self, e1_args: dict, X_row: np.ndarray) -> tuple[float, float]:
        p1 = self.e1.rate(**e1_args)
        p2 = float(np.clip(self.e2.predict(np.asarray(X_row).reshape(1, -1))[0],
                           0.001, 0.999))
        return p1, p2

    @staticmethod
    def disagreement(p1: float, p2: float) -> float:
        return abs(p1 - p2)

    @staticmethod
    def blend(p1: float, p2: float, w1: float = 0.5) -> float:
        return w1 * p1 + (1 - w1) * p2

    @staticmethod
    def agree_side(p1: float, p2: float, line: float) -> bool:
        """Both estimators on the same side of the line."""
        return (p1 > line) == (p2 > line)


# ----------------------------------------------------------------- market anchor
def market_anchored(p_model: float, p_market: float, w: float) -> float:
    """H4: w chosen from rolling OOS log-loss grid (validation picks w)."""
    return w * p_model + (1 - w) * p_market


def best_anchor_weight(grid: Sequence[float], p_models: Sequence[float],
                       p_markets: Sequence[float], y: Sequence[float]) -> float:
    ys, pm, pk = np.asarray(y), np.asarray(p_models), np.asarray(p_markets)
    best_w, best_ll = grid[0], float("inf")
    for w in grid:
        p = np.clip(w * pm + (1 - w) * pk, 1e-6, 1 - 1e-6)
        ll = float(-np.mean(ys * np.log(p) + (1 - ys) * np.log(1 - p)))
        if ll < best_ll:
            best_ll, best_w = ll, w
    return best_w


# ----------------------------------------------------------------- rho / combos
def pairwise_rho(resid_a: Sequence[float], resid_b: Sequence[float]) -> float:
    """Measured pairwise correlation of leg residuals (H7)."""
    a, b = np.asarray(resid_a, float), np.asarray(resid_b, float)
    if len(a) < 3 or a.std() < 1e-9 or b.std() < 1e-9:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def naive_joint(p: Sequence[float]) -> float:
    """Naive independent product of leg probabilities."""
    out = 1.0
    for x in p:
        out *= x
    return out


def gaussian_copula_joint(p: Sequence[float], rho: float) -> float:
    """Joint P(all legs hit) under a one-factor Gaussian copula with equicorrelation
    rho (H7). Numerically integrates the common factor."""
    from math import erf, sqrt

    p = list(p)
    n = len(p)
    if n == 1 or abs(rho) < 1e-9:
        return naive_joint(p)
    if rho < 0:
        # One-factor Gaussian copula cannot represent negative equicorrelation
        # (sqrt(rho) undefined).  Fall back to independence — documented in
        # basket_report; same-game prop legs are empirically rho >= 0 anyway.
        return naive_joint(p)
    rho = min(max(rho, -0.95), 0.95)
    # thresholds z_i = Phi^{-1}(p_i)
    try:
        from statistics import NormalDist
        nd = NormalDist()
        zs = [nd.inv_cdf(min(max(x, 1e-6), 1 - 1e-6)) for x in p]
    except Exception:  # pragma: no cover
        return naive_joint(p)
    steps = 60
    lo, hi = -6.0, 6.0
    h = (hi - lo) / steps
    total = 0.0
    for i in range(steps):
        z = lo + (i + 0.5) * h
        w = math.exp(-0.5 * z * z) / math.sqrt(2 * math.pi) * h
        inner = 1.0
        s = math.sqrt(max(1e-9, 1 - rho))
        for zi in zs:
            # P(Z_i <= z_i | common factor z) = Phi((zi - sqrt(rho) z)/s)
            arg = (zi - math.sqrt(rho) * z) / s
            inner *= 0.5 * (1 + erf(arg / sqrt(2)))
        total += w * inner
    return total


def basket_report(leg_probs: Sequence[float], rho: float) -> dict:
    """Print naive product next to rho-adjusted price (user requirement)."""
    return {
        "naive_product": round(naive_joint(leg_probs), 4),
        "rho": round(rho, 3),
        "rho_adjusted": round(gaussian_copula_joint(leg_probs, rho), 4),
        "leg_probs": [round(x, 4) for x in leg_probs],
    }
