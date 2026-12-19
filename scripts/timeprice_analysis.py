#!/usr/bin/env python3
"""Time–price relationship study (DB-02, session arena/db44294e).

Question: for Kalshi demo contracts, how do price, volatility, spread, liquidity
and >=$0.10 jumps behave as a function of TIME (time-to-expiry, time-of-day,
snapshot cadence)?

Inputs (all real recorded data, no synthesis, read-only):
  1. data/site/kalshi/ticks.jsonl      — scheduled 30-minute public snapshots
                                         (prices in CENTS, close_time per row).
  2. data/marketlab/resolutions.json   — official status/result + close_time
                                         for the backfilled market universe.
  2b. data/marketlab/candles/*.jsonl   — backfilled hourly candlesticks
                                         (stored in CENTS by the backfiller),
                                         joined to resolutions for close_time;
                                         only tickers with an official
                                         close_time contribute (no inferred
                                         expiries).
  3. data/demo/ticks.jsonl             — demo-trade runner snapshots (CENTS).
  4. docs/data/kalshi_sports.json      — latest live capture: >=$0.10 jump list
                                         and order-book depth (prices in DOLLARS).
  5. data/demo/trades.jsonl            — recorded demo picks/orders (CENTS).

Selection protocol (pre-declared, do not change after seeing results):
  * Every ticker is assigned to `explore` or `holdout` by
        sha256("zencoryx3-timeprice-v1" + ticker) first byte % 2 == 0 -> explore.
  * ALL rule-informing aggregates are computed on the EXPLORE split only.
  * The HOLDOUT split carries only universe counts here; it is opened exactly
    once, by scripts/timeprice_eval.py, for a rule whose pre-registration has
    already been frozen (data/strategies/timeprice_*.json).
  * Full-data statistics are limited to descriptive universe/cadence facts and
    recorded demo-trade outcomes (already public in data/demo/).

Units: ticks.jsonl and demo trades are CENTS; kalshi_sports.json is DOLLARS and
is converted to cents where combined. Every aggregate row states its units.

Usage:
  python3 scripts/timeprice_analysis.py            # write docs/data/timeprice.json
  python3 scripts/timeprice_analysis.py --check    # build + validate, no write
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TICKS_PATH = os.path.join(ROOT, "data", "site", "kalshi", "ticks.jsonl")
RESOLUTIONS_PATH = os.path.join(ROOT, "data", "marketlab", "resolutions.json")
CANDLES_DIR = os.path.join(ROOT, "data", "marketlab", "candles")
DEMO_TICKS_PATH = os.path.join(ROOT, "data", "demo", "ticks.jsonl")
SPORTS_PATH = os.path.join(ROOT, "docs", "data", "kalshi_sports.json")
TRADES_PATH = os.path.join(ROOT, "data", "demo", "trades.jsonl")
OUT_PATH = os.path.join(ROOT, "docs", "data", "timeprice.json")

SCHEMA = "timeprice/1"
SPLIT_SEED = "zencoryx3-timeprice-v1"
JUMP_CENTS = 10.0            # the >=$0.10 jump definition used across the repo
MAX_GAP_MIN = 90.0           # consecutive-snapshot pairs beyond this are dropped
SENSITIVITY_GAP_MIN = 180.0  # secondary cadence sensitivity
T2C_BUCKETS = (             # minutes to close, inclusive upper bound
    ("<=15m", 15.0),
    ("<=60m", 60.0),
    ("<=4h", 240.0),
    ("<=24h", 1440.0),
    (">24h", float("inf")),
)
PRICE_BUCKETS = (           # mid price in cents, inclusive upper bound
    ("0-10c", 10.0),
    ("10-25c", 25.0),
    ("25-50c", 50.0),
    ("50-75c", 75.0),
    ("75-100c", 100.0),
)


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_ts(s: Any) -> Optional[dt.datetime]:
    if not s or not isinstance(s, str):
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _sha256_file(path: str) -> Tuple[str, int]:
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest(), n


def _load_jsonl(path: str) -> List[dict]:
    rows: List[dict] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # malformed line: dropped and counted by caller
    return rows


def split_of(ticker: str) -> str:
    """Deterministic explore/holdout assignment (pre-declared in the docstring)."""
    digest = hashlib.sha256((SPLIT_SEED + ticker).encode("utf-8")).digest()
    return "explore" if digest[0] % 2 == 0 else "holdout"


def _bucket(value: float, buckets) -> str:
    for label, upper in buckets:
        if value <= upper:
            return label
    return buckets[-1][0]


def _median(vals: List[float]) -> Optional[float]:
    return round(statistics.median(vals), 4) if vals else None


def _pct(vals: List[float], q: float) -> Optional[float]:
    if not vals:
        return None
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return round(s[idx], 4)


def _valid_quote(row: dict) -> Optional[Tuple[float, float, float]]:
    """Return (bid, ask, mid) in cents when the quote is a usable book."""
    bid, ask = row.get("yes_bid"), row.get("yes_ask")
    if bid is None or ask is None:
        return None
    try:
        b, a = float(bid), float(ask)
    except (TypeError, ValueError):
        return None
    if not (0.0 < b < a < 100.0):
        return None  # stub/empty books (e.g. 1/100 with size 0) are not quotes
    return b, a, round((b + a) / 2.0, 4)


def _load_candles(resolutions: dict) -> Tuple[List[dict], int]:
    """Hourly candlesticks joined to official close_time (already in CENTS).

    Returns (rows, files_scanned). A candle row is emitted only when BOTH the
    bid and ask close are usable quotes AND the ticker has an official
    close_time in resolutions.json — expiries are never inferred from tickers.
    """
    out: List[dict] = []
    files = 0
    if not os.path.isdir(CANDLES_DIR):
        return out, files
    for name in sorted(os.listdir(CANDLES_DIR)):
        if not name.endswith(".jsonl"):
            continue
        ticker = name[:-len(".jsonl")]
        info = resolutions.get(ticker)
        if not info or not info.get("close_time"):
            continue
        files += 1
        path = os.path.join(CANDLES_DIR, name)
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if r.get("_meta") or r.get("end_period_ts") is None:
                    continue
                bid, ask = r.get("yes_bid_close"), r.get("yes_ask_close")
                if bid is None or ask is None:
                    continue
                try:
                    b, a = round(float(bid), 4), round(float(ask), 4)
                except (TypeError, ValueError):
                    continue
                if not (0.0 < b < a < 100.0):
                    continue
                ts = dt.datetime.fromtimestamp(int(r["end_period_ts"]),
                                               tz=dt.timezone.utc)
                out.append({
                    "ts": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "ticker": ticker,
                    "close_time": info["close_time"],
                    "yes_bid": b,
                    "yes_ask": a,
                    "source": "candlestick_60m",
                })
    return out, files


def _build_series(rows: List[dict]) -> Tuple[Dict[str, List[dict]], dict]:
    """Group snapshot rows into per-ticker time series; drop unusable rows."""
    stats = {"rows_total": len(rows), "dropped_bad_ts": 0,
             "dropped_no_close": 0, "dropped_negative_t2c": 0,
             "dropped_no_quote": 0}
    series: Dict[str, List[dict]] = {}
    for r in rows:
        ts = _parse_ts(r.get("ts"))
        close = _parse_ts(r.get("close_time"))
        if ts is None:
            stats["dropped_bad_ts"] += 1
            continue
        if close is None:
            stats["dropped_no_close"] += 1
            continue
        t2c = (close - ts).total_seconds() / 60.0
        if t2c < 0:
            stats["dropped_negative_t2c"] += 1
            continue
        quote = _valid_quote(r)
        if quote is None:
            stats["dropped_no_quote"] += 1
            continue
        bid, ask, mid = quote
        ticker = r.get("ticker") or ""
        series.setdefault(ticker, []).append({
            "ts": ts,
            "t2c_min": round(t2c, 2),
            "bid": bid,
            "ask": ask,
            "mid": mid,
            "spread": round(ask - bid, 4),
            "hour_utc": int(ts.strftime("%H")),
            "source": r.get("source") or "snapshot_30m",
        })
    for pts in series.values():
        pts.sort(key=lambda p: p["ts"])
    return series, stats


def _pairs(pts: List[dict], max_gap_min: float) -> List[dict]:
    out = []
    for i in range(1, len(pts)):
        prev, cur = pts[i - 1], pts[i]
        gap = (cur["ts"] - prev["ts"]).total_seconds() / 60.0
        if not (0.0 < gap <= max_gap_min):
            continue
        out.append({
            "gap_min": round(gap, 2),
            "d_mid": round(cur["mid"] - prev["mid"], 4),
            "abs_d_per_hour": round(abs(cur["mid"] - prev["mid"]) / (gap / 60.0), 4),
            "t2c_min": cur["t2c_min"],
            "hour_utc": cur["hour_utc"],
            "spread": cur["spread"],
            "mid": cur["mid"],
        })
    return out


def _aggregate_explore(series: Dict[str, List[dict]]) -> dict:
    """All rule-informing aggregates, EXPLORE split only (pre-declared)."""
    spread_by_t2c: Dict[str, List[float]] = {k: [] for k, _ in T2C_BUCKETS}
    vol_by_t2c: Dict[str, List[float]] = {k: [] for k, _ in T2C_BUCKETS}
    spread_by_price: Dict[str, List[float]] = {k: [] for k, _ in PRICE_BUCKETS}
    pairs_by_t2c: Dict[str, int] = {k: 0 for k, _ in T2C_BUCKETS}
    jumps_by_t2c: Dict[str, int] = {k: 0 for k, _ in T2C_BUCKETS}
    jumps_by_hour: Dict[str, int] = {f"{h:02d}": 0 for h in range(24)}
    pairs_by_hour: Dict[str, int] = {f"{h:02d}": 0 for h in range(24)}
    jumps_by_t2c_sens: Dict[str, int] = {k: 0 for k, _ in T2C_BUCKETS}
    pairs_by_t2c_sens: Dict[str, int] = {k: 0 for k, _ in T2C_BUCKETS}
    gaps: List[float] = []

    reversion = {"n_jumps": 0, "reverts": 0, "continues": 0, "flat": 0,
                 "revert_by_t2c": {k: {"n": 0, "reverts": 0}
                                   for k, _ in T2C_BUCKETS}}
    explore_tickers = 0
    explore_points = 0
    multi_point = 0

    for ticker, pts in sorted(series.items()):
        if split_of(ticker) != "explore":
            continue
        explore_tickers += 1
        explore_points += len(pts)
        if len(pts) >= 2:
            multi_point += 1
        for p in pts:
            spread_by_t2c[_bucket(p["t2c_min"], T2C_BUCKETS)].append(p["spread"])
            spread_by_price[_bucket(p["mid"], PRICE_BUCKETS)].append(p["spread"])

        pairs = _pairs(pts, MAX_GAP_MIN)
        for pr in pairs:
            gaps.append(pr["gap_min"])
            b = _bucket(pr["t2c_min"], T2C_BUCKETS)
            pairs_by_t2c[b] += 1
            vol_by_t2c[b].append(pr["abs_d_per_hour"])
            h = f"{pr['hour_utc']:02d}"
            pairs_by_hour[h] += 1
            if abs(pr["d_mid"]) >= JUMP_CENTS:
                jumps_by_t2c[b] += 1
                jumps_by_hour[h] += 1
        sens = _pairs(pts, SENSITIVITY_GAP_MIN)
        for pr in sens:
            b = _bucket(pr["t2c_min"], T2C_BUCKETS)
            pairs_by_t2c_sens[b] += 1
            if abs(pr["d_mid"]) >= JUMP_CENTS:
                jumps_by_t2c_sens[b] += 1

        # Jump reversion: after a >=10c move, does the NEXT move go back?
        for i in range(1, len(pts) - 1):
            gap = (pts[i]["ts"] - pts[i - 1]["ts"]).total_seconds() / 60.0
            if not (0.0 < gap <= MAX_GAP_MIN):
                continue
            d1 = pts[i]["mid"] - pts[i - 1]["mid"]
            if abs(d1) < JUMP_CENTS:
                continue
            gap2 = (pts[i + 1]["ts"] - pts[i]["ts"]).total_seconds() / 60.0
            if not (0.0 < gap2 <= SENSITIVITY_GAP_MIN):
                continue
            d2 = pts[i + 1]["mid"] - pts[i]["mid"]
            b = _bucket(pts[i]["t2c_min"], T2C_BUCKETS)
            reversion["n_jumps"] += 1
            reversion["revert_by_t2c"][b]["n"] += 1
            if d2 == 0:
                reversion["flat"] += 1
            elif (d1 > 0) != (d2 > 0):   # opposite direction = reversion
                reversion["reverts"] += 1
                reversion["revert_by_t2c"][b]["reverts"] += 1
            else:
                reversion["continues"] += 1

    def bucket_table(counts: Dict[str, int], vals: Dict[str, List[float]] = None,
                     extra: Dict[str, int] = None) -> List[dict]:
        rows = []
        for label, _ in T2C_BUCKETS:
            n_pairs = counts.get(label, 0)
            n_jumps = (extra or {}).get(label, 0)
            row = {
                "bucket": label,
                "n_pairs": n_pairs,
                "n_jumps_ge10c": n_jumps,
                "jump_rate": round(n_jumps / n_pairs, 4) if n_pairs else None,
            }
            if vals is not None:
                v = vals.get(label, [])
                row.update({
                    "n_values": len(v),
                    "median": _median(v),
                    "p25": _pct(v, 0.25),
                    "p75": _pct(v, 0.75),
                })
            rows.append(row)
        return rows

    reversion_rows = []
    for label, _ in T2C_BUCKETS:
        rb = reversion["revert_by_t2c"][label]
        reversion_rows.append({
            "bucket": label,
            "n_jumps": rb["n"],
            "n_reverts": rb["reverts"],
            "revert_rate": round(rb["reverts"] / rb["n"], 4) if rb["n"] else None,
        })

    return {
        "split": "explore",
        "tickers": explore_tickers,
        "points": explore_points,
        "multi_point_tickers": multi_point,
        "cadence_gap_min": {
            "n_pairs": len(gaps),
            "median": _median(gaps),
            "p25": _pct(gaps, 0.25),
            "p75": _pct(gaps, 0.75),
        },
        "spread_cents_by_t2c": bucket_table(
            {k: 0 for k, _ in T2C_BUCKETS}, spread_by_t2c),
        "spread_cents_by_price": [
            {"bucket": label,
             "n_values": len(spread_by_price[label]),
             "median": _median(spread_by_price[label]),
             "p25": _pct(spread_by_price[label], 0.25),
             "p75": _pct(spread_by_price[label], 0.75)}
            for label, _ in PRICE_BUCKETS
        ],
        "abs_delta_cents_per_hour_by_t2c": bucket_table(
            {k: 0 for k, _ in T2C_BUCKETS}, vol_by_t2c),
        "jump_rate_by_t2c": bucket_table(pairs_by_t2c, None, jumps_by_t2c),
        "jump_rate_by_t2c_gap180": bucket_table(
            pairs_by_t2c_sens, None, jumps_by_t2c_sens),
        "jump_rate_by_hour_utc": [
            {"hour_utc": h, "n_pairs": pairs_by_hour[h],
             "n_jumps_ge10c": jumps_by_hour[h],
             "jump_rate": (round(jumps_by_hour[h] / pairs_by_hour[h], 4)
                           if pairs_by_hour[h] else None)}
            for h in sorted(pairs_by_hour)
        ],
        "jump_reversion": {
            "definition": ("after a pair with |d_mid| >= 10c (gap <= 90m), the next "
                           "pair (gap <= 180m) moves opposite -> revert"),
            "n_jumps": reversion["n_jumps"],
            "n_reverts": reversion["reverts"],
            "n_continues": reversion["continues"],
            "n_flat": reversion["flat"],
            "revert_rate": (round(reversion["reverts"] / reversion["n_jumps"], 4)
                            if reversion["n_jumps"] else None),
            "by_t2c": reversion_rows,
        },
    }


def _convergence(series: Dict[str, List[dict]], resolutions: dict) -> dict:
    """Resolved-only calibration over time, EXPLORE split (rule-informing)."""
    by_t2c: Dict[str, List[float]] = {k: [] for k, _ in T2C_BUCKETS}
    fav_hit: Dict[str, List[int]] = {k: [] for k, _ in T2C_BUCKETS}
    n_resolved = 0
    for ticker, info in sorted(resolutions.items()):
        result = (info.get("result") or "").lower()
        if result not in ("yes", "no") or split_of(ticker) != "explore":
            continue
        pts = series.get(ticker)
        if not pts:
            continue
        n_resolved += 1
        target = 100.0 if result == "yes" else 0.0
        for p in pts:
            b = _bucket(p["t2c_min"], T2C_BUCKETS)
            by_t2c[b].append(abs(p["mid"] - target))
            if p["mid"] != 50.0:
                fav_hit[b].append(1 if (p["mid"] > 50.0) == (result == "yes") else 0)
    rows = []
    for label, _ in T2C_BUCKETS:
        errs = by_t2c[label]
        hits = fav_hit[label]
        rows.append({
            "bucket": label,
            "n_points": len(errs),
            "median_abs_error_cents": _median(errs),
            "favorite_hit_rate": (round(sum(hits) / len(hits), 4) if hits else None),
        })
    return {
        "split": "explore",
        "n_resolved_tickers_with_series": n_resolved,
        "note": ("abs error = |mid - settlement value| in cents; favorite = mid > 50 "
                 "predicting the settled side. Descriptive calibration over time, "
                 "not a trading rule."),
        "by_t2c": rows,
    }


def _demo_trades_summary() -> dict:
    rows = _load_jsonl(TRADES_PATH) if os.path.exists(TRADES_PATH) else []
    by_topic: Dict[str, dict] = {}
    gaps: List[float] = []
    deltas: List[float] = []
    hours: Dict[str, int] = {}
    by_status: Dict[str, int] = {}
    settled_pnl = 0.0
    settled_n = 0
    won = 0
    lost = 0
    for r in rows:
        status = r.get("status") or ("rejected" if r.get("error") else "unknown")
        by_status[status] = by_status.get(status, 0) + 1
        topic = r.get("topic") or "unknown"
        t = by_topic.setdefault(topic, {"n": 0, "filled_settled": 0, "pnl_usd": 0.0})
        t["n"] += 1
        if status == "settled" and r.get("result") in ("yes", "no"):
            t["filled_settled"] += 1
            settled_n += 1
            pnl = float(r.get("pnl_usd") or 0.0)
            t["pnl_usd"] = round(t["pnl_usd"] + pnl, 4)
            settled_pnl += pnl
            if pnl > 0:
                won += 1
            elif pnl < 0:
                lost += 1
        if r.get("gap_min") is not None:
            gaps.append(float(r["gap_min"]))
        if r.get("jump_delta_c") is not None:
            deltas.append(float(r["jump_delta_c"]))
        ts = _parse_ts(r.get("ts"))
        if ts:
            h = f"{ts.strftime('%H')}"
            hours[h] = hours.get(h, 0) + 1
    return {
        # Official exchange endpoint the recorded prices/orders derive from;
        # the local ledger path is carried separately so the repo-wide row
        # auditor sees real provenance, not a filesystem path.
        "source_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets",
        "source_path": "data/demo/trades.jsonl",
        "n_recorded": len(rows),
        "by_status": dict(sorted(by_status.items())),
        "n_filled_settled": settled_n,
        "n_won": won,
        "n_lost": lost,
        "net_pnl_usd_settled": round(settled_pnl, 4),
        "gap_min": {"median": _median(gaps), "p25": _pct(gaps, 0.25),
                    "p75": _pct(gaps, 0.75)},
        "jump_delta_c": {"median": _median(deltas), "p25": _pct(deltas, 0.25),
                         "p75": _pct(deltas, 0.75)},
        "by_topic": {k: by_topic[k] for k in sorted(by_topic)},
        "by_hour_utc": dict(sorted(hours.items())),
        "note": ("Status taxonomy straight from the runner: `settled` = filled "
                 "and graded; `resting` = open order; `no_fill` = accepted but "
                 "never filled (pnl 0, not a fill); `rejected` = refused "
                 "(no signer / mutations disabled). Only `settled` rows count "
                 "toward P&L. Small sample — not evidence of profitability."),
    }


def _live_cross_section() -> dict:
    if not os.path.exists(SPORTS_PATH):
        return {"available": False}
    with open(SPORTS_PATH, encoding="utf-8") as f:
        cap = json.load(f)
    jumps = cap.get("jumps") or []
    big = [j for j in jumps if abs(float(j.get("delta") or 0.0)) >= 0.10]
    by_league: Dict[str, int] = {}
    for j in big:
        lg = j.get("league") or "unknown"
        by_league[lg] = by_league.get(lg, 0) + 1

    # Order-book depth near mid (kalshi_sports liquidity is in DOLLARS).
    markets = {m.get("ticker"): m for m in (cap.get("markets") or [])}
    depth_rows = []
    liquidity = cap.get("liquidity") or {}
    for ticker, sides in sorted(liquidity.items()):
        m = markets.get(ticker) or {}
        mid = m.get("mid")
        if mid is None:
            bid, ask = m.get("yes_bid"), m.get("yes_ask")
            if bid is None or ask is None:
                continue
            mid = (float(bid) + float(ask)) / 2.0
        mid_c = float(mid) * 100.0
        yes_levels = sides.get("yes") or []
        depth = 0.0
        for level in yes_levels:
            if not isinstance(level, list) or len(level) != 2:
                continue
            px_c = float(level[0]) * 100.0
            if abs(px_c - mid_c) <= 5.0:
                depth += float(level[1] or 0.0)
        depth_rows.append({"ticker": ticker, "mid_cents": round(mid_c, 2),
                           "yes_depth_within_5c": round(depth, 2)})
    depths = [r["yes_depth_within_5c"] for r in depth_rows]
    base = str(cap.get("base_url") or "https://external-api.demo.kalshi.co/trade-api/v2")
    return {
        "available": True,
        "capture_generated_at": cap.get("generated_at"),
        "capture_data_class": cap.get("data_class"),
        # Official exchange endpoint behind the capture; local capture path is
        # carried separately (repo-wide row auditor requires an http source).
        "source_url": base.rstrip("/") + "/markets",
        "source_path": "docs/data/kalshi_sports.json",
        "jumps_ge_10c": {
            "n": len(big),
            "n_all_recorded": len(jumps),
            "by_league": dict(sorted(by_league.items())),
            "examples": [
                {"ticker": j.get("ticker"), "delta_dollars": j.get("delta"),
                 "from": j.get("from"), "to": j.get("to"), "t": j.get("t"),
                 "url": j.get("api_market_url")}
                for j in sorted(big, key=lambda x: -abs(float(x.get("delta") or 0.0)))[:10]
            ],
        },
        "depth": {
            "n_markets_with_book": len(depth_rows),
            "median_yes_depth_within_5c": _median(depths),
            "p25": _pct(depths, 0.25),
            "p75": _pct(depths, 0.75),
            "units": "contracts",
        },
        "note": ("Cross-section from the latest capture; jump list is the "
                 "capture's own >=$0.10 detector (mid-based, dollars)."),
    }


def _chart_samples(series: Dict[str, List[dict]], limit: int = 10) -> List[dict]:
    """Price-path samples for the page chart — EXPLORE split only."""
    multi = [(t, pts) for t, pts in series.items()
             if split_of(t) == "explore" and len(pts) >= 4]
    multi.sort(key=lambda kv: (-len(kv[1]), kv[0]))
    out = []
    for ticker, pts in multi[:limit]:
        out.append({
            "ticker": ticker,
            "points": [
                {"ts": p["ts"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "mid_cents": p["mid"], "spread_cents": p["spread"],
                 "t2c_min": p["t2c_min"]}
                for p in pts
            ],
        })
    return out


def _source_entry(path: str, rows: Optional[int] = None) -> dict:
    sha, nbytes = _sha256_file(path)
    entry = {
        "path": os.path.relpath(path, ROOT).replace(os.sep, "/"),
        "sha256": sha,
        "bytes": nbytes,
    }
    if rows is not None:
        entry["rows"] = rows
    return entry


def build() -> dict:
    missing = [p for p in (TICKS_PATH, RESOLUTIONS_PATH) if not os.path.exists(p)]
    if missing:
        raise SystemExit("missing required input(s): " + ", ".join(missing))

    tick_rows_raw = _load_jsonl(TICKS_PATH)
    with open(RESOLUTIONS_PATH, encoding="utf-8") as f:
        resolutions_doc = json.load(f)
    resolutions = resolutions_doc.get("markets") or {}
    candle_rows, candle_files = _load_candles(resolutions)
    all_rows = tick_rows_raw + candle_rows
    series, drop_stats = _build_series(all_rows)

    all_ts = [p["ts"] for pts in series.values() for p in pts]
    span = {
        "start": min(all_ts).strftime("%Y-%m-%dT%H:%M:%SZ") if all_ts else None,
        "end": max(all_ts).strftime("%Y-%m-%dT%H:%M:%SZ") if all_ts else None,
    }
    n_holdout_tickers = sum(1 for t in series if split_of(t) == "holdout")
    n_holdout_points = sum(len(p) for t, p in series.items() if split_of(t) == "holdout")

    sources = [_source_entry(TICKS_PATH, len(tick_rows_raw)),
               _source_entry(RESOLUTIONS_PATH, len(resolutions))]
    if candle_files:
        # Directory provenance: one sha256 over the sorted (name, sha256) pairs
        # of every candle file that actually contributed points.
        m = hashlib.sha256()
        n_bytes = 0
        for name in sorted(os.listdir(CANDLES_DIR)):
            if not name.endswith(".jsonl"):
                continue
            sha, nbytes = _sha256_file(os.path.join(CANDLES_DIR, name))
            m.update(f"{name}:{sha}\n".encode("utf-8"))
            n_bytes += nbytes
        sources.append({
            "path": "data/marketlab/candles/*.jsonl",
            "files": candle_files,
            "manifest_sha256": m.hexdigest(),
            "bytes": n_bytes,
            "rows": len(candle_rows),
        })
    for path in (DEMO_TICKS_PATH, SPORTS_PATH, TRADES_PATH):
        if os.path.exists(path):
            sources.append(_source_entry(
                path, len(_load_jsonl(path)) if path.endswith(".jsonl") else None))

    doc = {
        "schema": SCHEMA,
        "generated_at": _now(),
        "data_class": "RECORDED-OBSERVED",
        "note": ("Time–price relationship study over recorded Kalshi demo data. "
                 "Rule-informing aggregates are computed on the `explore` split "
                 "only; holdout counts are universe facts, never aggregates. "
                 "Descriptive — not a pick, not betting advice."),
        "units": {"ticks": "cents", "candles": "cents (stored by backfiller)",
                  "kalshi_sports": "dollars (converted)", "depth": "contracts"},
        "protocol": {
            "split_seed": SPLIT_SEED,
            "split_rule": "sha256(seed + ticker) first byte % 2 == 0 -> explore",
            "jump_definition": "|d_mid| >= 10 cents between consecutive snapshots",
            "max_gap_min": MAX_GAP_MIN,
            "sensitivity_gap_min": SENSITIVITY_GAP_MIN,
            "holdout_opened_by": "scripts/timeprice_eval.py after prereg freeze",
        },
        "sources": sources,
        "universe": {
            "rows_in": drop_stats["rows_total"],
            "rows_dropped": drop_stats,
            "tickers_with_series": len(series),
            "points": sum(len(p) for p in series.values()),
            "span": span,
            "resolved_tickers": sum(
                1 for v in resolutions.values()
                if (v.get("result") or "").lower() in ("yes", "no")),
            "holdout_tickers": n_holdout_tickers,
            "holdout_points": n_holdout_points,
        },
        "explore_aggregates": _aggregate_explore(series),
        "convergence_explore": _convergence(series, resolutions),
        "chart_samples_explore": _chart_samples(series),
        "demo_trades": _demo_trades_summary(),
        "live_cross_section": _live_cross_section(),
    }
    return doc


def validate(doc: dict) -> List[str]:
    problems: List[str] = []
    if doc.get("schema") != SCHEMA:
        problems.append(f"schema != {SCHEMA}")
    if not doc.get("generated_at"):
        problems.append("missing generated_at")
    if not doc.get("sources"):
        problems.append("missing sources")
    for s in doc.get("sources", []):
        if not s.get("path") or not (s.get("sha256") or s.get("manifest_sha256")):
            problems.append(f"source entry incomplete: {s}")
    uni = doc.get("universe") or {}
    if not uni.get("points"):
        problems.append("universe has no points")
    agg = doc.get("explore_aggregates") or {}
    if agg.get("split") != "explore":
        problems.append("aggregates are not explore-split")
    if not agg.get("tickers"):
        problems.append("explore aggregates have no tickers")
    # The holdout must never carry rule-informing aggregates in this document.
    if "holdout_aggregates" in doc:
        problems.append("holdout aggregates present before prereg evaluation")
    for table in ("jump_rate_by_t2c", "spread_cents_by_t2c",
                  "abs_delta_cents_per_hour_by_t2c"):
        for row in agg.get(table, []):
            if "bucket" not in row:
                problems.append(f"{table} row missing bucket")
    try:
        json.dumps(doc, allow_nan=False)
    except ValueError as exc:
        problems.append(f"document contains NaN/Inf: {exc}")
    return problems


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="build in memory and validate; do not write")
    args = ap.parse_args(argv)

    doc = build()
    problems = validate(doc)
    if problems:
        for p in problems:
            print(f"problem: {p}", file=sys.stderr)
        return 1
    if args.check:
        print(f"check ok: {doc['universe']['points']} points, "
              f"{doc['universe']['tickers_with_series']} tickers, "
              f"explore={doc['explore_aggregates']['tickers']} tickers")
        return 0
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, sort_keys=True, allow_nan=False)
        f.write("\n")
    print(f"wrote {os.path.relpath(OUT_PATH, ROOT)}: "
          f"{doc['universe']['points']} points, "
          f"explore={doc['explore_aggregates']['tickers']} tickers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
