"""Daily player-props engine: NBA, NFL, NCAAF (men's), NCAAB men's & women's.

Rule: surface ONLY players who cleared the line in 9 of last 10 games AND
whose model probability beats the offered price. Two independent estimators;
disagreement is the headline confidence signal. Parlays priced with measured
rho next to the naive product. No invented data: every input row must carry
a source URL + retrieval timestamp or it is dropped and flagged unverified.
"""
from __future__ import annotations
import json, math, os, time
from typing import Optional

LEAGUES = ["NBA", "NFL", "NCAAF", "NCAAB_M", "NCAAB_W"]


def hit_rate(last10: list) -> float:
    return sum(1 for x in last10 if x) / 10.0 if len(last10) == 10 else 0.0


def estimator_e1(game_log: list, line: float) -> float:
    """E1: empirical hit frequency. This is a descriptive baseline, not a
    possessions/PPP model; inputs do not currently contain those features."""
    if not game_log:
        return 0.5
    return sum(1 for g in game_log[-10:] if g["stat"] > line) / len(game_log[-10:])


def estimator_e2(game_log: list, line: float) -> float:
    """E2: player game-log regression (mean stat vs line, shrunk)."""
    if not game_log:
        return 0.5
    stats = [g["stat"] for g in game_log[-10:]]
    mean = sum(stats) / len(stats)
    var = sum((x - mean) ** 2 for x in stats) / len(stats)
    sd = math.sqrt(var) or 1.0
    z = (mean - line) / sd
    return 1 / (1 + math.exp(-z))  # logistic


def luck_zscore(player: str, game_log: list) -> float:
    """z-score of recent performance vs longer baseline; |z|>=2 = outside noise."""
    if len(game_log) < 20:
        return 0.0
    recent = [g["stat"] for g in game_log[-10:]]
    base = [g["stat"] for g in game_log[:-10]]
    bm = sum(base) / len(base)
    sd = math.sqrt(sum((x - bm) ** 2 for x in base) / len(base)) or 1.0
    return (sum(recent) / len(recent) - bm) / (sd / math.sqrt(len(recent)))


def implied_prob(american_odds: int) -> float:
    if american_odds > 0:
        return 100 / (american_odds + 100)
    return abs(american_odds) / (abs(american_odds) + 100)


def measured_rho(leg_a: list, leg_b: list) -> float:
    """Correlation of two legs' clear indicators from historical game logs."""
    n = min(len(leg_a), len(leg_b))
    if n < 10:
        return 0.0
    a, b = leg_a[:n], leg_b[:n]
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b)) / n
    va = sum((x - ma) ** 2 for x in a) / n
    vb = sum((y - mb) ** 2 for y in b) / n
    if va == 0 or vb == 0:
        return 0.0
    return cov / math.sqrt(va * vb)


def parlay_price(legs: list, rho: Optional[float] = None,
                 empirical_joint_probability: Optional[float] = None) -> dict:
    """Return the independence price and, only when available, an empirically
    measured joint probability. Pairwise rho alone does not identify a multi-leg
    joint probability, so never manufacture an adjusted parlay price from it."""
    naive = math.prod(legs)
    valid_joint = (empirical_joint_probability is not None and
                   0 <= empirical_joint_probability <= 1)
    return {
        "naive_product": round(naive, 4),
        "rho_adjusted": round(empirical_joint_probability, 4) if valid_joint else None,
        "rho": round(rho, 3) if rho is not None else None,
        "price_status": "empirical joint rate" if valid_joint else "unavailable: paired outcome sample required",
    }


def scan_slate(props: list, min_edge: float = 0.03, max_disagreement: float = 0.15) -> dict:
    """props: list of dicts {league, player, market, line, odds, game_log, source, retrieved_at}.
    Returns {projection: [...], bets: [...], unverified: [...]} — surfaces never mixed."""
    projection, bets, unverified = [], [], []
    for p in props:
        if not p.get("source") or not p.get("retrieved_at"):
            unverified.append({**p, "flag": "missing source/timestamp"})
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
               "luck_z": round(lz, 2), "source": p["source"],
               "rotation_availability": p.get("rotation_availability", "unverified")}
        projection.append(row)
        # Bet surface: 9-of-10 rule + beats the price + estimators agree + luck in band
        if hr >= 0.9 and (blend - ip) >= min_edge and disagreement <= max_disagreement and abs(lz) < 2:
            bets.append(row)
    return {"projection": projection, "bets": bets, "unverified": unverified,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
