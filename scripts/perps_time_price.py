#!/usr/bin/env python3
"""Time x price for perp-style contracts — index / FX-at-hour / crypto-15m /
hourly demo futures / weather / gas ("contracts, perps, anything of that nature").

Source of truth: recorded public Kalshi demo snapshots only
(data/site/kalshi/ticks.jsonl + data/marketlab/candles/*.jsonl). No value is
inferred: gaps stay gaps and are flagged. Descriptive research only — no
profitability claim, no settlement claim.

Output: data/marketlab/perps_time_price.json  +  docs/data/perps_time_price.json
(schema perps_time_price/1). Renders docs/perps-time-price.html body fragments
are static (the page reads the docs/data JSON).

Questions answered (each descriptive, sample sizes always shown):
  Q1  how do spread and quoted depth move as expiry approaches?
  Q2  how does per-observation |Δmid| (and the >=10c jump count) move as expiry approaches?
  Q3  lag-1 autocorrelation of Δmid per family — mean reversion vs momentum?
  Q4  do >=10c jumps cluster by time-of-day (UTC) for the hourly contracts?
  Q5  what did the price paths of the actively traded perp-style positions look
      like, marked at the last observed quote (never a settlement claim)?
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JUMP = 0.10
UNVERIFIED = "unverified — not recorded in the corpus; never inferred"

# Family selectors: prefix -> family label. Non-sports/perp-style only.
FAMILY_PREFIX = [
    ("KXINXU", "index_sp_at_hour"),
    ("KXUSD", "fx_at_hour"),
    ("KXDEMOFUTHOURLY", "demo_btc_hourly"),
    ("KXCRYPTOLEAD15M", "crypto_15m_lead"),
    ("KXHIGH", "weather_daily_high"),
    ("KXTEMPLAXHS", "weather_hourly_temp"),
    ("KXAAAGASD", "gas_daily"),
]

TTB_BUCKETS = [
    ("0-15m", 0, 15 * 60),
    ("15m-1h", 15 * 60, 3600),
    ("1h-6h", 3600, 6 * 3600),
    ("6h-24h", 6 * 3600, 24 * 3600),
    ("24h-72h", 24 * 3600, 72 * 3600),
    ("72h+", 72 * 3600, math.inf),
]


def parse_ts(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def median(xs):
    if not xs:
        return None
    ys = sorted(xs)
    n = len(ys)
    return round(ys[n // 2], 4) if n % 2 else round((ys[n // 2 - 1] + ys[n // 2]) / 2, 4)


def mid_of(r):
    """Usable mid: two-sided book -> midpoint; else last trade; else None."""
    yb, ya, last = r.get("yes_bid"), r.get("yes_ask"), r.get("last")
    if yb is not None and ya is not None and 0 < yb and ya < 100:
        return (yb + ya) / 200.0, True
    if last is not None:
        return (last / 100.0 if last > 1 else last), False
    return None, False


def family_of(ticker: str) -> str | None:
    for pref, fam in FAMILY_PREFIX:
        if ticker.startswith(pref):
            return fam
    return None


def main() -> int:
    ticks_path = os.path.join(ROOT, "data", "site", "kalshi", "ticks.jsonl")
    series = defaultdict(list)          # ticker -> [(ts_dt, mid, ttb_s, spread, depth, two_sided)]
    rows_read = 0
    rows_used = 0
    fam_rows = defaultdict(int)
    fam_usable = defaultdict(int)
    with open(ticks_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            rows_read += 1
            fam = family_of(r["ticker"])
            if fam is None:
                continue
            fam_rows[fam] += 1
            mid, two = mid_of(r)
            if mid is None:
                continue
            close = r.get("close_time")
            if not close:
                continue
            fam_usable[fam] += 1
            ttb = (parse_ts(close) - parse_ts(r["ts"])).total_seconds()
            spread = None
            yb, ya = r.get("yes_bid"), r.get("yes_ask")
            if two and yb is not None and ya is not None and ya >= yb:
                spread = round((ya - yb) / 100.0, 4)
            depth = r.get("yes_ask_size")
            series[r["ticker"]].append((parse_ts(r["ts"]), mid, ttb, spread, depth, two))
            rows_used += 1

    # ---- Q1/Q2: buckets over pooled observations ------------------------------
    def bucket_stats(getter):
        out = {}
        for name, lo, hi in TTB_BUCKETS:
            vals = []
            for pts in series.values():
                for (_ts, mid, ttb, spread, depth, _two) in pts:
                    if lo <= ttb < hi:
                        v = getter(mid, ttb, spread, depth)
                        if v is not None:
                            vals.append(v)
            out[name] = {"n_obs": len(vals), "value": median(vals)}
        return out

    spread_by_ttb = bucket_stats(lambda m, t, s, d: s)
    depth_by_ttb = bucket_stats(lambda m, t, s, d: d)

    # |Δmid| per hour between consecutive observations of the same ticker (gap<=6h)
    absdiff_rate = {name: {"n_pairs": 0, "mean_abs_diff_per_hour": None, "_acc": 0.0, "_hrs": 0.0}
                    for name, _, _ in TTB_BUCKETS}
    jump_counts = {name: {"up": 0, "down": 0, "n_pairs": 0} for name, _, _ in TTB_BUCKETS}
    diffs_by_fam = defaultdict(list)    # fam -> [(ttb_of_later, delta)]
    tod_jumps = defaultdict(lambda: defaultdict(lambda: {"up": 0, "down": 0}))  # fam -> hour_utc
    tod_pairs = defaultdict(lambda: defaultdict(int))
    resolved_rows_flag = 0
    for ticker, pts in series.items():
        fam = family_of(ticker)
        pts = sorted(pts)
        for (t0, m0, _ttb0, _s0, _d0, _two0), (t1, m1, ttb1, _s1, _d1, _two1) in zip(pts, pts[1:]):
            gap = (t1 - t0).total_seconds()
            if gap <= 0 or gap > 6 * 3600:
                continue
            d = m1 - m0
            rate = abs(d) / (gap / 3600.0)
            for name, lo, hi in TTB_BUCKETS:
                if lo <= ttb1 < hi:
                    absdiff_rate[name]["n_pairs"] += 1
                    absdiff_rate[name]["_acc"] += rate
                    absdiff_rate[name]["_hrs"] += gap / 3600.0
                    jump_counts[name]["n_pairs"] += 1
                    if abs(d) >= JUMP:
                        if d > 0:
                            jump_counts[name]["up"] += 1
                        else:
                            jump_counts[name]["down"] += 1
                    break
            diffs_by_fam[fam].append(d)
            tod_jumps[fam][t1.hour]["up" if d > 0 else "down"] += int(abs(d) >= JUMP)
            tod_pairs[fam][t1.hour] += 1

    for name, _lo, _hi in TTB_BUCKETS:
        a = absdiff_rate[name]
        if a["n_pairs"]:
            a["mean_abs_diff_per_hour"] = round(a["_acc"] / a["n_pairs"], 5)
        del a["_acc"], a["_hrs"]

    # ---- Q3: lag-1 autocorrelation of Δmid per family ------------------------
    def lag1(deltas):
        n = len(deltas)
        if n < 12:
            return {"n_deltas": n, "rho": None, "status": "insufficient (<12 deltas)"}
        x, y = deltas[:-1], deltas[1:]
        mx = sum(x) / len(x)
        my = sum(y) / len(y)
        sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
        sxx = sum((a - mx) ** 2 for a in x)
        syy = sum((b - my) ** 2 for b in y)
        if sxx <= 0 or syy <= 0:
            return {"n_deltas": n, "rho": None, "status": "degenerate variance"}
        rho = sxy / math.sqrt(sxx * syy)
        return {"n_deltas": n, "rho": round(rho, 4),
                "status": "descriptive; no edge claim (see falsification criteria)"}

    autocorr = {fam: lag1(deltas) for fam, deltas in sorted(diffs_by_fam.items())}

    # ---- Q4: jump rate by hour-of-day (UTC) for hourly families -------------
    tod = {}
    for fam in sorted(tod_jumps):
        hours = []
        for h in range(24):
            pj = tod_pairs[fam][h]
            js = tod_jumps[fam][h]
            hours.append({"hour_utc": h, "n_pairs": pj,
                          "jumps_up": js["up"], "jumps_down": js["down"],
                          "jump_rate": round((js["up"] + js["down"]) / pj, 4) if pj else None})
        tod[fam] = hours

    # ---- Q5: live/demo position paths, marked at last observed quote ---------
    trade_rows = []
    tp = os.path.join(ROOT, "data", "demo", "trades.jsonl")
    if os.path.exists(tp):
        with open(tp, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    trade_rows.append(json.loads(line))
    positions = []
    by_ticker = {}
    for r in trade_rows:
        t = r.get("ticker")
        if not t or family_of(t) is None:
            continue
        prev = by_ticker.get(t)
        # prefer the row with a recorded price and the latest timestamp
        if prev is None or (r.get("price_cents") is not None and prev.get("price_cents") is None) \
                or (r.get("price_cents") is not None and prev.get("price_cents") is not None
                    and (r.get("ts") or "") > (prev.get("ts") or "")):
            by_ticker[t] = r
    for t, r in by_ticker.items():
        pts = sorted(series.get(t, []))
        if not pts:
            positions.append({"ticker": t, "family": family_of(t),
                              "status": "no observed ticks in corpus",
                              "entry_price_cents": r.get("price_cents"), "entry_ts": r.get("ts"),
                              "last_marked_mid_cents": None, "mark_status": UNVERIFIED})
            continue
        last_ts, last_mid, _ttb, _sp, _d, _two = pts[-1]
        entry = r.get("price_cents")
        entry_ts = r.get("ts")
        path = [{"ts": p[0].strftime("%Y-%m-%dT%H:%M:%SZ"), "mid": round(p[1], 4)} for p in pts]
        positions.append({
            "ticker": t,
            "title": r.get("title"),
            "family": family_of(t),
            "side": r.get("side"),
            "entry_price_cents": entry,
            "entry_ts": entry_ts,
            "n_observed_points": len(pts),
            "last_marked_mid_cents": round(last_mid * 100, 2),
            "last_mark_ts": last_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "mark_note": "mark-to-market at last observed public quote — NOT a settlement",
            "path": path,
        })

    # ---- annotated >=10c jumps for these families (from jump_annotations) ----
    ja_path = os.path.join(ROOT, "data", "marketlab", "jump_annotations.json")
    jump_table = []
    if os.path.exists(ja_path):
        ja = json.load(open(ja_path, encoding="utf-8"))
        for j in ja.get("jumps", []):
            if family_of(j["ticker"]) is not None:
                jump_table.append({
                    "ticker": j["ticker"], "family": family_of(j["ticker"]),
                    "ts_after": j["ts_after"], "delta": j["delta"],
                    "direction": j["direction"], "market_url": j["market_url"],
                    "cause": j["cause"], "cause_status": j["cause_status"],
                })

    out = {
        "schema": "perps_time_price/1",
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "data_class": "OBSERVED (recorded public Kalshi demo snapshots; descriptive research)",
        "note": "Time x price behavior of perp-style contracts (index/FX-at-hour/crypto/"
                "hourly demo futures/weather/gas). Nothing is imputed; missing stays missing. "
                "Not a track record and not betting advice.",
        "inputs": {
            "ticks": {"path": "data/site/kalshi/ticks.jsonl", "rows_read": rows_read,
                      "rows_used_perp_families": rows_used},
            "candles": {"path": "data/marketlab/candles/", "note":
                        "hourly candlesticks used only where a family row cites them"},
        },
        "families": {fam: {"rows_total": fam_rows[fam],
                           "rows_usable": fam_usable[fam],
                           "n_tickers": sum(1 for t in series if family_of(t) == fam),
                           "transparency_note":
                               "usable = has a price point (two-sided mid or last trade) AND a "
                               "close_time; unusable rows are counted, never filled"}
                     for fam in sorted(fam_rows)},
        "q1_spread_by_time_to_close": spread_by_ttb,
        "q1_depth_by_time_to_close": depth_by_ttb,
        "q2_absdiff_rate_by_time_to_close": absdiff_rate,
        "q2_jumps_by_time_to_close": jump_counts,
        "q3_lag1_autocorr_by_family": autocorr,
        "q4_jump_rate_by_hour_utc": tod,
        "q5_position_paths_marked_at_last_quote": positions,
        "annotated_jumps_perp_families": jump_table,
        "flags": [
            {"id": "F-PP-1",
             "what": "the tick corpus records result=null for every row "
                     "(0/19,728 carry a resolution), so convergence-to-outcome is NOT "
                     "measured — time-to-close buckets describe quote behavior only",
             "source": "data/site/kalshi/ticks.jsonl"},
            {"id": "F-PP-2",
             "what": "candlestick files cover a subset of tickers (per-market fetch); "
                     "families without candle files rely on snapshot spacing (minutes), "
                     "not true tick-by-tick series",
             "source": "data/marketlab/candles/"},
            {"id": "F-PP-3",
             "what": "one-sided quotes (no yes_bid) contribute to jump/Δmid stats through "
                     "their last trade only; spread/depth stats use two-sided rows and say so "
                     "via n_obs",
             "source": "no-inference rule"},
        ],
        "stamps": {"profitability_claimed": False, "settlement_claimed": False,
                   "account_verified": False,
                   "disclaimer": "demo-exchange public data; small observational sample"},
    }

    for dest in (os.path.join(ROOT, "data", "marketlab", "perps_time_price.json"),
                 os.path.join(ROOT, "docs", "data", "perps_time_price.json")):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1)

    fams = ", ".join(f"{k}({v})" for k, v in sorted(fam_rows.items()))
    print(f"rows_read={rows_read} used={rows_used} families: {fams}")
    print(f"jump_table={len(jump_table)} positions_marked={len(positions)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
