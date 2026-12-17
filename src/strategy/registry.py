"""Strategy registry — every strategy is a row => Optional[Bet] function with a
frozen pre-registration spec (see docs/HYPOTHESIS.md, strategies/*.json).

Row schema (data/fixtures and CI data pipelines both emit this):
  {date, league, game_id, player, team, opp, stat, line, outcome(0/1),
   market_p (devigged), est1_p, est2_p, streak_hits, rest_days, b2b, travel_km,
   minutes_shift, model_p (optional precomputed), home_p, total_line, ...}

Bet:
  {side: "over"|"under", price: devigged market prob, model_p: prob of side,
   edge: model_p - price, row: row}
EV per unit staked on a binary that pays 1/price-scaled... For Kalshi-style
contracts bought at price c (0..1), win pays 1: EV = model_p - c.
"""
from __future__ import annotations

from typing import Callable, Dict, Optional

from .estimators import (RidgeEstimator, ShrinkageEstimator, best_anchor_weight,
                         market_anchored, pairwise_rho, basket_report)

Bet = dict
StrategyFn = Callable[[dict, dict], Optional[Bet]]


def _side_prob(row: dict, side: str, p_over: float) -> float:
    return p_over if side == "over" else 1 - p_over


def _make_bet(row: dict, side: str, price: float, model_p: float,
              extra: dict | None = None) -> Bet:
    b = {"side": side, "price": price, "model_p": model_p,
         "edge": round(model_p - price, 4), "row": row}
    if extra:
        b.update(extra)
    return b


# --------------------------------------------------------------- strategies
def value_edge_v1(row: dict, spec: dict) -> Optional[Bet]:
    """H3 core: both estimators agree on side of the line AND their minimum
    exceeds the devigged market price by >= tau."""
    th = spec["thresholds"]
    tau = th["edge"]
    p_o = row["est1_p"]
    if (p_o > 0.5) != (row["est2_p"] > 0.5):
        return None                      # estimators disagree -> no bet
    line_p = row.get("line_prob", 0.5)   # implied prob of the over at the line
    # side where estimators lean
    side = "over" if p_o > line_p else "under"
    # both estimators' prob of chosen side
    e1 = _side_prob(row, side, row["est1_p"])
    e2 = _side_prob(row, side, row["est2_p"])
    model_p = min(e1, e2)                # conservative: worst of the pair
    price = row["market_p"] if side == "over" else 1 - row["market_p"]
    if model_p - price < tau:
        return None
    return _make_bet(row, side, price, model_p)


def streak_9of10(row: dict, spec: dict) -> Optional[Bet]:
    """H2: player cleared the line >=9 of last 10, estimators agree, edge >= tau."""
    th = spec["thresholds"]
    if row.get("streak_hits", 0) < th.get("min_streak", 9):
        return None
    return value_edge_v1(row, {**spec, "thresholds": {"edge": th["edge"]}})


def market_anchored_blend(row: dict, spec: dict) -> Optional[Bet]:
    """H4: blend model with market using frozen weight w (fit OOS on train only)."""
    th = spec["thresholds"]
    w = spec.get("_fitted_w", th.get("w", 0.5))
    p_model_over = row["est1_p"]
    p_final_over = market_anchored(p_model_over, row["market_p"], w)
    line_p = row.get("line_prob", 0.5)
    side = "over" if p_final_over > line_p else "under"
    model_p = _side_prob(row, side, p_final_over)
    price = row["market_p"] if side == "over" else 1 - row["market_p"]
    if model_p - price < th["edge"]:
        return None
    return _make_bet(row, side, price, model_p, {"fitted_w": w})


def totals_ppp(row: dict, spec: dict) -> Optional[Bet]:
    """H5: total = possessions * PPP; compare to market total line."""
    th = spec["thresholds"]
    if row.get("stat") != "total":
        return None
    pred_total = row.get("possessions_pred", 0) * row.get("ppp_pred", 0)
    line_total = row.get("total_line") or (row.get("line")
                                           if row.get("stat") == "total" else None)
    if not pred_total or not line_total:
        return None
    resid_sd = th.get("resid_sd", 12.0)
    # P(over) under normal residuals
    from math import erf, sqrt
    z = (pred_total - line_total) / resid_sd
    p_over = 0.5 * (1 + erf(z / sqrt(2)))
    line_p = row.get("line_prob", 0.5)
    side = "over" if p_over > line_p else "under"
    model_p = _side_prob(row, side, p_over)
    price = row["market_p"] if side == "over" else 1 - row["market_p"]
    if model_p - price < th["edge"]:
        return None
    return _make_bet(row, side, price, model_p,
                     {"pred_total": round(pred_total, 1)})


def home_court_pinned(row: dict, spec: dict) -> Optional[Bet]:
    """H6: home-win prob pinned to MEASURED home-win rate (no free fitting)."""
    th = spec["thresholds"]
    if row.get("stat") != "winner":
        return None
    p_home = row.get("home_win_rate_pinned")   # computed from train window only
    if p_home is None:
        return None
    mkt = row["market_p"]                      # devigged P(home win)
    # bet the side where pinned rate beats market
    if p_home - mkt >= th["edge"]:
        side, price, model_p = "over", mkt, p_home          # 'over' = home win
    elif (1 - p_home) - (1 - mkt) >= th["edge"]:
        side, price, model_p = "under", 1 - mkt, 1 - p_home  # away win
    else:
        return None
    return _make_bet(row, side, price, model_p, {"pinned": p_home})


