"""Kalshi demo live market collector (public data, no key needed).

Fetches open markets from the demo API (public GET /markets), converts them to
the dashboard's docs/data/live/markets.json format, and maintains a tick history
for jump detection (>= $0.10 moves).

Schema version 2 is deliberately fail-closed about observation quality:
  * official last trades and derived two-sided midpoints are different bases;
  * a midpoint is labelled and is never represented as a trade;
  * one-sided quotes without a last trade are retained in state/history but are
    not charted as a price;
  * missing/invalid prices and sizes remain null and are explicitly flagged;
  * zero depth is observed zero, not missing, and is never replaced by 100;
  * legacy pre-v2 state is never reused as verified chart/jump history;
  * incomplete pagination, malformed history, empty captures, and duplicate
    tickers fail before the previous live payload is replaced.

Official raw fields include yes/no bid/ask `_dollars`, last_price_dollars,
yes/no bid/ask `_size_fp`, volume_fp, and open_interest_fp. Per-market URLs are
official manual-review links; the list URL in ``capture_source`` is the endpoint
actually fetched for the snapshot.

Output:
  docs/data/live/markets.json   (dashboard LIVE feed)
  artifacts/kalshi_live.json    (provenance + summary)
  artifacts/kalshi_ticks.jsonl  (tick history, 7-day retention)
  artifacts/kalshi_state.json   (last observed row per ticker)

Run: python -m pipeline.cli collect-kalshi   (needs internet; GitHub Actions)
No credential or order endpoint is used.
"""

from __future__ import annotations

import json
import math
import os
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import quote, urlencode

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
SCHEMA_VERSION = 2
PRICE_FIELDS = ("yes_bid", "yes_ask", "no_bid", "no_ask", "last")
SIZE_FIELDS = ("yes_bid_size", "yes_ask_size", "no_bid_size", "no_ask_size")
COUNT_FIELDS = ("volume", "open_interest")
QUOTE_FIELDS = PRICE_FIELDS + SIZE_FIELDS
TICK_COMPARE_FIELDS = QUOTE_FIELDS
PRICE_RAW_FIELDS = {
    "yes_bid": "yes_bid_dollars",
    "yes_ask": "yes_ask_dollars",
    "no_bid": "no_bid_dollars",
    "no_ask": "no_ask_dollars",
    "last": "last_price_dollars",
}
SIZE_RAW_FIELDS = {
    "yes_bid_size": "yes_bid_size_fp",
    "yes_ask_size": "yes_ask_size_fp",
    "no_bid_size": "no_bid_size_fp",
    "no_ask_size": "no_ask_size_fp",
}
COUNT_RAW_FIELDS = {"volume": "volume_fp", "open_interest": "open_interest_fp"}
INFERENCE_POLICY = (
    "Official fields only; missing/invalid values are null and flagged. "
    "Zero depth is observed zero. A two-sided midpoint is derived and labelled; "
    "one-sided quotes are never converted into trades or chart prices."
)


def now_dt() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _finite_number(value: Any) -> Optional[float]:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def dollars_to_dollars(value: Any) -> Optional[float]:
    """Parse an official dollar price; API zero means no quote/trade.

    Invalid, non-finite, negative, and greater-than-one values also return None;
    :func:`tick_row` records the more precise field status for those cases.
    """
    number = _finite_number(value)
    if number is None or not 0 < number <= 1:
        return None
    return round(number, 4)


def contracts(value: Any) -> Optional[float]:
    """Parse a non-negative fixed-point count without conflating zero/null."""
    number = _finite_number(value)
    if number is None or number < 0:
        return None
    return number


def _parse_field(raw: Any, kind: str) -> tuple[Optional[float], str]:
    if raw is None or raw == "":
        return None, "missing"
    number = _finite_number(raw)
    if number is None:
        return None, "invalid"
    if kind == "price":
        if number == 0:
            return None, "no_quote"
        if not 0 < number <= 1:
            return None, "invalid"
        return round(number, 4), "observed"
    if number < 0:
        return None, "invalid"
    return number, "observed"


def topic_of(market: dict) -> str:
    event_ticker = market.get("event_ticker") or market.get("ticker") or "UNKNOWN"
    return event_ticker.split("-")[0]


def is_combo(market: dict) -> bool:
    return bool(market.get("mve_collection_ticker")) or str(
        market.get("event_ticker", "")).startswith("KXMVE")


def reference_price_basis(row: dict) -> Optional[str]:
    """Return last_trade, derived_mid, or None; never infer from one side."""
    if row.get("last") is not None:
        return "last_trade"
    if row.get("yes_bid") is not None and row.get("yes_ask") is not None:
        return "derived_mid"
    return None


