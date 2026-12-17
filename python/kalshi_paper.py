"""Kalshi demo paper trader: tick history, jump detection, simulated fills, settlement.

Public data only for the simulation (no key needed). Strategy spec is frozen in
data/strategies/kalshi_jump_reversion_v2.json and read at runtime; any trade it
makes is recorded in data/paper_trades.jsonl with the strategy id.

Pipeline per run (every scheduled run):
  1. Snapshot all open demo markets (paginated, public GET /markets) -> data/site/kalshi/ticks.jsonl
     Prices are read from the *_dollars fields (official market schema) and stored in cents.
  2. Settle open paper trades whose market has a result ("yes"/"no") -> P&L net of fees.
  3. Detect jumps: |last - previous snapshot| >= 10c within the gap limit -> fade entry
     (buy the opposite side at the displayed ask; 1 contract; simulated taker fill).
  4. Write data/site/paper_summary.json (counts, P&L by topic, gate status).

Fee (taker, official Kalshi fee schedule, effective 2026-07-07):
  fee = round_up_to_centicent(0.07 * C * P * (1 - P)),  P in dollars
  Source: https://kalshi.com/docs/kalshi-fee-schedule.pdf

Demo order placement is OFF unless KALSHI_DEMO_TRADING=1 AND credentials exist.
The order request shape is UNVERIFIED (Kalshi create-order docs were not reachable);
see docs/LIMITATIONS.md L-12 / Flagged F-12.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(ROOT, "data")
TICKS_PATH = os.path.join(DATA, "site", "kalshi", "ticks.jsonl")  # under data/site so the site build publishes it
TRADES_PATH = os.path.join(DATA, "paper_trades.jsonl")
STATE_PATH = os.path.join(DATA, "site", "kalshi", "state.json")
PRICE_FIELDS = ("yes_bid", "yes_ask", "no_bid", "no_ask", "last", "yes_ask_size", "no_ask_size", "status", "result")
STRATEGY_PATH = os.path.join(DATA, "strategies", "kalshi_jump_reversion_v2.json")
SUMMARY_PATH = os.path.join(DATA, "site", "paper_summary.json")
DEMO_BASE = "https://demo-api.kalshi.co/trade-api/v2"
TICK_RETENTION = timedelta(days=7)


def now_dt() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


# ---------- pure helpers (unit-tested) ----------

def dollars_to_cents(v) -> Optional[float]:
    """'0.5600' -> 56.0. Zero/empty/None -> None (no quote)."""
    if v in (None, ""):
        return None
    x = round(float(v) * 100, 4)
    return x if x > 0 else None


def topic_of(m: dict) -> str:
    """Series prefix of the event ticker, e.g. KXNCAAMBGAME-26DEC18... -> KXNCAAMBGAME."""
    et = m.get("event_ticker") or m.get("ticker") or "UNKNOWN"
    return et.split("-")[0]


def taker_fee_cents(price_cents: float, contracts: int = 1) -> float:
    """Official taker fee in cents, rounded UP to the centicent (direct member)."""
    p = price_cents / 100.0
    fee_dollars = 0.07 * contracts * p * (1 - p)
    return math.ceil(fee_dollars * 10000 - 1e-9) / 100.0  # cents with 4 decimals


def is_combo(m: dict) -> bool:
    return bool(m.get("mve_collection_ticker")) or str(m.get("event_ticker", "")).startswith("KXMVE")


def tick_row(m: dict, ts: str) -> dict:
    return {
        "ts": ts, "ticker": m.get("ticker"), "event_ticker": m.get("event_ticker"),
        "topic": topic_of(m), "title": m.get("title") or m.get("yes_sub_title"),
        "status": m.get("status"),
        "yes_bid": dollars_to_cents(m.get("yes_bid_dollars")),
        "yes_ask": dollars_to_cents(m.get("yes_ask_dollars")),
        "no_bid": dollars_to_cents(m.get("no_bid_dollars")),
        "no_ask": dollars_to_cents(m.get("no_ask_dollars")),
        "yes_ask_size": float(m["yes_ask_size_fp"]) if m.get("yes_ask_size_fp") else None,
        "no_ask_size": float(m["no_ask_size_fp"]) if m.get("no_ask_size_fp") else None,
        "last": dollars_to_cents(m.get("last_price_dollars")),
        "volume": float(m["volume_fp"]) if m.get("volume_fp") else None,
        "open_interest": float(m["open_interest_fp"]) if m.get("open_interest_fp") else None,
        "close_time": m.get("close_time"),
        "result": m.get("result") or None,
    }


def detect_jump(prev: Optional[dict], cur: dict, threshold_c: float = 10.0,
                max_gap_min: float = 35.0) -> Optional[dict]:
    """Return {delta_c, gap_min} if last price moved >= threshold within the gap limit."""
    if not prev or prev.get("last") is None or cur.get("last") is None:
        return None
    gap = (parse_iso(cur["ts"]) - parse_iso(prev["ts"])).total_seconds() / 60
    if gap <= 0 or gap > max_gap_min:
        return None
    d = cur["last"] - prev["last"]
    if abs(d) < threshold_c:
        return None
    return {"delta_c": round(d, 4), "gap_min": round(gap, 2)}


def fade_entry(cur: dict, delta_c: float) -> Optional[dict]:
    """Jump up -> buy NO at no_ask. Jump down -> buy YES at yes_ask. Needs a real ask."""
    side, price = ("no", cur.get("no_ask")) if delta_c > 0 else ("yes", cur.get("yes_ask"))
    size = cur.get("no_ask_size") if side == "no" else cur.get("yes_ask_size")
    if price is None or not (0 < price < 100) or not size or size < 1:
        return None
    return {"side": side, "price_cents": price, "size_at_ask": size}


def settle_pnl_cents(side: str, price_cents: float, fee_cents: float, result: str) -> float:
    """Hold to settlement: pays 100c if the side wins, else 0. Fee paid on entry."""
    payoff = 100.0 if result == side else 0.0
    return round(payoff - price_cents - fee_cents, 4)


# ---------- I/O ----------

def load_jsonl(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(l) for l in f if l.strip()]


def write_jsonl(path: str, rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def write_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f)


RETRY_STATUS = {429, 500, 502, 503, 504}
BACKOFF_S = (2, 5, 10, 20, 40, 60)   # honours rate limits; gives up after the last step


def get_with_retry(session, url: str, params: Optional[dict] = None, sleep=time.sleep):
    """GET with backoff on 429/5xx. Raises after the final attempt (job fails closed)."""
    last = None
    for attempt in range(len(BACKOFF_S) + 1):
        r = session.get(url, params=params, timeout=30)
        if r.status_code not in RETRY_STATUS:
            r.raise_for_status()
            return r
        last = f"{r.status_code} for {url}"
        if attempt < len(BACKOFF_S):
            sleep(BACKOFF_S[attempt])
    raise RuntimeError(f"gave up after retries: {last}")


def fetch_open_markets(session, base: str = DEMO_BASE, max_pages: int = 20, page_pause_s: float = 1.0,
                       sleep=time.sleep) -> list[dict]:
    out, cursor = [], None
    for page in range(max_pages):
        params = {"status": "open", "limit": 1000}
        if cursor:
            params["cursor"] = cursor
        j = get_with_retry(session, f"{base}/markets", params, sleep=sleep).json()
        out.extend(j.get("markets", []))
        cursor = j.get("cursor")
        if not cursor:
            break
        sleep(page_pause_s)  # pace pages to avoid 429
    return out


def fetch_market(session, ticker: str, base: str = DEMO_BASE) -> dict:
    r = session.get(f"{base}/markets/{ticker}", timeout=30)
    r.raise_for_status()
    return r.json().get("market", {})


def place_demo_order(entry: dict, ticker: str, client=None) -> Optional[dict]:
    """UNVERIFIED request shape (see F-12). Only runs if KALSHI_DEMO_TRADING=1."""
    if os.environ.get("KALSHI_DEMO_TRADING") != "1" or client is None:
        return None
    price_key = "yes_price" if entry["side"] == "yes" else "no_price"
    body = {"ticker": ticker, "client_order_id": str(uuid.uuid4()), "side": entry["side"],
            "action": "buy", "count": 1, "type": "limit", price_key: int(round(entry["price_cents"]))}
    return client.request("POST", "/portfolio/orders", body=body)


def run(session=None, client=None, now: Optional[datetime] = None, base: str = DEMO_BASE) -> dict:
    if session is None:
        import requests
        session = requests.Session()
    now = now or now_dt()
    ts = iso(now)
    strategy = json.load(open(STRATEGY_PATH))
    thr = strategy["thresholds"]

    # 1. snapshot. state.json holds the last observed row per ticker (for jump detection);
    #    ticks.jsonl only receives rows whose prices changed (keeps git size small).
    markets = fetch_open_markets(session, base)
    state = json.load(open(STATE_PATH)) if os.path.exists(STATE_PATH) else {}
    cur_rows = []
    for m in markets:
        if is_combo(m):
            continue  # universe excludes multivariate combos (KXMVE parlays), see v2 spec
        row = tick_row(m, ts)
        if row["yes_bid"] is None and row["yes_ask"] is None and row["last"] is None:
            continue  # no quote at all; skip
        cur_rows.append(row)
    changed = []
    for row in cur_rows:
        prev = state.get(row["ticker"])
        if not prev or any(prev.get(k) != row.get(k) for k in PRICE_FIELDS):
            changed.append(row)
    ticks_all = load_jsonl(TICKS_PATH)
    cutoff = now - TICK_RETENTION
    kept = [t for t in ticks_all if parse_iso(t["ts"]) >= cutoff]
    write_jsonl(TICKS_PATH, kept + changed)
    last_tick = dict(state)
    write_json(STATE_PATH, {r["ticker"]: r for r in cur_rows})

    # 2. settle open trades
    trades = load_jsonl(TRADES_PATH)
    settled_now = 0
    for tr in trades:
        if tr.get("settled"):
            continue
        try:
            m = fetch_market(session, tr["ticker"], base)
        except Exception:  # noqa: BLE001 - keep job alive; trade stays open
            continue
        res = m.get("result")
        if res in ("yes", "no"):
            pnl = settle_pnl_cents(tr["side"], tr["price_cents"], tr["fee_cents"], res)
            tr.update({"settled": True, "result": res, "pnl_cents": pnl,
                       "settled_at": ts, "settlement_source": f"{base}/markets/{tr['ticker']}"})
            settled_now += 1

    # 3. new entries from jumps (one open position per ticker, 1 contract)
    open_tickers = {t["ticker"] for t in trades if not t.get("settled")}
    new = 0
    for cur in cur_rows:
        if cur["ticker"] in open_tickers:
            continue
        jump = detect_jump(last_tick.get(cur["ticker"]), cur, thr["jump_cents"], thr["max_gap_min"])
        if not jump:
            continue
        entry = fade_entry(cur, jump["delta_c"])
        if not entry:
            continue
        fee = taker_fee_cents(entry["price_cents"], 1)
        trade = {"trade_id": f"{strategy['strategy_id']}-{cur['ticker']}-{ts}",
                 "strategy_id": strategy["strategy_id"], "ticker": cur["ticker"],
                 "topic": cur["topic"], "title": cur["title"], "entered_at": ts,
                 "jump_delta_c": jump["delta_c"], "gap_min": jump["gap_min"],
                 "side": entry["side"], "price_cents": entry["price_cents"],
                 "count": 1, "fee_cents": fee, "size_at_ask": entry["size_at_ask"],
                 "settled": False, "result": None, "pnl_cents": None,
                 "demo_order": None, "source": f"{base}/markets?status=open"}
        try:
            trade["demo_order"] = place_demo_order(entry, cur["ticker"], client)
        except Exception as e:  # noqa: BLE001
            trade["demo_order"] = {"error": str(e)[:300]}
        trades.append(trade)
        open_tickers.add(cur["ticker"])
        new += 1

    write_jsonl(TRADES_PATH, trades)

    # 4. summary (MTM open positions at current bid for reporting only)
    summary = summarize(trades, cur_rows, strategy, ts, markets_seen=len(cur_rows))
    summary["snapshot_truncated"] = bool(markets) and len(markets) >= 20000  # page cap reached
    summary["universe_raw_markets"] = len(markets)
    summary["new_entries"] = new
    summary["settled_this_run"] = settled_now
    os.makedirs(os.path.dirname(SUMMARY_PATH), exist_ok=True)
    with open(SUMMARY_PATH, "w") as f:
        json.dump(summary, f, indent=1)
    return summary


def summarize(trades: list, cur_rows: list, strategy: dict, ts: str, markets_seen: int) -> dict:
    cur = {r["ticker"]: r for r in cur_rows}
    by_topic: dict = {}
    for t in trades:
        b = by_topic.setdefault(t["topic"], {"entries": 0, "settled": 0, "wins": 0, "net_pnl_cents": 0.0, "open": 0})
        b["entries"] += 1
        if t.get("settled"):
            b["settled"] += 1
            b["net_pnl_cents"] = round(b["net_pnl_cents"] + t["pnl_cents"], 4)
            b["wins"] += 1 if t["pnl_cents"] > 0 else 0
        else:
            b["open"] += 1
    settled = [t for t in trades if t.get("settled")]
    open_mtm = 0.0
    for t in trades:
        if t.get("settled"):
            continue
        r = cur.get(t["ticker"])
        bid = None if not r else r.get("yes_bid" if t["side"] == "yes" else "no_bid")
        if bid is not None:
            open_mtm += bid - t["price_cents"]
    need = strategy["gates"]["min_settled_bets"]
    return {
        "generated_at": ts, "strategy_id": strategy["strategy_id"], "markets_seen": markets_seen,
        "entries_total": len(trades), "settled_total": len(settled), "open_total": len(trades) - len(settled),
        "net_pnl_cents_settled": round(sum(t["pnl_cents"] for t in settled), 4),
        "open_mtm_cents_vs_bid": round(open_mtm, 4),
        "by_topic": by_topic,
        "gates": {
            "min_settled_bets": need,
            "status": "insufficient sample" if len(settled) < need else
                      ("positive net P&L" if sum(t["pnl_cents"] for t in settled) > 0 else "negative net P&L"),
            "note": "Gate is a sample-size gate only. Statistical significance is NOT established at small n.",
        },
        "disclaimer": "Demo/paper results. Simulated fills at displayed ask; no market impact modeled. Not evidence of profitability.",
    }


if __name__ == "__main__":
    try:
        from kalshi_client import KalshiClient
        client = KalshiClient() if os.environ.get("KALSHI_KEY_ID") and os.environ.get("KALSHI_PRIVATE_KEY") else None
    except Exception as e:  # noqa: BLE001
        print(f"demo client unavailable: {e}", file=sys.stderr)
        client = None
    try:
        s = run(client=client)
        print(json.dumps({k: s[k] for k in ("markets_seen", "entries_total", "settled_total", "new_entries", "settled_this_run")}))
    except Exception as e:  # noqa: BLE001 - fail closed; record the flag, keep prior data
        flag = os.path.join(DATA, "kalshi", "errors.jsonl")
        os.makedirs(os.path.dirname(flag), exist_ok=True)
        with open(flag, "a") as f:
            f.write(json.dumps({"at": iso(now_dt()), "error": str(e)[:500]}) + "\n")
        print(f"kalshi run failed: {e}", file=sys.stderr)
