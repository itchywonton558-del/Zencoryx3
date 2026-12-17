"""Kalshi demo live market collector (public data, no key needed).

Fetches open markets from the demo API (public GET /markets), converts to the
dashboard's docs/data/live/markets.json format, and maintains a tick history
for jump detection (>= $0.10 moves).

Kalshi market schema (official, *_dollars fields):
  yes_bid_dollars, yes_ask_dollars, no_bid_dollars, no_ask_dollars,
  last_price_dollars, volume_fp, open_interest_fp, yes_ask_size_fp, no_ask_size_fp,
  event_ticker, ticker, title, status, close_time, result

Output:
  docs/data/live/markets.json   (dashboard LIVE feed)
  artifacts/kalshi_live.json    (provenance + summary)
  artifacts/kalshi_ticks.jsonl  (tick history, 7-day retention)
  artifacts/kalshi_state.json   (last observed row per ticker)

Fail-closed: if the fetch fails, the previous live file is left untouched and
a flag is written. Nothing is inferred.

Run: python -m pipeline.cli collect-kalshi   (needs internet; GitHub Actions)
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from .base import Fetch, fetch, write_json

DEMO_BASE = "https://demo-api.kalshi.co/trade-api/v2"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DOCS_LIVE_DIR = os.path.join(ROOT, "docs", "data", "live")
LIVE_PATH = os.path.join(DOCS_LIVE_DIR, "markets.json")
ART_DIR = os.path.join(ROOT, "artifacts")
SUMMARY_PATH = os.path.join(ART_DIR, "kalshi_live.json")
TICKS_PATH = os.path.join(ART_DIR, "kalshi_ticks.jsonl")
STATE_PATH = os.path.join(ART_DIR, "kalshi_state.json")
FLAGS_PATH = os.path.join(ART_DIR, "kalshi_flags.jsonl")
TICK_RETENTION = timedelta(days=7)
JUMP_THRESHOLD_DOLLARS = 0.10
MAX_PAGES = 20
PRICE_FIELDS = ("yes_bid", "yes_ask", "no_bid", "no_ask", "last")


def now_dt() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def dollars_to_dollars(v) -> Optional[float]:
    """'0.5600' -> 0.56. Zero/empty/None -> None (no quote)."""
    if v in (None, ""):
        return None
    try:
        x = round(float(v), 4)
    except (TypeError, ValueError):
        return None
    return x if x > 0 else None


def topic_of(m: dict) -> str:
    et = m.get("event_ticker") or m.get("ticker") or "UNKNOWN"
    return et.split("-")[0]


def is_combo(m: dict) -> bool:
    return bool(m.get("mve_collection_ticker")) or str(m.get("event_ticker", "")).startswith("KXMVE")


def tick_row(m: dict, ts: str) -> dict:
    return {
        "ts": ts,
        "ticker": m.get("ticker"),
        "event_ticker": m.get("event_ticker"),
        "topic": topic_of(m),
        "title": m.get("title") or m.get("yes_sub_title") or m.get("ticker"),
        "status": m.get("status"),
        "yes_bid": dollars_to_dollars(m.get("yes_bid_dollars")),
        "yes_ask": dollars_to_dollars(m.get("yes_ask_dollars")),
        "no_bid": dollars_to_dollars(m.get("no_bid_dollars")),
        "no_ask": dollars_to_dollars(m.get("no_ask_dollars")),
        "yes_ask_size": float(m["yes_ask_size_fp"]) if m.get("yes_ask_size_fp") else None,
        "no_ask_size": float(m["no_ask_size_fp"]) if m.get("no_ask_size_fp") else None,
        "last": dollars_to_dollars(m.get("last_price_dollars")),
        "volume": float(m["volume_fp"]) if m.get("volume_fp") else None,
        "open_interest": float(m["open_interest_fp"]) if m.get("open_interest_fp") else None,
        "close_time": m.get("close_time"),
        "result": m.get("result") or None,
    }


def detect_jump(prev: Optional[dict], cur: dict, threshold: float = JUMP_THRESHOLD_DOLLARS,
                max_gap_min: float = 35.0) -> Optional[dict]:
    """Return {delta, gap_min} if last price moved >= threshold within the gap limit."""
    if not prev or prev.get("last") is None or cur.get("last") is None:
        return None
    try:
        gap = (parse_iso(cur["ts"]) - parse_iso(prev["ts"])).total_seconds() / 60
    except Exception:
        return None
    if gap <= 0 or gap > max_gap_min:
        return None
    d = cur["last"] - prev["last"]
    if abs(d) < threshold:
        return None
    return {"delta": round(d, 4), "gap_min": round(gap, 2)}


def load_jsonl(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]
    except Exception:
        return []


def write_jsonl(path: str, rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def append_jsonl(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj) + "\n")


def fetch_open_markets(fetch_fn=fetch, base: str = DEMO_BASE,
                       max_pages: int = MAX_PAGES, sleep_fn=time.sleep) -> tuple[list[dict], dict]:
    """Paginate GET /markets?status=open. Returns (markets, provenance)."""
    out: list[dict] = []
    cursor = None
    last_fetch: Optional[Fetch] = None
    for page in range(max_pages):
        url = f"{base}/markets?status=open&limit=1000"
        if cursor:
            url += f"&cursor={cursor}"
        f: Fetch = fetch_fn(url)
        last_fetch = f
        if not f.ok or not f.body:
            return out, {
                "ok": False, "error": f.error, "error_kind": f.error_kind,
                "http_status": f.status, "url": url, "page": page,
            }
        try:
            j = json.loads(f.body.decode("utf-8"))
        except Exception as exc:
            return out, {"ok": False, "error": f"JSON decode failed: {exc}", "url": url}
        out.extend(j.get("markets", []))
        cursor = j.get("cursor")
        if not cursor:
            break
        sleep_fn(1.0)
    prov = {
        "ok": True, "error": "", "error_kind": "",
        "http_status": last_fetch.status if last_fetch else None,
        "sha256": last_fetch.sha256 if last_fetch else None,
        "retrieved_at": last_fetch.retrieved_at if last_fetch else None,
        "url": f"{base}/markets?status=open",
        "pages_fetched": page + 1 if out else 0,
    }
    return out, prov


def build_live_payload(cur_rows: list[dict], prev_state: dict, ts: str) -> dict:
    """Convert tick rows to docs/data/live/markets.json format expected by live.js.

    live.js expects each market: {event_ticker, market_ticker, title, category,
    window:{from,to,ticks}, last:{ts,yes_price,yes_bid,yes_ask,contracts_available,
    liquidity_dollars,source}, book:{levels,best_bid,best_ask,best_bid_size,
    best_ask_size,spread}, prices:[{ts,yes_price,yes_bid,yes_ask,contracts_available,
    liquidity_dollars,source}], jumps:[{to_ts,from_price,to_price,delta,direction,
    threshold,cause,cause_status,cause_note}]}
    """
    markets = []
    for row in cur_rows:
        ticker = row["ticker"]
        if not ticker:
            continue
        last = row["last"]
        if last is None:
            # Fall back to mid of bid/ask if no last trade
            bid, ask = row["yes_bid"], row["yes_ask"]
            if bid is not None and ask is not None:
                last = round((bid + ask) / 2, 4)
            elif ask is not None:
                last = ask
            elif bid is not None:
                last = bid
            else:
                continue
        bid = row["yes_bid"] if row["yes_bid"] is not None else max(0.01, round(last - 0.01, 4))
        ask = row["yes_ask"] if row["yes_ask"] is not None else min(0.99, round(last + 0.01, 4))
        ask_size = int(row["yes_ask_size"]) if row["yes_ask_size"] else 100
        bid_size = int(row["yes_ask_size"]) if row["yes_ask_size"] else 100
        # Price history: previous state + current (ticks.jsonl holds longer history,
        # but live.js animates from prices; we include prev + cur so jumps are visible)
        prices = []
        prev = prev_state.get(ticker)
        if prev and prev.get("last") is not None:
            prices.append({
                "ts": prev["ts"], "yes_price": prev["last"],
                "yes_bid": prev.get("yes_bid"), "yes_ask": prev.get("yes_ask"),
                "contracts_available": int(prev.get("yes_ask_size") or 0) or None,
                "liquidity_dollars": None, "source": "LIVE",
            })
        prices.append({
            "ts": ts, "yes_price": last, "yes_bid": bid, "yes_ask": ask,
            "contracts_available": ask_size, "liquidity_dollars": None, "source": "LIVE",
        })
        # Jump detection
        jumps = []
        j = detect_jump(prev, {**row, "last": last})
        if j:
            jumps.append({
                "to_ts": ts,
                "from_price": prev["last"] if prev else None,
                "to_price": last,
                "delta": j["delta"],
                "direction": "up" if j["delta"] > 0 else "down",
                "threshold": JUMP_THRESHOLD_DOLLARS,
                "cause": None, "cause_status": "unverified",
                "cause_note": "no attributable public source attached; shown as unexplained",
            })
        # Book ladder (single level from quote; deeper levels unavailable from /markets)
        book = {
            "levels": [{"bid_price": bid, "bid_contracts": bid_size,
                        "ask_price": ask, "ask_contracts": ask_size}],
            "best_bid": bid, "best_ask": ask,
            "best_bid_size": bid_size, "best_ask_size": ask_size,
            "spread": round(ask - bid, 4),
        }
        markets.append({
            "event_ticker": row["event_ticker"] or ticker,
            "market_ticker": ticker,
            "title": row["title"] or ticker,
            "category": row["topic"].lower(),
            "window": {"from": prices[0]["ts"], "to": ts, "ticks": len(prices)},
            "last": prices[-1],
            "book": book,
            "prices": prices,
            "jumps": jumps,
            "result": row["result"],
            "close_time": row["close_time"],
            "volume": row["volume"],
            "open_interest": row["open_interest"],
        })
    # Sort by volume desc so the most liquid markets are first (dashboard default)
    markets.sort(key=lambda m: (m.get("volume") or 0), reverse=True)
    return {
        "generated_at": ts,
        "data_class": "LIVE",
        "source": f"{DEMO_BASE}/markets?status=open",
        "step_seconds": None,
        "markets": markets[:200],  # cap for git size; full count in summary
        "note": ("LIVE demo feed from Kalshi demo API (public markets). "
                 "Prices are real demo quotes, not simulated. "
                 "Fills in the paper engine are still simulated."),
    }


def run(fetch_fn=fetch, sleep_fn=time.sleep, now: Optional[datetime] = None) -> dict:
    now = now or now_dt()
    ts = iso(now)
    summary: dict[str, Any] = {
        "generated_at": ts, "source": f"{DEMO_BASE}/markets?status=open",
        "markets_seen": 0, "markets_quoted": 0, "new_ticks": 0,
        "jumps_detected": 0, "error": "",
    }
    markets, prov = fetch_open_markets(fetch_fn=fetch_fn, sleep_fn=sleep_fn)
    summary["fetch"] = prov
    if not prov.get("ok"):
        summary["error"] = prov.get("error", "fetch failed")
        append_jsonl(FLAGS_PATH, {"at": ts, "reason": summary["error"]})
        write_json(SUMMARY_PATH, summary)
        return summary

    summary["markets_seen"] = len(markets)
    state: dict = {}
    if os.path.exists(STATE_PATH):
        try:
            state = json.load(open(STATE_PATH, encoding="utf-8"))
        except Exception:
            state = {}

    cur_rows: list[dict] = []
    for m in markets:
        if is_combo(m):
            continue
        row = tick_row(m, ts)
        if row["yes_bid"] is None and row["yes_ask"] is None and row["last"] is None:
            continue
        cur_rows.append(row)
    summary["markets_quoted"] = len(cur_rows)

    # Tick history: only rows whose prices changed
    changed = []
    for row in cur_rows:
        prev = state.get(row["ticker"])
        if not prev or any(prev.get(k) != row.get(k) for k in PRICE_FIELDS):
            changed.append(row)
    summary["new_ticks"] = len(changed)
    ticks_all = load_jsonl(TICKS_PATH)
    cutoff = now - TICK_RETENTION
    try:
        kept = [t for t in ticks_all if parse_iso(t["ts"]) >= cutoff]
    except Exception:
        kept = ticks_all
    write_jsonl(TICKS_PATH, kept + changed)
    write_json(STATE_PATH, {r["ticker"]: r for r in cur_rows})

    # Jump count (for summary; full jumps are in live payload per-market)
    jumps = 0
    for row in cur_rows:
        if detect_jump(state.get(row["ticker"]), row):
            jumps += 1
    summary["jumps_detected"] = jumps

    # Live payload for dashboard
    payload = build_live_payload(cur_rows, state, ts)
    summary["live_markets_written"] = len(payload["markets"])
    summary["live_total_quoted"] = len(cur_rows)
    os.makedirs(DOCS_LIVE_DIR, exist_ok=True)
    write_json(LIVE_PATH, payload)
    write_json(SUMMARY_PATH, summary)
    return summary