def reference_price(row: dict) -> Optional[float]:
    basis = reference_price_basis(row)
    if basis == "last_trade":
        return row.get("last")
    if basis == "derived_mid":
        return round((row["yes_bid"] + row["yes_ask"]) / 2, 4)
    return None


def tick_row(market: dict, ts: str) -> dict:
    ticker = market.get("ticker")
    row = {
        "schema_version": SCHEMA_VERSION,
        "ts": ts,
        "ticker": ticker,
        "event_ticker": market.get("event_ticker"),
        "topic": topic_of(market),
        "title": market.get("title") or market.get("yes_sub_title") or ticker,
        "status": market.get("status"),
        "close_time": market.get("close_time"),
        "result": market.get("result") or None,
        "capture_source": f"{DEMO_BASE}/markets?status=open",
        "market_url": (f"{DEMO_BASE}/markets/{quote(str(ticker), safe='')}"
                       if ticker else None),
    }
    statuses: dict[str, str] = {}
    for field, raw_field in PRICE_RAW_FIELDS.items():
        row[field], statuses[field] = _parse_field(market.get(raw_field), "price")
    for field, raw_field in SIZE_RAW_FIELDS.items():
        row[field], statuses[field] = _parse_field(market.get(raw_field), "count")
    for field, raw_field in COUNT_RAW_FIELDS.items():
        row[field], statuses[field] = _parse_field(market.get(raw_field), "count")
    row["field_status"] = statuses
    row["no_quote_fields"] = sorted(k for k, v in statuses.items() if v == "no_quote")
    row["unverified_fields"] = sorted(
        k for k, v in statuses.items() if v in ("missing", "invalid"))
    row["missing_fields"] = sorted(k for k, v in statuses.items() if v != "observed")
    row["price_basis"] = reference_price_basis(row)
    row["reference_price"] = reference_price(row)
    return row


def detect_jump(prev: Optional[dict], cur: dict, threshold: float = JUMP_THRESHOLD_DOLLARS,
                max_gap_min: float = 35.0) -> Optional[dict]:
    """Return {delta, gap_min} for a last/reference price move within the gap limit."""
    if not prev or prev.get("last") is None or cur.get("last") is None:
        return None
    try:
        gap = (parse_iso(cur["ts"]) - parse_iso(prev["ts"])).total_seconds() / 60
        delta = cur["last"] - prev["last"]
    except (AttributeError, KeyError, TypeError, ValueError):
        return None
    if gap <= 0 or gap > max_gap_min or not math.isfinite(delta):
        return None
    if abs(delta) < threshold:
        return None
    return {"delta": round(delta, 4), "gap_min": round(gap, 2)}


def reference_jump(prev: Optional[dict], cur: dict) -> Optional[dict]:
    """Detect jumps only between v2 rows with the same labelled price basis."""
    if not prev or prev.get("schema_version") != SCHEMA_VERSION:
        return None
    if cur.get("schema_version") != SCHEMA_VERSION:
        return None
    prev_basis = reference_price_basis(prev)
    cur_basis = reference_price_basis(cur)
    if prev_basis is None or prev_basis != cur_basis:
        return None
    prev_ref = reference_price(prev)
    cur_ref = reference_price(cur)
    jump = detect_jump(
        {"ts": prev.get("ts"), "last": prev_ref},
        {"ts": cur.get("ts"), "last": cur_ref},
    )
    if jump:
        jump["price_basis"] = cur_basis
        jump["is_derived"] = cur_basis == "derived_mid"
    return jump


def load_jsonl(path: str) -> list[dict]:
    """Strictly load JSONL; malformed input must never silently erase history."""
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc.msg}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{line_number}: row is not an object")
            rows.append(row)
    return rows


def write_jsonl(path: str, rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, allow_nan=False) + "\n")


def append_jsonl(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(obj, allow_nan=False) + "\n")


def _request_provenance(fetch_result: Fetch, url: str, page: int) -> dict:
    return {
        "page": page,
        "url": url,
        "ok": fetch_result.ok,
        "http_status": fetch_result.status,
        "retrieved_at": fetch_result.retrieved_at,
        "sha256": fetch_result.sha256,
        "error": fetch_result.error,
        "error_kind": fetch_result.error_kind,
    }


