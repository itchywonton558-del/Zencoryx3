#!/usr/bin/env python3
"""Morning player-prop run: projections + bet surface, sources always linked.

Modes:
  --from-captures  (default) read data/inputs/morning/<date>/ captures written by
                   the live capture step (Arena fetch / CI --fetch mode).
  --fetch          re-fetch captures from official sources (NBA.com game logs,
                   injury PDF, DK board). Requires outbound network (GitHub
                   runners); NOT available in the Arena sandbox (egress allowlist),
                   so the documented automation path is the morning_props.yml CI job.

Design constraints (see PRE_REGISTRATIONS/S7, S8 and python/props_engine.py):
  * projection vs bet surface are separate outputs;
  * every numeric cell carries a source link or is blank + unverified;
  * DK odds are NEVER inferred (flag IRR-DK-ODDS) — prices come only from the
    recorded Kalshi demo snapshot (public API, no credentials);
  * bets require ALL pre-registered gates, incl. rotation verified (official
    injury report submitted and player not Out/Doubtful) and luck z from a
    >=20-game log;
  * 9-of-10 rule is a PARLAY leg rule (S1/S8), not a single-bet rule (S5).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import props_engine  # noqa: E402  (python/props_engine.py — frozen engine)
from ledger import hash_pick  # noqa: E402

STAT_FIELDS = {
    "PTS": lambda g: g["pts"],
    "REB": lambda g: g["reb"],
    "AST": lambda g: g["ast"],
    "STL": lambda g: g["stl"],
    "BLK": lambda g: g["blk"],
    "STOCK": lambda g: g["stl"] + g["blk"],
    "PRA": lambda g: g["pts"] + g["reb"] + g["ast"],
    "3PM": lambda g: g["tpm"],
}
UNVERIFIED = "unverified"
DK_ODDS_FLAG = "IRR-DK-ODDS"


def load(rel: str):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


def kalshi_rows(date: str) -> list[dict]:
    """Tonight's player-prop rows from the recorded demo snapshot (mechanical).
    Snapshot schema: single JSON object keyed by ticker, fields incl. ticker,
    title, yes_bid, yes_ask, yes_ask_size, no_ask, no_bid, ts."""
    snap = os.path.join(ROOT, "data", "site", "kalshi", "state.json")
    if not os.path.exists(snap):
        return []
    d = dt.datetime.strptime(date, "%Y-%m-%d")
    date_tok = d.strftime("%y") + d.strftime("%b").upper() + d.strftime("%d")
    kinds = ("KXNBAPTS", "KXNBAREB", "KXNBAAST", "KXNBASTOCK",
             "KXNBABLK", "KXNBA3PM", "KXNBAPRA", "KXNBASGL")
    with open(snap, encoding="utf-8") as f:
        data = json.load(f)
    out = []
    for t, r in data.items():
        if t.startswith(kinds) and date_tok in t:
            r = dict(r)
            r.setdefault("ticker", t)
            out.append(r)
    return out


def parse_ticker(t: str):
    """KXNBASTOCK-26DEC17DALPHI-DALDGAFFORD21-3 -> ('STOCK','DAL',21,3)."""
    try:
        kind = t.split("-")[0].replace("KXNBA", "")
        tail = t.split("-")[-2]
        thresh = int(t.split("-")[-1])
        team = tail[:3]
        num = int("".join(ch for ch in tail[3:] if ch.isdigit())[-2:])
        return kind, team, num, thresh
    except (ValueError, IndexError):
        return None


TEAM_FULL = {"DAL": "Dallas Mavericks", "PHI": "Philadelphia 76ers",
             "POR": "Portland Trail Blazers", "DEN": "Denver Nuggets",
             "CHI": "Chicago Bulls", "SAS": "San Antonio Spurs",
             "BKN": "Brooklyn Nets", "UTA": "Utah Jazz", "CLE": "Cleveland Cavaliers",
             "MIN": "Minnesota Timberwolves", "ATL": "Atlanta Hawks",
             "MIA": "Miami Heat", "HOU": "Houston Rockets", "ORL": "Orlando Magic",
             "NYK": "New York Knicks", "IND": "Indiana Pacers", "CHA": "Charlotte Hornets",
             "WAS": "Washington Wizards", "BOS": "Boston Celtics", "MIL": "Milwaukee Bucks",
             "PHX": "Phoenix Suns", "MEM": "Memphis Grizzlies", "GSW": "Golden State Warriors",
             "TOR": "Toronto Raptors", "DET": "Detroit Pistons"}


def rotation_status(player: str, injury: dict, team_code: str | None = None) -> tuple[str, bool, str]:
    """(label, gate_ok, source). Verified only when the team report is submitted
    and the player is absent from it (active) or not Out/Doubtful. Team resolves
    from the game-log team code (never guessed)."""
    team = TEAM_FULL.get(team_code or "")
    if team is None:
        team = {"Cooper Flagg": "Dallas Mavericks", "Daniel Gafford": "Dallas Mavericks",
                "LeBron James": "Philadelphia 76ers", "Tyrese Maxey": "Philadelphia 76ers",
                "Deni Avdija": "Portland Trail Blazers", "Nikola Jokić": "Denver Nuggets"}[player]
    rows = [r for r in injury["rows"] if r["team"] == team]
    if any(r["status"] == "NOT YET SUBMITTED" for r in rows):
        return ("pending — team injury report NOT YET SUBMITTED (10:00 AM ET)", False,
                injury["source"])
    surname = player.split()[-1]
    hit = [r for r in rows if r["player"] and surname in r["player"]]
    if not hit:
        return ("active — not on official report", True, injury["source"])
    st = hit[0]["status"]
    ok = st not in ("Out", "Doubtful")
    return (f"{st.lower()} — {hit[0]['reason']}", ok, injury["source"])


def evaluate(player: str, market: str, thresh: int, games: list[dict],
             price_yes, price_no, quote: dict | None, injury: dict,
             dk_leg: str | None, game_log_src: str, team_code: str | None = None) -> dict:
    """Projection + S7 gate evaluation for one (player, market, threshold) cell."""
    fn = STAT_FIELDS[market]
    values = [fn(g) for g in games]                 # newest-first as captured
    line = thresh - 0.5
    last10 = values[:10]
    clears = sum(1 for v in last10 if v >= thresh)
    # frozen engine expects oldest-first logs
    game_log = [{"stat": v} for v in reversed(values)]
    e1 = props_engine.estimator_e1(game_log, line)
    e2 = props_engine.estimator_e2(game_log, line)
    disc = abs(e1 - e2)
    blend = round((e1 + e2) / 2, 3)
    luck = props_engine.luck_zscore(player, game_log)  # None when log < 20
    rot_label, rot_ok, rot_src = rotation_status(player, injury, team_code)
    row = {
        "player": player, "market": market, "threshold": thresh,
        "games_analyzed": len(values),
        "last10_cleared": f"{clears}/10",
        "hit_rate_l10": round(clears / 10, 2),
        "E1_clear_rate": round(e1, 3),
        "E2_logistic_mean_vs_line": round(e2, 3),
        "estimator_disagreement": round(disc, 3),
        "model_prob_blend": blend,
        "luck_z": round(luck, 3) if luck is not None else None,
        "luck_n": len(values),
        "price_yes_ask": price_yes,
        "price_no_buy": price_no,
        "kalshi_ticker": quote.get("ticker") if quote else None,
        "dk_sgp_leg": dk_leg,
        "dk_price": UNVERIFIED,
        "dk_price_flag": DK_ODDS_FLAG,
        "rotation_availability": rot_label,
        "rotation_gate_ok": rot_ok,
        "rotation_source": rot_src,
        "market_source": "Kalshi demo recorded snapshot (data/site/kalshi/state.json)" if quote else None,
        "market_retrieved_at": quote.get("ts") if quote else None,
        "official_source_verified": True,
        "official_source": game_log_src,
        "market_source_verified": bool(quote),
    }
    # S7 gates (PRE_REGISTRATIONS/S7-prop-singles-price-edge.md, frozen)
    checks: dict = {}
    checks["hit_rate_floor_0.30"] = (clears / 10) >= 0.30
    checks["estimator_agreement_0.15"] = disc <= 0.15
    if price_yes is not None:
        row["edge_yes"] = round(blend - price_yes / 100, 3)
        checks["edge_yes_ge_0.05"] = row["edge_yes"] >= 0.05
    else:
        row["edge_yes"] = None
        checks["edge_yes_ge_0.05"] = False
    if price_no is not None:
        row["edge_no"] = round((1 - blend) - price_no / 100, 3)
        checks["edge_no_ge_0.05"] = row["edge_no"] >= 0.05
    else:
        row["edge_no"] = None
        checks["edge_no_ge_0.05"] = None  # side not executable — not a fail
    checks["luck_in_band_20g"] = luck is not None and abs(luck) <= 2
    checks["rotation_verified"] = rot_ok
    checks["market_quoted"] = quote is not None
    row["s7_gates"] = checks
    blockers = [k for k, v in checks.items() if v is False]
    row["blocked_by"] = blockers
    yes_ok = checks["edge_yes_ge_0.05"] and all(
        v for k, v in checks.items() if k not in ("edge_no_ge_0.05", "edge_yes_ge_0.05"))
    no_ok = checks.get("edge_no_ge_0.05") is True and all(
        v for k, v in checks.items() if k not in ("edge_no_ge_0.05", "edge_yes_ge_0.05"))
    if yes_ok or no_ok:
        row["surface"] = "bet"
        row["bet_side"] = "YES" if yes_ok else "NO"
    else:
        # Conditional candidate (frozen S7 rule): the pick's OWN side clears the
        # price edge, and the only failed gates are luck-z uncomputable and/or
        # rotation pending. The opposite side's edge gate never blocks this side
        # (implementation fix F-MP-3: it wrongly did, suppressing candidates).
        cond_blockers = [k for k in blockers
                         if k not in ("edge_no_ge_0.05", "edge_yes_ge_0.05")]
        cond_yes = checks["edge_yes_ge_0.05"] and \
            set(cond_blockers) <= {"rotation_verified", "luck_in_band_20g"}
        cond_no = checks.get("edge_no_ge_0.05") is True and \
            set(cond_blockers) <= {"rotation_verified", "luck_in_band_20g"}
        if cond_yes or cond_no:
            row["surface"] = "conditional (blocked: " + ", ".join(
                cond_blockers or ["edge side unpriced"]) + ")"
            row["bet_side"] = None
        else:
            row["surface"] = "projection only"
            row["bet_side"] = None
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-12-17")
    ap.add_argument("--from-captures", action="store_true", default=True)
    ap.add_argument("--fetch", action="store_true",
                    help="re-fetch official sources (needs outbound network; CI mode)")
    args = ap.parse_args()
    if args.fetch:
        print("--fetch mode: run the morning_props.yml CI job on GitHub runners "
              "(Arena sandbox egress allowlist blocks nba.com/kalshi/draftkings).")
        return 2

    d = args.date
    logs = load(f"data/inputs/morning/{d}/game_logs.json")
    board = load(f"data/inputs/morning/{d}/board.json")
    injury = load(f"data/inputs/morning/{d}/injury_report.json")
    games_by_player = {p["player"]: p for p in logs["players"]}

    # Quoted prices come from the FROZEN capture (board.json) when present, so a
    # --from-captures run is reproducible even after the live snapshot rolls on.
    # Live snapshot extraction remains the capture-time mechanism (CI --fetch).
    quotes: dict = {}
    for r in kalshi_rows(d):
        parsed = parse_ticker(r.get("ticker", ""))
        if not parsed:
            continue
        kind, team, num, thresh = parsed
        for p in logs["players"]:
            if p["team"] == team and p["num"] == num:
                quotes[(p["player"], kind, thresh)] = r
    for q in board.get("kalshi_markets", {}).get("quoted_player_props_observed_at_capture", []):
        parsed = parse_ticker(q.get("ticker", ""))
        if not parsed:
            continue
        kind, team, num, thresh = parsed
        for p in logs["players"]:
            if p["team"] == team and p["num"] == num:
                key = (p["player"], kind, thresh)
                if key not in quotes:
                    quotes[key] = {
                        "ticker": q["ticker"], "title": q.get("title"),
                        "yes_ask": q.get("yes_ask"), "yes_ask_size": q.get("yes_ask_size"),
                        "no_bid": q.get("no_bid"), "yes_bid": None, "no_ask": 100,
                        "ts": board["kalshi_markets"].get("snapshot_ts"),
                        "captured_from": "board.json frozen capture",
                    }

    dk_legs = {}
    for leg in board["dk_board"]["captured_sgp_threshold_legs"]:
        dk_legs[(leg["player"], leg["market"], leg["threshold"])] = leg["leg"]

    player_to_event = {}
    for g in board["dk_board"]["games"]:
        for name in g["players"]:
            player_to_event[name] = board["dk_board"]["event_pages"].get(g["game"])

    rows = []
    for (player, market, thresh) in sorted(set(quotes) | set(dk_legs)):
        gp = games_by_player.get(player)
        quote = quotes.get((player, market, thresh))
        # Executable sides strictly follow the resting book: YES buy = yes_ask
        # (size > 0, < 100); NO buy = no_ask when a resting no offer exists.
        # A one-sided book (yes_ask only, no_ask = 100) does NOT make NO
        # executable — record the side as unexecutable, never invent it.
        price_yes = None
        price_no = None
        if quote:
            ya, sz = quote.get("yes_ask"), quote.get("yes_ask_size") or 0
            if ya is not None and ya < 100 and sz > 0:
                price_yes = ya
            na = quote.get("no_ask")
            if na is not None and na < 100:
                price_no = na
        if gp is None:
            rows.append({
                "player": player, "market": market, "threshold": thresh,
                "surface": "projection only",
                "unverified": "game log not captured — analysis skipped, values left blank",
                "dk_sgp_leg": dk_legs.get((player, market, thresh)),
                "dk_source": player_to_event.get(player),
                "kalshi_ticker": quote.get("ticker") if quote else None,
                "price_yes_ask": price_yes,
                "market_source": "Kalshi demo recorded snapshot (data/site/kalshi/state.json)" if quote else None,
                "market_retrieved_at": quote.get("ts") if quote else None,
                "dk_price": UNVERIFIED,
                "dk_price_flag": DK_ODDS_FLAG,
            })
            continue
        row = evaluate(player, market, thresh, gp["games"], price_yes,
                       price_no, quote, injury,
                       dk_legs.get((player, market, thresh)), gp["source"],
                       gp.get("team"))
        row["dk_source"] = player_to_event.get(player) if row.get("dk_sgp_leg") else None
        rows.append(row)

    bets = [r for r in rows if r.get("surface") == "bet"]
    conditional = [r for r in rows if str(r.get("surface", "")).startswith("conditional")]

    # Parlay board (S8): legs cleared >=9/10 at captured thresholds
    legs = [r for r in rows if isinstance(r.get("hit_rate_l10"), float)
            and r["hit_rate_l10"] >= 0.9]
    parlay_rows = []
    for i in range(len(legs)):
        for j in range(i + 1, len(legs)):
            a, b = legs[i], legs[j]
            if a["player"] == b["player"]:
                continue  # F-MP-4: a parlay is a pair of PLAYERS; same-player
                # nested thresholds (10+ implies 5+) are not a two-leg pair
            pa, pb = a["model_prob_blend"], b["model_prob_blend"]
            ga = games_by_player[a["player"]]["games"]
            gb = games_by_player[b["player"]]["games"]
            sa = {g["date"]: int(STAT_FIELDS[a["market"]](g) >= a["threshold"]) for g in ga}
            sb = {g["date"]: int(STAT_FIELDS[b["market"]](g) >= b["threshold"]) for g in gb}
            common = sorted(set(sa) & set(sb))
            rho = props_engine.measured_rho([sa[k] for k in common],
                                            [sb[k] for k in common],
                                            min_pairs=10) if len(common) >= 10 else None
            priced = props_engine.parlay_price([pa, pb], rho)
            parlay_rows.append({
                "legs": [f"{a['player']} {a['threshold']}+ {a['market']} (L10 {a['last10_cleared']})",
                         f"{b['player']} {b['threshold']}+ {b['market']} (L10 {b['last10_cleared']})"],
                "leg_probs": [pa, pb],
                "naive_product": priced["naive_product"],
                "aligned_games": len(common),
                "measured_rho": priced["rho"],
                "rho_adjusted_joint": priced["rho_adjusted"],
                "dependence_status": priced["status"],
                "market_parlay_price": UNVERIFIED,
                "market_parlay_price_flag": DK_ODDS_FLAG,
                "executable": False,
                "note": "projection only — DK SGP parlay price unverified (IRR-DK-ODDS); "
                        "legs must pass S7 gates vs a verified price before this becomes a bet (S8). "
                        "rho measured on date-aligned clear/miss indicators (min_pairs=10 per S8; "
                        "engine default is 30 and reports None below that).",
            })

    report = {
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "date": d,
        "mode": "from-captures",
        "sources": {
            "game_logs": [p["source"] for p in logs["players"]],
            "game_logs_captured_at": logs["captured_at"],
            "game_logs_parity_check": logs["row_parity_check"],
            "injury_report": injury["source"],
            "injury_revision_time_et": injury["report_revision_time_et"],
            "injury_retrieved_at_utc": injury["retrieved_at_utc"],
            "dk_board": board["dk_board"]["source"],
            "dk_odds_captured": False,
            "dk_odds_flag": DK_ODDS_FLAG,
            "kalshi_prices": "data/site/kalshi/state.json (recorded public Kalshi demo snapshot, no credentials)",
        },
        "projection_board": rows,
        "bets": bets,
        "conditional_candidates": conditional,
        "parlay_board": parlay_rows,
        "counts": {"rows": len(rows), "bets": len(bets), "conditional": len(conditional),
                   "parlays": len(parlay_rows)},
        "strategy_versions": ["S7-prop-singles-price-edge", "S8-morning-9of10-parlay"],
    }
    out_dir = os.path.join(ROOT, "data", "morning")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, f"report-{d}.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    site = {k: report[k] for k in ("generated_at", "date", "sources", "projection_board",
                                   "bets", "conditional_candidates", "parlay_board", "counts")}
    os.makedirs(os.path.join(ROOT, "docs", "data"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "data", "morning_props.json"), "w", encoding="utf-8") as f:
        json.dump(site, f, indent=1, ensure_ascii=False)

    # Hash-seal any bets before tip (ledger integrity contract)
    if bets:
        with open(os.path.join(ROOT, "data", "ledger.jsonl"), "a", encoding="utf-8") as f:
            for b in bets:
                b["pick_hash"] = hash_pick(b)
                f.write(json.dumps({"hash": b["pick_hash"], "pick": b,
                                    "settled": False, "outcome": None,
                                    "verified": None}, sort_keys=True) + "\n")

    print(f"rows={len(rows)} bets={len(bets)} conditional={len(conditional)} "
          f"parlays={len(parlay_rows)} -> data/morning/report-{d}.json + docs/data/morning_props.json")
    for r in rows:
        if "E1_clear_rate" in r:
            print(f"  {r['player']:15s} {r['threshold']}+ {r['market']:5s} L10 {r['last10_cleared']:>4s} "
                  f"E1 {r['E1_clear_rate']:.2f} E2 {r['E2_logistic_mean_vs_line']:.2f} "
                  f"disc {r['estimator_disagreement']:.2f} blend {r['model_prob_blend']:.2f} "
                  f"ask {str(r['price_yes_ask']):>4s} edge {str(r.get('edge_yes')):>6s} "
                  f"luck {str(r.get('luck_z')):>6s} [{r['surface']}]")
    for p in parlay_rows:
        print(f"  PARLAY {' + '.join(p['legs'])} naive {p['naive_product']} "
              f"rho {p['measured_rho']} adj {p['rho_adjusted_joint']} ({p['dependence_status']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