def rest_travel(row: dict, spec: dict) -> Optional[Bet]:
    """Rest/B2B/3-in-4 + travel adjustment applied to a base probability.

    Adjustments are FROZEN constants in the spec (not fit): each derived on the
    train window as a measured differential, stored at freeze time.
    """
    th = spec["thresholds"]
    adj = spec.get("adjustments", {})
    p_base = row["est1_p"]
    delta = 0.0
    if row.get("b2b"):
        delta += adj.get("b2b", 0.0)
    if row.get("rest_days", 2) >= 3:
        delta += adj.get("rest3", 0.0)
    if row.get("travel_km", 0) >= adj.get("travel_km_threshold", 2500):
        delta += adj.get("travel", 0.0)
    p_over = min(0.99, max(0.01, p_base + delta))
    line_p = row.get("line_prob", 0.5)
    side = "over" if p_over > line_p else "under"
    model_p = _side_prob(row, side, p_over)
    price = row["market_p"] if side == "over" else 1 - row["market_p"]
    if model_p - price < th["edge"]:
        return None
    return _make_bet(row, side, price, model_p, {"rest_adjustment": delta})


def minutes_redistribution(row: dict, spec: dict) -> Optional[Bet]:
    """Injury -> minutes redistribution (top-8 shares -> replacement) shifts the
    projected line.  The market is slow to rotation news (H1), so the model is
    the MARKET price plus the frozen minutes coefficient beta (measured on the
    train window at freeze time) — NOT the estimators' output, which already
    contains the minutes effect through raw_p (adding it twice was a real
    calibration bug found by the G4 team-z gate).  Estimator agreement is still
    required as the H3 confidence filter."""
    th = spec["thresholds"]
    shift = row.get("minutes_shift", 0.0)
    if abs(shift) < th.get("min_shift", 1.0):
        return None
    # H3 filter: both estimators must agree on the side of the line
    if (row["est1_p"] > 0.5) != (row["est2_p"] > 0.5):
        return None
    beta = th.get("beta", 0.05)      # frozen: dP(over)/projected-minute
    p_over = min(0.97, max(0.03, row["market_p"] + beta * shift))
    line_p = row.get("line_prob", 0.5)
    side = "over" if p_over > line_p else "under"
    model_p = _side_prob(row, side, p_over)
    price = row["market_p"] if side == "over" else 1 - row["market_p"]
    if model_p - price < th["edge"]:
        return None
    return _make_bet(row, side, price, model_p, {"minutes_shift": shift})


STRATEGIES: Dict[str, StrategyFn] = {
    "value_edge_v1": value_edge_v1,
    "streak_9of10": streak_9of10,
    "market_anchored_blend": market_anchored_blend,
    "totals_ppp": totals_ppp,
    "home_court_pinned": home_court_pinned,
    "rest_travel": rest_travel,
    "minutes_redistribution": minutes_redistribution,
}


# ------------------------------------------------------- two-estimator fitting
def fit_estimators(train_rows: list[dict], league: str) -> tuple[ShrinkageEstimator, RidgeEstimator]:
    """Fit E1 (league-mean shrinkage) and E2 (ridge) on train rows only (G7)."""
    import numpy as np
    ys = [r["outcome"] for r in train_rows]
    league_mean = float(np.mean(ys)) if ys else 0.5
    e1 = ShrinkageEstimator(league_mean=league_mean, k=8.0)
    feats = ["raw_p", "rest_days", "b2b", "travel_km", "minutes_shift",
             "streak_hits"]
    X, y = [], []
    for r in train_rows:
        row_feats = []
        for f in feats:
            v = r.get(f, r.get("est1_p", 0.5) if f == "raw_p" else 0)
            row_feats.append(float(v or 0))
        X.append(row_feats)
        y.append(float(r["outcome"]))
    e2 = RidgeEstimator(feature_names=feats, alpha=1.0)
    if len(set(y)) > 1 and len(y) >= 10:
        e2.fit(np.asarray(X), np.asarray(y))
    else:
        e2.w = np.zeros(len(feats)); e2.b = league_mean
        e2.x_mean = np.zeros(len(feats)); e2.x_std = np.ones(len(feats))
    return e1, e2


def estimate_pair(row: dict, e1: ShrinkageEstimator, e2: RidgeEstimator) -> tuple[float, float]:
    """Produce (p_over_E1, p_over_E2) for a row."""
    import numpy as np
    p1 = e1.rate(n_games=float(row.get("n_games", 10)),
                 raw_rate=float(row.get("raw_rate",
                                        row.get("raw_p", row.get("est1_p", 0.5)))),
                 opp_factor=float(row.get("opp_factor", 1.0)))
    feats = e2.feature_names
    x = np.asarray([[float(row.get(f, 0) or 0) for f in feats]])
    p2 = float(np.clip(e2.predict(x)[0], 0.01, 0.99))
    return p1, p2


def legs_rho(legs: list[dict]) -> float:
    """Measured rho for a combo from rolling residual overlap (H7)."""
    # residuals vs each leg's market price, aligned by game/date when available
    ra = [r["outcome"] - r["market_p"] for r in legs]
    rb = [r.get("est1_p", 0.5) - r["outcome"] for r in legs]
    return pairwise_rho(ra, rb)


def combo_quote(legs: list[dict]) -> dict:
    """Naive product vs rho-adjusted joint — both printed (H7 requirement)."""
    p = [r.get("combo_p", r["market_p"]) for r in legs]
    return basket_report(p, legs_rho(legs))
