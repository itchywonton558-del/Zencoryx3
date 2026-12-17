"""Build one unified, time-ordered price series per market ticker.

Inputs (all real recorded data, no synthesis):
  1. data/site/kalshi/ticks.jsonl   — 30-minute public demo snapshots written by
                                      the scheduled data-refresh job (prices in
                                      cents, includes ask sizes and, once a
                                      market resolves, its `result`).
  2. data/marketlab/candles/*.jsonl — backfilled public candlesticks (dollars
                                      on the wire, converted to cents here),
                                      each row carrying its source URL and
                                      fetch time (provenance per row).

Every point carries `source` and `provenance` so the report can say exactly
where a price came from. Points without a usable reference price are dropped
and counted, never imputed.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Optional

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TICKS_PATH = os.path.join(ROOT, "data", "site", "kalshi", "ticks.jsonl")
CANDLES_DIR = os.path.join(ROOT, "data", "marketlab", "candles")
RESOLUTIONS_PATH = os.path.join(ROOT, "data", "marketlab", "resolutions.json")

SOURCES = ("snapshot_30m", "candlestick_60m", "candlestick_1m")


def parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def dollars_to_cents(v: Any) -> Optional[float]:
    """'0.5600' -> 56.0. None/''/0 -> None (no quote)."""
    if v is None or v == "":
        return None
    try:
        x = round(float(v) * 100, 4)
    except (TypeError, ValueError):
        return None
    return x if x > 0 else None


def _mid(yes_bid, yes_ask) -> Optional[float]:
    if yes_bid is None or yes_ask is None:
        return None
    return round((yes_bid + yes_ask) / 2.0, 4)


def reference_price(point: dict) -> Optional[float]:
    """Reference price used for move detection, in cents.

    Preference: recorded last trade -> recorded trade close -> bid/ask mid.
    Never imputed: returns None when none of them exist.
    """
    for key in ("last", "trade_close"):
        v = point.get(key)
        if v is not None and 0 < float(v) < 100:
            return float(v)
    return _mid(point.get("yes_bid"), point.get("yes_ask"))


def point_valid(point: dict) -> bool:
    return reference_price(point) is not None


# ---------------------------------------------------------------------------

def load_snapshot_points(ticks_path: str = TICKS_PATH) -> list[dict]:
    """Points from the scheduled 30-minute snapshots (already in cents)."""
    if not os.path.exists(ticks_path):
        return []
    out = []
    with open(ticks_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not r.get("ticker") or not r.get("ts"):
                continue
            out.append({
                "ts": r["ts"],
                "ticker": r["ticker"],
                "event_ticker": r.get("event_ticker"),
                "topic": r.get("topic") or "UNKNOWN",
                "source": "snapshot_30m",
                "yes_bid": r.get("yes_bid"),
                "yes_ask": r.get("yes_ask"),
                "no_bid": r.get("no_bid"),
                "no_ask": r.get("no_ask"),
                "last": r.get("last"),
                "trade_close": None,
                "yes_ask_size": r.get("yes_ask_size"),
                "no_ask_size": r.get("no_ask_size"),
                "status": r.get("status"),
                "recorded_result": r.get("result") or None,
                "provenance": {"job": "data_refresh.yml",
                               "url": "https://demo-api.kalshi.co/trade-api/v2/markets"},
            })
    return out


def load_candle_points(candles_dir: str = CANDLES_DIR) -> list[dict]:
    """Points from backfilled candlestick files (dollars -> cents).

    File shape (written by marketlab.backfill): one JSON per ticker, a list of
    rows: {"end_period_ts", "yes_bid_close", "yes_ask_close", "trade_close",
           "volume", "source_url", "fetched_at"} where *close prices are in
            cents already (converted at fetch time) and end_period_ts is Unix
            seconds (candle END time).
    """
    if not os.path.isdir(candles_dir):
        return []
    out = []
    for fn in sorted(os.listdir(candles_dir)):
        if not fn.endswith(".jsonl"):
            continue
        ticker = fn[:-6]
        path = os.path.join(candles_dir, fn)
        meta: dict = {}
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if r.get("_meta"):
                    meta = r
                    continue
                ets = r.get("end_period_ts")
                if ets is None:
                    continue
                ts = iso(datetime.fromtimestamp(int(ets), tz=timezone.utc))
                yb = r.get("yes_bid_close")
                ya = r.get("yes_ask_close")
                # Official orderbook description (Kalshi OpenAPI, GET
                # /markets/{ticker}/orderbook): "a bid for yes at price X is
                # equivalent to an ask for no at price (100-X)" — an exact
                # identity, so the NO side of candle points is derived from the
                # recorded YES book and flagged as derived, never invented.
                out.append({
                    "ts": ts,
                    "ticker": ticker,
                    "event_ticker": r.get("event_ticker"),
                    "topic": (r.get("topic") or ticker.split("-")[0].removeprefix("KX")
                              or "UNKNOWN"),
                    "source": r.get("source") or "candlestick_60m",
                    "yes_bid": yb,
                    "yes_ask": ya,
                    "no_bid": round(100.0 - ya, 4) if ya is not None else None,
                    "no_ask": round(100.0 - yb, 4) if yb is not None else None,
                    "no_side_derived": True,
                    "last": None,
                    "trade_close": r.get("trade_close"),
                    "yes_ask_size": None,    # candles carry no depth
                    "no_ask_size": None,
                    "status": None,
                    "recorded_result": None,
                    "provenance": {"url": r.get("source_url") or meta.get("source_url"),
                                   "fetched_at": r.get("fetched_at") or meta.get("fetched_at"),
                                   "endpoint": "GET /markets/candlesticks"},
                })
    return out


def load_resolutions(path: str = RESOLUTIONS_PATH) -> dict[str, dict]:
    """{ticker: {result, status, source_url, fetched_at}} from backfill or ticks."""
    res: dict[str, dict] = {}
    if os.path.exists(path):
        try:
            doc = json.load(open(path, encoding="utf-8"))
            for t, v in (doc.get("markets") or {}).items():
                res[t] = v
        except (json.JSONDecodeError, AttributeError, OSError):
            pass
    # Snapshots may already carry the result (data-refresh sees resolved markets).
    for p in load_snapshot_points():
        if p.get("recorded_result") in ("yes", "no") and p["ticker"] not in res:
            res[p["ticker"]] = {
                "result": p["recorded_result"],
                "status": p.get("status"),
                "source_url": p["provenance"].get("url"),
                "fetched_at": None,
                "via": "snapshot_result_field",
            }
    return res


def build_series(ticks_path: str = TICKS_PATH,
                 candles_dir: str = CANDLES_DIR,
                 resolutions_path: str = RESOLUTIONS_PATH
                 ) -> tuple[dict[str, list[dict]], dict]:
    """Return ({ticker: sorted points}, stats). Invalid points are dropped and
    counted — never imputed."""
    points = load_snapshot_points(ticks_path) + load_candle_points(candles_dir)
    dropped = 0
    by_ticker: dict[str, list[dict]] = {}
    for p in points:
        if not point_valid(p):
            dropped += 1
            continue
        by_ticker.setdefault(p["ticker"], []).append(p)
    for t in by_ticker:
        # stable order: ts, then source (snapshot before candle on exact ties)
        by_ticker[t].sort(key=lambda x: (x["ts"], SOURCES.index(x["source"])
                                        if x["source"] in SOURCES else 99))
    resolutions = load_resolutions(resolutions_path)
    multi = sum(1 for v in by_ticker.values() if len(v) >= 2)
    stats = {
        "points_total": len(points),
        "points_dropped_no_price": dropped,
        "tickers": len(by_ticker),
        "tickers_multi_point": multi,
        "by_source": {s: sum(1 for p in points if p["source"] == s)
                      for s in SOURCES},
        "resolved_tickers": sum(1 for t in by_ticker
                                if (resolutions.get(t) or {}).get("result") in ("yes", "no")),
        "built_at": iso(datetime.now(timezone.utc)),
    }
    return by_ticker, stats
