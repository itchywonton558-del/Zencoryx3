"""Strategy engine: 9/10 prop filter, edge vs DraftKings, validation gates,
leaderboard, walk-forward OOS, robustness critique helpers.

Only bets where model number beats DraftKings price are published.
"""
from __future__ import annotations
import math
import random
from .estimators import log_loss, brier, luck_z, implied_prob


def clear_rate(last10: list[bool]) -> float:
    return sum(1 for x in last10 if x) / max(len(last10), 1)


def qualifies_9of10(last10: list[bool]) -> bool:
    return len(last10) >= 10 and sum(1 for x in last10 if x) >= 9


def edge(model_prob: float, american_odds: float | None) -> float | None:
    if american_odds is None:
        return None  # unverified price -> no edge, never publish
    return model_prob - implied_prob(american_odds)


def passes_gates(pick: dict, gates: dict) -> tuple[bool, list[str]]:
    """Validation gates G1-G8. Returns (pass, failed_gates)."""
    failed = []
    if not pick.get("freshness_ok"):
        failed.append("G1-freshness")
    if pick.get("sample_n", 0) < gates.get("min_sample", 30):
        failed.append("G2-sample")
    e = pick.get("edge")
    if e is None or e < gates.get("min_edge", 0.05):
        failed.append("G3-edge")
    if pick.get("disagreement", 1.0) > gates.get("max_disagreement", 0.10):
        failed.append("G4-disagreement")
    if abs(pick.get("luck_z", 99.0)) > gates.get("max_luck_z", 2.58):
        failed.append("G5-luck")
    if pick.get("strategy") == "parlay-rho-9of10" and not pick.get("all_legs_9of10"):
        failed.append("G6-clear-rate")
    if pick.get("oos_logloss", 99.0) >= pick.get("baseline_logloss", 0.0):
        failed.append("G7-logloss")
    if not pick.get("ledger_sealed"):
        failed.append("G8-ledger")
    return (len(failed) == 0, failed)


def leaderboard(strategies: list[dict]) -> list[dict]:
    """Score strategies: ROI, log-loss, Brier, hit rate, luck-adjusted ROI."""
    out = []
    for s in strategies:
        bets = s.get("bets", [])
        n = len(bets)
        if n == 0:
            out.append({**s, "n": 0, "roi": None, "logloss": None,
                        "brier": None, "hit_rate": None, "luck_adj_roi": None})
            continue
        probs = [b["model_prob"] for b in bets]
        outcomes = [1 if b["result"] == "win" else 0 for b in bets]
        pnl = sum(b["pnl_units"] for b in bets)
        roi = pnl / n
        # Luck adjustment: shrink toward 0 by sqrt(n) factor
        luck_adj = roi * (n / (n + 10))
        out.append({**s, "n": n, "roi": roi, "logloss": log_loss(probs, outcomes),
                    "brier": brier(probs, outcomes),
                    "hit_rate": sum(outcomes) / n, "luck_adj_roi": luck_adj})
    return sorted(out, key=lambda x: (x["luck_adj_roi"] is not None, x["luck_adj_roi"] or -99), reverse=True)


def bootstrap_roi(pnls: list[float], n_boot: int = 10000, seed: int = 42) -> dict:
    """Bootstrap 95% CI on mean ROI. Promote only if lower bound > 0."""
    if not pnls:
        return {"mean": None, "ci_low": None, "ci_high": None, "promote": False}
    rng = random.Random(seed)
    means = []
    for _ in range(n_boot):
        sample = [rng.choice(pnls) for _ in pnls]
        means.append(sum(sample) / len(sample))
    means.sort()
    lo = means[int(0.025 * n_boot)]
    hi = means[int(0.975 * n_boot)]
    mean = sum(pnls) / len(pnls)
    return {"mean": mean, "ci_low": lo, "ci_high": hi, "promote": lo > 0}


def sensitivity_check(base_pick: dict, gates: dict, perturbations: int = 20) -> dict:
    """Perturb edge/disagreement thresholds; must pass in >=80% of cases."""
    passes = 0
    rng = random.Random(7)
    for _ in range(perturbations):
        g = dict(gates)
        g["min_edge"] = gates.get("min_edge", 0.05) + rng.uniform(-0.02, 0.02)
        g["max_disagreement"] = gates.get("max_disagreement", 0.10) + rng.uniform(-0.05, 0.05)
        ok, _ = passes_gates(base_pick, g)
        passes += 1 if ok else 0
    return {"pass_rate": passes / perturbations, "robust": (passes / perturbations) >= 0.8}
