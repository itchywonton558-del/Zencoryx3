"""Deterministic SIMULATED fixture data for pipeline/backtest testing.

IMPORTANT: every row generated here is synthetic and labelled
`"fixture": "SIMULATED"`.  It is NOT real sports data and must never be
published as a finding.  Its only job is to exercise the strategy -> gates ->
ledger -> paper-trade loop offline; the CI data pipeline (src/data/fetchers.py)
replaces it with official-source rows in environments with network access.
"""
from __future__ import annotations

import hashlib
import json
import random
from typing import Dict, List

LEAGUES = {
    "NBA": {"n_games": 1400, "pop": 30, "sigma": 9.5, "home_edge": 0.055},
    "NFL": {"n_games": 420, "pop": 18, "sigma": 6.5, "home_edge": 0.050},
    "NCAAB": {"n_games": 1800, "pop": 22, "sigma": 8.0, "home_edge": 0.075},
    "NCAAF": {"n_games": 480, "pop": 20, "sigma": 7.0, "home_edge": 0.085},
}
STATS = ["points", "rebounds", "assists", "total", "winner"]

# Market construction reflects the H1 premise: prices underreact to slow
# rotation/minutes information and half of the rest/travel signal, add retail
# shading (more on streak overs), plus a small noise term.  The model inputs
# (raw_p) see the full latent probability — so a feature-aware estimator can
# genuinely beat the market out-of-sample when the hypothesis holds.  This is
# what makes G3 (model log-loss < market log-loss) achievable on merit.


def _rng(*key: str) -> random.Random:
    seed = int(hashlib.sha256("|".join(key).encode()).hexdigest()[:12], 16)
    return random.Random(seed)


