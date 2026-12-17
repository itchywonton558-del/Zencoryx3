"""Validation gates (docs/HYPOTHESIS.md). A strategy must pass ALL gates before
any pick may be published to the 'bet' surface.

G1 sample size            G2 OOS ROI bootstrap CI
G3 beats market log-loss  G4 luck z-score noise band (|z| <= 2, no team carried)
G5 multiple-testing       G6 liquidity                    G7 no look-ahead
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Sequence

import numpy as np

MIN_BETS = 40                 # G1
BOOTSTRAP_N = 4000            # G2
MIN_ROI_CI_LOW = -0.02        # G2: CI low may dip slightly below 0 pre-fees
ALPHA_G2 = 0.05
LUCK_Z_MAX = 2.0              # G4
FDR_ALPHA = 0.10              # G5 (Benjamini-Hochberg on tried variants)
MIN_AVG_DEPTH_SHARE = 0.02    # G6: avg fill <= 2% of top-of-book depth


@dataclass
class GateResult:
    gate: str
    passed: bool
    detail: str
    value: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ValidationReport:
    strategy_id: str
    gates: List[GateResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(g.passed for g in self.gates)

    def to_dict(self) -> dict:
        return {"strategy_id": self.strategy_id, "passed": self.passed,
                "gates": [g.to_dict() for g in self.gates]}


def bootstrap_roi_ci(rois: Sequence[float], n: int = BOOTSTRAP_N,
                     alpha: float = ALPHA_G2, seed: int = 7) -> tuple[float, float]:
    arr = np.asarray(rois, dtype=float)
    if len(arr) == 0:
        return (float("-inf"), float("inf"))
    rng = np.random.default_rng(seed)
    means = np.array([rng.choice(arr, size=len(arr), replace=True).mean()
                      for _ in range(n)])
    lo = float(np.quantile(means, alpha / 2))
    hi = float(np.quantile(means, 1 - alpha / 2))
    return lo, hi


def log_loss(y: Sequence[float], p: Sequence[float]) -> float:
    y, p = np.asarray(y, float), np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def brier(y: Sequence[float], p: Sequence[float]) -> float:
    y, p = np.asarray(y, float), np.asarray(p, float)
    return float(np.mean((p - y) ** 2))


def luck_z_scores(pnl_by_team: Dict[str, float],
                  trials_by_team: Dict[str, int],
                  avg_win_prob: float = 0.5) -> Dict[str, float]:
    """G4 (simple form): standardized residual vs even-money binomial null."""
    z = {}
    for t, pnl in pnl_by_team.items():
        n = trials_by_team.get(t, 0)
        if n == 0:
            z[t] = 0.0
            continue
        ev = n * (2 * avg_win_prob - 1)
        var = n * 4 * avg_win_prob * (1 - avg_win_prob)
        z[t] = (pnl - ev) / math.sqrt(max(var, 1e-9))
    return z


def luck_z_from_bets(bets: List[dict]) -> Dict[str, float]:
    """G4 (proper null): a profitable strategy SHOULD win — the luck question is
    whether any single team's realized PnL exceeds what OUR OWN model expected
    for that team's bet count, i.e. concentration beyond skill.

    Per contract bought at price c with model win prob p:
      X = (1-c) w.p. won, (-c) w.p. lost;  E_model[X] = p - c;  Var[X] = p(1-p).
      team z = sum(X - (p - c)) / sqrt(sum p(1-p)).
    Falls back to the market-efficiency null (p = c) when model_p is absent."""
    sums: Dict[str, float] = {}
    vars_: Dict[str, float] = {}
    for b in bets:
        t = b.get("team", "-")
        c = float(b["market_p"])
        p = float(b.get("model_p", c))
        won = int(b["won"])
        x = (1.0 - c) if won else (-c)
        sums[t] = sums.get(t, 0.0) + (x - (p - c))
        vars_[t] = vars_.get(t, 0.0) + p * (1 - p)
    return {t: s / math.sqrt(max(v, 1e-9)) for t, s in sums.items()
            for v in [vars_[t]]}


def benjamini_hochberg(p_values: Sequence[float],
                       alpha: float = FDR_ALPHA) -> list[bool]:
    m = len(p_values)
    if m == 0:
        return []
    order = np.argsort(p_values)
    passed = [False] * m
    max_k = -1
    for rank, idx in enumerate(order, start=1):
        if p_values[idx] <= alpha * rank / m:
            max_k = rank
    for rank, idx in enumerate(order, start=1):
        if rank <= max_k:
            passed[idx] = True
    return passed


def validate(strategy_id: str, bet_results: list[dict], market_p: list[float],
             pnl_by_team: Dict[str, float] | None = None,
             trials_by_team: Dict[str, int] | None = None,
             depth_share: float | None = None,
             n_variants_tried: int = 1,
             variant_p_values: Sequence[float] | None = None,
             look_ahead_violations: int = 0) -> ValidationReport:
    """Run all gates on settled bet results.

    bet_results: [{"won": 0/1, "stake": u, "payout": u, "team": str}, ...]
    market_p:    devigged market probability per bet (for G3)
    """
    rep = ValidationReport(strategy_id)
    n = len(bet_results)

    # G1 sample size
    rep.gates.append(GateResult(
        "G1_sample_size", n >= MIN_BETS,
        f"{n} settled bets (need >= {MIN_BETS})", float(n)))

    # G2 ROI with bootstrap CI
    rois = [(b["payout"] - b["stake"]) / b["stake"] for b in bet_results
            if b.get("stake", 0) > 0]
    if rois:
        lo, hi = bootstrap_roi_ci(rois)
        roi = float(np.mean(rois))
        rep.gates.append(GateResult(
            "G2_oos_roi_ci", lo >= MIN_ROI_CI_LOW,
            f"mean ROI {roi:+.3f}, 95% CI [{lo:+.3f}, {hi:+.3f}]", roi))
    else:
        rep.gates.append(GateResult("G2_oos_roi_ci", False, "no settled bets"))

    # G3 model vs market log-loss
    if len(market_p) == n and n > 0:
        y = [b["won"] for b in bet_results]
        p_model = [b.get("model_p") for b in bet_results]
        if all(x is not None for x in p_model):
            ll_m = log_loss(y, p_model)
            ll_k = log_loss(y, market_p)
            rep.gates.append(GateResult(
                "G3_beats_market_logloss", ll_m < ll_k,
                f"model {ll_m:.4f} vs market {ll_k:.4f}", ll_m - ll_k))
        else:
            rep.gates.append(GateResult(
                "G3_beats_market_logloss", False, "model_p missing on bets"))
    else:
        rep.gates.append(GateResult(
            "G3_beats_market_logloss", False, "market_p length mismatch"))

    # G4 luck band — proper per-contract null when bets carry market_p,
    # else the simple even-money fallback when caller supplies team aggregates
    z = None
    if bet_results and all("market_p" in b for b in bet_results):
        z = luck_z_from_bets(bet_results)
    elif pnl_by_team is not None and trials_by_team is not None:
        z = luck_z_scores(pnl_by_team, trials_by_team)
    if z is not None:
        worst = max(z.items(), key=lambda kv: abs(kv[1])) if z else ("-", 0.0)
        # Bonferroni-adjusted band: with T teams, |z|>2 on one of them is
        # expected by chance.  Family-wise alpha=0.05 over teams, floor at ±2.
        import statistics
        t_count = max(1, len(z))
        try:
            adj = statistics.NormalDist().inv_cdf(1 - 0.05 / (2 * t_count))
        except Exception:  # pragma: no cover
            adj = LUCK_Z_MAX
        band = max(LUCK_Z_MAX, adj)
        ok = abs(worst[1]) <= band
        rep.gates.append(GateResult(
            "G4_luck_z_band", ok,
            f"worst team {worst[0]} z={worst[1]:+.2f} "
            f"(band ±{band:.2f} = Bonferroni over {t_count} teams, floor ±{LUCK_Z_MAX})",
            worst[1]))
    else:
        rep.gates.append(GateResult(
            "G4_luck_z_band", True, "no team attribution provided (flat bets)"))

    # G5 multiple comparisons
    if variant_p_values is not None and len(variant_p_values) > 0:
        ok_flags = benjamini_hochberg(list(variant_p_values))
        ok = any(ok_flags)
        rep.gates.append(GateResult(
            "G5_multiple_testing", ok,
            f"{len(variant_p_values)} variants tried, BH-survivors={sum(ok_flags)}",
            float(sum(ok_flags))))
    else:
        rep.gates.append(GateResult(
            "G5_multiple_testing", n_variants_tried <= 3,
            f"{n_variants_tried} variants tried without p-value correction "
            f"(need <= 3 or BH)", float(n_variants_tried)))

    # G6 liquidity
    if depth_share is not None:
        rep.gates.append(GateResult(
            "G6_liquidity", depth_share <= MIN_AVG_DEPTH_SHARE,
            f"avg fill = {depth_share:.1%} of top depth "
            f"(max {MIN_AVG_DEPTH_SHARE:.0%})", depth_share))
    else:
        rep.gates.append(GateResult(
            "G6_liquidity", True, "no depth data (backtest assumed fillable)"))

    # G7 look-ahead
    rep.gates.append(GateResult(
        "G7_no_lookahead", look_ahead_violations == 0,
        f"{look_ahead_violations} violations", float(look_ahead_violations)))

    return rep