def fetch_open_markets(fetch_fn=fetch, base: str = DEMO_BASE,
                       max_pages: int = MAX_PAGES, sleep_fn=time.sleep) -> tuple[list[dict], dict]:
    """Paginate GET /markets?status=open; any incomplete snapshot fails closed."""
    out: list[dict] = []
    requests: list[dict] = []
    cursor = None
    if max_pages < 1:
        return [], {"ok": False, "complete": False, "error": "max_pages must be >= 1",
                    "pages_fetched": 0, "requests": requests}
    for page in range(max_pages):
        params = {"status": "open", "limit": 1000}
        if cursor:
            params["cursor"] = cursor
        url = f"{base}/markets?{urlencode(params)}"
        result: Fetch = fetch_fn(url)
        requests.append(_request_provenance(result, url, page + 1))
        if not result.ok or not result.body:
            return out, {
                "ok": False, "complete": False, "error": result.error or "empty response",
                "error_kind": result.error_kind, "http_status": result.status,
                "url": url, "page": page + 1, "pages_fetched": len(requests),
                "requests": requests,
            }
        try:
            payload = json.loads(result.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return out, {"ok": False, "complete": False,
                         "error": f"JSON decode failed: {type(exc).__name__}",
                         "url": url, "page": page + 1, "pages_fetched": len(requests),
                         "requests": requests}
        if not isinstance(payload, dict) or not isinstance(payload.get("markets"), list):
            return out, {"ok": False, "complete": False,
                         "error": "response missing markets array", "url": url,
                         "page": page + 1, "pages_fetched": len(requests),
                         "requests": requests}
        out.extend(payload["markets"])
        cursor = payload.get("cursor")
        if not cursor:
            last = requests[-1]
            return out, {
                "ok": True, "complete": True, "error": "", "error_kind": "",
                "http_status": last["http_status"], "sha256": last["sha256"],
                "retrieved_at": last["retrieved_at"],
                "url": f"{base}/markets?status=open",
                "pages_fetched": len(requests), "requests": requests,
            }
        if page + 1 < max_pages:
            sleep_fn(1.0)
    return out, {
        "ok": False, "complete": False,
        "error": f"pagination limit ({max_pages}) reached with a continuation cursor",
        "error_kind": "incomplete_pagination", "pages_fetched": len(requests),
        "url": f"{base}/markets?status=open", "requests": requests,
    }


def point_from_row(row: dict) -> Optional[dict]:
    """Build a labelled chart point, or None when no defensible price exists."""
    if row.get("schema_version") != SCHEMA_VERSION:
        return None
    basis = reference_price_basis(row)
    price = reference_price(row)
    if basis is None or price is None:
        return None
    return {
        "schema_version": SCHEMA_VERSION,
        "ts": row.get("ts"),
        "yes_price": price,
        "last_trade": row.get("last"),
        "price_basis": basis,
        "is_derived": basis == "derived_mid",
        "derivation": "(yes_bid + yes_ask) / 2" if basis == "derived_mid" else None,
        "yes_bid": row.get("yes_bid"),
        "yes_ask": row.get("yes_ask"),
        "yes_bid_size": row.get("yes_bid_size"),
        "yes_ask_size": row.get("yes_ask_size"),
        "contracts_available": row.get("yes_ask_size"),
        "liquidity_dollars": None,
        "liquidity_status": "not_computed_from_top_of_book_snapshot",
        "source": row.get("capture_source"),
        "market_url": row.get("market_url"),
        "field_status": row.get("field_status") or {},
        "unverified_fields": row.get("unverified_fields") or [],
    }


def book_from_row(row: dict) -> dict:
    """Expose only complete price+size levels as executable book depth.

    Price-only official quotes remain available under ``quotes``. This prevents
    the current dashboard from turning an unknown size into zero or 100.
    """
    bid, ask = row.get("yes_bid"), row.get("yes_ask")
    bid_size, ask_size = row.get("yes_bid_size"), row.get("yes_ask_size")
    complete_bid = bid is not None and bid_size is not None
    complete_ask = ask is not None and ask_size is not None
    levels = []
    if complete_bid or complete_ask:
        levels.append({
            "bid_price": bid if complete_bid else None,
            "bid_contracts": bid_size if complete_bid else None,
            "ask_price": ask if complete_ask else None,
            "ask_contracts": ask_size if complete_ask else None,
        })
    return {
        "levels": levels,
        "best_bid": bid if complete_bid else None,
        "best_ask": ask if complete_ask else None,
        "best_bid_size": bid_size if complete_bid else None,
        "best_ask_size": ask_size if complete_ask else None,
        "spread": round(ask - bid, 4) if bid is not None and ask is not None else None,
        "spread_basis": ("derived_from_official_quotes"
                         if bid is not None and ask is not None else "unavailable"),
        "quotes": {
            "yes_bid": bid, "yes_ask": ask,
            "yes_bid_size": bid_size, "yes_ask_size": ask_size,
        },
        "complete": complete_bid and complete_ask,
        "display_basis": "levels require both official price and size; price-only quotes are under quotes",
        "source": row.get("capture_source"),
        "market_url": row.get("market_url"),
        "unverified_fields": row.get("unverified_fields") or [],
    }


def build_live_payload(cur_rows: list[dict], prev_state: dict, ts: str) -> dict:
    """Convert v2 tick rows to the dashboard schema without invented values."""
    markets = []
    quality = {
        "legacy_history_rows_rejected": 0,
        "unpriced_history_rows_rejected": 0,
        "price_basis_changes_not_jumped": 0,
        "derived_midpoints": 0,
        "incomplete_books": 0,
        "rows_with_unverified_fields": 0,
    }
    for row in cur_rows:
        ticker = row.get("ticker")
        point = point_from_row(row)
        if not ticker or point is None:
            continue
        prices = []
        prev = prev_state.get(ticker)
        if prev:
            if prev.get("schema_version") != SCHEMA_VERSION:
                quality["legacy_history_rows_rejected"] += 1
                prev = None
            else:
                prev_point = point_from_row(prev)
                if prev_point:
                    prices.append(prev_point)
                else:
                    quality["unpriced_history_rows_rejected"] += 1
        prices.append(point)
        if point["is_derived"]:
            quality["derived_midpoints"] += 1
        if row.get("unverified_fields"):
            quality["rows_with_unverified_fields"] += 1

        jumps = []
        if prev:
            prev_basis = reference_price_basis(prev)
            cur_basis = reference_price_basis(row)
            jump = reference_jump(prev, row)
            if jump:
                jumps.append({
                    "to_ts": ts,
                    "from_price": reference_price(prev),
                    "to_price": reference_price(row),
                    "delta": jump["delta"],
                    "direction": "up" if jump["delta"] > 0 else "down",
                    "threshold": JUMP_THRESHOLD_DOLLARS,
                    "gap_min": jump["gap_min"],
                    "price_basis": jump["price_basis"],
                    "is_derived": jump["is_derived"],
                    "cause": None,
                    "cause_status": "unverified",
                    "cause_note": "no attributable public source attached; shown as unexplained",
                    "source": row.get("capture_source"),
                    "market_url": row.get("market_url"),
                })
            elif (prev_basis is not None and cur_basis is not None
                  and prev_basis != cur_basis):
                quality["price_basis_changes_not_jumped"] += 1

        book = book_from_row(row)
        if not book["complete"]:
            quality["incomplete_books"] += 1
        markets.append({
            "schema_version": SCHEMA_VERSION,
            "event_ticker": row.get("event_ticker") or ticker,
            "market_ticker": ticker,
            "title": row.get("title") or ticker,
            "category": str(row.get("topic") or "UNKNOWN").lower(),
            "window": {"from": prices[0]["ts"], "to": ts, "ticks": len(prices)},
            "last": point,
            "last_trade": row.get("last"),
            "reference_price": point["yes_price"],
            "price_basis": point["price_basis"],
            "book": book,
            "prices": prices,
            "jumps": jumps,
            "result": row.get("result"),
            "close_time": row.get("close_time"),
            "volume": row.get("volume"),
            "open_interest": row.get("open_interest"),
            "source": row.get("capture_source"),
            "market_url": row.get("market_url"),
            "field_status": row.get("field_status") or {},
            "unverified_fields": row.get("unverified_fields") or [],
            "no_quote_fields": row.get("no_quote_fields") or [],
        })
    markets.sort(key=lambda market: (market.get("volume") or 0), reverse=True)
    capture_source = next((row.get("capture_source") for row in cur_rows
                           if row.get("capture_source")), f"{DEMO_BASE}/markets?status=open")
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": ts,
        "data_class": "LIVE",
        "source": capture_source,
        "step_seconds": None,
        "markets": markets[:200],
        "quality": quality,
        "inference_policy": INFERENCE_POLICY,
        "note": ("LIVE demo feed from public Kalshi demo API fields. Official last trades "
                 "and labelled derived midpoints are distinct. Missing depth is unavailable, "
                 "not zero; paper fills remain simulated."),
    }


