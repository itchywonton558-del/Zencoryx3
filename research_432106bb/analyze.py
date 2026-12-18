"""Frozen analysis for T1_time_price_atlas_v1 (prereg + amendment A1).

Reads only committed/derived data (no network):
  - research_432106bb/data/panel_full.csv.gz      capture panel (dollars)
  - research_432106bb/data/fetched/*.jsonl         A1-U2 fetch (dollars)
  - data/marketlab/candles/*.jsonl                 committed backfill (cents -> dollars)
  - research_432106bb/data/liquidity_snapshots.csv capture books (sizes)
  - research_432106bb/data/resolutions.csv         exchange results
  - data/results/*_results_web.json                official finals (audit A5)

Writes docs/data/review_432106bb.json. Every number traces to a source entry;
anything unconfirmable stays null and flagged. Fail-closed: insufficient inputs
report insufficient, never a conclusion.
"""
from __future__ import annotations

import csv
import glob
import gzip
import hashlib
import json
import math
import os
import random
from collections import defaultdict
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
DATA = os.path.join(HERE, "data")
OUT_JSON = os.path.join(ROOT, "docs", "data", "review_432106bb.json")

PREREG = os.path.join(HERE, "PREREG_432106bb.json")
AMENDMENT = os.path.join(HERE, "AMENDMENT_A1_432106bb.json")

SEED = 432106
BOOT = 2000
FEE_COEFF = 0.07
FEE_URL = "https://kalshi.com/docs/kalshi-fee-schedule.pdf"
GAME_SERIES = {"KXNBAGAME", "KXNFLGAME", "KXNCAAFGAME", "KXNCAAMBGAME", "KXNCAAWBGAME"}
WINDOW_MID = int(datetime(2026, 12, 18, 2, 57, 43, tzinfo=timezone.utc).timestamp())

# amendment A1 windows
H1_NEAR, H1_FAR = (-6, 0), (-24, -12)
H2_NEAR, H2_FAR = (-6, 0), (-24, -12)
H4_NEAR, H4_FAR = (-12, 0), (-36, -24)
MIN_PTS_WINDOW = 5           # amendment T1
MIN_TICKERS = 10             # frozen


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _epoch(s) -> int | None:
    if not s:
        return None
    try:
        return int(datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def _sha(path: str) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


# ---------------------------------------------------------------- load sources

def load_series() -> tuple[dict[str, list[tuple[int, float | None, float | None, float | None]]],
                           dict[str, dict], dict]:
    """Merged per-ticker points (t, bid, ask, px) in dollars with precedence
    capture panel > fetched > marketlab (amendment T4). Also merged meta and
    a source-count dict."""
    series: dict[str, dict[int, tuple]] = {}
    stats = {"capture_points": 0, "fetched_points": 0, "marketlab_points": 0,
             "conflicts_capture_over_fetched": 0, "conflicts_capture_over_marketlab": 0,
             "conflicts_fetched_over_marketlab": 0}

    def put(tk, t, bid, ask, px, layer):
        cur = series.setdefault(tk, {})
        if t in cur:
            order = {"capture": 3, "fetched": 2, "marketlab": 1}
            if order[layer] > order[cur[t][4]]:
                if cur[t][4] == "fetched" and layer == "capture":
                    stats["conflicts_capture_over_fetched"] += 1
                elif cur[t][4] == "marketlab" and layer == "capture":
                    stats["conflicts_capture_over_marketlab"] += 1
                elif cur[t][4] == "marketlab" and layer == "fetched":
                    stats["conflicts_fetched_over_marketlab"] += 1
                cur[t] = (bid, ask, px, layer, layer)
            # else: existing higher/equal precedence wins
        else:
            cur[t] = (bid, ask, px, layer, layer)

    # layer 3: capture panel
    with gzip.open(os.path.join(DATA, "panel_full.csv.gz"), "rt") as fh:
        for row in csv.DictReader(fh):
            bid = float(row["bid"]) if row["bid"] not in ("", None) else None
            ask = float(row["ask"]) if row["ask"] not in ("", None) else None
            px = float(row["px"]) if row["px"] not in ("", None) else None
            put(row["ticker"], int(row["t"]), bid, ask, px, "capture")
            stats["capture_points"] += 1

    # layer 2: fetched candles (dollars already)
    for path in sorted(glob.glob(os.path.join(DATA, "fetched", "*.jsonl"))):
        for line in open(path):
            d = json.loads(line)
            if d.get("_meta"):
                continue
            t = d.get("end_period_ts")
            if t is None:
                continue
            bid, ask = d.get("yes_bid_close"), d.get("yes_ask_close")
            px = d.get("trade_close")
            put(os.path.basename(path)[:-6], int(t),
                float(bid) if bid is not None else None,
                float(ask) if ask is not None else None,
                float(px) if px is not None else None, "fetched")
            stats["fetched_points"] += 1

    # layer 1: marketlab candles (cents -> dollars, amendment T2)
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "marketlab", "candles", "*.jsonl"))):
        for line in open(path):
            d = json.loads(line)
            if d.get("_meta"):
                continue
            t = d.get("end_period_ts")
            if t is None:
                continue
            def dollars(v):
                return round(float(v) / 100.0, 4) if v is not None else None
            put(os.path.basename(path)[:-6], int(t),
                dollars(d.get("yes_bid_close")), dollars(d.get("yes_ask_close")),
                dollars(d.get("trade_close")), "marketlab")
            stats["marketlab_points"] += 1

    merged = {tk: sorted(pts.items()) for tk, pts in series.items()}
    merged = {tk: [(t, v[0], v[1], v[2]) for t, v in pts] for tk, pts in merged.items()}

    # meta: capture first, marketlab fills gaps
    meta: dict[str, dict] = {}
    meta_path = os.path.join(DATA, "panel_meta.json")
    if os.path.exists(meta_path):
        for tk, m in json.load(open(meta_path)).items():
            meta[tk] = dict(m, _src="capture")
    res_path = os.path.join(DATA, "resolutions.csv")
    if os.path.exists(res_path):
        for row in csv.DictReader(open(res_path)):
            m = meta.setdefault(row["ticker"], {"ticker": row["ticker"], "_src": "capture_res"})
            for k in ("league", "event_ticker", "series_ticker", "title", "result",
                      "settlement_ts", "close_time", "api_market_url"):
                if row.get(k) and not m.get(k):
                    m[k] = row[k]
    ml_path = os.path.join(ROOT, "data", "marketlab", "resolutions.json")
    if os.path.exists(ml_path):
        for tk, m in (json.load(open(ml_path)).get("markets") or {}).items():
            if tk in meta:
                continue
            meta[tk] = {"ticker": tk, "_src": "marketlab",
                        "result": m.get("result"), "settlement_ts": m.get("close_time"),
                        "close_time": m.get("close_time"), "api_market_url": m.get("source_url")}
    # anchor (prereg + amendment T3)
    for tk, m in meta.items():
        if "_src" in ("capture", "capture_res"):
            exp, settle = _epoch(m.get("expected_expiration_time")), _epoch(m.get("settlement_ts"))
            m["anchor_ts"] = exp or settle
            m["anchor_src"] = "expected_expiration_time" if exp else (
                "settlement_ts" if settle else None)
        else:
            m["anchor_ts"] = _epoch(m.get("close_time"))
            m["anchor_src"] = "marketlab_close_time" if m["anchor_ts"] else None
        # series_ticker fallback from ticker prefix
        if not m.get("series_ticker"):
            m["series_ticker"] = m.get("ticker", "-").split("-")[0]
    return merged, meta, stats


