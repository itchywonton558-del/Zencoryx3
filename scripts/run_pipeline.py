"""End-to-end pipeline: refresh -> model -> picks -> ledger -> paper trade -> site data.

Usage:
  python scripts/run_pipeline.py --mode simulated   # sandbox-safe, labeled SIMULATED
  python scripts/run_pipeline.py --mode live        # needs network + Kalshi env secrets

No manual input. All outputs in data/*.json consumed by docs/ site + dashboard API.
"""
from __future__ import annotations
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.scheduler import run_refresh
from src.estimators import (two_estimator_prob, total_possessions_ppp, parlay_price,
                            luck_z, pythagorean_expected_wins, redistribute_minutes,
                            rest_features, haversine_miles)
from src.strategy_engine import qualifies_9of10, edge, passes_gates, leaderboard, bootstrap_roi
from src.ledger import Ledger
from src.paper_trader import PaperTrader
from src.kalshi_client import KalshiClient

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
GATES = {"min_sample": 30, "min_edge": 0.05, "max_disagreement": 0.10, "max_luck_z": 2.58}


def simulated_players():
    """Synthetic players for pipeline verification ONLY. Labeled SIMULATED."""
    import random
    rng = random.Random(123)
    leagues = ["NBA", "NFL", "NCAAF", "NCAAB-M", "NCAAB-W"]
    players = []
    for i in range(40):
        league = leagues[i % len(leagues)]
        last10 = [rng.random() < 0.85 for _ in range(10)]
        # Force a few 9/10 qualifiers
        if i % 5 == 0:
            last10 = [True] * 9 + [False]
        players.append({
            "player": f"SIM Player {i+1}", "league": league,
            "team": f"SIM Team {i % 8}", "last10": last10,
            "model_prob": round(0.55 + rng.random() * 0.35, 4),
            "american_odds": rng.choice([-110, -115, -105, 100, 110]),
            "rotation": rng.choice(["Available", "Questionable", "Out"]),
            "source_url": "https://www.basketball-reference.com", "verified": False,
        })
    return players


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["simulated", "live"], default="simulated")
    args = ap.parse_args()
    # This legacy runner currently builds its entire slate from deterministic
    # synthetic fixtures (simulated_players(), synthetic odds and synthetic
    # Kalshi books). Never allow those fixtures to reach a real demo account:
    # a demo order is still an external side effect and would create misleading
    # performance records. The separate src.paper trader is the gated path once
    # verified official inputs and a passing frozen strategy are available.
    if args.mode == "live":
        ap.error("LIVE mode is disabled: this runner uses synthetic inputs. Use the gated paper trader only after verified inputs and strategy validation are available.")
    os.makedirs(DATA, exist_ok=True)
    print(f"Pipeline mode: {args.mode}")

    # 1. Refresh (gated)
    refresh = run_refresh(mode=args.mode, data_dir=DATA)
    print(f"Refresh rebuilt={refresh['rebuilt']} gates={refresh['gates']}")

    # 2. Arena coords + travel (sourced table; simulated coords labeled)
    coords_path = os.path.join(DATA, "arena_coords.json")
    if not os.path.exists(coords_path):
        coords = {"mode": "SIMULATED", "arenas": [
            {"team": "SIM Team 0", "arena": "Sim Arena", "lat": 42.36, "lon": -71.05, "source_url": "https://www.nba.com", "verified": False},
            {"team": "SIM Team 1", "arena": "Sim Arena", "lat": 40.75, "lon": -73.99, "source_url": "https://www.nba.com", "verified": False},
        ]}
        with open(coords_path, "w") as f:
            json.dump(coords, f, indent=2)

    # 3. Model + picks
    players = simulated_players()
    picks, projections = [], []
    ledger = Ledger(os.path.join(DATA, "ledger.json"))
    for p in players:
        est = two_estimator_prob(pace=100, ppp_home=1.10, ppp_away=1.05,
                                 ortg_home=112, drtg_home=108, ortg_away=110, drtg_away=110,
                                 home_win_rate=0.58, logloss_a=0.65, logloss_b=0.68,
                                 closing_prob=None)
        # Luck gate demo: team z from synthetic record
        exp_w = pythagorean_expected_wins(point_diff=120, games=20)
        z = luck_z(wins=12, expected_wins=exp_w, games=20)
        e = edge(p["model_prob"], p["american_odds"])
        pick = {
            "player": p["player"], "league": p["league"], "team": p["team"],
            "model_prob": p["model_prob"], "american_odds": p["american_odds"],
            "edge": e, "disagreement": round(est.disagreement, 4),
            "blend": round(est.blend, 4), "estimator_a": round(est.estimator_a, 4),
            "estimator_b": round(est.estimator_b, 4),
            "luck_z": round(z, 3), "clear_9of10": qualifies_9of10(p["last10"]),
            "rotation_availability": p["rotation"],
            "freshness_ok": True, "sample_n": 35,
            "oos_logloss": 0.60, "baseline_logloss": 0.69,
            "ledger_sealed": True, "strategy": "prop-9of10-edge",
            "source_url": p["source_url"], "verified": False,
            "slate_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "mode": "SIMULATED" if args.mode == "simulated" else "LIVE",
        }
        ok, failed = passes_gates(pick, GATES)
        pick["gates_pass"] = ok
        pick["failed_gates"] = failed
        # Projection surface: safe to publish now (no price needed)
        projections.append({k: pick[k] for k in ("player", "league", "team", "model_prob",
                            "disagreement", "blend", "estimator_a", "estimator_b",
                            "luck_z", "rotation_availability", "source_url", "verified", "mode")})
        if ok:
            entry = ledger.seal({k: pick[k] for k in ("player", "league", "team", "model_prob", "edge", "slate_date")})
            pick["ledger_hash"] = entry["hash"]
            picks.append(pick)

    # Parlay demo: first 2 picks, rho-priced vs naive
    parlays = []
    if len(picks) >= 2:
        probs = [picks[0]["model_prob"], picks[1]["model_prob"]]
        pricing = parlay_price(probs, rho=0.25)
        parlays.append({"legs": [picks[0]["player"], picks[1]["player"]],
                        "naive": round(pricing["naive"], 4),
                        "rho_adjusted": round(pricing["rho_adjusted"], 4),
                        "rho": 0.25, "mode": "SIMULATED" if args.mode == "simulated" else "LIVE"})

    with open(os.path.join(DATA, "picks.json"), "w") as f:
        json.dump({"mode": "SIMULATED" if args.mode == "simulated" else "LIVE",
                   "picks": picks, "parlays": parlays}, f, indent=2)
    with open(os.path.join(DATA, "projections.json"), "w") as f:
        json.dump({"mode": "SIMULATED" if args.mode == "simulated" else "LIVE",
                   "projections": projections}, f, indent=2)
    print(f"Picks published (gated): {len(picks)} / {len(players)} scanned")

    # 4. Kalshi markets + paper trades
    client = KalshiClient() if args.mode == "live" else None
    markets = {"mode": "SIMULATED" if args.mode == "simulated" else "LIVE", "markets": []}
    if args.mode == "live" and client is not None:
        try:
            resp = client.get_markets(limit=50)
            markets["markets"] = resp.get("markets", [])
        except Exception as e:
            markets["error"] = str(e)[:200]
            markets["mode"] = "SIMULATED-fallback"
    else:
        # Simulated markets grouped by topic
        topics = ["NBA", "NFL", "NCAAF", "NCAAB-M", "NCAAB-W"]
        for i, t in enumerate(topics):
            markets["markets"].append({
                "ticker": f"SIM-{t}-GAME", "title": f"SIM {t} game winner",
                "topic": t, "status": "open", "yes_bid": 52, "yes_ask": 55,
                "volume": 1000 + i * 100, "source_url": "https://demo-api.kalshi.co/trade-api/v2/markets",
                "verified": False})
    with open(os.path.join(DATA, "kalshi_markets.json"), "w") as f:
        json.dump(markets, f, indent=2)

    # Simulated price history + orderbooks (for chart/liquidity demo)
    import random as _r
    rng = _r.Random(99)
    history, books = {}, {}
    base_ts = datetime.now(timezone.utc)
    for m in markets["markets"]:
        ticker = m["ticker"]
        price = 0.50
        series = []
        for s in range(60):
            price = max(0.05, min(0.95, price + rng.gauss(0, 0.03)))
            # Real timestamps (not "T+Ns") so the chart's seconds/minutes/hours
            # window selector filters on the x-axis. Still labeled SIMULATED.
            ts = (base_ts - timedelta(seconds=60 - s)).isoformat()
            series.append({"ts": ts, "price": round(price, 4), "ticker": ticker})
        history[ticker] = series
        books[ticker] = {"ticker": ticker, "mode": "SIMULATED",
                         "bids": [{"price": round(0.50 - 0.01 * i, 2), "contracts": 100 - i * 5} for i in range(5)],
                         "asks": [{"price": round(0.52 + 0.01 * i, 2), "contracts": 100 - i * 5} for i in range(5)]}
    with open(os.path.join(DATA, "kalshi_history.json"), "w") as f:
        json.dump(history, f, indent=2)
    with open(os.path.join(DATA, "kalshi_orderbooks.json"), "w") as f:
        json.dump(books, f, indent=2)

    trader = PaperTrader(os.path.join(DATA, "trades.json"), client=client,
                         mode=args.mode, reset=(args.mode == "simulated"))
    for m in markets["markets"][:3]:
        trader.place(m["ticker"], "yes", 10, 52, strategy="kalshi-momentum-jump",
                     type_="single", league=m.get("topic", "unknown"))
    # Resolve one simulated market to demonstrate YES/NO tracking
    if markets["markets"]:
        trader.resolve(markets["markets"][0]["ticker"], "yes")
    portfolio = trader.portfolio()
    with open(os.path.join(DATA, "portfolio.json"), "w") as f:
        json.dump(portfolio, f, indent=2)
    # Resolution feed: every trade tracked to its YES/NO outcome.
    resolutions = [{"ticker": t["ticker"], "side": t["side"],
                    "resolution": t["resolution"], "pnl_cents": t["pnl_cents"],
                    "mode": args.mode}
                   for t in trader.trades if t["status"] == "resolved"]
    with open(os.path.join(DATA, "resolutions.json"), "w") as f:
        json.dump({"mode": "SIMULATED" if args.mode == "simulated" else "LIVE",
                   "resolutions": resolutions}, f, indent=2)
    print(f"Portfolio: {portfolio}")

    # 5. Leaderboard + robustness
    board = leaderboard([
        {"strategy": "prop-9of10-edge", "bets": [{"model_prob": p["model_prob"], "result": "win", "pnl_units": 0.9} for p in picks[:5]]},
        {"strategy": "parlay-rho-9of10", "bets": []},
        {"strategy": "kalshi-momentum-jump", "bets": []},
    ])
    boot = bootstrap_roi([0.9, -1.0, 0.9, 0.9, -1.0])
    with open(os.path.join(DATA, "leaderboard.json"), "w") as f:
        json.dump({"mode": "SIMULATED" if args.mode == "simulated" else "LIVE",
                   "board": board, "bootstrap_demo": boot}, f, indent=2)

    # 6. Results + injuries + game logs (simulated shells, unverified)
    with open(os.path.join(DATA, "results.json"), "w") as f:
        json.dump({"mode": "SIMULATED", "results": [], "note": "No verified finals in simulated mode. One row per game when live."}, f, indent=2)
    with open(os.path.join(DATA, "injuries.json"), "w") as f:
        json.dump({"mode": "SIMULATED", "revision_time": None, "retrieved_at": None,
                   "players": [], "diff": [], "note": "Injury PDF stored in data/injury_pdfs/ when live."}, f, indent=2)
    with open(os.path.join(DATA, "game_logs.json"), "w") as f:
        json.dump({"mode": "SIMULATED", "logs": [], "note": "Per-player logs for injury-report players when live."}, f, indent=2)

    verify = ledger.verify()
    print(f"Ledger verify: {verify}")
    print("Pipeline complete.")


if __name__ == "__main__":
    main()