def _failed_run(summary: dict, ts: str, reason: str) -> dict:
    summary["error"] = reason
    append_jsonl(FLAGS_PATH, {"at": ts, "reason": reason})
    write_json(SUMMARY_PATH, summary)
    return summary


def run(fetch_fn=fetch, sleep_fn=time.sleep, now: Optional[datetime] = None) -> dict:
    now = now or now_dt()
    ts = iso(now)
    summary: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": ts,
        "source": f"{DEMO_BASE}/markets?status=open",
        "markets_seen": 0,
        "markets_quoted": 0,
        "markets_priced": 0,
        "markets_unpriced": 0,
        "combo_markets_skipped": 0,
        "rows_rejected": 0,
        "new_ticks": 0,
        "jumps_detected": 0,
        "inference_policy": INFERENCE_POLICY,
        "error": "",
    }
    markets, provenance = fetch_open_markets(fetch_fn=fetch_fn, sleep_fn=sleep_fn)
    summary["fetch"] = provenance
    if not provenance.get("ok"):
        return _failed_run(summary, ts, provenance.get("error", "fetch failed"))
    summary["source"] = provenance.get("url") or summary["source"]
    summary["markets_seen"] = len(markets)
    if not markets:
        return _failed_run(summary, ts, "empty market capture; previous live payload retained")

    try:
        state: dict = {}
        if os.path.exists(STATE_PATH):
            with open(STATE_PATH, encoding="utf-8") as handle:
                state = json.load(handle)
            if not isinstance(state, dict) or any(
                    not isinstance(key, str) or not isinstance(value, dict)
                    for key, value in state.items()):
                raise ValueError("state is not a ticker-to-object mapping")
        ticks_all = load_jsonl(TICKS_PATH)
        cutoff = now - TICK_RETENTION
        kept = [tick for tick in ticks_all if parse_iso(tick["ts"]) >= cutoff]
    except (OSError, AttributeError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        return _failed_run(summary, ts,
                           f"local history/state invalid; previous live payload retained: {type(exc).__name__}: {exc}")

    state_rows: list[dict] = []
    rejected = 0
    combos = 0
    for market in markets:
        if not isinstance(market, dict):
            rejected += 1
            continue
        if is_combo(market):
            combos += 1
            continue
        row = tick_row(market, ts)
        row["capture_source"] = summary["source"]
        if not row.get("ticker"):
            rejected += 1
            continue
        if all(row.get(field) is None for field in QUOTE_FIELDS):
            rejected += 1
            continue
        state_rows.append(row)
    summary["rows_rejected"] = rejected
    summary["combo_markets_skipped"] = combos
    tickers = [row["ticker"] for row in state_rows]
    duplicates = sorted(ticker for ticker, count in Counter(tickers).items() if count > 1)
    if duplicates:
        return _failed_run(summary, ts,
                           f"duplicate tickers in capture; previous live payload retained: {duplicates[:5]}")

    priced_rows = [row for row in state_rows if reference_price(row) is not None]
    summary["markets_quoted"] = len(state_rows)
    summary["markets_priced"] = len(priced_rows)
    summary["markets_unpriced"] = len(state_rows) - len(priced_rows)
    if not priced_rows:
        return _failed_run(summary, ts,
                           "no defensible last trade or two-sided midpoint; previous live payload retained")

    changed = []
    for row in state_rows:
        prev = state.get(row["ticker"])
        if not prev or any(prev.get(key) != row.get(key) for key in TICK_COMPARE_FIELDS):
            changed.append(row)
    summary["new_ticks"] = len(changed)
    summary["jumps_detected"] = sum(
        1 for row in priced_rows if reference_jump(state.get(row["ticker"]), row))
    unverified_counts = Counter(
        field for row in state_rows for field in row["unverified_fields"])
    no_quote_counts = Counter(
        field for row in state_rows for field in row["no_quote_fields"])
    summary["unverified_field_counts"] = dict(sorted(unverified_counts.items()))
    summary["no_quote_field_counts"] = dict(sorted(no_quote_counts.items()))
    summary["rows_with_unverified_fields"] = sum(
        1 for row in state_rows if row["unverified_fields"])

    payload = build_live_payload(priced_rows, state, ts)
    summary["quality"] = payload["quality"]
    summary["live_markets_written"] = len(payload["markets"])
    summary["live_total_quoted"] = len(state_rows)
    summary["live_total_priced"] = len(priced_rows)

    # Build and validate everything before replacing any prior output.
    write_jsonl(TICKS_PATH, kept + changed)
    write_json(STATE_PATH, {row["ticker"]: row for row in state_rows})
    os.makedirs(os.path.dirname(LIVE_PATH) or ".", exist_ok=True)
    write_json(LIVE_PATH, payload)
    write_json(SUMMARY_PATH, summary)
    return summary
