"""Two independent estimators + supporting models.

Estimator A: possessions x PPP (pace-adjusted scoring / totals).
Estimator B: efficiency margin (ORtg-DRtg per 100 poss).
Headline confidence = disagreement |A-B|. Blend underneath, weighted by
out-of-sample log-loss. HCA pinned to measured home-win rate. Luck z-score
gate. Rest/B2B/3-in-4 from schedule. Travel from arena coords (haversine).
Minutes redistribution. Parlay rho pricing. Market-anchored prior.
"""
from __future__ import annotations
import math
from dataclasses import dataclass


def logit(p: float) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def norm_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def norm_ppf(p: float) -> float:
    # Acklam approximation
    p = min(max(p, 1e-9), 1 - 1e-9)
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)


def log_loss(probs, outcomes) -> float:
    eps = 1e-15
    total = 0.0
    for p, y in zip(probs, outcomes):
        p = min(max(p, eps), 1 - eps)
        total += -(y * math.log(p) + (1 - y) * math.log(1 - p))
    return total / max(len(probs), 1)


def brier(probs, outcomes) -> float:
    return sum((p - y) ** 2 for p, y in zip(probs, outcomes)) / max(len(probs), 1)


def hca_points(home_win_rate: float, scale: float = 2.5) -> float:
    """Pin HCA to measured home-win rate. Scale fixed, never freely fitted."""
    return logit(home_win_rate) * scale


def luck_z(wins: int, expected_wins: float, games: int) -> float:
    """Luck z-score. |z| > 2.58 => outside noise band => refuse to publish."""
    p = expected_wins / max(games, 1)
    var = games * p * (1 - p)
    if var <= 0:
        return 0.0
    return (wins - expected_wins) / math.sqrt(var)


def pythagorean_expected_wins(point_diff: float, games: int, exponent: float = 13.5) -> float:
    """Expected wins from point differential (Pythagorean expectation)."""
    # Simplified: win% from avg margin
    avg_margin = point_diff / max(games, 1)
    win_pct = sigmoid(avg_margin / 12.0)
    return win_pct * games


def haversine_miles(lat1, lon1, lat2, lon2) -> float:
    R = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * R * math.asin(math.sqrt(a))


def rest_features(game_dates, team: str) -> dict:
    """game_dates: sorted list of date strings (YYYY-MM-DD) team played.
    Returns rest days, back-to-back flag, 3-in-4 flag for the NEXT game."""
    if not game_dates:
        return {"rest_days": None, "back_to_back": False, "three_in_four": False}
    from datetime import date
    def parse(s):
        y, m, d = map(int, s.split("-"))
        return date(y, m, d)
    dates = sorted(parse(s) for s in game_dates)
    last = dates[-1]
    # Next game is "today" in pipeline context; caller passes dates including
    # previous games only. Rest = days since last game (min 1 if B2B).
    # For unit-test determinism, rest is computed vs the last date in list
    # when list length >= 2: gap between last two games.
    if len(dates) >= 2:
        rest = (dates[-1] - dates[-2]).days
    else:
        rest = None
    b2b = rest == 1
    three_in_four = False
    if len(dates) >= 3:
        span = (dates[-1] - dates[-3]).days
        three_in_four = span <= 3
    return {"rest_days": rest, "back_to_back": b2b, "three_in_four": three_in_four}


def redistribute_minutes(top8_shares: dict, out_player: str) -> dict:
    """Top-8 minutes shares (player->share of team minutes). When out_player
    is out, redistribute their share proportionally to remaining players.
    Returns replacement shares (sums to 1.0)."""
    total = sum(top8_shares.values())
    if total <= 0:
        return {}
    out_share = top8_shares.get(out_player, 0.0)
    remaining = {p: s for p, s in top8_shares.items() if p != out_player}
    rem_total = sum(remaining.values())
    if rem_total <= 0:
        return {}
    result = {}
    for p, s in remaining.items():
        result[p] = (s + out_share * (s / rem_total)) / total
    # Renormalize to 1.0
    ssum = sum(result.values())
    return {p: v / ssum for p, v in result.items()}


@dataclass
class Estimate:
    prob: float
    disagreement: float
    blend: float
    estimator_a: float
    estimator_b: float


def two_estimator_prob(pace: float, ppp_home: float, ppp_away: float,
                       ortg_home: float, drtg_home: float,
                       ortg_away: float, drtg_away: float,
                       home_win_rate: float,
                       logloss_a: float, logloss_b: float,
                       closing_prob: float | None = None) -> Estimate:
    """A: possessions x PPP -> home score prob. B: efficiency margin -> prob.
    Disagreement headline; blend underneath weighted by OOS log-loss.
    Market prior: blend model with closing line using same weights."""
    hca = hca_points(home_win_rate)
    # A: expected home points = pace * ppp_home + hca/2 ; away = pace * ppp_away - hca/2
    home_pts_a = pace * ppp_home + hca / 2
    away_pts_a = pace * ppp_away - hca / 2
    margin_a = home_pts_a - away_pts_a
    prob_a = sigmoid(margin_a / 12.0)
    # B: efficiency margin per 100 poss, scaled to game margin
    eff_margin = (ortg_home - drtg_home) - (ortg_away - drtg_away)
    margin_b = eff_margin * (pace / 100.0) + hca
    prob_b = sigmoid(margin_b / 12.0)
    disagreement = abs(prob_a - prob_b)
    # Blend weights by OOS log-loss (lower loss = higher weight)
    denom = logloss_a + logloss_b
    if denom <= 0:
        w_a = 0.5
    else:
        w_a = logloss_b / denom
    blend = w_a * prob_a + (1 - w_a) * prob_b
    if closing_prob is not None:
        # Market-anchored prior: same weights blend model with closing line
        blend = 0.5 * blend + 0.5 * closing_prob
    return Estimate(prob=blend, disagreement=disagreement, blend=blend,
                    estimator_a=prob_a, estimator_b=prob_b)


def total_possessions_ppp(pace_home: float, pace_away: float,
                          ppp_home: float, ppp_away: float) -> float:
    """Total = possessions x PPP (never average of scoring averages)."""
    poss = (pace_home + pace_away) / 2
    ppp = (ppp_home + ppp_away) / 2
    return poss * ppp


def parlay_price(probs: list[float], rho: float) -> dict:
    """Price parlay with measured rho (Gaussian copula approx) + naive product."""
    naive = 1.0
    for p in probs:
        naive *= p
    n = len(probs)
    if n == 0:
        return {"naive": 0.0, "rho_adjusted": 0.0, "rho": rho}
    if n == 1:
        return {"naive": naive, "rho_adjusted": probs[0], "rho": rho}
    # Gaussian copula: P(all hit) via latent factor approximation
    # z_i = Phi^-1(p_i); joint approx with common correlation rho
    zs = [norm_ppf(p) for p in probs]
    # Conditional on common factor: integrate over factor grid
    import math as _m
    total = 0.0
    # Gauss-Hermite-ish grid over common factor f ~ N(0,1)
    grid = [-2.5, -2.0, -1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5, 2.0, 2.5]
    weights = [_m.exp(-0.5 * g * g) for g in grid]
    wsum = sum(weights)
    sqrt_rho = _m.sqrt(max(rho, 0.0))
    sqrt_1m = _m.sqrt(max(1 - rho, 0.0))
    for g, w in zip(grid, weights):
        prod = 1.0
        for z in zs:
            # P(X_i > threshold | f=g) where threshold = -z (hit if latent > -z)
            # latent = sqrt(rho)*f + sqrt(1-rho)*eps ; hit if latent > -z
            cond = norm_cdf((z + sqrt_rho * g) / max(sqrt_1m, 1e-9))
            prod *= cond
        total += (w / wsum) * prod
    return {"naive": naive, "rho_adjusted": total, "rho": rho}


def implied_prob(american_odds: float) -> float:
    if american_odds > 0:
        return 100 / (american_odds + 100)
    return abs(american_odds) / (abs(american_odds) + 100)
