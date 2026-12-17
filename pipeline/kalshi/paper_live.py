"""Demo paper-trading loop on LIVE market data (simulated fills, real quotes).

Reads the live Kalshi demo snapshot (docs/data/live/markets.json or
artifacts/kalshi_state.json), detects >= $0.10 jumps, and places simulated
paper trades via the pipeline PaperAccount (quote-size-capped fills, fee model,
strategy tagging). Settles open trades when the market result is known.

This is NOT demo order placement. Demo orders require KALSHI_DEMO_TRADING=1
plus credentials and go through pipeline/kalshi/client.py create_order (v2).
Default is paper-only, which is what the scheduled job runs.

Strategy: kalshi_jump_reversion_v2 (frozen spec in data/strategies/).
  Jump up >= $0.10 -> buy NO at no_ask (fade the move)
  Jump down >= $0.10 -> buy YES at yes_ask
  1 contract per entry, simulated taker fill at displayed ask.

Output:
  artifacts/paper_live.json       (summary + trades)
  artifacts/paper_live_state.json (PaperAccount state)
  artifacts/ledger.jsonl          (appended seal + settlement entries)

Run: python -m pipeline.cli paper-live
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Optional

from ..core.ledger import Ledger
from ..core.provenance import VERIFIED, Cell, iso, utcnow
from .paper import PaperAccount

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ART_DIR = os.path.join(ROOT, "artifacts")
LIVE_PATH = os.path.join(ROOT, "docs", "data", "live", "markets.json")
STATE_PATH = os.path.join(ART_DIR, "kalshi_state.json")
TICKS_PATH = os.path.join(ART_DIR, "kalshi_ticks.jsonl")
PAPER_LIVE_PATH = os.path.join(ART_DIR, "paper_live.json")
PAPER_LIVE_STATE = os.path.join(ART_DIR, "paper_live_state.json")
LEDGER_PATH = os.path.join(ART_DIR, "ledger.jsonl")
STRATEGY_ID = "kalshi_jump_reversion_v2"
JUMP_THRESHOLD = 0.10
MAX_GAP_MIN = 35.0


def now_iso() -> str:
    return iso(utcnow()) or ""


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def load_live_rows() -> tuple[list[dict], dict]:
    """Return (tick_rows, meta). Prefers kalshi_state.json (full quote), falls back to live payload."""
    if os.path.exists(STATE_PATH):
        try:
            state = json.load(open(STATE_PATH, encoding="utf-8"))
            rows = list(state.values())
            return rows, {"source": "artifacts/kalshi_state.json", "count": len(rows)}
        except Exception:
            pass
    if os.path.exists(LIVE_PATH):
        try:
            live = json.load(open(LIVE_PATH, encoding="utf-8"))
            rows = []
            for m in live.get("markets", []):
                last = m.get("last", {})
                rows.append({
                    "ticker": m["market_ticker"],
                    "event_ticker": m["event_ticker"],
                    "topic": m.get("category", "").upper(),
                    "title": m.get("title"),
                    "last": last.get("yes_price"),
                    "yes_bid": last.get("yes_bid"),
                    "yes_ask": last.get("yes_ask"),
                    "yes_ask_size": (m.get("book") or {}).get("best_ask_size"),
                    "no_ask": None,  # not in live payload; paper-live needs state file for NO side
                    "no_ask_size": None,
                    "result": m.get("result"),
                    "ts": last.get("ts"),
                })
            return rows, {"source": "docs/data/live/markets.json", "count": len(rows)}
        except Exception:
            pass
    return [], {"source": "none", "count": 0}


def load_ticks() -> list[dict]:
    if not os.path.exists(TICKS_PATH):
        return []
    try:
        with open(TICKS_PATH, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]
    except Exception:
        return []


def detect_jump(prev: Optional[dict], cur: dict) -> Optional[dict]:
    if not prev or prev.get("last") is None or cur.get("last") is None:
        return None
    try:
        gap = (parse_iso(cur["ts"]) - parse_iso(prev["ts"])).total_seconds() / 60
    except Exception:
        return None
    if gap <= 0 or gap > MAX_GAP_MIN:
        return None
    d = cur["last"] - prev["last"]
    if abs(d) < JUMP_THRESHOLD:
        return None
    return {"delta": round(d, 4), "gap_min": round(gap, 2)}


def fade_entry(cur: dict, delta: float) -> Optional[dict]:
    """Jump up -> buy NO at no_ask. Jump down -> buy YES at yes_ask."""
    if delta > 0:
        side, price, size = "NO", cur.get("no_ask"), cur.get("no_ask_size")
    else:
        side, price, size = "YES", cur.get("yes_ask"), cur.get("yes_ask_size")
    if price is None or not (0 < price < 1) or not size or size < 1:
        return None
    return {"side": side, "price": price, "size_at_ask": int(size)}


def run() -> dict:
    ts = now_iso()
    cur_rows, meta = load_live_rows()
    ticks = load_ticks()
    # Build prev map from ticks: last tick per ticker before current ts
    prev_by_ticker: dict[str, dict] = {}
    for t in ticks:
        tk = t.get("ticker")
        if tk and t.get("ts") != ts:
            # Keep the latest tick strictly before now (ticks are appended in order)
            prev_by_ticker[tk] = t

    acct = PaperAccount.load(PAPER_LIVE_STATE)
    led = Ledger.load(LEDGER_PATH)
    # Seal the current live snapshot hash before trading (hash-before-tip rule)
    from ..core.canonical import sha256_obj
    seal_hash = sha256_obj({"ts": ts, "source": meta["source"], "count": meta["count"],
                            "tickers": sorted(r["ticker"] for r in cur_rows if r.get("ticker"))})
    led.append("paper_live_seal", STRATEGY_ID, {
        "seal_hash": seal_hash, "source": meta["source"],
        "markets": meta["count"], "data_class": "LIVE",
    }, ts=ts)

    new_entries = 0
    for row in cur_rows:
        ticker = row.get("ticker")
        if not ticker:
            continue
        prev = prev_by_ticker.get(ticker)
        # If prev is the same as cur (state file), skip — need a genuine prior tick
        if prev and prev.get("last") == row.get("last") and prev.get("ts") == row.get("ts"):
            continue
        j = detect_jump(prev, row)
        if not j:
            continue
        entry = fade_entry(row, j["delta"])
        if not entry:
            continue
        # Avoid duplicate entries for the same jump (same ticker + same ts already traded)
        already = any(t.ticker == ticker and t.ts == row.get("ts") for t in acct.trades)
        if already:
            continue
        res = acct.buy(
            ticker=ticker,
            event_ticker=row.get("event_ticker") or ticker,
            league="KALSHI-DEMO",
            market_type="binary",
            side=entry["side"],
            price=entry["price"],
            contracts=1,
            strategy_id=STRATEGY_ID,
            category=row.get("topic") or "UNKNOWN",
            quote_size=entry["size_at_ask"],
            model_prob=None,
            seal_hash=seal_hash,
            ts=row.get("ts") or ts,
        )
        if res.get("filled", 0) > 0:
            new_entries += 1
            led.append("paper_live_trade", ticker, {
                "side": entry["side"], "price": entry["price"],
                "jump_delta": j["delta"], "gap_min": j["gap_min"],
                "strategy_id": STRATEGY_ID, "data_class": "LIVE",
                "seal_hash": seal_hash,
            }, ts=row.get("ts") or ts)

    # Settlement: open trades whose market now has a result
    settled_now = 0
    result_by_ticker = {r["ticker"]: r.get("result") for r in cur_rows if r.get("result")}
    # Also check ticks for results (state file carries result)
    for t in ticks:
        if t.get("result"):
            result_by_ticker[t["ticker"]] = t["result"]
    for tr in acct.trades:
        if tr.state != "open":
            continue
        res = result_by_ticker.get(tr.ticker)
        if not res:
            continue
        # res is "yes"/"no" (lowercase from Kalshi) or "YES"/"NO"
        res_up = str(res).upper()
        if res_up not in ("YES", "NO"):
            continue
        # Settle via PaperAccount.settle_event (requires VERIFIED cells in Event path,
        # but PaperAccount settles directly on result — record evidence here)
        payoff = 1.0 if (tr.side == "YES") == (res_up == "YES") else 0.0
        tr.payout = payoff * tr.contracts
        tr.state = "won" if payoff == 1.0 else "lost"
        tr.settled_at = ts
        acct.realized += tr.pnl()
        acct.cash += tr.payout
        settled_now += 1
        led.append("paper_live_settlement", tr.ticker, {
            "resolution": res_up, "payout": tr.payout, "pnl": tr.pnl(),
            "data_class": "LIVE",
        }, ts=ts)

    acct.save(PAPER_LIVE_STATE)
    led.save(LEDGER_PATH)
    verify = led.verify()
    # Report
    marks = {r["ticker"]: r["last"] for r in cur_rows if r.get("last") is not None}
    rep = acct.report(marks)
    # By-topic P&L
    by_topic: dict[str, dict] = {}
    for t in acct.trades:
        b = by_topic.setdefault(t.category, {"trades": 0, "settled": 0, "pnl": 0.0})
        b["trades"] += 1
        if t.state in ("won", "lost"):
            b["settled"] += 1
            b["pnl"] = round(b["pnl"] + t.pnl(), 4)
    out = {
        "generated_at": ts,
        "strategy_id": STRATEGY_ID,
        "data_class": "LIVE",
        "source": meta,
        "markets_seen": len(cur_rows),
        "new_entries": new_entries,
        "settled_this_run": settled_now,
        "entries_total": len(acct.trades),
        "settled_total": sum(1 for t in acct.trades if t.state in ("won", "lost")),
        "open_total": sum(1 for t in acct.trades if t.state == "open"),
        "equity": rep["equity"],
        "roi": rep["roi"],
        "net_pnl_settled": round(acct.realized, 4),
        "by_topic": by_topic,
        "ledger": {"entries": verify["entries"], "ok": verify["ok"], "head": verify["head"]},
        "trades": [t.to_dict() for t in acct.trades],
        "disclaimer": ("Simulated fills at displayed ask on live demo quotes. "
                       "No market impact modeled. Not evidence of profitability. "
                       "Demo orders are OFF unless KALSHI_DEMO_TRADING=1."),
    }
    os.makedirs(ART_DIR, exist_ok=True)
    with open(PAPER_LIVE_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, sort_keys=True)
        f.write("\n")
    return out
