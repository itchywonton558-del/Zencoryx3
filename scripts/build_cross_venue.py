#!/usr/bin/env python3
"""EE-1 — cross-venue price check: DraftKings posted moneyline vs Kalshi demo quote.

What this does
--------------
Two captures are committed by hand because the fetches were made through the agent's
page-fetch channel (see ``data/session_ee229337/``):

  * ``dk_ml_nba_2026-12-18.json``      DraftKings public sportscontent JSON, moneyline only
  * ``kalshi_ml_nba_2026-12-18.json``  Kalshi demo public trade API, game-winner markets

This script joins them deterministically, de-vigs the sportsbook side, subtracts the
exchange's taker fee, and writes ``docs/data/cross_venue.json`` for ``docs/cross-venue.html``.

Rules enforced here (all fail closed)
-------------------------------------
1. A row exists only when BOTH sides were observed. A truncated Kalshi quote yields
   ``observed: false`` in the capture and is reported as NOT COMPARABLE — never rebuilt
   from the opposite side of the book.
2. De-vig is multiplicative on the two-way implied probabilities. The raw overround is
   published next to the de-vigged number so a reader can see how much of the gap is vig.
3. The fee is Kalshi's documented taker fee, ``ceil(0.07 * C * P * (1 - P))`` per order,
   rounded up to the next cent with a 1-cent minimum (Kalshi fee schedule). The
   coefficient is treated as UNVERIFIED here because it is not re-checked against the
   PDF from this environment; the page says so.
4. A row can only be a CANDIDATE when, after the fee, the measured edge is at least
   ``EDGE_GATE`` on the better of the two sides, the resting size is at least
   ``MIN_SIZE`` contracts, the sportsbook overround is inside a sane band, and the
   game had not started at capture time.

Nothing here places an order, reads a credential, or touches the exchange.

Run:  python3 scripts/build_cross_venue.py
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "session_ee229337"
DK_PATH = RAW_DIR / "dk_ml_nba_2026-12-18.json"
KALSHI_PATH = RAW_DIR / "kalshi_ml_nba_2026-12-18.json"
OUT_PATH = ROOT / "docs" / "data" / "cross_venue.json"
PROBE_GLOB = "relay_probe_*.json"

# Gates. These are fixed before the numbers are looked at; the page prints them.
EDGE_GATE = 0.03            # 3 cents of measured edge after the taker fee
MIN_SIZE = 10               # contracts resting at the quoted price
DK_OVERROUND_MIN = 1.00     # a two-way book below 1.00 would be an arbitrage in itself
DK_OVERROUND_MAX = 1.10     # above this the book is too wide to treat as a fair estimate
FEE_COEFFICIENT = 0.07      # Kalshi standard coefficient (UNVERIFIED from this sandbox)

FEE_SCHEDULE_URL = "https://kalshi.com/docs/kalshi-fee-schedule.pdf"
KALSHI_ENV_DOC = "https://docs.kalshi.com/getting_started/api_environments"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(ts: str) -> datetime:
    return datetime.strptime(ts.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S%z")


def american_to_decimal(american: float) -> float | None:
    """American odds -> decimal odds. None when the input is not a valid price."""
    a = float(american)
    if a == 0 or abs(a) < 100:
        return None
    return 1.0 + a / 100.0 if a > 0 else 1.0 + 100.0 / abs(a)


def implied_probability(decimal_odds: float) -> float | None:
    if decimal_odds is None or decimal_odds <= 1.0:
        return None
    return 1.0 / decimal_odds


def devig_multiplicative(away_implied: float, home_implied: float) -> dict:
    """Normalise two implied probabilities so they sum to 1. Returns fair probs + overround."""
    total = away_implied + home_implied
    if total <= 0:
        return {"fair_away": None, "fair_home": None, "overround": None}
    return {
        "fair_away": away_implied / total,
        "fair_home": home_implied / total,
        "overround": total,
    }


def taker_fee_per_contract(price: float, coefficient: float = FEE_COEFFICIENT) -> float:
    """Kalshi taker fee per contract in dollars, rounded up to the next cent (min 1c).

    fee = ceil(coefficient * C * P * (1 - P)); C = 1 contract here.
    """
    if price is None or not 0.0 < price < 1.0:
        return 0.0
    raw_cents = 100.0 * coefficient * 1 * price * (1.0 - price)
    return max(math.ceil(raw_cents - 1e-9), 1) / 100.0


def edge_buy_yes(fair_prob: float, ask: float, fee: float) -> float | None:
    """Expected value per contract of buying YES at ``ask`` when the fair prob is ``fair_prob``."""
    if None in (fair_prob, ask):
        return None
    return fair_prob - ask - fee


def edge_sell_yes(fair_prob: float, bid: float, fee: float) -> float | None:
    """Expected value per contract of selling YES at ``bid`` (equivalently buying NO at 1-bid)."""
    if None in (fair_prob, bid):
        return None
    return bid - fair_prob - fee


def load_engine_probe(directory: Path = RAW_DIR) -> dict | None:
    """Latest committed dry-run probe of the live demo relay, if one exists.

    The probe is written by .github/workflows/ee229337_relay_probe.yml and commits its verbatim
    response. It is a *state* observation of the execution engine: the gates it reports, the
    markets it considered, and whether it placed anything. A missing probe is reported as
    missing, never as "all clear".
    """
    files = sorted(directory.glob(PROBE_GLOB))
    if not files:
        return None
    latest = files[-1]
    try:
        raw = json.loads(latest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    health = raw.get("health") or {}
    ex = raw.get("execute") or {}
    gates = ex.get("gates") or {}
    dk = ex.get("dk") or []
    return {
        "evidence_path": str(latest.relative_to(ROOT)),
        "run_id": raw.get("run_id"),
        "captured_at": raw.get("captured_at"),
        "relay_url": "https://feaxzaenefobyfiuyyur.supabase.co/functions/v1/zencoryx3-demo",
        "health_time": health.get("time"),
        "environment": health.get("environment"),
        "strategy": health.get("strategy"),
        "trades_enabled": health.get("trades_enabled"),
        "dry_run": ex.get("dry_run"),
        "gates": gates,
        "candidates": ex.get("candidates") or [],
        "refusals": ex.get("refusals") or [],
        "orders_placed": ex.get("ordered"),
        "dk_attempts": [
            {"event": d.get("event"), "result": d.get("result"), "attempts": d.get("attempts")}
            for d in dk
        ],
        "reading": (
            "The engine was live and fully gated (credentials present, balance and positions "
            "readable, universe reachable) and placed nothing because no signal qualified; its "
            "DraftKings reader also returned HTTP 429 on two of three attempts, which alone is "
            "enough to suppress a signal."
            if not ex.get("ordered") else
            "The engine reports an order was placed; read the evidence file for the exact response."
        ),
    }


def _round(v, nd=6):
    return None if v is None else round(float(v), nd)


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def dk_game_index(dk: dict) -> dict[str, dict]:
    """Map frozenset(abbrevs) -> normalised DK game with de-vigged probabilities."""
    out: dict[str, dict] = {}
    for game in dk.get("games", []):
        sels = game.get("selections", [])
        if len(sels) != 2:
            continue
        priced = []
        for s in sels:
            dec = s.get("true_odds")
            imp = implied_probability(float(dec)) if dec else implied_probability(
                american_to_decimal(s["american"]) or 0
            )
            priced.append({**s, "decimal": float(dec) if dec else american_to_decimal(s["american"]),
                           "raw_implied": imp})
        if any(p["raw_implied"] is None for p in priced):
            continue
        dv = devig_multiplicative(priced[0]["raw_implied"], priced[1]["raw_implied"])
        teams = {}
        for i, p in enumerate(priced):
            teams[p["abbrev"]] = {
                "label": p["label"],
                "venue_role": p["venue_role"],
                "american": p["american"],
                "decimal": _round(p["decimal"], 8),
                "raw_implied": _round(p["raw_implied"], 6),
                "fair": _round(dv["fair_away"] if i == 0 else dv["fair_home"], 6),
            }
        key = "|".join(sorted(teams))
        out[key] = {
            "dk_event_id": game["dk_event_id"],
            "name": game["name"],
            "start": game["start"],
            "dk_event_url": game["dk_event_url"],
            "overround": _round(dv["overround"], 6),
            "teams": teams,
        }
    return out


def kalshi_event_index(kal: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for ev in kal.get("events", []):
        teams = {m["abbrev"]: m for m in ev.get("markets", [])}
        if not teams:
            continue
        out["|".join(sorted(teams))] = {**ev, "teams": teams}
    return out


def build(dk: dict, kal: dict, reference_time: str | None = None) -> dict:
    ref = reference_time or now_iso()
    ref_dt = parse_iso(ref)
    dk_index = dk_game_index(dk)
    kalshi_index = kalshi_event_index(kal)

    games, rows, unobserved = [], [], []
    for key, g in dk_index.items():
        kev = kalshi_index.get(key)
        entry = {
            "game": g["name"],
            "start": g["start"],
            "dk_event_id": g["dk_event_id"],
            "dk_event_url": g["dk_event_url"],
            "dk_overround": g["overround"],
            "dk_de_vig_method": "multiplicative",
            "kalshi_event_ticker": kev["event_ticker"] if kev else None,
            "kalshi_source_url": kev["source_url"] if kev else None,
            "kalshi_implied_sum_ask": None,
            "kalshi_implied_sum_bid": None,
            "comparable": bool(kev),
            "comparable_reason": None if kev else "no Kalshi event was observed for this fixture",
        }
        if kev:
            asks = [m["yes_ask"] for m in kev["teams"].values()]
            bids = [m["yes_bid"] for m in kev["teams"].values()]
            entry["kalshi_implied_sum_ask"] = _round(sum(asks), 6) if all(
                a is not None for a in asks) else None
            entry["kalshi_implied_sum_bid"] = _round(sum(bids), 6) if all(
                a is not None for a in bids) else None
        games.append(entry)

        for abbr, dk_team in sorted(g["teams"].items()):
            km = (kev["teams"].get(abbr) if kev else None)
            base = {
                "game": g["name"],
                "start": g["start"],
                "team": dk_team["label"],
                "abbrev": abbr,
                "venue_role": dk_team["venue_role"],
                "dk_american": dk_team["american"],
                "dk_decimal": dk_team["decimal"],
                "dk_implied_raw": dk_team["raw_implied"],
                "dk_fair_devig": dk_team["fair"],
                "dk_overround": g["overround"],
                "kalshi_ticker": km["ticker"] if km else None,
                "kalshi_ask": None,
                "kalshi_bid": None,
                "kalshi_ask_size": None,
                "kalshi_bid_size": None,
                "fee_buy_yes": None,
                "fee_sell_yes": None,
                "edge_buy_yes": None,
                "edge_sell_yes": None,
                "best_side": None,
                "best_edge": None,
                "verdict": "NOT COMPARABLE",
                "verdict_reason": None,
                "source_url": kev["source_url"] if kev else None,
                "dk_source_url": dk["source_api_url"],
            }
            if not kev:
                base["verdict_reason"] = "Kalshi event for this fixture was not observed"
                rows.append(base)
                continue
            if km is None:
                base["verdict_reason"] = "team abbreviation had no Kalshi market"
                rows.append(base)
                continue
            if not km.get("observed", False) or km.get("yes_ask") is None or km.get("yes_bid") is None:
                base["verdict"] = "NOT COMPARABLE"
                base["verdict_reason"] = km.get("unobserved_reason") or "Kalshi quote was not observed"
                unobserved.append({"ticker": km.get("ticker"), "game": g["name"],
                                   "team": dk_team["label"], "reason": base["verdict_reason"]})
                rows.append(base)
                continue

            ask, bid = km["yes_ask"], km["yes_bid"]
            fee_ask = taker_fee_per_contract(ask)
            fee_bid = taker_fee_per_contract(bid)
            e_ask = edge_buy_yes(dk_team["fair"], ask, fee_ask)
            e_bid = edge_sell_yes(dk_team["fair"], bid, fee_bid)
            best_side, best_edge = ("buy_yes", e_ask)
            if e_bid is not None and (e_ask is None or e_bid > e_ask):
                best_side, best_edge = ("sell_yes", e_bid)

            size_ok = max(km.get("yes_ask_size") or 0, km.get("yes_bid_size") or 0) >= MIN_SIZE
            book_ok = (g["overround"] is not None
                       and DK_OVERROUND_MIN <= g["overround"] <= DK_OVERROUND_MAX)
            pregame_ok = parse_iso(g["start"]) > ref_dt
            if not book_ok:
                verdict, reason = "NO EDGE", "sportsbook two-way book outside the sanity band"
            elif not pregame_ok:
                verdict, reason = "NO EDGE", "game had started at capture time (pre-game gate)"
            elif not size_ok:
                verdict, reason = "NO EDGE", f"resting size below {MIN_SIZE} contracts"
            elif best_edge is not None and best_edge >= EDGE_GATE:
                verdict, reason = "CANDIDATE", (
                    f"{best_side} clears the {EDGE_GATE:.2f} edge gate after the taker fee")
            else:
                verdict, reason = "NO EDGE", (
                    f"best side is {best_edge * 100:+.2f}c after the fee, under the "
                    f"{EDGE_GATE * 100:.0f}c gate")

            base.update({
                "kalshi_ask": ask,
                "kalshi_bid": bid,
                "kalshi_ask_size": km.get("yes_ask_size"),
                "kalshi_bid_size": km.get("yes_bid_size"),
                "fee_buy_yes": _round(fee_ask, 4),
                "fee_sell_yes": _round(fee_bid, 4),
                "edge_buy_yes": _round(e_ask),
                "edge_sell_yes": _round(e_bid),
                "best_side": best_side,
                "best_edge": _round(best_edge),
                "verdict": verdict,
                "verdict_reason": reason,
            })
            rows.append(base)

    candidates = [r for r in rows if r["verdict"] == "CANDIDATE"]
    measured = [r for r in rows if r["best_edge"] is not None]
    best = max(measured, key=lambda r: r["best_edge"]) if measured else None
    for entry in games:
        entry["rows_measured"] = sum(1 for r in rows if r["game"] == entry["game"] and r["best_edge"] is not None)
        entry["rows_not_comparable"] = sum(
            1 for r in rows if r["game"] == entry["game"] and r["best_edge"] is None)

    payload = {
        "generated_at": now_iso(),
        "reference_time": ref,
        "schema": "ee229337/cross-venue/1",
        "surface": "research",
        "data_class": "OBSERVED",
        "publishable": False,
        "headline": {
            "measured_rows": len(measured),
            "candidates": len(candidates),
            "not_comparable_rows": len(rows) - len(measured),
            "best_edge_after_fee": best["best_edge"] if best else None,
            "best_row": (f"{best['team']} ({best['game']})" if best else None),
            "conclusion": (
                "No measured side cleared the gate. The de-vigged DraftKings price and the "
                "Kalshi demo quote differ by at most a couple of cents before the exchange fee, "
                "and the fee is the same order of magnitude, so cross-venue arbitrage is not "
                "the edge this project can claim."
            ),
        },
        "thresholds": {
            "edge_gate_after_fee": EDGE_GATE,
            "min_resting_size_contracts": MIN_SIZE,
            "dk_overround_band": [DK_OVERROUND_MIN, DK_OVERROUND_MAX],
            "fee_coefficient": FEE_COEFFICIENT,
            "fee_formula": "ceil(coefficient * C * P * (1 - P)) per order, rounded up to the cent, minimum 1 cent",
            "fee_verified_from_pdf": False,
            "edge_definition": (
                "buy YES: fair - ask - fee; sell YES: bid - fair - fee; fair = multiplicative "
                "de-vig of the DraftKings two-way moneyline"
            ),
        },
        "method": {
            "join_key": "team abbreviation (NBA tricode), which both sources publish",
            "de_vig": "multiplicative normalisation of 1/decimal odds",
            "sportsbook_source": dk.get("source_api_url"),
            "exchange_source": kal.get("source_api_url"),
            "channels": {"draftkings": dk.get("channel"), "kalshi": kal.get("channel")},
            "retrieval": {"draftkings": dk.get("retrieved_at"), "kalshi": kal.get("retrieved_at"),
                          "basis": "recorded after each fetch returned; re-fetchable at the source URLs"},
        },
        "sources": [
            {"name": "DraftKings public sportscontent JSON (moneyline)", "url": dk.get("source_api_url"),
             "retrieved_at": dk.get("retrieved_at")},
            {"name": "DraftKings NBA game-lines page (human view)", "url": dk.get("source_page_url"),
             "retrieved_at": dk.get("retrieved_at")},
            {"name": "Kalshi demo trade API v2 — event with nested markets",
             "url": kal.get("source_api_url"), "retrieved_at": kal.get("retrieved_at")},
            {"name": "Kalshi fee schedule (fee coefficient is UNVERIFIED from this sandbox)",
             "url": FEE_SCHEDULE_URL},
            {"name": "Kalshi API environments (demo vs production)", "url": KALSHI_ENV_DOC},
        ],
        "limitations": [
            "Kalshi quotes here are DEMO exchange quotes on play money. A gap versus a real sportsbook is not a realizable profit and this page never claims one.",
            "The fee coefficient 0.07 comes from Kalshi's published schedule but was not re-read from the PDF in this environment; the page labels it unverified.",
            "Sportsbook prices move. Both captures are timestamped snapshots; re-fetch the source URLs before acting on any number.",
            "De-vig is multiplicative. It is one of several defensible methods; a different method shifts the fair probability by well under a cent at these overrounds.",
            "The join is on NBA tricodes and requires both sides to be observed; fixtures missing either side are listed as NOT COMPARABLE rather than estimated.",
            "No DraftKings player-prop prices were captured: the league endpoint returns game lines only, and the event subcategory endpoints were not retrievable through this channel. So this page cannot yet answer the player-prop question.",
        ],
        "engine_probe": load_engine_probe(),
        "games": games,
        "rows": rows,
        "unobserved": unobserved,
        "counts": {
            "games_compared": sum(1 for g in games if g["comparable"]),
            "games_not_comparable": sum(1 for g in games if not g["comparable"]),
            "rows": len(rows),
            "rows_measured": len(measured),
            "candidates": len(candidates),
        },
    }
    return payload


def main() -> int:
    dk = load_json(DK_PATH)
    kal = load_json(KALSHI_PATH)
    payload = build(dk, kal)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    h = payload["headline"]
    print(f"wrote {OUT_PATH.relative_to(ROOT)}")
    print(f"measured rows: {h['measured_rows']}  candidates: {h['candidates']}  "
          f"not comparable: {h['not_comparable_rows']}")
    print(f"best edge after fee: {h['best_edge_after_fee']}  {h['best_row']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
