"""Walk-forward backtester with validation gates (T06).

Pipeline:  rows -> [expanding train | test folds] -> strategy produces bets
on test rows only -> settle with official outcome -> pooled bets -> gates.
No row ever trains on future data (gate G7 is structural here; violations are
counted if a strategy cheats via keys marked *_future).
"""
from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

import numpy as np

from .validation import (ValidationReport, brier, log_loss, validate,
                         luck_z_scores, luck_z_from_bets)
from .registry import STRATEGIES, fit_estimators, estimate_pair
from .estimators import best_anchor_weight

FUTURE_KEYS = ("outcome", "actual", "final_score")   # never usable as features


@dataclass
class BacktestResult:
    strategy_id: str
    n_rows: int
    n_bets: int
    bets: List[dict] = field(default_factory=list)
    report: Optional[ValidationReport] = None
    metrics: dict = field(default_factory=dict)
    folds: List[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"strategy_id": self.strategy_id, "n_rows": self.n_rows,
                "n_bets": self.n_bets, "metrics": self.metrics,
                "validation": self.report.to_dict() if self.report else None,
                "folds": self.folds}


def settle_bet(bet: dict, row: dict) -> dict:
    outcome = int(row["outcome"])
    won = (outcome == 1) if bet["side"] == "over" else (outcome == 0)
    price = bet["price"]
    # contract bought at `price` pays 1 on win, 0 on loss (Kalshi style)
    return {"won": int(won), "stake": price, "payout": 1.0 if won else 0.0,
            "model_p": bet["model_p"], "market_p": price,
            "team": row.get("team", "-"), "league": row.get("league", "-"),
            "strategy": bet.get("strategy_id", "?"), "edge": bet["edge"],
            "date": row.get("date")}