def generate(n_days: int = 60, seed: str = "sim-2026", start_date: str = "2026-10-15"
             ) -> List[dict]:
    import datetime as dt

    start = dt.date.fromisoformat(start_date)
    rows: List[dict] = []
    for league, cfg in LEAGUES.items():
        rng = _rng(seed, league)
        for d in range(n_days):
            date = (start + dt.timedelta(days=d)).isoformat()
            b2b_day = (d % 5 == 0)
            n_games = cfg["n_games"] // n_days
            for g in range(n_games):
                game_id = f"{league}-{date}-{g}"
                home = rng.random() < 0.5
                # latent true prob of the OVER / home win
                rest = rng.choice([0, 1, 1, 2, 2, 3, 4])
                b2b = int(rest == 0)
                travel = rng.choice([0, 300, 800, 1500, 2400, 3000])
                opp_def = rng.gauss(1.0, 0.08)      # opponent defensive strength
                minutes_shift = rng.gauss(0, 1.2)   # injury-driven projected delta
                for stat in STATS:
                    if stat == "winner":
                        base = 0.5 + cfg["home_edge"] * (1 if home else -1)
                        base += (0.03 if rest >= 2 else -0.02 if b2b else 0)
                        base -= 0.015 * (travel / 3000)
                        line_p_true = min(0.9, max(0.1, base))
                        # market underreacts: sees 40% of home edge, half the
                        # rest/travel effect (H1 premise applied to winners)
                        m_base = 0.5 + 0.4 * cfg["home_edge"] * (1 if home else -1)
                        m_base += (0.015 if rest >= 2 else -0.01 if b2b else 0)
                        m_base -= 0.0075 * (travel / 3000)
                        market_p = min(0.92, max(0.08,
                                       m_base + rng.gauss(0, 0.03)))
                        outcome = 1 if rng.random() < line_p_true else 0
                        rows.append({
                            "date": date, "league": league, "game_id": game_id,
                            "player": None, "team": f"{league}-T{g % 10}",
                            "opp": f"{league}-T{(g + 5) % 10}", "stat": "winner",
                            "line": None, "line_prob": 0.5,
                            "market_p": round(market_p, 4),
                            "raw_p": round(min(0.95, max(0.05,
                                            line_p_true + rng.gauss(0, 0.05))), 4),
                            "outcome": outcome, "streak_hits": rng.randrange(0, 11),
                            "rest_days": rest, "b2b": b2b, "travel_km": travel,
                            "minutes_shift": round(minutes_shift, 2),
                            "n_games": 12 + rng.randrange(0, 20),
                            "opp_factor": round(opp_def, 3),
                            "fixture": "SIMULATED",
                        })
                        continue
                    # player prop rows
                    line = round(cfg["pop"] + rng.gauss(0, cfg["sigma"] * 0.4), 0)
                    # latent P(over): depends on rest/travel/minutes/opp
                    z = (0.10 * (rest >= 2) - 0.16 * b2b - 0.05 * (travel / 3000)
                         + 1.20 * minutes_shift / 6.0
                         - 0.6 * (opp_def - 1.0))
                    p_true = min(0.88, max(0.12, 0.5 + z * 0.25))
                    # market perceives only a slow-moving part of the signal:
                    # half the rest/travel effect, NO minutes/rotation component
                    z_slow = (0.05 * (rest >= 2) - 0.08 * b2b
                              - 0.025 * (travel / 3000)
                              - 0.6 * (opp_def - 1.0))
                    p_slow = min(0.88, max(0.12, 0.5 + z_slow * 0.25))
                    # streak drawn from the latent rate BEFORE pricing (books
                    # observe the streak and shade hyped overs further)
                    streak = 0
                    for _ in range(10):
                        streak += 1 if rng.random() < p_true else 0
                    # retail shading: overs shaded up, extra on 9/10 streak overs
                    shade = rng.choice([0.0, 0.01, 0.02, 0.03, 0.04])
                    if streak >= 9:
                        shade += 0.04
                    market_p = min(0.93, max(0.07, p_slow + shade
                                            + rng.gauss(0, 0.025)))
                    # raw model view: full signal + modest noise
                    raw_p = min(0.95, max(0.05, p_true + rng.gauss(0, 0.045)))
                    outcome = 1 if rng.random() < p_true else 0
                    rows.append({
                        "date": date, "league": league, "game_id": game_id,
                        "player": f"{league}-P{rng.randrange(1, 400):03d}",
                        "team": f"{league}-T{g % 10}",
                        "opp": f"{league}-T{(g + 5) % 10}", "stat": stat,
                        "line": line, "line_prob": 0.5,
                        "market_p": round(market_p, 4),
                        "raw_p": round(raw_p, 4),
                        "outcome": outcome, "streak_hits": streak,
                        "rest_days": rest, "b2b": b2b, "travel_km": travel,
                        "minutes_shift": round(minutes_shift, 2),
                        "n_games": 12 + rng.randrange(0, 20),
                        "opp_factor": round(opp_def, 3),
                        "fixture": "SIMULATED",
                    })
    # totals rows (H5)
    rng = _rng(seed, "totals")
    for d in range(n_days):
        date = (start + dt.timedelta(days=d)).isoformat()
        for g in range(10):
            poss = rng.gauss(70, 4) if rng.random() < 0.5 else rng.gauss(67, 3)
            ppp = rng.gauss(1.06, 0.05)
            pred = poss * ppp
            line_total = round(pred + rng.gauss(0, 8), 0)
            actual = pred + rng.gauss(0, 11)
            z = (pred - line_total) / 11.0
            from math import erf, sqrt
            p_true_over = 0.5 * (1 + erf(z / sqrt(2)))
            # market prices off its OWN (noisier) pace estimate — H1 underreaction
            mkt_total_err = rng.gauss(0, 8.0)
            z_mkt = (pred + mkt_total_err - line_total) / 11.0
            p_market_over = 0.5 * (1 + erf(z_mkt / sqrt(2)))
            market_p = min(0.9, max(0.1, p_market_over + rng.gauss(0, 0.015)))
            rows.append({
                "date": date, "league": rng.choice(list(LEAGUES)),
                "game_id": f"TOT-{date}-{g}", "player": None,
                "team": "-", "opp": "-", "stat": "total",
                "line": line_total, "line_prob": 0.5,
                "market_p": round(market_p, 4),
                "raw_p": round(min(0.95, max(0.05, p_true_over + rng.gauss(0, 0.06))), 4),
                "outcome": 1 if rng.random() < p_true_over else 0,
                "streak_hits": rng.randrange(0, 11),
                "rest_days": rng.choice([1, 2, 3]), "b2b": 0,
                "travel_km": rng.choice([0, 800, 1600]),
                "minutes_shift": 0.0, "n_games": 20,
                "opp_factor": 1.0,
                "possessions_pred": round(poss, 2),
                "ppp_pred": round(ppp, 3),
                "actual_total": round(actual, 1),
                "fixture": "SIMULATED",
            })
    return rows


def write_jsonl(path: str, rows: List[dict]) -> None:
    import os
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    meta = {"fixture": "SIMULATED", "n_rows": len(rows),
            "disclaimer": "Synthetic data for pipeline testing only — "
                          "not real sports results."}
    with open(path + ".meta.json", "w") as f:
        json.dump(meta, f, indent=2)


def read_jsonl(path: str) -> List[dict]:
    rows = []
    with open(path) as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows
