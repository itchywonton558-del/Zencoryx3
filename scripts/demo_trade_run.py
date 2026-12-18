#!/usr/bin/env python3
"""Demo trade runner — real orders on the Kalshi demo exchange, observed data only.

Design rules (fail closed):
  * Signals come ONLY from market snapshots fetched live from the demo exchange.
    No fixture, no synthetic slate, no simulated player rows (PR #29 boundary).
  * The strategy is the frozen pre-registration
    ``data/strategies/kalshi_jump_reversion_v2.json`` — a >=10c jump in the last
    traded price between two consecutive snapshots (<=35 min apart) is faded by
    buying the opposite side at the displayed ask, 1 contract, one open position
    per ticker, excluding multivariate combo markets.
  * Every pick is appended to the local tamper-evident hash chain
    (data/demo/ledger.jsonl) BEFORE the order is sent, and settlement is stamped
    after the exchange reports a result.
  * Without credentials the runner only observes/settles with the public API and
    never attempts an order. The private key is read from the environment, never
    printed, never written to disk by this script.

Order schema (verified 2026-12-17 against three independent GitHub references
generated from / maintained against Kalshi's official spec — see COORDINATION.md
D-log): POST /trade-api/v2/portfolio/events/orders with unified-book body
{ticker, side: bid|ask, price: YES-leg dollars (4dp string), count: 2dp string,
time_in_force: good_till_canceled, self_trade_prevention_type: taker_at_cross,
client_order_id}. buy YES -> bid at yes_ask; buy NO -> ask at (1 - no_ask).

Usage:
  python scripts/demo_trade_run.py --mode probe
  python scripts/demo_trade_run.py --mode cycle --poll-minutes 14 --interval-s 180
  python scripts/demo_trade_run.py --mode settle
  python scripts/demo_trade_run.py --mode cycle --dry-run     # signals only, no orders
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from pipeline.kalshi.client import KalshiClient  # noqa: E402
from pipeline.kalshi.fees import trade_fee_usd  # noqa: E402

DEMO_DIR = os.path.join(REPO_ROOT, "data", "demo")
STATE_PATH = os.path.join(DEMO_DIR, "state.json")
TICKS_PATH = os.path.join(DEMO_DIR, "ticks.jsonl")
# Hard cap on the tick history file: GitHub rejects blobs >100MB, and a run
# appends several snapshots, so keep well under the limit (drop oldest first).
TICK_MAX_BYTES = 25 * 1024 * 1024
# Telemetry from the most recent reconcile_account() call, surfaced in the
# run summary so silent fetch failures are visible in CI annotations.
RECONCILE_INFO: Dict[str, Any] = {}
TRADES_PATH = os.path.join(DEMO_DIR, "trades.jsonl")
LEDGER_PATH = os.path.join(DEMO_DIR, "ledger.jsonl")
PORTFOLIO_PATH = os.path.join(DEMO_DIR, "portfolio.json")
SUMMARY_PATH = os.path.join(DEMO_DIR, "summary.json")
PROBE_PATH = os.path.join(DEMO_DIR, "probe.json")
REPORT_PATH = os.path.join(REPO_ROOT, "reports", "demo", "README.md")
STRATEGY_PATH = os.path.join(REPO_ROOT, "data", "strategies",
                             "kalshi_jump_reversion_v2.json")

SOURCES = {
    "strategy": "data/strategies/kalshi_jump_reversion_v2.json",
    "fee_schedule": "https://kalshi.com/docs/kalshi-fee-schedule.pdf",
    "api_keys_docs": "https://docs.kalshi.com/getting_started/api_keys",
    "create_order_docs": "https://docs.kalshi.com/api-reference/order/create-order",
    "canvas": "https://pro.kalshi.com/canvas",
    "demo_base": "https://external-api.demo.kalshi.co/trade-api/v2",
}

RETRY_STATUS = (429, 500, 502, 503, 504)
BACKOFF_S = (2, 5, 10)
MAX_PAGES = 25
PAGE_PAUSE_S = 0.7
TICK_RETENTION_DAYS = 7


# --------------------------------------------------------------------------- io

def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(ts: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))


def load_json(path: str, default: Any = None) -> Any:
    if not os.path.exists(path):
        return default
    with open(path) as fh:
        return json.load(fh)


def load_jsonl(path: str) -> List[dict]:
    if not os.path.exists(path):
        return []
    with open(path) as fh:
        return [json.loads(line) for line in fh if line.strip()]


def append_jsonl(path: str, rows: List[dict]) -> None:
    if not rows:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True) + "\n")


def write_json(path: str, obj: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(obj, fh, indent=1, sort_keys=True)


def normalize_pem(raw: str) -> str:
    """Accept single-line / space-wrapped PEM (as pasted in chat) or a path."""
    raw = raw.strip()
    if raw.startswith("~"):
        raw = os.path.expanduser(raw)
    if os.path.isfile(raw):
        with open(raw) as fh:
            raw = fh.read()
    raw = raw.replace("\\n", "\n")
    if "BEGIN PRIVATE KEY" in raw:
        body = "".join(re.findall(r"[A-Za-z0-9+/=]+",
                                 raw.split("BEGIN PRIVATE KEY")[1]
                                 .split("END")[0]))
        return ("-----BEGIN PRIVATE KEY-----\n"
                + "\n".join(body[i:i + 64] for i in range(0, len(body), 64))
                + "\n-----END PRIVATE KEY-----\n")
    return raw


def client_for(base: str, require_key: bool,
               allow_mutations: bool = False) -> Tuple[Optional[KalshiClient], str]:
    """Build the client. Returns (client, note). client is None if key required
    but unavailable — callers must then refuse to trade.

    ``allow_mutations`` sets the transport-level constructor opt-in; the client
    ALSO requires ``KALSHI_ENABLE_DEMO_ORDERS=1`` in the environment (two-key
    safety switch added by the transport-hardening session). We only pass True
    for the explicit trading pass; read paths stay guarded.
    """
    kid = os.environ.get("KALSHI_KEY_ID") or os.environ.get("KALSHI_ACCESS_KEY_ID") or ""
    pem = os.environ.get("KALSHI_PRIVATE_KEY") or os.environ.get("KALSHI_PRIVATE_KEY_PATH") or ""
    if kid and pem:
        os.environ["KALSHI_KEY_ID"] = kid
        os.environ["KALSHI_PRIVATE_KEY"] = normalize_pem(pem)
    have_key = bool(kid and pem)
    if require_key and not have_key:
        return None, "no credentials in environment (KALSHI_KEY_ID / KALSHI_PRIVATE_KEY)"
    env = "demo-alt" if base == "demo-alt" else "demo"
    try:
        client = KalshiClient(env=env, allow_demo_mutations=allow_mutations)
        if have_key:
            client.signer  # noqa: B018 - materialize early, fail fast on bad key
        return client, "ok"
    except Exception as exc:  # noqa: BLE001 - report, do not crash the pass
        if require_key:
            return None, f"client init failed: {type(exc).__name__}: {exc}"
        # public data still works without a signer
        return KalshiClient(env=env, allow_demo_mutations=False), \
            f"public-only ({type(exc).__name__})"


def get_with_retry(client: KalshiClient, method: str, path: str,
                   **kw: Any) -> Tuple[bool, Any, str]:
    last = ""
    for attempt in range(len(BACKOFF_S) + 1):
        resp = client.request(method, path, **kw)
        if resp.ok:
            return True, resp.data, ""
        last = f"HTTP {resp.status} {resp.error_kind}: {resp.error[:200]}"
        if resp.status in RETRY_STATUS and attempt < len(BACKOFF_S):
            time.sleep(BACKOFF_S[attempt])
            continue
        break
    return False, None, last


# ------------------------------------------------------------------ market data

def is_combo(m: dict) -> bool:
    return bool(m.get("mve_collection_ticker")) or \
        str(m.get("event_ticker", "")).startswith("KXMVE")


def dollars_to_cents(v: Any) -> Optional[float]:
    if v in (None, ""):
        return None
    x = round(float(v) * 100, 4)
    return x if x > 0 else None


def topic_of(m: dict) -> str:
    et = m.get("event_ticker") or m.get("ticker") or "UNKNOWN"
    return et.split("-")[0]


def row_from_market(m: dict, ts: str) -> dict:
    """Observed row in cents — mirrors the official *_dollars market schema."""
    return {
        "ts": ts,
        "ticker": m.get("ticker"),
        "event_ticker": m.get("event_ticker"),
        "topic": topic_of(m),
        "title": m.get("title") or m.get("yes_sub_title"),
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


def fetch_open_markets(client: KalshiClient) -> Tuple[List[dict], bool]:
    out: List[dict] = []
    cursor: Optional[str] = None
    truncated = False
    for page in range(MAX_PAGES):
        params: Dict[str, Any] = {"status": "open", "limit": 1000}
        if cursor:
            params["cursor"] = cursor
        ok, data, err = get_with_retry(client, "GET", "/markets", params=params)
        if not ok:
            raise RuntimeError(f"markets page {page}: {err}")
        out.extend(data.get("markets", []))
        cursor = data.get("cursor")
        if not cursor:
            break
        if page == MAX_PAGES - 1:
            truncated = True
        time.sleep(PAGE_PAUSE_S)
    return out, truncated


def snapshot(client: KalshiClient) -> Tuple[Dict[str, dict], bool]:
    """Fetch all open markets; return {ticker: row} for rows with any quote."""
    ts = now_iso()
    markets, truncated = fetch_open_markets(client)
    rows: Dict[str, dict] = {}
    for m in markets:
        if is_combo(m):
            continue
        row = row_from_market(m, ts)
        if row["yes_bid"] is None and row["yes_ask"] is None and row["last"] is None:
            continue
        rows[row["ticker"]] = row
    if truncated:
        for row in rows.values():
            row["snapshot_truncated"] = True
    return rows, truncated


def persist_snapshot(rows: Dict[str, dict], prev_state: Dict[str, dict]) -> List[dict]:
    """Append last-price changes to ticks.jsonl (7-day retention) and rewrite state.

    Only rows whose LAST traded price changed are kept in the tick history —
    that is the series the jump rule is defined on. Bid/ask/size churn stays in
    state.json only, so the history file stays small enough for git.
    """
    changed = []
    for row in rows.values():
        prev = prev_state.get(row["ticker"])
        if prev is None:
            if row.get("last") is not None:
                changed.append(row)
        elif prev.get("last") != row.get("last"):
            changed.append(row)
    kept = [t for t in load_jsonl(TICKS_PATH)
            if parse_iso(t["ts"]) >= dt.datetime.now(dt.timezone.utc)
            - dt.timedelta(days=TICK_RETENTION_DAYS)]
    content = kept + changed
    # Enforce the byte cap by dropping the OLDEST rows first. Never append the
    # retained history back onto the file — that re-appends everything on every
    # snapshot and doubles the file (hit 792MB / GH001 in run 49986143830).
    size = sum(len(json.dumps(t, sort_keys=True)) + 1 for t in content)
    while content and size > TICK_MAX_BYTES:
        size -= len(json.dumps(content.pop(0), sort_keys=True)) + 1
    write_jsonl(TICKS_PATH, content)
    write_json(STATE_PATH, rows)
    return changed


# -------------------------------------------------------------------- strategy

def load_strategy() -> dict:
    strat = load_json(STRATEGY_PATH)
    if not strat:
        raise SystemExit(f"missing frozen strategy spec: {STRATEGY_PATH}")
    return strat


def detect_jump(prev: Optional[dict], cur: dict, threshold_c: float,
                max_gap_min: float) -> Optional[dict]:
    """Frozen rule: |delta last| >= threshold between consecutive snapshots."""
    if not prev or prev.get("last") is None or cur.get("last") is None:
        return None
    gap = (parse_iso(cur["ts"]) - parse_iso(prev["ts"])).total_seconds() / 60
    if gap <= 0 or gap > max_gap_min:
        return None
    delta = cur["last"] - prev["last"]
    if abs(delta) < threshold_c:
        return None
    return {"delta_c": round(delta, 4), "gap_min": round(gap, 2)}


def fade_entry(cur: dict, delta_c: float) -> Optional[dict]:
    """Jump up -> buy NO at no_ask; jump down -> buy YES at yes_ask."""
    side, price = ("no", cur.get("no_ask")) if delta_c > 0 else ("yes", cur.get("yes_ask"))
    size = cur.get("no_ask_size") if side == "no" else cur.get("yes_ask_size")
    if price is None or not (0 < price < 100) or not size or size < 1:
        return None
    if cur.get("status") not in (None, "open", "active"):
        return None
    return {"side": side, "price_cents": price, "size_at_ask": size}


# ---------------------------------------------------------------------- ledger

def ledger_core(entry_like: dict) -> dict:
    """The fields covered by the hash (body is the stored serialization of these)."""
    return {k: entry_like[k] for k in ("seq", "ts", "type", "payload", "prev")}


def ledger_append(kind: str, payload: dict) -> dict:
    """Append a hash-chained entry.

    ``body`` is the exact canonical serialization that was hashed, stored so a
    browser can re-verify with WebCrypto without re-serializing numbers (Python
    float repr and JSON.stringify disagree on integral floats). The chain is
    additionally anchored by the git commit that publishes it.
    """
    rows = load_jsonl(LEDGER_PATH)
    prev = rows[-1]["hash"] if rows else "0" * 64
    entry = {"seq": len(rows) + 1, "ts": now_iso(), "type": kind,
             "payload": payload, "prev": prev}
    body = json.dumps(entry, sort_keys=True, separators=(",", ":"))
    entry["body"] = body
    entry["hash"] = hashlib.sha256(body.encode()).hexdigest()
    append_jsonl(LEDGER_PATH, [entry])
    return entry


def ledger_verify() -> Tuple[bool, int, str]:
    """Verify the chain. Two entry formats coexist by design (append-only):

    * v1 (pre-body): hash was sha256 of the canonical core fields; recomputed
      here in Python (float repr is stable within Python).
    * v2: entry stores the exact ``body`` string that was hashed.

    Published entries are never rewritten; the report shows both counts.
    """
    rows = load_jsonl(LEDGER_PATH)
    prev = "0" * 64
    legacy = 0
    for row in rows:
        core = json.dumps(ledger_core(row), sort_keys=True,
                          separators=(",", ":"))
        body = row.get("body")
        if body is None:
            legacy += 1
            digest = hashlib.sha256(core.encode()).hexdigest()
            if digest != row.get("hash"):
                return False, len(rows), f"break at seq {row.get('seq')} (v1 hash)"
        else:
            if body != core:
                return False, len(rows), f"break at seq {row.get('seq')} (body)"
            if hashlib.sha256(body.encode()).hexdigest() != row.get("hash"):
                return False, len(rows), f"break at seq {row.get('seq')} (hash)"
        if row.get("prev") != prev:
            return False, len(rows), f"break at seq {row.get('seq')} (prev)"
        prev = row["hash"]
    return True, len(rows), prev


# --------------------------------------------------------------------- trading

def open_tickers() -> set:
    return {t["ticker"] for t in load_jsonl(TRADES_PATH)
            if not t.get("settled") and t.get("status") not in
            ("rejected", "no_fill", "error")}


def place_trade(client: KalshiClient, cur: dict, jump: dict, entry: dict,
                strategy: dict, dry_run: bool) -> dict:
    """Publish pick to the hash chain FIRST, then send the demo order."""
    fee = trade_fee_usd(1, entry["price_cents"] / 100.0)
    pick_payload = {
        "strategy_id": strategy["strategy_id"],
        "ticker": cur["ticker"],
        "topic": cur.get("topic"),
        "title": cur.get("title"),
        "prop_side": entry["side"],
        "jump": jump,
        "ask_price_cents": entry["price_cents"],
        "size_at_ask": entry["size_at_ask"],
        "count": 1,
        "fee_usd": fee,
        "data_class": "OBSERVED",
        "source": f"{SOURCES['demo_base']}/markets/{cur['ticker']}",
    }
    pick = ledger_append("pick", pick_payload)  # published BEFORE the order

    trade = {
        "ts": now_iso(),
        "strategy_id": strategy["strategy_id"],
        "ticker": cur["ticker"],
        "topic": cur.get("topic"),
        "title": cur.get("title"),
        "jump_delta_c": jump["delta_c"],
        "gap_min": jump["gap_min"],
        "side": entry["side"],
        "price_cents": entry["price_cents"],
        "count": 1,
        "fee_usd": fee,
        "size_at_ask": entry["size_at_ask"],
        "pick_hash": pick["hash"],
        "settled": False,
        "result": None,
        "pnl_usd": None,
        "status": "dry_run" if dry_run else "pending",
        "order": None,
        "data_class": "OBSERVED",
        "source": f"{SOURCES['demo_base']}/markets/{cur['ticker']}",
    }
    if dry_run:
        ledger_append("order_skipped", {"pick_hash": pick["hash"],
                                        "reason": "dry_run"})
        return trade

    try:
        resp = client.create_order(
            ticker=cur["ticker"], side=entry["side"], action="buy", count=1,
            yes_price=int(round(entry["price_cents"])) if entry["side"] == "yes" else None,
            no_price=int(round(entry["price_cents"])) if entry["side"] == "no" else None,
            client_order_id=f"zen-{pick['hash'][:16]}",
        )
    except Exception as exc:  # noqa: BLE001 - schema guard / transport
        trade["status"] = "error"
        trade["error"] = f"{type(exc).__name__}: {exc}"[:300]
        ledger_append("order_error", {"pick_hash": pick["hash"],
                                      "error": trade["error"]})
        return trade
    if not resp.ok:
        trade["status"] = "rejected"
        trade["error"] = f"HTTP {resp.status}: {resp.error[:300]}"
        ledger_append("order_error", {"pick_hash": pick["hash"],
                                      "status": resp.status,
                                      "error": resp.error[:300]})
        return trade

    ack = resp.data or {}
    fill = float(ack.get("fill_count") or 0)
    trade["order"] = {
        "order_id": ack.get("order_id"),
        "client_order_id": ack.get("client_order_id"),
        "fill_count": ack.get("fill_count"),
        "remaining_count": ack.get("remaining_count"),
        "ts_ms": ack.get("ts_ms"),
        "endpoint": f"{SOURCES['demo_base']}/portfolio/events/orders",
    }
    trade["status"] = "filled" if fill >= 1 else ("partial" if fill > 0 else "resting")
    ledger_append("order", {"pick_hash": pick["hash"],
                            "order_id": ack.get("order_id"),
                            "fill_count": ack.get("fill_count"),
                            "remaining_count": ack.get("remaining_count")})
    return trade


def settle_open(client: KalshiClient) -> Tuple[int, List[dict]]:
    """Stamp settlement from the exchange's own result (yes/no), net of fees."""
    trades = load_jsonl(TRADES_PATH)
    changed: List[dict] = []
    for tr in trades:
        if tr.get("settled") or tr.get("status") in ("rejected", "error", "dry_run"):
            continue
        if tr.get("status") == "resting" and not tr.get("order"):
            continue
        ok, data, _ = get_with_retry(client, "GET",
                                     f"/markets/{tr['ticker']}")
        if not ok:
            continue
        m = data.get("market", {}) if isinstance(data, dict) else {}
        result = m.get("result")
        if result not in ("yes", "no"):
            continue
        fill = float((tr.get("order") or {}).get("fill_count") or
                     (1 if tr.get("status") == "filled" else 0))
        if fill < 1:
            tr["settled"] = True
            tr["status"] = "no_fill"
            tr["result"] = result
            tr["pnl_usd"] = 0.0
            tr["settled_at"] = now_iso()
            ledger_append("no_fill", {"pick_hash": tr["pick_hash"],
                                      "result": result})
            changed.append(tr)
            continue
        won = (result == tr["side"])
        price = tr["price_cents"] / 100.0
        pnl = round((1.0 if won else 0.0) - price - tr["fee_usd"], 4)
        tr["settled"] = True
        tr["status"] = "settled"
        tr["result"] = result
        tr["won"] = int(won)
        tr["pnl_usd"] = pnl
        tr["settled_at"] = now_iso()
        tr["settlement_source"] = f"{SOURCES['demo_base']}/markets/{tr['ticker']}"
        ledger_append("settlement", {"pick_hash": tr["pick_hash"],
                                     "result": result, "won": int(won),
                                     "pnl_usd": pnl})
        changed.append(tr)
    if changed:
        write_jsonl(TRADES_PATH, trades)
    return len(changed), changed


def write_jsonl(path: str, rows: List[dict]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True) + "\n")


def reconcile_account(client: KalshiClient) -> int:
    """Adopt exchange-side orders/fills that are missing locally.

    The account is the source of truth for what was actually traded: if a run's
    outputs are lost (push conflict, crash), the next signed pass adopts every
    fill and resting order whose order_id is not already recorded, so no real
    demo trade can silently vanish from the report.
    """
    if getattr(client, "_signer", None) is None:
        RECONCILE_INFO.clear()
        RECONCILE_INFO["skipped"] = "no signer"
        return 0
    RECONCILE_INFO.clear()
    trades = load_jsonl(TRADES_PATH)
    known = {(t.get("order") or {}).get("order_id") for t in trades}
    known |= {t.get("order_id") for t in trades}
    known.discard(None)
    adopted = 0

    # 1) executed fills — signed=True: portfolio endpoints require the Ed25519
    # signature (unsigned fetches 401 with token_authentication_failure; the
    # signing rule is path-without-query, same as the node relay client).
    ok, data, err = get_with_retry(client, "GET", "/portfolio/fills",
                                   params={"limit": 200}, signed=True)
    fills = []
    if ok and isinstance(data, dict):
        fills = data.get("trades") or data.get("fills") or []
    RECONCILE_INFO["fills_fetch"] = {"ok": bool(ok), "fetched": len(fills),
                                     "error": err or None}
    for f in fills:
        oid = f.get("order_id")
        if not oid or oid in known:
            continue
        side = str(f.get("side") or "").lower()
        action = str(f.get("action") or "").lower()
        if action == "sell" or side not in ("yes", "no"):
            continue  # only adopt long positions this strategy could have opened
        price_d = f.get("yes_price_fixed") if side == "yes" else f.get("no_price_fixed")
        try:
            price_c = round(float(price_d) * 100, 4) if price_d else None
        except (TypeError, ValueError):
            price_c = None
        if price_c is None:
            continue
        count = int(round(float(f.get("count_fp") or 1)))
        rec = ledger_append("adoption", {
            "order_id": oid, "trade_id": f.get("trade_id"),
            "ticker": f.get("ticker"), "side": side, "price_cents": price_c,
            "count": count, "created_time": f.get("created_time"),
            "reason": "exchange fill not present locally; adopted from account",
            "source": f"{SOURCES['demo_base']}/portfolio/fills",
        })
        trades.append({
            "ts": f.get("created_time") or now_iso(),
            "strategy_id": load_strategy()["strategy_id"],
            "ticker": f.get("ticker"),
            "topic": topic_of({"event_ticker": f.get("ticker")}),
            "title": None,
            "jump_delta_c": None, "gap_min": None,
            "side": side, "price_cents": price_c, "count": count,
            "fee_usd": trade_fee_usd(count, price_c / 100.0),
            "size_at_ask": None,
            "pick_hash": rec["hash"],
            "adopted": True,
            "settled": False, "result": None, "pnl_usd": None,
            "status": "filled",
            "order": {"order_id": oid, "fill_count": f.get("count_fp") or str(count),
                      "client_order_id": f.get("client_order_id"),
                      "endpoint": f"{SOURCES['demo_base']}/portfolio/fills"},
            "data_class": "OBSERVED",
            "source": f"{SOURCES['demo_base']}/markets/{f.get('ticker')}",
        })
        known.add(oid)
        adopted += 1

    # 2) resting (unfilled) orders
    fills_adopted = adopted
    ok, data, err = get_with_retry(client, "GET", "/portfolio/orders",
                                   signed=True)
    orders = []
    if ok and isinstance(data, dict):
        orders = (data.get("orders") or data.get("market_orders")
                  or data.get("active_orders") or [])
    RECONCILE_INFO["orders_fetch"] = {"ok": bool(ok), "fetched": len(orders),
                                      "error": err or None}
    for o in orders:
        oid = o.get("order_id")
        if not oid or oid in known or str(o.get("status", "")).lower() in (
                "filled", "canceled", "cancelled"):
            continue
        side = str(o.get("side") or "").lower()
        if side not in ("yes", "no", "bid", "ask"):
            continue
        # unified book: bid = long yes, ask = long no
        if side == "bid":
            side = "yes"
        elif side == "ask":
            side = "no"
        rec = ledger_append("adoption", {
            "order_id": oid, "ticker": o.get("ticker"), "side": side,
            "status": o.get("status"),
            "reason": "exchange resting order not present locally; adopted",
            "source": f"{SOURCES['demo_base']}/portfolio/orders",
        })
        trades.append({
            "ts": o.get("created_time") or now_iso(),
            "strategy_id": load_strategy()["strategy_id"],
            "ticker": o.get("ticker"),
            "topic": topic_of({"event_ticker": o.get("ticker")}),
            "title": None,
            "jump_delta_c": None, "gap_min": None,
            "side": side, "price_cents": None, "count": int(float(o.get("count") or 1)),
            "fee_usd": None, "size_at_ask": None,
            "pick_hash": rec["hash"], "adopted": True,
            "settled": False, "result": None, "pnl_usd": None,
            "status": "resting",
            "order": {"order_id": oid, "fill_count": "0",
                      "endpoint": f"{SOURCES['demo_base']}/portfolio/orders"},
            "data_class": "OBSERVED",
            "source": f"{SOURCES['demo_base']}/markets/{o.get('ticker')}",
        })
        known.add(oid)
        adopted += 1

    if adopted:
        write_jsonl(TRADES_PATH, trades)
    RECONCILE_INFO["fills_adopted"] = fills_adopted
    RECONCILE_INFO["orders_adopted"] = adopted - fills_adopted
    RECONCILE_INFO["total_adopted"] = adopted
    return adopted


def portfolio_snapshot(client: KalshiClient) -> Optional[dict]:
    # signed=True — portfolio endpoints require the Ed25519 signature; the
    # unsigned form 401s (token_authentication_failure, observed 17:09Z run).
    ok_b, bal, err_b = get_with_retry(client, "GET", "/portfolio/balance",
                                      signed=True)
    if not ok_b:
        return {"ts": now_iso(), "error": err_b}
    ok_p, pos, err_p = get_with_retry(client, "GET", "/portfolio/positions",
                                      params={"limit": 500}, signed=True)
    snap = {
        "ts": now_iso(),
        "balance_cents": (bal or {}).get("balance"),
        "balance_dollars": (bal or {}).get("balance_dollars"),
        "portfolio_value_cents": (bal or {}).get("portfolio_value"),
        "updated_ts": (bal or {}).get("updated_ts"),
        "positions": (pos or {}).get("market_positions", []) if ok_p else None,
        "positions_error": None if ok_p else err_p,
        "source": f"{SOURCES['demo_base']}/portfolio/balance",
    }
    write_json(PORTFOLIO_PATH, snap)
    return snap


# --------------------------------------------------------------------- report

def summarize(strategy: dict, probe: Optional[dict],
              portfolio: Optional[dict]) -> dict:
    trades = load_jsonl(TRADES_PATH)
    settled = [t for t in trades if t.get("settled") and t.get("status") == "settled"]
    open_tr = [t for t in trades if not t.get("settled") and
               t.get("status") in ("filled", "partial")]
    rejected = [t for t in trades if t.get("status") in ("rejected", "error")]
    net = round(sum(t.get("pnl_usd") or 0 for t in settled), 4)
    fees = round(sum(t.get("fee_usd") or 0 for t in trades
                     if t.get("status") in ("filled", "partial", "settled")), 4)
    by_topic: Dict[str, Dict[str, Any]] = {}
    for t in settled:
        b = by_topic.setdefault(t.get("topic") or "?",
                                {"n": 0, "won": 0, "pnl_usd": 0.0})
        b["n"] += 1
        b["won"] += t.get("won") or 0
        b["pnl_usd"] = round(b["pnl_usd"] + (t.get("pnl_usd") or 0), 4)
    ok_chain, n_entries, head = ledger_verify()
    gate = strategy.get("gates", {}).get("min_settled_bets", 200)
    summary = {
        "generated_at": now_iso(),
        "strategy_id": strategy["strategy_id"],
        "data_class": "OBSERVED",
        "trades_total": len(trades),
        "filled_or_open": len(open_tr) + len(settled),
        "rejected": len(rejected),
        "settled_total": len(settled),
        "open_total": len(open_tr),
        "won": sum(t.get("won") or 0 for t in settled),
        "net_pnl_usd_settled": net,
        "fees_usd": fees,
        "by_topic": by_topic,
        "gate_min_settled": gate,
        "gate_status": ("pass" if len(settled) >= gate else
                        f"insufficient sample ({len(settled)}/{gate})"),
        "ledger": {"entries": n_entries, "head": head, "verifies": ok_chain},
        "probe": probe,
        "portfolio": portfolio,
        "disclaimer": ("Real orders on the KALSHI DEMO exchange with observed "
                       "market data; demo funds only. Small sample — not "
                       "evidence of profitability."),
        "sources": SOURCES,
    }
    write_json(SUMMARY_PATH, summary)
    return summary


def write_report(summary: dict) -> None:
    trades = load_jsonl(TRADES_PATH)
    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    L: List[str] = []
    L.append("# Demo trading report — Kalshi demo exchange\n")
    L.append(f"Generated: {summary['generated_at']} · strategy "
             f"`{summary['strategy_id']}` "
             f"([frozen spec]({SOURCES['strategy']})) · data class: "
             f"**{summary['data_class']}** (live exchange snapshots only)\n")
    probe = summary.get("probe") or {}
    L.append("## Account & connectivity\n")
    L.append("| Item | Value | Source |")
    L.append("|---|---|---|")
    L.append(f"| Demo API reachable | {probe.get('reachable')} "
             f"(HTTP {probe.get('http_status')}) | "
             f"[exchange status]({SOURCES['demo_base']}/exchange/status) |")
    L.append(f"| Auth (signed balance) | {probe.get('auth_ok')} | "
             f"[API keys docs]({SOURCES['api_keys_docs']}) |")
    bal = (summary.get("portfolio") or {})
    L.append(f"| Balance | {bal.get('balance_dollars') or '—'} "
             f"({bal.get('balance_cents') if bal.get('balance_cents') is not None else '—'}¢) | "
             f"[GET /portfolio/balance]({SOURCES['demo_base']}/portfolio/balance) |")
    L.append(f"| Portfolio value | {bal.get('portfolio_value_cents') or '—'}¢ | "
             f"same |")
    L.append("")
    L.append("## Trades\n")
    if not trades:
        L.append("_No orders placed yet. Signals require a >=10¢ last-price "
                 "jump between consecutive observed snapshots "
                 "([strategy spec](" + SOURCES["strategy"] + "))._\n")
    else:
        L.append("| # | Placed (UTC) | Topic | Ticker | Jump | Side | Price | "
                 "Order id | Status | Result | PnL $ | Source |")
        L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for i, t in enumerate(trades, 1):
            src = t.get("settlement_source") or t.get("source") or ""
            order = (t.get("order") or {}).get("order_id") or "—"
            pnl = t.get("pnl_usd")
            L.append(
                f"| {i} | {t['ts']} | {t.get('topic') or '—'} | `{t['ticker']}` | "
                f"{t.get('jump_delta_c')}¢/{t.get('gap_min')}min | "
                f"{t.get('side')} | {t.get('price_cents')}¢ | {order} | "
                f"{t.get('status')} | {t.get('result') or '—'} | "
                f"{pnl if pnl is not None else '—'} | "
                f"[market]({src}) |")
        L.append("")
        L.append(f"Settled: {summary['settled_total']} · won: {summary['won']} · "
                 f"net PnL: **${summary['net_pnl_usd_settled']}** · "
                 f"fees: ${summary['fees_usd']} · open: {summary['open_total']} · "
                 f"rejected: {summary['rejected']}\n")
        if summary["by_topic"]:
            L.append("### By topic\n")
            L.append("| Topic | Settled | Won | PnL $ |")
            L.append("|---|---|---|---|")
            for topic, b in sorted(summary["by_topic"].items()):
                L.append(f"| {topic} | {b['n']} | {b['won']} | {b['pnl_usd']} |")
            L.append("")
    led = summary.get("ledger") or {}
    L.append("## Tamper-evident ledger\n")
    L.append(f"- entries: {led.get('entries')} · head `{led.get('head')}` · "
             f"recomputed locally: **{'VERIFIED' if led.get('verifies') else 'BREAK'}**")
    L.append(f"- pick published before order, settlement stamped after result "
             f"(chain: `{os.path.relpath(LEDGER_PATH, REPO_ROOT)}`)\n")
    L.append("## Validation gate\n")
    L.append(f"- `{summary['gate_status']}` "
             f"(min {summary['gate_min_settled']} settled bets — sample-size "
             f"gate only; statistical significance is NOT established at small n)")
    L.append("- This report does not claim profitability; see "
             "[Flagged for review](../../flagged.html) for open items.\n")
    L.append("## Sources\n")
    for name, url in SOURCES.items():
        L.append(f"- {name}: {url}")
    L.append("")
    with open(REPORT_PATH, "w") as fh:
        fh.write("\n".join(L))


# ----------------------------------------------------------------------- main

def do_probe(client: Optional[KalshiClient], note: str) -> dict:
    probe = {"ts": now_iso(), "base": None, "reachable": False,
             "http_status": None, "auth_ok": False, "note": note}
    if client is None:
        write_json(PROBE_PATH, probe)
        return probe
    probe["base"] = client.base_url
    try:
        r = client.exchange_status()
        probe["reachable"] = r.ok
        probe["http_status"] = r.status
        probe["error"] = (r.error or "")[:300] or None
    except Exception as exc:  # noqa: BLE001 - record, never crash the pass
        probe["reachable"] = False
        probe["error"] = f"{type(exc).__name__}: {exc}"[:300]
    if getattr(client, "_signer", None) is not None:
        try:
            bal = client.balance()
            probe["auth_ok"] = bool(bal.ok)
            probe["auth_status"] = bal.status
            probe["auth_error"] = (bal.error or "")[:300] or None
            if bal.ok:
                probe["balance_cents"] = (bal.data or {}).get("balance")
        except Exception as exc:  # noqa: BLE001
            probe["auth_ok"] = False
            probe["auth_error"] = f"{type(exc).__name__}: {exc}"[:300]
    write_json(PROBE_PATH, probe)
    return probe


def do_cycle(client: Optional[KalshiClient], strategy: dict, *,
             poll_minutes: float, interval_s: float, dry_run: bool,
             max_orders: int) -> dict:
    prev_state = load_json(STATE_PATH) or {}
    # bootstrap from the scheduled job's observed snapshot if ours is missing
    if not prev_state:
        site_state = load_json(os.path.join(REPO_ROOT, "data", "site",
                                            "kalshi", "state.json")) or {}
        if site_state:
            prev_state = site_state
    deadline = time.time() + poll_minutes * 60
    placed = 0
    observations = 0
    signals = 0
    errors: List[str] = []
    traded = open_tickers()

    while True:
        try:
            rows, _ = snapshot(client)
        except Exception as exc:  # noqa: BLE001 - keep the pass alive
            errors.append(f"snapshot: {type(exc).__name__}: {exc}"[:300])
            rows = {}
        if rows:
            observations += 1
            changed = persist_snapshot(rows, prev_state)
            thr = strategy.get("thresholds", {})
            for row in rows.values():
                if placed >= max_orders:
                    break
                if row["ticker"] in traded:
                    continue
                jump = detect_jump(prev_state.get(row["ticker"]), row,
                                   float(thr.get("jump_cents", 10)),
                                   float(thr.get("max_gap_min", 35)))
                if not jump:
                    continue
                entry = fade_entry(row, jump["delta_c"])
                if not entry:
                    continue
                signals += 1
                if client is None or dry_run:
                    t = place_trade(client, row, jump, entry, strategy,
                                    dry_run=True)
                    append_jsonl(TRADES_PATH, [t])
                    continue
                t = place_trade(client, row, jump, entry, strategy,
                                dry_run=False)
                append_jsonl(TRADES_PATH, [t])
                if t["status"] in ("filled", "partial", "resting"):
                    placed += 1
                    traded.add(row["ticker"])
            prev_state = rows
        if time.time() >= deadline:
            break
        time.sleep(max(5.0, interval_s))

    settled_n, _ = settle_open(client) if client else (0, [])
    adopted = reconcile_account(client) if client is not None else 0
    if adopted:
        settled_n += settle_open(client)[0]
    portfolio = (portfolio_snapshot(client)
                 if client is not None and client._signer is not None else None)
    probe = load_json(PROBE_PATH) or {}
    summary = summarize(strategy, probe, portfolio)
    summary["run"] = {"observations": observations, "signals": signals,
                      "orders_placed": placed, "settled_this_run": settled_n,
                      "adopted_from_account": adopted,
                      "reconcile": dict(RECONCILE_INFO),
                      "dry_run": dry_run, "errors": errors}
    write_json(SUMMARY_PATH, summary)
    write_report(summary)
    return summary


def do_settle(client: KalshiClient, strategy: dict) -> dict:
    adopted = reconcile_account(client)
    settled_n, _ = settle_open(client)
    portfolio = portfolio_snapshot(client) if client._signer else None
    probe = load_json(PROBE_PATH) or {}
    summary = summarize(strategy, probe, portfolio)
    summary["run"] = {"settled_this_run": settled_n,
                      "adopted_from_account": adopted,
                      "reconcile": dict(RECONCILE_INFO)}
    write_json(SUMMARY_PATH, summary)
    write_report(summary)
    return summary


def do_report(strategy: dict) -> dict:
    summary = summarize(strategy, load_json(PROBE_PATH),
                        load_json(PORTFOLIO_PATH))
    write_report(summary)
    return summary


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Kalshi demo trade runner "
                                             "(observed data only)")
    ap.add_argument("--mode", choices=["probe", "observe", "cycle", "settle",
                                       "report"], default="cycle")
    ap.add_argument("--base", choices=["demo", "demo-alt"], default="demo-alt",
                    help="demo-alt = external-api.demo.kalshi.co (default)")
    ap.add_argument("--poll-minutes", type=float, default=14.0)
    ap.add_argument("--interval-s", type=float, default=180.0)
    ap.add_argument("--max-orders", type=int, default=5,
                    help="run-level risk guard (not part of the strategy)")
    ap.add_argument("--dry-run", action="store_true",
                    help="detect signals and log picks, place no orders")
    args = ap.parse_args(argv)

    os.makedirs(DEMO_DIR, exist_ok=True)
    strategy = load_strategy()
    need_key = args.mode in ("cycle",) and not args.dry_run
    client, note = client_for(args.base, require_key=need_key,
                              allow_mutations=need_key)

    if args.mode == "probe":
        probe = do_probe(client, note)
        print(json.dumps(probe, indent=1, sort_keys=True))
        return 0 if probe.get("reachable") else 1

    if args.mode == "observe":
        rows, trunc = snapshot(client)
        changed = persist_snapshot(rows, load_json(STATE_PATH) or {})
        print(json.dumps({"observed_at": now_iso(), "rows": len(rows),
                          "changed": len(changed), "truncated": trunc},
                         indent=1))
        return 0

    if args.mode == "cycle":
        if need_key and client is None:
            # fail closed: never trade without a working signed client
            print(json.dumps({"error": "trade mode refused", "detail": note},
                             indent=1))
            return 3
        if client is not None and client._signer is None and not args.dry_run:
            print(json.dumps({"error": "no signer available", "detail": note},
                             indent=1))
            return 3
        do_probe(client, note)
        summary = do_cycle(client, strategy, poll_minutes=args.poll_minutes,
                           interval_s=args.interval_s, dry_run=args.dry_run,
                           max_orders=args.max_orders)
        print(json.dumps({"run": summary.get("run"),
                          "settled_total": summary.get("settled_total"),
                          "net_pnl_usd_settled": summary.get("net_pnl_usd_settled"),
                          "ledger": summary.get("ledger")}, indent=1,
                         sort_keys=True))
        return 0

    if args.mode == "settle":
        if client is None:
            client, note = client_for(args.base, require_key=False)
        do_probe(client, note)
        summary = do_settle(client, strategy)
        print(json.dumps({"settled_this_run": summary["run"].get("settled_this_run"),
                          "settled_total": summary.get("settled_total"),
                          "net_pnl_usd_settled": summary.get("net_pnl_usd_settled"),
                          "ledger": summary.get("ledger")}, indent=1,
                         sort_keys=True))
        return 0

    summary = do_report(strategy)
    print(json.dumps({"trades_total": summary.get("trades_total"),
                      "settled_total": summary.get("settled_total"),
                      "ledger": summary.get("ledger")}, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
