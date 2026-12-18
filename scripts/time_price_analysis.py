#!/usr/bin/env python3
"""Time x price analysis for Kalshi event contracts and 15-minute rolling contracts.

Research question (session mandate): what is the relationship between TIME and
PRICE for these instruments — event contracts, 15-minute rolling contracts
(perp-like), and sports contracts? Every statistic below is EXPLORATORY and
computed only from recorded public-demo market data (no credentials): tick
snapshots (data/site/kalshi/ticks.jsonl, ts + yes_bid/yes_ask/last + close_time)
and 60s candlesticks (data/marketlab/candles/*.jsonl, end_period_ts + closes).

Measurement rules (no invented values):
  * a price observation exists only when a two-sided mid (yes_bid>0, yes_ask<100)
    or a last trade is present — one-sided dust rows are counted but never priced;
  * time-to-close (ttc) = close_time - ts, taken from the record;
  * a "jump" is |delta mid| >= 0.10 between consecutive usable observations of
    the same market;
  * everything is bucketed by contract family (15m-rolling FX/crypto = perp-like;
    dated event contracts by topic prefix) and reported with sample counts.

Outputs:
  data/marketlab/time_price_stats.json   (full stats, machine)
  docs/data/time_price.json              (site payload)
  reports/time-price/2026-12-18.md       (narrative)
"""
from __future__ import annotations

import glob
import json
import math
import os
from collections import defaultdict
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JUMP = 0.10


def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def family(ticker: str) -> str:
    t = ticker.split("-")[0]
    if t.startswith("KXBTC") or t.startswith("KXETH"):
        return "crypto-15m (perp-like)"
    if "15M" in t:
        return "fx-15m (perp-like)"
    if t.startswith("KXNBA"):
        return "nba-event"
    if t.startswith("KXNCAAMB") or t.startswith("KXNCAAWB"):
        return "ncaab-event"
    if t.startswith("KXNFL") or t.startswith("KXNCAAFB"):
        return "football-event"
    if t.startswith(("KXITF", "KXESOCCER", "KXATP", "KXWTA", "KXBUNDESLIGA", "KXSERIEA", "KXNHL")):
        return "other-sports-event"
    return "other"


def ttc_bucket(hours: float) -> str:
    if hours < 0.25:
        return "0-15m"
    if hours < 1:
        return "15-60m"
    if hours < 6:
        return "1-6h"
    if hours < 24:
        return "6-24h"
    return ">24h"


def load_ticks():
    out = defaultdict(list)  # ticker -> [(ts, mid, close_ts, dust)]
    path = os.path.join(ROOT, "data", "site", "kalshi", "ticks.jsonl")
    n_rows = n_dust = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            n_rows += 1
            yb, ya, last = r.get("yes_bid"), r.get("yes_ask"), r.get("last")
            mid = None
            if yb is not None and ya is not None and 0 < yb and ya < 100:
                mid = (yb + ya) / 200.0
            elif last is not None:
                mid = last / 100.0 if last > 1 else last
            if mid is None:
                n_dust += 1
                continue
            close = r.get("close_time")
            out[r["ticker"]].append(
                (parse_ts(r["ts"]), mid, parse_ts(close) if close else None))
    return out, n_rows, n_dust


def load_candles():
    out = defaultdict(list)
    n_rows = n_priced = 0
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "marketlab", "candles", "*.jsonl"))):
        ticker = os.path.basename(p)[: -len(".jsonl")]
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            n_rows += 1
            if r.get("_meta"):
                continue
            price = r.get("trade_close")
            if price is None:
                bb, ba = r.get("yes_bid_close"), r.get("yes_ask_close")
                if bb is not None and ba is not None and 0 < bb and ba < 100:
                    price = (bb + ba) / 200.0
            if price is None:
                continue
            n_priced += 1
            price = price / 100.0 if price > 1 else price
            out[ticker].append((float(r["end_period_ts"]), price, None))
    return out, n_rows, n_priced


def series_stats(series):
    """Deltas, jumps, post-jump drift for one market's (ts, mid, close) series."""
    series = sorted(series)
    deltas = []           # (dt_s, delta, ttc_h or None)
    jumps = []
    for (t0, p0, c0), (t1, p1, c1) in zip(series, series[1:]):
        dt = t1 - t0
        if dt <= 0 or dt > 6 * 3600:      # gaps > 6h are not comparable intervals
            continue
        d = p1 - p0
        ttc = (c1 - t1) / 3600.0 if c1 else None
        deltas.append((dt, d, ttc, t1))
        if abs(d) >= JUMP:
            jumps.append((t1, d, ttc))
    return deltas, jumps


def autocorr(xs):
    n = len(xs)
    m = sum(xs) / n
    var = sum((x - m) ** 2 for x in xs) / n
    if var == 0:
        return 0.0
    cov = sum((xs[i] - m) * (xs[i + 1] - m) for i in range(n - 1)) / (n - 1)
    return cov / var


def main() -> int:
    ticks, n_ticks, n_dust = load_ticks()
    candles, n_crows, n_priced = load_candles()

    per_market = {}
    for src, book in (("ticks", ticks), ("candles", candles)):
        for ticker, series in book.items():
            if len(series) < 3:
                continue
            d, j = series_stats(series)
            if not d:
                continue
            per_market.setdefault(ticker, {"source": src, "deltas": [], "jumps": []})
            per_market[ticker]["deltas"].extend(d)
            per_market[ticker]["jumps"].extend(j)

    # ---- aggregate: volatility term structure (|delta| per 30-min normalized)
    vol_by_ttc = defaultdict(list)
    spread_rows = 0
    jump_by_ttc = defaultdict(int)
    obs_by_ttc = defaultdict(int)
    jump_by_hour = defaultdict(int)
    drift_after_jump = []
    family_delta = defaultdict(list)
    for ticker, m in per_market.items():
        fam = family(ticker)
        for dt, d, ttc, t in m["deltas"]:
            norm = abs(d) * math.sqrt(1800.0 / dt)   # scale to a 30-min step
            if ttc is not None:
                b = ttc_bucket(ttc)
                vol_by_ttc[b].append(norm)
                obs_by_ttc[b] += 1
                jump_by_ttc[b] += int(abs(d) >= JUMP)
            family_delta[fam].append(d)
        for t, d, ttc in m["jumps"]:
            if ttc is not None:
                jump_by_hour[datetime.fromtimestamp(t, tz=timezone.utc).hour] += 1
        # post-jump drift: mean of the next deltas' signs vs jump sign (reversion probe)
        dlist = m["deltas"]
        for i, (dt, d, ttc, t) in enumerate(dlist):
            if abs(d) < JUMP:
                continue
            fut = [x[1] for x in dlist[i + 1: i + 4]]   # next <=3 intervals
            if fut:
                drift_after_jump.append(
                    (1 if sum(fut) * d < 0 else 0, len(fut)))   # 1 = reverts

    def median(xs):
        s = sorted(xs)
        return s[len(s) // 2] if s else None

    term_structure = {}
    for b in ("0-15m", "15-60m", "1-6h", "6-24h", ">24h"):
        v = vol_by_ttc.get(b, [])
        term_structure[b] = {
            "obs": obs_by_ttc.get(b, 0),
            "median_abs_delta_30m": round(median(v), 4) if v else None,
            "jump_rate_per_obs": round(jump_by_ttc.get(b, 0) / len(v), 4) if v else None,
        }

    family_summary = {}
    for fam, ds in sorted(family_delta.items()):
        jumps_n = sum(1 for d in ds if abs(d) >= JUMP)
        family_summary[fam] = {
            "obs": len(ds),
            "median_abs_delta": round(median([abs(d) for d in ds]), 4),
            "mean_delta": round(sum(ds) / len(ds), 5),
            "jump_rate": round(jumps_n / len(ds), 4),
            "autocorr_lag1": round(autocorr(ds), 3) if len(ds) > 20 else None,
        }

    n_rev = sum(x[0] for x in drift_after_jump)
    n_post = sum(x[1] for x in drift_after_jump)
    stats = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "question": "relationship between time and price for event contracts and 15m rolling (perp-like) contracts",
        "method": {
            "price": "two-sided mid (0<yes_bid, yes_ask<100) or last trade; one-sided dust never priced",
            "jump": f"|delta mid| >= {JUMP} between consecutive usable observations (gap <= 6h)",
            "vol_scaling": "|delta| scaled by sqrt(1800s / dt) to a 30-minute step",
            "ttc": "close_time - ts taken from the record; candle rows have no close_time -> excluded from ttc buckets",
        },
        "sources": {
            "ticks": "data/site/kalshi/ticks.jsonl (recorded public Kalshi demo snapshots)",
            "candles": "data/marketlab/candles/*.jsonl (demo-api /markets/candlesticks, 60s periods)",
        },
        "counts": {
            "tick_rows": n_ticks, "tick_rows_dust_unpriced": n_dust,
            "candle_rows": n_crows, "candle_rows_priced": n_priced,
            "markets_analyzed": len(per_market),
            "delta_obs": sum(len(m["deltas"]) for m in per_market.values()),
        },
        "vol_term_structure_by_time_to_close": term_structure,
        "jump_rate_by_hour_utc": {str(h): jump_by_hour.get(h, 0) for h in range(24)},
        "post_jump_reversion_probe": {
            "jumps_with_followup": len(drift_after_jump),
            "revert_share": round(n_rev / len(drift_after_jump), 3) if drift_after_jump else None,
            "followup_intervals": n_post,
            "note": "exploratory: share of jumps whose next<=3 deltas sum opposite to the jump. Not a strategy.",
        },
        "family_summary": family_summary,
        "exploratory": True,
        "strategy_claimed": False,
    }
    os.makedirs(os.path.join(ROOT, "data", "marketlab"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "marketlab", "time_price_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=1)
    os.makedirs(os.path.join(ROOT, "docs", "data"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "data", "time_price.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=1)
    print(json.dumps(stats["counts"], indent=1))
    print("term structure:", json.dumps(term_structure, indent=1))
    print("families:", json.dumps(family_summary, indent=1))
    print("reversion:", stats["post_jump_reversion_probe"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