def mid_of(bid, ask, px) -> float | None:
    if bid is not None and ask is not None:
        return (bid + ask) / 2.0
    return px


def fee(price: float, contracts: int = 1) -> float:
    """Official taker fee, dollars, rounded up to the centicent (marketlab/fees.py)."""
    return math.ceil(FEE_COEFF * contracts * price * (1.0 - price) * 10000 - 1e-9) / 10000.0


def bootstrap_ci(values, replicates=BOOT, seed=SEED, pct=(2.5, 97.5)):
    if not values:
        return None
    rng = random.Random(seed)
    n = len(values)
    means = []
    for _ in range(replicates):
        s = 0.0
        for _ in range(n):
            s += values[rng.randrange(n)]
        means.append(s / n)
    means.sort()
    lo = means[int((pct[0] / 100.0) * (replicates - 1))]
    hi = means[int((pct[1] / 100.0) * (replicates - 1))]
    return [round(lo, 6), round(hi, 6)]


# ---------------------------------------------------------------- hypotheses

def window_points(pts, anchor, win):
    lo, hi = win
    return [(t, bid, ask, px) for t, bid, ask, px in pts
            if lo <= (t - anchor) / 3600.0 < hi]


def h1_convergence(series, meta):
    rows = []
    for tk, pts in series.items():
        m = meta.get(tk, {})
        if m.get("result") not in ("yes", "no") or not m.get("anchor_ts"):
            continue
        anchor = m["anchor_ts"]
        res = 1.0 if m["result"] == "yes" else 0.0
        near = window_points(pts, anchor, H1_NEAR)
        far = window_points(pts, anchor, H1_FAR)
        if len(near) < MIN_PTS_WINDOW or len(far) < MIN_PTS_WINDOW:
            continue
        def mean_abs(sub):
            vals = []
            for _, bid, ask, px in sub:
                mid = mid_of(bid, ask, px)
                if mid is not None:
                    vals.append(abs(mid - res))
            return (sum(vals) / len(vals)) if vals else None
        mn, mf = mean_abs(near), mean_abs(far)
        if mn is None or mf is None:
            continue
        rows.append({"ticker": tk, "league": m.get("league") or None,
                     "series": m.get("series_ticker"), "n_near": len(near),
                     "n_far": len(far), "near_mean_abs": round(mn, 6),
                     "far_mean_abs": round(mf, 6), "diff": round(mn - mf, 6),
                     "source": pts[0][0] and _point_source(tk)})
    out = {"window_near": list(H1_NEAR), "window_far_amended": list(H1_FAR),
           "min_pts_window_amended": MIN_PTS_WINDOW,
           "tickers_qualifying": len(rows), "min_tickers": MIN_TICKERS}
    if len(rows) < MIN_TICKERS:
        out.update(status="insufficient",
                   reason=f"{len(rows)} tickers with >={MIN_PTS_WINDOW} points in both windows; frozen minimum is {MIN_TICKERS}")
        return out, rows
    diffs = [r["diff"] for r in rows]
    mean = sum(diffs) / len(diffs)
    out.update(
        status="evaluated",
        mean_paired_diff=round(mean, 6),
        median_paired_diff=round(sorted(diffs)[len(diffs) // 2], 6),
        ci95=bootstrap_ci(diffs, pct=(2.5, 97.5)),
        ci99_bonferroni=bootstrap_ci(diffs, pct=(0.5, 99.5)),
        direction="near < far (convergence)",
        supported=bool(bootstrap_ci(diffs, pct=(0.5, 99.5)) and bootstrap_ci(diffs, pct=(0.5, 99.5))[1] < 0),
        per_league=_cut_by(rows, "league", "diff"),
        tickers=[r["ticker"] for r in rows],
    )
    return out, rows


def _point_source(tk):
    return "merged(capture>fetched>marketlab)"


def h2_volatility(series, meta):
    rows = []
    for tk, pts in series.items():
        m = meta.get(tk, {})
        if m.get("result") not in ("yes", "no") or not m.get("anchor_ts"):
            continue
        anchor = m["anchor_ts"]

        def hourly_deltas(win):
            lo, hi = win
            grid = [a for a in range(int(math.ceil(anchor + lo * 3600)),
                                    int(anchor + hi * 3600), 3600)]
            vals = []
            for g in grid:
                p1 = _last_le(pts, g)
                p0 = _last_le(pts, g - 3600)
                if not p1 or not p0:
                    continue
                if g - p1[0] > 90 * 60 or (g - 3600) - p0[0] > 90 * 60:
                    continue
                m1, m0 = mid_of(*p1[1:]), mid_of(*p0[1:])
                if m1 is None or m0 is None:
                    continue
                vals.append(abs(m1 - m0))
            return vals

        vn, vf = hourly_deltas(H2_NEAR), hourly_deltas(H2_FAR)
        if len(vn) < MIN_PTS_WINDOW or len(vf) < MIN_PTS_WINDOW:
            continue
        med = lambda v: sorted(v)[len(v) // 2]
        rows.append({"ticker": tk, "league": m.get("league") or None,
                     "n_near": len(vn), "n_far": len(vf),
                     "near_median_abs_delta": round(med(vn), 6),
                     "far_median_abs_delta": round(med(vf), 6),
                     "diff": round(med(vn) - med(vf), 6)})
    out = {"window_near": list(H2_NEAR), "window_far": list(H2_FAR),
           "min_pts_window_amended": MIN_PTS_WINDOW,
           "tickers_qualifying": len(rows), "min_tickers": MIN_TICKERS}
    if len(rows) < MIN_TICKERS:
        out.update(status="insufficient",
                   reason=f"{len(rows)} tickers; frozen minimum is {MIN_TICKERS}")
        return out, rows
    diffs = [r["diff"] for r in rows]
    ci99 = bootstrap_ci(diffs, pct=(0.5, 99.5))
    out.update(
        status="evaluated",
        mean_paired_diff=round(sum(diffs) / len(diffs), 6),
        median_paired_diff=round(sorted(diffs)[len(diffs) // 2], 6),
        ci95=bootstrap_ci(diffs, pct=(2.5, 97.5)),
        ci99_bonferroni=ci99,
        direction="near < far (volatility decay)",
        supported=bool(ci99 and ci99[1] < 0),
        per_league=_cut_by(rows, "league", "diff"),
        tickers=[r["ticker"] for r in rows],
    )
    return out, rows


def _last_le(pts, t):
    lo, hi, best = 0, len(pts) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if pts[mid][0] <= t:
            best = pts[mid]
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def _cut_by(rows, key, metric):
    agg = defaultdict(list)
    for r in rows:
        agg[r.get(key) or "unknown"].append(r[metric])
    return {k: {"n": len(v), "mean": round(sum(v) / len(v), 6)}
            for k, v in sorted(agg.items())}


def h3_spread(series, meta):
    bins = [("gt48", 48, math.inf), ("24-48", 24, 48), ("6-24", 6, 24),
            ("1-6", 1, 6), ("lt1", 0, 1)]
    # panel point spreads by hours-to-close (anchor required)
    panel_stats = {b[0]: {"n": 0, "spreads": [], "rel": []} for b in bins}
    for tk, pts in series.items():
        anchor = meta.get(tk, {}).get("anchor_ts")
        if not anchor:
            continue
        for t, bid, ask, _px in pts:
            if bid is None or ask is None or ask <= bid:
                continue
            h = (anchor - t) / 3600.0
            if h < 0:
                continue
            for name, lo, hi in bins:
                if lo <= h < hi:
                    panel_stats[name]["n"] += 1
                    panel_stats[name]["spreads"].append(round(ask - bid, 4))
                    mid = (bid + ask) / 2
                    if mid > 0:
                        panel_stats[name]["rel"].append(round((ask - bid) / mid, 4))
                    break
    # capture liquidity snapshots: spread + depth by hours-to-close
    snap_stats = {b[0]: {"n": 0, "spreads": [], "depth_yes": [], "captures": set()}
                  for b in bins}
    snaps = list(csv.DictReader(open(os.path.join(DATA, "liquidity_snapshots.csv"))))
    for row in snaps:
        anchor = _epoch(row.get("expected_expiration_time")) or _epoch(row.get("close_time"))
        if not anchor or not row.get("capture_ts"):
            continue
        h = (anchor - int(row["capture_ts"])) / 3600.0
        if h < 0:
            continue
        for name, lo, hi in bins:
            if lo <= h < hi:
                snap_stats[name]["n"] += 1
                if row.get("spread"):
                    snap_stats[name]["spreads"].append(float(row["spread"]))
                if row.get("depth_yes"):
                    snap_stats[name]["depth_yes"].append(float(row["depth_yes"]))
                snap_stats[name]["captures"].add(row["commit"])
                break
    med = lambda v: round(sorted(v)[len(v) // 2], 4) if v else None
    # leave-one-capture-out deviation for snapshot medians (robustness)
    loo = {}
    commits = sorted({r["commit"] for r in snaps})
    for name, _, _ in bins:
        base = med(snap_stats[name]["spreads"])
        devs = []
        for c in commits:
            v = [float(r["spread"]) for r in snaps
                 if r["commit"] != c and r.get("spread") and _in_bin(r, c, name, bins)]
            if v:
                m = round(sorted(v)[len(v) // 2], 4)
                if base is not None:
                    devs.append(round(abs(m - base), 4))
        loo[name] = {"max_abs_deviation": max(devs) if devs else None,
                     "captures_dropped": len(commits)}
    out = {
        "role": "descriptive only (excluded from Bonferroni family)",
        "bins_hours_to_close": [b[0] for b in bins],
        "panel_points": {b[0]: {"n": panel_stats[b[0]]["n"],
                                "median_spread_usd": med(panel_stats[b[0]]["spreads"]),
                                "median_rel_spread": med(panel_stats[b[0]]["rel"])}
                         for b in bins},
        "capture_snapshots": {b[0]: {"n": snap_stats[b[0]]["n"],
                                     "median_spread_usd": med(snap_stats[b[0]]["spreads"]),
                                     "median_depth_yes": med(snap_stats[b[0]]["depth_yes"]),
                                     "n_captures": len(snap_stats[b[0]]["captures"])}
                              for b in bins},
        "leave_one_capture_out": loo,
        "status": "evaluated",
    }
    return out, None


def _in_bin(row, commit, name, bins):
    if row["commit"] != commit:
        return False
    anchor = _epoch(row.get("expected_expiration_time")) or _epoch(row.get("close_time"))
    if not anchor or not row.get("capture_ts"):
        return False
    h = (anchor - int(row["capture_ts"])) / 3600.0
    for bname, lo, hi in bins:
        if bname == name:
            return lo <= h < hi and h >= 0
    return False


def h4_jumps(series, meta):
    # jump events from merged panel: consecutive points <=120s apart, |dmid| >= 0.10
    jumps = defaultdict(list)   # ticker -> [t]
    cover = defaultdict(lambda: {"near_hours": set(), "far_hours": set(),
                                 "near_tickers": set(), "far_tickers": set()})
    for tk, pts in series.items():
        anchor = meta.get(tk, {}).get("anchor_ts")
        for i in range(1, len(pts)):
            t1, b1, a1, p1 = pts[i - 1]
            t2, b2, a2, p2 = pts[i]
            if t2 - t1 > 120:
                continue
            m1, m2 = mid_of(b1, a1, p1), mid_of(b2, a2, p2)
            if m1 is None or m2 is None:
                continue
            if abs(m2 - m1) >= 0.10:
                jumps[tk].append(t2)
        if not anchor:
            continue
        for t, _b, _a, _p in pts:
            h = (t - anchor) / 3600.0
            if H4_NEAR[0] <= h < H4_NEAR[1]:
                cover[tk]["near_hours"].add(int(t // 3600))
                cover[tk]["near_tickers"].add(tk)
            if H4_FAR[0] <= h < H4_FAR[1]:
                cover[tk]["far_hours"].add(int(t // 3600))
                cover[tk]["far_tickers"].add(tk)
    near_hours = sum(len(c["near_hours"]) for c in cover.values())
    far_hours = sum(len(c["far_hours"]) for c in cover.values())
    near_ticks = {tk for tk, c in cover.items() if c["near_hours"]}
    far_ticks = {tk for tk, c in cover.items() if c["far_hours"]}
    both = near_ticks & far_ticks
    near_j = sum(1 for tk in both for t in jumps.get(tk, [])
                 if H4_NEAR[0] <= (t - meta[tk]["anchor_ts"]) / 3600.0 < H4_NEAR[1])
    far_j = sum(1 for tk in both for t in jumps.get(tk, [])
                if H4_FAR[0] <= (t - meta[tk]["anchor_ts"]) / 3600.0 < H4_FAR[1])
    nh = sum(len(cover[tk]["near_hours"]) for tk in both)
    fh = sum(len(cover[tk]["far_hours"]) for tk in both)
    out = {"window_near": list(H4_NEAR), "window_far": list(H4_FAR),
           "jump_definition": "|mid2-mid1| >= 0.10, consecutive merged points <=120s apart",
           "tickers_both_windows": len(both), "min_tickers": MIN_TICKERS,
           "near_jumps": near_j, "far_jumps": far_j,
           "near_ticker_hours": nh, "far_ticker_hours": fh,
           "panel_jump_events_total": sum(len(v) for v in jumps.values())}
    if len(both) < MIN_TICKERS:
        out.update(status="insufficient",
                   reason=f"{len(both)} tickers cover both windows; frozen minimum is {MIN_TICKERS}")
        return out, None
    if fh == 0 or nh == 0:
        out.update(status="insufficient", reason="zero ticker-hours in a window")
        return out, None
    rr = (near_j / nh) / (far_j / fh) if far_j > 0 else math.inf
    # bootstrap over tickers
    rng = random.Random(SEED)
    rrs = []
    lst = sorted(both)
    for _ in range(BOOT):
        pick = [lst[rng.randrange(len(lst))] for _ in range(len(lst))]
        nj = sum(1 for tk in pick for t in jumps.get(tk, [])
                 if H4_NEAR[0] <= (t - meta[tk]["anchor_ts"]) / 3600.0 < H4_NEAR[1])
        fj = sum(1 for tk in pick for t in jumps.get(tk, [])
                 if H4_FAR[0] <= (t - meta[tk]["anchor_ts"]) / 3600.0 < H4_FAR[1])
        nhb = sum(len(cover[tk]["near_hours"]) for tk in pick)
        fhb = sum(len(cover[tk]["far_hours"]) for tk in pick)
        if fhb > 0 and nhb > 0 and fj > 0:
            rrs.append((nj / nhb) / (fj / fhb))
    ci = None
    if rrs:
        rrs.sort()
        ci = [round(rrs[int(0.005 * (len(rrs) - 1))], 4),
              round(rrs[int(0.995 * (len(rrs) - 1))], 4)]
    out.update(status="evaluated",
               rate_ratio=(round(rr, 4) if rr != math.inf else "inf (far-window zero events)"),
               ci99_bonferroni=ci,
               bootstrap_valid_replicates=len(rrs),
               direction="rate ratio > 1",
               supported=bool(ci and ci[0] > 1),
               far_window_zero_events=(far_j == 0),
               caveat=("far-window zero jump events: ratio is infinite by construction; "
                       "reported with ticker-hour coverage, not treated as proof"
                       if far_j == 0 else None))
    return out, None


# ---------------------------------------------------------------- strategies

def st1_late_drift(series, meta):
    trades = []
    skipped = defaultdict(int)
    for tk, pts in series.items():
        m = meta.get(tk, {})
        if m.get("result") not in ("yes", "no") or not m.get("anchor_ts"):
            skipped["no_result_or_anchor"] += 1
            continue
        anchor = m["anchor_ts"]
        if not pts or (anchor - pts[0][0]) / 3600.0 < 6:
            skipped["lt_6h_history"] += 1
            continue
        entry = None
        for k in range(6, 0, -1):          # marks: anchor-6h .. anchor-1h
            mark = anchor - k * 3600
            p1 = _last_le(pts, mark)
            p0 = _last_le(pts, mark - 3 * 3600)
            if not p1 or not p0:
                skipped["missing_drift_points"] += 1
                continue
            if mark - p1[0] > 70 * 60 or (mark - 3 * 3600) - p0[0] > 70 * 60:
                skipped["stale_points"] += 1
                continue
            mid1 = mid_of(p1[1], p1[2], p1[3])
            mid0 = mid_of(p0[1], p0[2], p0[3])
            if mid1 is None or mid0 is None:
                skipped["no_mid"] += 1
                continue
            if not (0.10 <= mid1 <= 0.90):
                skipped["mid_out_of_range"] += 1
                continue
            if p1[1] is None or p1[2] is None or p1[2] <= p1[1] or (p1[2] - p1[1]) > 0.05:
                skipped["spread_gate"] += 1
                continue
            drift = mid1 - mid0
            if abs(drift) < 0.04:
                continue
            side = "yes" if drift > 0 else "no"
            entry_price = p1[2] if side == "yes" else round(1.0 - p1[1], 4)
            if not (0 < entry_price < 1):
                skipped["bad_entry_price"] += 1
                continue
            entry = {"mark": mark, "side": side, "entry": entry_price,
                     "mid": round(mid1, 4), "drift": round(drift, 4)}
            break
        if not entry:
            skipped["no_qualifying_signal"] += 1
            continue
        f = fee(entry["entry"])
        result = m["result"]
        payoff = 1.0 if result == entry["side"] else 0.0
        pnl = round(payoff - entry["entry"] - f, 6)
        trades.append({
            "ticker": tk, "league": m.get("league") or None,
            "series": m.get("series_ticker"), "signal_ts": entry["mark"],
            "side": entry["side"], "entry": entry["entry"], "mid": entry["mid"],
            "drift": entry["drift"], "fee": f, "result": result,
            "pnl": pnl, "size_unverified": True,   # G7: candles carry no book size
            "anchor_src": m.get("anchor_src"),
        })
    graded = trades
    n = len(graded)
    net = round(sum(t["pnl"] for t in graded), 6)
    staked = round(sum(t["entry"] + t["fee"] for t in graded), 6)
    ci95 = bootstrap_ci([t["pnl"] for t in graded], pct=(5, 100)) if graded else None
    ci99 = bootstrap_ci([t["pnl"] for t in graded], pct=(1, 100)) if graded else None
    half_a = [t for t in graded if t["signal_ts"] < WINDOW_MID]
    half_b = [t for t in graded if t["signal_ts"] >= WINDOW_MID]
    pos = [t for t in graded if t["pnl"] > 0]
    pos_league = defaultdict(float)
    for t in pos:
        pos_league[t["league"] or "unknown"] += t["pnl"]
    total_pos = sum(pos_league.values())
    top_share = (max(pos_league.values()) / total_pos) if total_pos > 0 else None

    gates = {
        "G1_n": {"pass": n >= 30, "value": n, "need": ">=30 graded"},
        "G2_pnl": {"pass": net > 0, "value": net, "need": ">0 after fees"},
        "G3_bootstrap95": {"pass": bool(ci95 and ci95[0] > 0), "value": ci95,
                           "need": "95% bootstrap lower bound of mean PnL > 0"},
        "G4_split": {"pass": bool(half_a and half_b and
                                  sum(t["pnl"] for t in half_a) >= 0 and
                                  sum(t["pnl"] for t in half_b) >= 0),
                     "value": {"half_a": round(sum(t["pnl"] for t in half_a), 6),
                               "half_b": round(sum(t["pnl"] for t in half_b), 6)},
                     "need": "both chronological halves >= 0"},
        "G5_concentration": {"pass": bool(top_share is None or top_share <= 0.80),
                             "value": None if top_share is None else round(top_share, 4),
                             "need": "no league > 80% of positive PnL"},
        "G6_bonferroni": {"pass": bool(ci99 and ci99[0] > 0), "value": ci99,
                          "need": "Bonferroni (k=5) lower bound > 0"},
        "G7_fill_size": {"pass": False, "value": "all fills size_unverified (candles carry no book size)",
                         "need": "size evidence required for promotion"},
    }
    promotable = all(g["pass"] for g in gates.values())
    return {
        "statement": ("In the final 6h before expiration a >=4c mid drift over the trailing 3h "
                      "continues often enough that taking the drifting side at the recorded ask "
                      "settles positive after fees (frozen prereg ST1_late_drift)."),
        "status": "evaluated",
        "n_trades": n, "n_graded": n,
        "net_pnl_usd": net, "staked_usd": staked,
        "roi": round(net / staked, 6) if staked else None,
        "win_rate": round(sum(1 for t in graded if t["pnl"] > 0) / n, 4) if n else None,
        "ci95_mean_pnl": ci95, "ci99_bonferroni": ci99,
        "gates": gates, "promotable": promotable,
        "promotion_note": ("G7 is frozen false for candle-based fills: ST1 can be reported "
                           "but never promoted on this evidence alone"),
        "skips": dict(skipped),
        "trades": graded,
    }


def st2_event_pair_arb(series, meta):
    snaps = list(csv.DictReader(open(os.path.join(DATA, "liquidity_snapshots.csv"))))
    by_cap_event = defaultdict(list)
    for r in snaps:
        if r.get("event_ticker") and r.get("series_ticker") in GAME_SERIES:
            by_cap_event[(r["capture_ts"], r["event_ticker"])].append(r)
    graded, open_trades = [], []
    skipped = defaultdict(int)
    costs_seen = []
    for (cap_ts, event), rows in sorted(by_cap_event.items()):
        tickers = {r["ticker"] for r in rows}
        if len(tickers) != 2:
            skipped["not_exactly_two_markets"] += 1
            continue
        if len(rows) != 2:
            skipped["duplicate_snapshot_rows"] += 1
            continue
        legs = []
        ok = True
        for r in rows:
            try:
                ask = float(r["yes_ask"])
                size = float(r["yes_ask_size"])
            except (TypeError, ValueError):
                ok = False
                break
            if ask <= 0 or ask >= 1 or size < 1:
                ok = False
                break
            legs.append((r, ask, size))
        if not ok:
            skipped["missing_ask_or_size"] += 1
            continue
        (rA, askA, sizeA), (rB, askB, sizeB) = legs
        cost = askA + askB + fee(askA) + fee(askB)
        costs_seen.append(round(cost, 6))
        if cost > 1 - 0.01:
            skipped["no_arb_after_fees"] += 1
            continue
        size = int(min(10, math.floor(sizeA), math.floor(sizeB)))
        if size < 1:
            skipped["size_lt_1"] += 1
            continue
        resA = _result_of(rA["ticker"])
        resB = _result_of(rB["ticker"])
        row = {"capture_ts": int(cap_ts), "capture_gen": cap_ts and None,
               "event_ticker": event, "league": rA.get("league"),
               "leg_a": rA["ticker"], "leg_b": rB["ticker"],
               "ask_a": askA, "ask_b": askB, "size": size,
               "cost_with_fees": round(cost, 6),
               "locked_profit_per_contract": round(1 - cost, 6),
               "api_market_url": rA.get("api_market_url"),
               "size_source": "capture liquidity book (verified, G7)"}
        if resA in ("yes", "no") and resB in ("yes", "no"):
            pnl = 0.0
            for ask, res in ((askA, resA), (askB, resB)):
                f = fee(ask, size)
                payoff = 1.0 * size if res == "yes" else 0.0
                pnl += payoff - ask * size - f
            row["pnl"] = round(pnl, 6)
            row["result_a"], row["result_b"] = resA, resB
            graded.append(row)
        else:
            open_trades.append(row)
    n = len(graded)
    net = round(sum(t["pnl"] for t in graded), 6)
    ci95 = bootstrap_ci([t["pnl"] for t in graded], pct=(5, 100)) if graded else None
    ci99 = bootstrap_ci([t["pnl"] for t in graded], pct=(1, 100)) if graded else None
    half = WINDOW_MID
    ha = [t for t in graded if t["capture_ts"] < half]
    hb = [t for t in graded if t["capture_ts"] >= half]
    pos = [t for t in graded if t["pnl"] > 0]
    pos_lg = defaultdict(float)
    for t in pos:
        pos_lg[t["league"] or "unknown"] += t["pnl"]
    total_pos = sum(pos_lg.values())
    top_share = (max(pos_lg.values()) / total_pos) if total_pos > 0 else None
    gates = {
        "G1_n": {"pass": n >= 10, "value": n, "need": ">=10 graded"},
        "G2_pnl": {"pass": net > 0, "value": net, "need": ">0 after fees"},
        "G3_bootstrap95": {"pass": bool(ci95 and ci95[0] > 0), "value": ci95,
                           "need": "95% bootstrap lower bound > 0"},
        "G4_split": {"pass": bool(ha and hb and sum(t["pnl"] for t in ha) >= 0 and
                                  sum(t["pnl"] for t in hb) >= 0),
                     "value": {"half_a": round(sum(t["pnl"] for t in ha), 6),
                               "half_b": round(sum(t["pnl"] for t in hb), 6)},
                     "need": "both capture halves >= 0"},
        "G5_concentration": {"pass": bool(top_share is None or top_share <= 0.80),
                             "value": None if top_share is None else round(top_share, 4),
                             "need": "no league > 80% of positive PnL"},
        "G6_bonferroni": {"pass": bool(ci99 and ci99[0] > 0), "value": ci99,
                          "need": "Bonferroni (k=5) lower bound > 0"},
        "G7_size": {"pass": True, "value": "sizes from capture book",
                    "need": "missing book -> no fill (structural)"},
    }
    promotable = all(g["pass"] for g in gates.values())
    return {
        "statement": ("Two-outcome game event: simultaneous YES asks sum below $1 minus "
                      "fees -> riskless locked payoff (frozen prereg ST2_event_pair_arb)."),
        "status": "evaluated",
        "pair_snapshots_evaluated": len(costs_seen),
        "rule_fired": len(graded) + len(open_trades),
        "min_cost_with_fees_observed": min(costs_seen) if costs_seen else None,
        "threshold": 0.99,
        "candidates": len(graded) + len(open_trades),
        "n_graded": n, "n_open": len(open_trades),
        "net_pnl_usd": net,
        "locked_profit_sum_usd": round(sum(t["locked_profit_per_contract"] * t["size"]
                                           for t in graded + open_trades), 6),
        "ci95_mean_pnl": ci95, "ci99_bonferroni": ci99,
        "gates": gates, "promotable": promotable,
        "skips": dict(skipped),
        "trades": graded, "open_trades": open_trades,
        "window_split_ts": WINDOW_MID,
    }


def _result_of(tk):
    # capture resolutions.csv first, then panel meta, then marketlab
    path = os.path.join(DATA, "resolutions.csv")
    if not hasattr(_result_of, "cache"):
        _result_of.cache = {}
        for row in csv.DictReader(open(path)):
            _result_of.cache[row["ticker"]] = row.get("result")
        meta_path = os.path.join(DATA, "panel_meta.json")
        if os.path.exists(meta_path):
            for tk2, m in json.load(open(meta_path)).items():
                _result_of.cache.setdefault(tk2, m.get("result"))
        ml_path = os.path.join(ROOT, "data", "marketlab", "resolutions.json")
        if os.path.exists(ml_path):
            for tk2, m in (json.load(open(ml_path)).get("markets") or {}).items():
                _result_of.cache.setdefault(tk2, m.get("result"))
    return _result_of.cache.get(tk)


# ---------------------------------------------------------------- audit A5

def _official_rows():
    out = []
    nba = json.load(open(os.path.join(ROOT, "data", "results", "nba_results_web.json")))
    for r in nba.get("rows", []):
        out.append({"league": "nba", "date": r.get("date"),
                    "teams": [r.get("home_team"), r.get("away_team")],
                    "winner_code": (r.get("home_team") if (r.get("home_final") or 0) > (r.get("away_final") or 0)
                                    else r.get("away_team")),
                    "source": r.get("schedule_source") or "https://www.nba.com/games",
                    "retrieved_at": r.get("retrieved_at"), "sha256": r.get("games_page_sha256"),
                    "file": "data/results/nba_results_web.json"})
    nfl = json.load(open(os.path.join(ROOT, "data", "results", "nfl_results_web.json")))
    for r in nfl.get("rows", []):
        out.append({"league": "nfl", "date": r.get("date"),
                    "teams": [r.get("home"), r.get("home_short"), r.get("visitor"), r.get("visitor_short")],
                    "winner": (r.get("home") if (r.get("home_final") or 0) > (r.get("visitor_final") or 0)
                               else r.get("visitor")),
                    "source": r.get("schedule_source") or r.get("pdf_source_url"),
                    "retrieved_at": r.get("retrieved_at"), "sha256": r.get("pdf_sha256"),
                    "file": "data/results/nfl_results_web.json"})
    ncaa = json.load(open(os.path.join(ROOT, "data", "results", "ncaa_results_web.json")))
    for r in ncaa.get("rows", []):
        out.append({"league": r.get("league"), "date": r.get("date"),
                    "teams": [r.get("home_team"), r.get("away_team")],
                    "winner": (r.get("home_team") if (r.get("home_final") or 0) > (r.get("away_final") or 0)
                               else r.get("away_team")),
                    "source": r.get("schedule_source") or r.get("box_source_url"),
                    "retrieved_at": r.get("retrieved_at"), "sha256": r.get("box_sha256"),
                    "file": "data/results/ncaa_results_web.json"})
    return out


def _kalshi_date(event_ticker: str):
    # KXNBAGAME-26DEC16LALMIN -> 2026-12-16  (format: YY + MON + DD)
    parts = event_ticker.split("-")
    if len(parts) < 2 or len(parts[1]) < 6:
        return None
    yy, mon, dd = parts[1][:2], parts[1][2:5], parts[1][5:7]
    months = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
              "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
    if mon.upper() not in months or not dd.isdigit() or not yy.isdigit():
        return None
    return f"20{yy}-{months[mon.upper()]:02d}-{int(dd):02d}"


def a5_resolution_crosscheck():
    rows = [r for r in csv.DictReader(open(os.path.join(DATA, "resolutions.csv")))
            if r.get("series_ticker") in GAME_SERIES and r.get("result") in ("yes", "no")]
    by_event = defaultdict(list)
    for r in rows:
        by_event[r["event_ticker"]].append(r)
    official = _official_rows()
    results = []
    agree = disagree = unmatched = 0
    for event, legs in sorted(by_event.items()):
        date = _kalshi_date(event)
        if len(legs) != 2 or not date:
            results.append({"event_ticker": event, "status": "unmatched",
                            "reason": f"{len(legs)} legs or unparsable date"})
            unmatched += 1
            continue
        names = []
        for leg in legs:
            title = leg.get("title") or ""
            if not title.endswith(" wins"):
                names = []
                break
            names.append(title[:-5])
        if len(names) != 2:
            results.append({"event_ticker": event, "status": "unmatched",
                            "reason": "title does not end with ' wins'"})
            unmatched += 1
            continue
        lg = legs[0].get("league")
        off_lg = {"nba": "nba", "ncaawb": "ncaab_w", "ncaamb": "ncaab_m",
                  "ncaaf": "ncaaf", "nfl": "nfl"}.get(lg)
        # frozen rule: same league + same date + BOTH Kalshi team names present
        # exactly in the official row's team fields; no fuzzy matching.
        cands = []
        for o in official:
            if o["date"] != date:
                continue
            if lg == "nba":
                if o["league"] != "nba":
                    continue
                teamset = {t for t in (o.get("teams") or []) if t}
            else:
                if o["league"] != off_lg:
                    continue
                teamset = {t for t in (o.get("teams") or []) if t}
            if set(names) <= teamset:
                cands.append(o)
        if len(cands) != 1:
            if not cands:
                same_date = [o for o in official
                             if o["date"] == date and
                             (o["league"] == (off_lg if lg != "nba" else "nba"))]
                if not same_date:
                    reason = ("no official row for this league+date (collector coverage "
                              "or freshness gap)")
                else:
                    reason = ("official row(s) exist for league+date but Kalshi team "
                              "names are not exactly present (truncated display names "
                              "or spelling mismatch; fuzzy matching forbidden)")
            else:
                reason = f"{len(cands)} official candidates (ambiguous)"
            results.append({"event_ticker": event, "date": date,
                            "kalshi_teams": names, "league": lg,
                            "status": "unmatched", "reason": reason})
            unmatched += 1
            continue
        off = cands[0]
        winner = off.get("winner") or off.get("winner_code")
        per_leg = []
        for leg in legs:
            yes_team = (leg.get("title") or "")[:-5]
            expected = "yes" if winner == yes_team else "no"
            per_leg.append({"ticker": leg["ticker"], "title": leg.get("title"),
                            "kalshi_result": leg.get("result"),
                            "expected_result": expected,
                            "agree": expected == leg.get("result"),
                            "api_market_url": leg.get("api_market_url")})
        ev_agree = all(p["agree"] for p in per_leg)
        agree += ev_agree
        disagree += (not ev_agree)
        results.append({
            "event_ticker": event, "date": date, "league": lg,
            "kalshi_teams": names,
            "official_row": {"teams": off.get("teams"), "winner": winner,
                             "date": off.get("date"),
                             "source": off.get("source"), "file": off.get("file"),
                             "retrieved_at": off.get("retrieved_at"),
                             "sha256": off.get("sha256")},
            "legs": per_leg, "status": "agree" if ev_agree else "disagree",
        })
    return {
        "statement": ("Exchange yes/no vs official final score; exact date + exact name "
                      "matching only, ambiguous -> unmatched (frozen A5 rule)."),
        "events_total": len(by_event),
        "events_agree": agree, "events_disagree": disagree, "events_unmatched": unmatched,
        "rows": results,
        "status": "evaluated",
        "sources": ["data/results/nba_results_web.json", "data/results/nfl_results_web.json",
                    "data/results/ncaa_results_web.json",
                    "research_432106bb/data/resolutions.csv (exchange, api_market_url per row)"],
    }


# ---------------------------------------------------------------- main

def main() -> int:
    prereg_sha = _sha(PREREG)
    amend_sha = _sha(AMENDMENT)
    series, meta, stats = load_series()

    h1, h1_rows = h1_convergence(series, meta)
    h2, h2_rows = h2_volatility(series, meta)
    h3, _ = h3_spread(series, meta)
    h4, _ = h4_jumps(series, meta)
    st1 = st1_late_drift(series, meta)
    st2 = st2_event_pair_arb(series, meta)
    a5 = a5_resolution_crosscheck()

    panel_summary = json.load(open(os.path.join(DATA, "panel_summary.json")))
    fetched_manifest_path = os.path.join(DATA, "fetched", "manifest.json")
    fetched = json.load(open(fetched_manifest_path)) if os.path.exists(fetched_manifest_path) else None

    doc = {
        "schema": "review_432106bb/1",
        "session": "arena/432106bb-zencoryx3",
        "generated_at": _now(),
        "data_class": "LIVE (committed captures + official public demo GETs) + OBSERVED official finals",
        "prereg": {"file": "research_432106bb/PREREG_432106bb.json", "sha256": prereg_sha,
                   "amendment": "research_432106bb/AMENDMENT_A1_432106bb.json",
                   "amendment_sha256": amend_sha,
                   "frozen_before_outcome_computation": True},
        "fee_model": {"formula": "0.07 * C * p * (1-p) dollars, rounded up to centicent",
                      "source_url": FEE_URL,
                      "in_repo": "marketlab/fees.py"},
        "sources": [
            {"name": "Kalshi sports captures (15 committed versions)",
             "path": "docs/data/kalshi_sports.json",
             "url": panel_summary["provenance"][0]["url"] if panel_summary.get("provenance") else None,
             "commits": [p["commit"] for p in panel_summary.get("provenance", [])],
             "sha256": [p["raw_sha256"] for p in panel_summary.get("provenance", [])],
             "retrieved_window": panel_summary.get("provenance", [{}])[0].get("generated_at"),
             "data_class": "LIVE"},
            {"name": "A1-U2 candle fetch (official public demo endpoint)",
             "path": "research_432106bb/data/fetched/",
             "url": fetched["endpoint"] if fetched else None,
             "generated_at": fetched["generated_at"] if fetched else None,
             "files": len(fetched["files"]) if fetched else 0,
             "points": fetched.get("points") if fetched else 0,
             "sha256": [f["sha256"] for f in (fetched or {}).get("files", [])][:20],
             "data_class": "LIVE"},
            {"name": "marketlab committed candle backfill (read-only)",
             "path": "data/marketlab/candles/",
             "url": "https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks",
             "data_class": "RECORDED-REPLAY inputs (read-only reuse)"},
            {"name": "official league finals (audit only)",
             "paths": ["data/results/nba_results_web.json", "data/results/nfl_results_web.json",
                       "data/results/ncaa_results_web.json"],
             "urls": ["https://www.nba.com/games", "https://www.nfl.com/schedule",
                      "https://www.ncaa.com/scoreboard"],
             "data_class": "OBSERVED (official, per-row source_url + sha256)"},
        ],
        "panel": {**{k: panel_summary[k] for k in
                     ("captures_used", "panel_points_unique", "tickers_in_panel",
                      "tickers_with_result", "resolutions_rows", "liquidity_snapshots",
                      "jumps_rows", "panel_t_min", "panel_t_max", "data_class")},
                  "merge_stats": stats,
                  "fetched_points": (fetched or {}).get("points", 0)},
        "hypotheses": {"H1_convergence": h1, "H2_volatility_decay": h2,
                       "H3_spread_time": h3, "H4_jump_timing": h4},
        "strategies": {"ST1_late_drift": st1, "ST2_event_pair_arb": st2},
        "audit": {"A5_resolution_crosscheck": a5},
        "statistics": {"bootstrap_replicates": BOOT, "seed": SEED,
                       "bonferroni_family_k": 5, "alpha_per_test": 0.01},
        "limitations": [
            "Candle-based fills carry no book size: every ST1 fill is size_unverified and "
            "G7 keeps ST1 unpromotable by construction (frozen rule).",
            "Capture-panel far windows are shallow because committed captures begin "
            "2026-12-17; amendment A1-U3 narrows H1's far window for observability only.",
            "No DraftKings feed is used anywhere in this study (F-02); nothing here is a pick.",
            "Demo-exchange microstructure may differ from the real exchange; results are "
            "RECORDED/LIVE-capture analysis, not a track record.",
            "The chat-pasted Ed25519 key is treated as compromised and is never used here.",
        ],
        "promotion_rule_note": ("A strategy is published as promising only if every frozen "
                                "gate passes; otherwise tested-and-not-promoted or insufficient. "
                                "Nothing here is betting advice."),
    }
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w") as fh:
        json.dump(doc, fh, indent=1, sort_keys=False)
    print(json.dumps({
        "generated_at": doc["generated_at"],
        "H1": h1.get("status"), "H2": h2.get("status"), "H3": h3.get("status"),
        "H4": h4.get("status"),
        "ST1": {"n": st1["n_trades"], "net": st1["net_pnl_usd"], "promotable": st1["promotable"]},
        "ST2": {"graded": st2["n_graded"], "open": st2["n_open"], "net": st2["net_pnl_usd"],
                "promotable": st2["promotable"]},
        "A5": {k: a5[k] for k in ("events_total", "events_agree", "events_disagree", "events_unmatched")},
    }, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
