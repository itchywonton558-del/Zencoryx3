"""Research-only player-props calculations for NBA/NFL/NCAA football and basketball.

The functions named estimators are simple transforms of the same game log, not
independent calibrated models. No bet is eligible until official source/market
provenance, independent estimators, settlement terms and OOS evidence pass.
"""
from __future__ import annotations
import json, math, os, time
from datetime import datetime, timezone
from urllib.parse import urlparse
from typing import Optional

LEAGUES = ["NBA", "NFL", "NCAAF", "NCAAB_M", "NCAAB_W"]


def _fresh_https(url: Optional[str], timestamp: Optional[str], max_age_minutes: int) -> bool:
    if not isinstance(url, str) or not isinstance(timestamp, str):
        return False
    try:
        parsed_url = urlparse(url)
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            return False
        stamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return False
        age = (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds()
        return 0 <= age <= max_age_minutes * 60
    except (TypeError, ValueError):
        return False


def hit_rate(last10: list) -> float:
    return sum(1 for x in last10 if x) / 10.0 if len(last10) == 10 else 0.0


def estimator_e1(game_log: list, line: float) -> float:
    """E1 proxy: empirical clear frequency over up to the last 10 games.
    Divides by the games actually present (min(len, 10)), so a 3-game log
    that clears 3/3 scores 1.0, not 0.3. Not a possession/PPP estimator."""
    if not game_log:
        return 0.5
    window = game_log[-10:]
    clears = sum(1 for g in window if g["stat"] > line)
    return clears / len(window)


def estimator_e2(game_log: list, line: float) -> float:
    """E2 proxy: logistic transform of recent mean-vs-line. Not independent of E1."""
    if not game_log:
        return 0.5
    stats = [g["stat"] for g in game_log[-10:]]
    mean = sum(stats) / len(stats)
    var = sum((x - mean) ** 2 for x in stats) / len(stats)
    sd = math.sqrt(var) or 1.0
    z = (mean - line) / sd
    return 1 / (1 + math.exp(-z))  # logistic


def luck_zscore(player: str, game_log: list) -> Optional[float]:
    """z-score of recent performance vs longer baseline; |z|>=2 = outside noise."""
    if len(game_log) < 20:
        return None
    recent = [g["stat"] for g in game_log[-10:]]
    base = [g["stat"] for g in game_log[:-10]]
    bm = sum(base) / len(base)
    sd = math.sqrt(sum((x - bm) ** 2 for x in base) / len(base)) or 1.0
    return (sum(recent) / len(recent) - bm) / (sd / math.sqrt(len(recent)))


def implied_prob(american_odds: int) -> float:
    if american_odds > 0:
        return 100 / (american_odds + 100)
    return abs(american_odds) / (abs(american_odds) + 100)


def measured_rho(leg_a: list, leg_b: list, min_pairs: int = 30) -> Optional[float]:
    """Pearson correlation of aligned binary outcomes. Unknown is None, never 0."""
    if len(leg_a) != len(leg_b) or any(x not in (0, 1) for x in leg_a + leg_b):
        return None
    n = len(leg_a)
    if n < min_pairs:
        return None
    a, b = leg_a, leg_b
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b)) / n
    va = sum((x - ma) ** 2 for x in a) / n
    vb = sum((y - mb) ** 2 for y in b) / n
    if va == 0 or vb == 0:
        return None
    return cov / math.sqrt(va * vb)


def parlay_price(legs: list, rho: Optional[float]) -> dict:
    """Return naive product and a dependence-adjusted joint probability for two legs.

    For two Bernoulli legs, the joint is p1*p2 + rho*sqrt(var1*var2),
    bounded by the Frechet limits. For 3+ legs a single rho is insufficient,
    so no adjusted value is reported. rho must be estimated on aligned data.
    """
    if not legs or any(not isinstance(p, (int, float)) or not 0 <= p <= 1 for p in legs):
        raise ValueError("legs must be non-empty probabilities in [0, 1]")
    naive = math.prod(legs)
    adjusted = None
    if len(legs) == 2 and rho is not None and -1 <= rho <= 1:
        p1, p2 = legs
        covariance = rho * math.sqrt(p1 * (1 - p1) * p2 * (1 - p2))
        lower, upper = max(0.0, p1 + p2 - 1), min(p1, p2)
        candidate = naive + covariance
        if lower - 1e-12 <= candidate <= upper + 1e-12:
            adjusted = min(max(candidate, lower), upper)
    return {
        "naive_product": round(naive, 4),
        "rho_adjusted": round(adjusted, 4) if adjusted is not None else None,
        "rho": round(rho, 3) if rho is not None else None,
        "status": "estimated_two_leg_joint" if adjusted is not None else "insufficient_dependence_model",
    }


def scan_slate(props: list, min_edge: float = 0.03, max_disagreement: float = 0.15) -> dict:
    """props: list of dicts {league, player, market, line, odds, game_log, source, retrieved_at}.
    Returns {projection: [...], bets: [...], unverified: [...]} — surfaces never mixed."""
    projection, bets, unverified = [], [], []
    for p in props:
        provenance_ok = (
            p.get("official_source_verified") is True
            and _fresh_https(p.get("source"), p.get("retrieved_at"), 24 * 60)
            and p.get("market_source_verified") is True
            and _fresh_https(p.get("market_source"), p.get("market_retrieved_at"), 15)
            and isinstance(p.get("line"), (int, float))
            and isinstance(p.get("odds"), (int, float))
        )
        if not provenance_ok:
            unverified.append({**p, "flag": "missing, stale, or unverified official data/market provenance"})
            continue
        log = p.get("game_log", [])
        hr = hit_rate([g["stat"] > p["line"] for g in log[-10:]]) if len(log) >= 10 else 0.0
        e1, e2 = estimator_e1(log, p["line"]), estimator_e2(log, p["line"])
        disagreement = abs(e1 - e2)
        blend = (e1 + e2) / 2
        ip = implied_prob(p["odds"])
        lz = luck_zscore(p["player"], log)
        row = {"league": p["league"], "player": p["player"], "market": p["market"],
               "line": p["line"], "odds": p["odds"], "hit_rate_10": hr,
               "e1": round(e1, 3), "e2": round(e2, 3),
               "disagreement": round(disagreement, 3), "blend": round(blend, 3),
               "implied_prob": round(ip, 3), "edge": round(blend - ip, 3),
               "luck_z": round(lz, 2) if lz is not None else None, "source": p["source"],
               "market_source": p.get("market_source"),
               "market_retrieved_at": p.get("market_retrieved_at"),
               "rotation_availability": p.get("rotation_availability", "unverified")}
        projection.append(row)
        # The local E1/E2 are correlated transformations of the same player log,
        # not independent estimators. Never promote them absent upstream validation.
        independent = p.get("estimators_independent_validated") is True
        model_validated = p.get("model_validation_passed") is True
        market_verified = bool(p.get("market_source") and p.get("market_retrieved_at"))
        luck_observed = lz is not None and len(log) >= 20
        rotation_verified = p.get("rotation_availability") not in (None, "", "unverified")
        if (hr >= 0.9 and (blend - ip) >= min_edge and disagreement <= max_disagreement
                and luck_observed and abs(lz) < 2 and independent and model_validated
                and market_verified and rotation_verified):
            bets.append(row)
    return {"projection": projection, "bets": bets, "unverified": unverified,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
