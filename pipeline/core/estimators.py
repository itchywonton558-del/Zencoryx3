"""Two independent estimators, and the disagreement between them as the headline.

Why two, and why not blend them
-------------------------------
A single blended rating hides exactly the information a trader needs: how much the answer
moves when you change your mind about the mechanism. So this module keeps two models that
use *different* inputs and *different* functional forms, publishes their disagreement as the
primary confidence signal, and only then shows the blend underneath.

Estimator A — ``MinutesRate`` (bottom-up)
    projection = projected_minutes × per-minute rate × opponent pace/defence multiplier,
    with the per-minute rate shrunk toward the league mean by empirical Bayes.
    Inputs: player game logs, rotation model, pace.

Estimator B — ``RidgeContext`` (top-down)
    projection = league mean + home/away + rest/B2B + opponent defensive rating
    + team offensive rating, fitted by ridge regression on standardised context features.
    Inputs: team advanced stats, schedule context. It never sees the player's per-minute rate,
    which is what makes its errors different from A's.

Headline = disagreement (z-gap between A and B), blend = precision-weighted mean, shown under it.

Neither estimator is allowed to see a market price. The market enters only later, as a
*prior* whose weight is set by measured out-of-sample log-loss (``stats.blend_weight_by_logloss``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any, Sequence

from .stats import empirical_bayes_beta, norm_cdf, shrink_rate


@dataclass
class Estimate:
    name: str
    mean: float
    sd: float
    inputs_used: list[str]
    notes: str = ""

    def interval(self, z: float = 1.0) -> tuple[float, float]:
        return (self.mean - z * self.sd, self.mean + z * self.sd)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"interval_1sd": [round(x, 4) for x in self.interval(1.0)]}


@dataclass
class Disagreement:
    abs_diff: float
    z_gap: float
    overlap: float          # overlap coefficient of the two 1-sd intervals, 0..1
    headline: str
    blend: float
    blend_sd: float
    publishable: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def disagreement(a: Estimate, b: Estimate, max_publishable_z: float = 1.0) -> Disagreement:
    """Quantify how far apart the two estimators are.

    ``z_gap`` > 1 means the models differ by more than the combined 1-sd uncertainty — i.e.
    at least one of them is wrong about something structural. Such a row is *not* publishable
    on the projection surface; it is published on the flagged surface with both estimates shown.
    """
    pooled = math.sqrt(max(a.sd ** 2 + b.sd ** 2, 1e-12))
    z_gap = abs(a.mean - b.mean) / pooled

    lo_a, hi_a = a.interval(1.0)
    lo_b, hi_b = b.interval(1.0)
    inter = max(0.0, min(hi_a, hi_b) - max(lo_a, lo_b))
    union = max(hi_a, hi_b) - min(lo_a, lo_b)
    overlap = 0.0 if union <= 0 else max(0.0, min(1.0, inter / union))

    # precision-weighted blend, computed but displayed *under* the disagreement
    wa = 1.0 / max(a.sd ** 2, 1e-12)
    wb = 1.0 / max(b.sd ** 2, 1e-12)
    blend = (wa * a.mean + wb * b.mean) / (wa + wb)
    blend_sd = math.sqrt(1.0 / (wa + wb))

    if z_gap <= max_publishable_z:
        headline = "agreement"
    elif z_gap <= 2.0:
        headline = "disagreement"
    else:
        headline = "severe disagreement"
    return Disagreement(
        abs_diff=round(abs(a.mean - b.mean), 4),
        z_gap=round(z_gap, 4),
        overlap=round(overlap, 4),
        headline=headline,
        blend=round(blend, 4),
        blend_sd=round(blend_sd, 4),
        publishable=z_gap <= max_publishable_z,
    )


# --------------------------------------------------------------------------------------
# Estimator A: minutes × rate, shrunk
# --------------------------------------------------------------------------------------

@dataclass
class MinutesRateModel:
    stat: str = "points"
    alpha: float = 1.0
    beta: float = 1.0

    @classmethod
    def fit(cls, rows: Sequence[tuple[float, float]], stat: str = "points") -> "MinutesRateModel":
        """``rows`` = (stat_total, minutes_played). Returns a fitted rate + shrinkage prior."""
        rate_rows = [(s, m) for s, m in rows if m > 0]
        if not rate_rows:
            return cls(stat=stat)
        # treat each game as (makes, attempts) at per-36-minute scale for the Beta moments
        a, b = empirical_bayes_beta([(s, max(m, 1e-6) * 1.0) for s, m in rate_rows])
        return cls(stat=stat, alpha=a, beta=b)

    def project(self, *, projected_minutes: float, games: Sequence[tuple[float, float]],
                pace_multiplier: float = 1.0, defense_multiplier: float = 1.0,
                minutes_elasticity: float = 0.9) -> Estimate:
        """Bottom-up projection with an explicit minutes-elasticity term."""
        tot_stat = sum(s for s, _ in games)
        tot_min = sum(m for _, m in games)
        n = len(games)
        if tot_min <= 0 or n == 0:
            return Estimate("MinutesRate", float("nan"), float("nan"),
                            ["player_game_logs"], "no minutes: cannot project")
        prior_mean = self.alpha / (self.alpha + self.beta)
        # shrunk production per minute, then scaled from the player's own baseline minutes
        # to the projected minutes with an explicit elasticity (<1: extra minutes are cheaper)
        rate = shrink_rate(tot_stat, tot_min, self.alpha, self.beta, prior_mean=prior_mean)
        baseline_minutes = tot_min / n
        mean = rate * baseline_minutes * (projected_minutes / baseline_minutes) ** minutes_elasticity
        mean *= pace_multiplier * defense_multiplier
        # sd: Poisson-ish counting noise scaled to the new minutes plus model error
        base_sd = math.sqrt(max(mean, 0.0)) * 0.9
        model_sd = 0.10 * abs(mean) + 1.0
        return Estimate("MinutesRate", mean, math.sqrt(base_sd ** 2 + model_sd ** 2),
                        ["player_game_logs", "rotation_model", "pace", "opponent_defense"],
                        f"rate={rate:.4f} per minute, baseline={baseline_minutes:.1f} min, elasticity={minutes_elasticity}")


# --------------------------------------------------------------------------------------
# Estimator B: ridge on context features
# --------------------------------------------------------------------------------------

@dataclass
class RidgeContextModel:
    features: list[str]
    coefs: list[float]
    intercept: float = 0.0
    lam: float = 1.0
    resid_sd: float = 1.0

    @staticmethod
    def _solve(a: list[list[float]], b: list[float]) -> list[float]:
        """Gaussian elimination with partial pivoting (small dense systems only)."""
        n = len(b)
        m = [row[:] + [b[i]] for i, row in enumerate(a)]
        for col in range(n):
            piv = max(range(col, n), key=lambda r: abs(m[r][col]))
            if abs(m[piv][col]) < 1e-12:
                continue
            m[col], m[piv] = m[piv], m[col]
            pv = m[col][col]
            m[col] = [v / pv for v in m[col]]
            for r in range(n):
                if r != col and m[r][col] != 0.0:
                    f = m[r][col]
                    m[r] = [m[r][k] - f * m[col][k] for k in range(n + 1)]
        return [m[i][n] for i in range(n)]

    @classmethod
    def fit(cls, X: Sequence[Sequence[float]], y: Sequence[float], features: Sequence[str],
            lam: float = 1.0) -> "RidgeContextModel":
        k = len(features)
        if not X or k == 0:
            return cls(features=list(features), coefs=[0.0] * k)
        # standardise
        cols = list(zip(*X))
        mus, sds = [], []
        for c in cols:
            mu = sum(c) / len(c)
            sd = math.sqrt(sum((v - mu) ** 2 for v in c) / max(len(c) - 1, 1)) or 1.0
            mus.append(mu)
            sds.append(sd)
        Z = [[(x[i] - mus[i]) / sds[i] for i in range(k)] for x in X]
        ybar = sum(y) / len(y)
        yc = [v - ybar for v in y]
        # (Z'Z + lam I) b = Z'y   (intercept handled by centring)
        xtx = [[sum(Z[r][i] * Z[r][j] for r in range(len(Z))) + (lam if i == j else 0.0)
                for j in range(k)] for i in range(k)]
        xty = [sum(Z[r][i] * yc[r] for r in range(len(Z))) for i in range(k)]
        coefs = cls._solve(xtx, xty)
        # store in *raw* units so predict() can use unstandardised inputs
        raw = [coefs[i] / sds[i] for i in range(k)]
        intercept = ybar - sum(raw[i] * mus[i] for i in range(k))
        resid = [y[r] - (intercept + sum(raw[i] * X[r][i] for i in range(k)))
                 for r in range(len(y))]
        sd = math.sqrt(sum(r * r for r in resid) / max(len(resid) - k - 1, 1))
        return cls(features=list(features), coefs=raw, intercept=intercept, lam=lam, resid_sd=sd)

    def predict(self, x: dict[str, float]) -> float:
        return self.intercept + sum(self.coefs[i] * x.get(f, 0.0) for i, f in enumerate(self.features))

    def project(self, *, x: dict[str, float], extra_sd: float = 1.0) -> Estimate:
        mean = self.predict(x)
        sd = math.sqrt(self.resid_sd ** 2 + extra_sd ** 2)
        return Estimate("RidgeContext", mean, sd,
                        ["team_stats_advanced", "schedule_context", "home_away", "rest"],
                        f"lam={self.lam}, resid_sd={self.resid_sd:.3f}")


# --------------------------------------------------------------------------------------
# probability helpers
# --------------------------------------------------------------------------------------

def prob_over(mean: float, sd: float, line: float, push_mass: float = 0.0) -> float:
    """P(stat > line) for a normal predictive distribution with optional push mass."""
    if sd <= 0 or math.isnan(sd) or math.isnan(mean):
        return float("nan")
    p = 1.0 - norm_cdf((line - mean) / sd)
    return p * (1.0 - push_mass) + 0.5 * push_mass


def market_anchored_prior(model_p: float, market_p: float, w_model: float) -> float:
    """``w*model + (1-w)*market`` with ``w`` measured out-of-sample, not asserted."""
    w_model = max(0.0, min(1.0, w_model))
    return w_model * model_p + (1 - w_model) * market_p