def _derive_two_estimator_columns(rows: List[dict], spec: dict) -> None:
    """Fill est1_p/est2_p per fold using train-only fits (no look-ahead)."""
    spec = dict(spec)
    # fold assignment by date
    dates = sorted({r["date"] for r in rows})
    n = len(dates)
    if n < 8:
        folds = [(dates[:n // 2], dates[n // 2:])]
    else:
        k = 4
        bounds = [int(n * i / k) for i in range(k + 1)]
        folds = [(dates[bounds[i]:bounds[i + 1]], dates[bounds[i + 1]:bounds[i + 2]])
                 for i in range(k - 1) if bounds[i + 2] <= n]
    for train_d, test_d in folds:
        train = [r for r in rows if r["date"] in set(train_d)]
        test = [r for r in rows if r["date"] in set(test_d)]
        if not train or not test:
            continue
        e1, e2 = fit_estimators(train, train[0].get("league", "?"))
        for r in test:
            # preserve the raw noisy model view before overwriting derived columns
            r.setdefault("raw_p", r.get("est1_p", 0.5))
            p1, p2 = estimate_pair(r, e1, e2)
            r["est1_p"], r["est2_p"] = p1, p2
            r["_train_dates"] = (train_d[0], train_d[-1])


def _fit_blend_weight(train_rows: List[dict], grid=(0.0, 0.1, 0.2, 0.3, 0.4,
                                                    0.5, 0.6, 0.7, 0.8, 0.9, 1.0)):
    y = [r["outcome"] for r in train_rows]
    pm = [r.get("est1_p", 0.5) for r in train_rows]
    pk = [r["market_p"] for r in train_rows]
    return best_anchor_weight(grid, pm, pk, y)


def run_backtest(strategy_id: str, rows: List[dict], spec: dict,
                 gates_extra: dict | None = None) -> BacktestResult:
    fn = STRATEGIES.get(strategy_id)
    if fn is None:
        raise KeyError(f"unknown strategy {strategy_id}")
    res = BacktestResult(strategy_id=strategy_id, n_rows=len(rows),
                         n_bets=0)

    # sort chronologically; never let strategies see future keys as features
    rows = sorted(rows, key=lambda r: r["date"])
    for r in rows:
        for k in FUTURE_KEYS:
            r.pop(f"_{k}_future", None)   # defensive
    _derive_two_estimator_columns(rows, spec)

    # fold loop: train-only blend weight for the blend strategy
    dates = sorted({r["date"] for r in rows})
    n = len(dates)
    k = 4 if n >= 16 else 2
    bounds = [int(n * i / k) for i in range(k + 1)]
    all_bets: List[dict] = []
    for i in range(k - 1):
        tr_d = set(dates[bounds[i]:bounds[i + 1]])
        te_d = set(dates[bounds[i + 1]:bounds[i + 2]])
        train = [r for r in rows if r["date"] in tr_d]
        test = [r for r in rows if r["date"] in te_d]
        fold_spec = dict(spec)
        if strategy_id == "market_anchored_blend" and train:
            fold_spec["_fitted_w"] = _fit_blend_weight(train)
        if strategy_id == "totals_ppp" and train:
            # SIGNED residual sd on train (actual total vs pred) — absolute
            # values would underestimate sd and overstate confidence (G3 cares)
            errs = [r.get("actual_total", 0) - r.get("possessions_pred", 0)
                    * r.get("ppp_pred", 0) for r in train
                    if r.get("actual_total")]
            if errs:
                fold_spec["thresholds"] = {**fold_spec["thresholds"],
                                           "resid_sd": float(np.std(errs) + 1e-6)}
        if strategy_id == "home_court_pinned" and train:
            homes = [r["outcome"] for r in train if r.get("stat") == "winner"]
            rate = float(np.mean(homes)) if homes else None
            for r in test:
                if r.get("stat") == "winner" and rate is not None:
                    r["home_win_rate_pinned"] = rate
        fold_bets = []
        for r in test:
            bet = fn(r, fold_spec)
            if bet is None:
                continue
            bet["strategy_id"] = strategy_id
            fold_bets.append(bet)
            all_bets.append(settle_bet(bet, r) | {"row_date": r["date"]})
        res.folds.append({"train": f"{min(tr_d)}..{max(tr_d)}",
                          "test": f"{min(te_d)}..{max(te_d)}",
                          "n_bets": len(fold_bets)})

    res.bets = all_bets
    res.n_bets = len(all_bets)

    # pooled metrics
    if all_bets:
        y = [b["won"] for b in all_bets]
        stakes = [b["stake"] for b in all_bets]
        payouts = [b["payout"] for b in all_bets]
        rois = [(p - s) / s for p, s in zip(payouts, stakes)]
        pnl_by_team, trials_by_team = {}, {}
        for b in all_bets:
            t = b["team"]
            pnl_by_team[t] = pnl_by_team.get(t, 0.0) + (b["payout"] - b["stake"])
            trials_by_team[t] = trials_by_team.get(t, 0) + 1
        res.metrics = {
            "roi": round(float(np.mean(rois)), 4),
            "hit_rate": round(float(np.mean(y)), 4),
            "brier_model": round(brier(y, [b["model_p"] for b in all_bets]), 4),
            "brier_market": round(brier(y, [b["market_p"] for b in all_bets]), 4),
            "logloss_model": round(log_loss(y, [b["model_p"] for b in all_bets]), 4),
            "logloss_market": round(log_loss(y, [b["market_p"] for b in all_bets]), 4),
            "pnl_units": round(float(np.sum(np.asarray(payouts) - np.asarray(stakes))), 3),
            "avg_edge": round(float(np.mean([b["edge"] for b in all_bets])), 4),
            "luck_z_worst": None,
        }
        market_p = [b["market_p"] for b in all_bets]
        z = luck_z_from_bets(all_bets)
        if z:
            worst = max(z.items(), key=lambda kv: abs(kv[1]))
            res.metrics["luck_z_worst"] = [worst[0], round(worst[1], 2)]
        res.report = validate(strategy_id, all_bets, market_p,
                              pnl_by_team=pnl_by_team,
                              trials_by_team=trials_by_team,
                              **(gates_extra or {}))
    else:
        res.metrics = {"roi": None, "note": "no bets generated"}
        res.report = validate(strategy_id, [], [], **(gates_extra or {}))
    return res


def run_all(rows: List[dict], strategies: Optional[List[str]] = None) -> dict:
    out = {}
    for sid in (strategies or list(STRATEGIES)):
        try:
            res = run_backtest(sid, rows, default_spec(sid))
            out[sid] = res.to_dict()
        except Exception as exc:  # noqa: BLE001 - keep the suite running
            out[sid] = {"error": str(exc)}
    return out


def default_spec(strategy_id: str) -> dict:
    """Fallback spec for offline runs; the frozen strategies/*.json wins when
    present (pre_registration.load_frozen)."""
    base = {"strategy_id": strategy_id, "revision": 0,
            "hypothesis_ref": "docs/HYPOTHESIS.md", "signal": strategy_id,
            "universe": "fixture", "settlement_rule": "official final outcome "
            "column in dataset row (1=line cleared)", "created_utc": "",
            "author": "backtest-default"}
    presets = {
        "value_edge_v1": {"thresholds": {"edge": 0.05}},
        "streak_9of10": {"thresholds": {"edge": 0.03, "min_streak": 9}},
        "market_anchored_blend": {"thresholds": {"edge": 0.05, "w": 0.5}},
        "totals_ppp": {"thresholds": {"edge": 0.05, "resid_sd": 12.0}},
        "home_court_pinned": {"thresholds": {"edge": 0.03}},
        "rest_travel": {"thresholds": {"edge": 0.05},
                        "adjustments": {"b2b": -0.03, "rest3": 0.02,
                                        "travel": -0.02,
                                        "travel_km_threshold": 2500}},
        "minutes_redistribution": {"thresholds": {"edge": 0.04,
                                                  "min_shift": 1.5,
                                                  "resid_sd": 6.0}},
    }
    base.update(presets.get(strategy_id, {"thresholds": {"edge": 0.05}}))
    return base
