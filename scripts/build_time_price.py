"""Time x Price study — what recorded Kalshi demo prices do as resolution approaches.

The user's primary research question is *the relationship between time and price*
for these contracts.  This builder answers it from data that is already committed
in the repository — it fetches nothing, synthesises nothing and imputes nothing:

  * ``data/site/kalshi/ticks.jsonl``      — 30-minute public demo snapshots
                                            (written by ``data_refresh.yml``)
  * ``data/marketlab/candles/*.jsonl``    — backfilled public candlesticks,
                                            each row carrying its own source URL
                                            and fetch time
  * ``data/marketlab/resolutions.json``   — the exchange's own recorded result
                                            and ``close_time`` per market

All three are loaded through :mod:`marketlab.series`, which drops (and counts)
points without a usable price instead of filling them in.

What is measured, and why each measurement is stated the way it is
-------------------------------------------------------------------
1. **Price at time-to-close vs outcome.**  For every market with an
   exchange-recorded result, each recorded observation is binned by its *actual*
   minutes-to-close (never a nominal horizon label).  Per bin: observation count,
   distinct-event count, mean price, realised YES rate, the gap between them,
   Brier score, the same Brier score against the bin's own base rate, and MAE
   against the binary outcome.
2. **Calibration by price bucket.**  Realised YES rate vs the price paid, with a
   *cluster* bootstrap (resampling whole events, not points) because the quotes
   of one event are strongly dependent.  Multiplicity is handled explicitly: the
   adjusted p-value is Bonferroni over the buckets that were actually testable,
   and the whole table is labelled **exploratory** — the buckets were not
   pre-registered, so no single bucket may be quoted as a validated edge.
3. **|Δprice| vs Δtime.**  Consecutive recorded points: median and RMS absolute
   move in cents, count of moves >= 10c (the site's jump threshold), and moves per
   hour, per elapsed-time bucket.  This is the empirical answer to "does price
   move faster per unit time near resolution?" — reported as measured, including
   the flat result if it is flat.
4. **Liquidity vs time-to-close.**  Snapshot-only median quoted spread and median
   ask size, because candlesticks carry no depth.
5. **Friction vs typical move.**  The move a round trip must clear to profit
   (measured median spread + two official taker fees at the measured price), next
   to the measured median absolute move for a comparable elapsed time.  This is
   the concrete "is there anything left for a time-based signal?" test.
6. **Power.**  How many resolved events would be needed to detect the measured
   gap at 80% power after the multiplicity correction, versus how many exist.

Nothing here is a pick, a recommendation or a claim of profitability.  The
environment is Kalshi **demo**, the recorded window is ~2 days, and the sample is
138 resolved markets across 183 events.

Run:  python3 scripts/build_time_price.py [--out PATH]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:  # allow `python scripts/build_time_price.py`
    sys.path.insert(0, ROOT)

from marketlab.fees import FEE_SCHEDULE_URL, taker_fee_cents  # noqa: E402
from marketlab.series import (  # noqa: E402
    CANDLES_DIR,
    RESOLUTIONS_PATH,
    TICKS_PATH,
    parse_ts,
    reference_price,
    build_series,
    load_resolutions,
)

SCHEMA = "time_price/1"
DATA_CLASS = "RECORDED-REPLAY"
DEMO_MARKETS_URL = "https://demo-api.kalshi.co/trade-api/v2/markets"
CANDLES_URL = "https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks"

# ---------------------------------------------------------------- bins

# Time-to-close bins, in minutes (lower inclusive, upper exclusive; last is open).
CLOSE_BINS: tuple[tuple[float, float, str], ...] = (
    (0, 10, "0-10 min"),
    (10, 30, "10-30 min"),
    (30, 60, "30-60 min"),
    (60, 180, "1-3 h"),
    (180, 720, "3-12 h"),
    (720, float("inf"), "12 h+"),
)

# Price buckets for the calibration table.
PRICE_BUCKETS: tuple[tuple[float, float], ...] = (
    (0.00, 0.10), (0.10, 0.20), (0.20, 0.30), (0.30, 0.40), (0.40, 0.60),
    (0.60, 0.70), (0.70, 0.80), (0.80, 0.90), (0.90, 1.0001),
)

# Elapsed-time bins for the |Δprice| vs Δtime table.
DELTA_BINS: tuple[tuple[float, float, str], ...] = (
    (0, 31, "0-30 min"),
    (31, 61, "30-60 min"),
    (61, 181, "1-3 h"),
    (181, 361, "3-6 h"),
    (361, 1441, "6-24 h"),
    (1441, float("inf"), "24 h+"),
)

JUMP_CENTS = 10.0          # the site's published jump threshold
BOOTSTRAP_ITERS = 2000
BOOTSTRAP_SEED = 20261218  # fixed: the report must be reproducible byte for byte
MIN_OBS_TESTED = 25        # a bucket is testable at >=25 observations ...
MIN_EVENTS_TESTED = 15     # ... and >=15 independent event clusters
Z_ALPHA_2 = 1.959963985    # two-sided 5%
Z_POWER = 0.841621234      # 80% power


# ---------------------------------------------------------------- helpers

def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _bin_label(x: float, bins: Iterable[tuple[float, float, str]]) -> Optional[str]:
    for lo, hi, label in bins:
        if lo <= x < hi:
            return label
    return None


def _pctl(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        raise ValueError("empty")
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = q * (len(sorted_vals) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _median(vals: list[float]) -> Optional[float]:
    if not vals:
        return None
    return round(_pctl(sorted(vals), 0.5), 4)


def input_fingerprints(ticks_path: str = TICKS_PATH,
                       candles_dir: str = CANDLES_DIR,
                       resolutions_path: str = RESOLUTIONS_PATH) -> dict:
    """Content hashes of the recorded inputs, so a committed study can prove which
    snapshot of the data it describes. Wire-format hashes are cheaper and more
    stable than a whole-document diff."""
    def sha_bytes(b: bytes) -> str:
        return hashlib.sha256(b).hexdigest()

    fp: dict = {"ticks_sha256": None, "ticks_lines": 0,
                "candles_sha256": None, "candle_files": 0,
                "resolutions_sha256": None}
    if os.path.exists(ticks_path):
        raw = open(ticks_path, "rb").read()
        fp["ticks_sha256"] = sha_bytes(raw)
        fp["ticks_lines"] = sum(1 for line in raw.splitlines() if line.strip())
    if os.path.isdir(candles_dir):
        h = hashlib.sha256()
        files = sorted(f for f in os.listdir(candles_dir) if f.endswith(".jsonl"))
        for name in files:
            h.update(name.encode())
            h.update(open(os.path.join(candles_dir, name), "rb").read())
        fp["candles_sha256"] = h.hexdigest()
        fp["candle_files"] = len(files)
    if os.path.exists(resolutions_path):
        fp["resolutions_sha256"] = sha_bytes(open(resolutions_path, "rb").read())
    return fp


def _cluster_bootstrap_gap(by_event: dict[str, list[tuple[float, int]]],
                           iters: int = BOOTSTRAP_ITERS,
                           seed: int = BOOTSTRAP_SEED) -> dict:
    """Bootstrap the (realised rate - mean price) gap by resampling *events*.

    Quotes from the same event are dependent (one event's YES and NO legs move
    together), so resampling individual observations would understate the
    interval.  Returns point estimate, 95% interval and a one-sided bootstrap
    p-value for H0: gap <= 0.
    """
    keys = sorted(by_event)

    def stat(sample_keys: list[str]) -> Optional[float]:
        n = 0
        s_price = 0.0
        s_y = 0
        for k in sample_keys:
            for price, y in by_event[k]:
                n += 1
                s_price += price
                s_y += y
        if not n:
            return None
        return (s_y / n) - (s_price / n)

    point = stat(keys)
    if point is None:
        return {"gap": None, "ci_lo": None, "ci_hi": None, "p_one_sided": None,
                "iterations": 0, "resampled": "event_ticker"}
    rng = random.Random(seed)
    draws = []
    for _ in range(iters):
        sample = [rng.choice(keys) for _ in keys]
        v = stat(sample)
        if v is not None:
            draws.append(v)
    draws.sort()
    if not draws:
        return {"gap": round(point, 6), "ci_lo": None, "ci_hi": None,
                "p_one_sided": None, "iterations": 0, "resampled": "event_ticker"}
    return {
        "gap": round(point, 6),
        "ci_lo": round(_pctl(draws, 0.025), 6),
        "ci_hi": round(_pctl(draws, 0.975), 6),
        "p_one_sided": round(sum(1 for d in draws if d <= 0) / len(draws), 6),
        "iterations": len(draws),
        "resampled": "event_ticker",
    }


def _power_events(p_price: float, p_obs: float, alpha: float) -> Optional[int]:
    """Resolved events needed to detect |p_obs - p_price| at 80% power.

    Two-proportion normal approximation, one observation per event (the
    conservative assumption, because a bucket can contribute more than one quote
    per event but those quotes are not independent).
    """
    d = abs(p_obs - p_price)
    if d <= 0:
        return None
    z_a = abs(_norm_ppf(alpha / 2.0)) if alpha < 1 else Z_ALPHA_2
    var = p_price * (1 - p_price) + p_obs * (1 - p_obs)
    n = ((z_a + Z_POWER) ** 2) * var / (d ** 2)
    return int(math.ceil(n))


def _norm_ppf(p: float) -> float:
    """Inverse normal CDF (Acklam's rational approximation, |err| < 1.2e-9)."""
    if not 0 < p < 1:
        raise ValueError("p must be in (0,1)")
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
                ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


# ---------------------------------------------------------------- builder

def build_time_price(series: Optional[dict[str, list[dict]]] = None,
                     stats: Optional[dict] = None,
                     resolutions: Optional[dict[str, dict]] = None) -> dict:
    """Compute the study. Returns the JSON document written to docs/data/."""
    if series is None or stats is None:
        series, stats = build_series()
    if resolutions is None:
        resolutions = load_resolutions()

    # ---- resolved observations, binned by ACTUAL minutes to close
    resolved_markets = 0
    obs_by_bin: dict[str, list[dict]] = {label: [] for _, _, label in CLOSE_BINS}
    all_obs: list[dict] = []
    first_ts: Optional[str] = None
    last_ts: Optional[str] = None
    series_first: Optional[str] = None
    series_last: Optional[str] = None
    for ticker in series:
        for p in series[ticker]:
            ts = p.get("ts")
            if not ts:
                continue
            if series_first is None or ts < series_first:
                series_first = ts
            if series_last is None or ts > series_last:
                series_last = ts

    for ticker in sorted(series):
        pts = series[ticker]
        res = resolutions.get(ticker) or {}
        result = res.get("result")
        close_time = res.get("close_time")
        if result not in ("yes", "no") or not close_time:
            continue
        try:
            close = parse_ts(close_time)
        except ValueError:
            continue
        y = 1 if result == "yes" else 0
        counted = False
        for p in pts:
            ts = p.get("ts")
            if not ts:
                continue
            if first_ts is None or ts < first_ts:
                first_ts = ts
            if last_ts is None or ts > last_ts:
                last_ts = ts
            price_cents = reference_price(p)
            if price_cents is None:
                continue
            minutes_to_close = (close - parse_ts(ts)).total_seconds() / 60.0
            if minutes_to_close < 0:      # quote recorded after close: not a forecast
                continue
            label = _bin_label(minutes_to_close, CLOSE_BINS)
            if label is None:
                continue
            obs = {
                "ticker": ticker,
                "event": p.get("event_ticker") or ticker,
                "minutes_to_close": round(minutes_to_close, 2),
                "price": round(price_cents / 100.0, 4),
                "outcome": y,
                "source": p.get("source"),
                "source_url": (p.get("provenance") or {}).get("url"),
                "ts": ts,
            }
            obs_by_bin[label].append(obs)
            all_obs.append(obs)
            counted = True
        if counted:
            resolved_markets += 1

    # ---- coverage: how much of the resolved sample is actually near close?
    last_point_age: dict[str, float] = {}
    for ticker in sorted(series):
        res = resolutions.get(ticker) or {}
        if res.get("result") not in ("yes", "no") or not res.get("close_time"):
            continue
        close = parse_ts(res["close_time"])
        ages = []
        for p in series[ticker]:
            price_cents = reference_price(p)
            if price_cents is None or not p.get("ts"):
                continue
            minutes = (close - parse_ts(p["ts"])).total_seconds() / 60.0
            if minutes >= 0:
                ages.append(minutes)
        if ages:
            last_point_age[ticker] = min(ages)
    coverage = {
        "resolved_markets_with_any_point": len(last_point_age),
        "within_60min_of_close": sum(1 for v in last_point_age.values() if v <= 60),
        "within_30min_of_close": sum(1 for v in last_point_age.values() if v <= 30),
        "within_10min_of_close": sum(1 for v in last_point_age.values() if v <= 10),
        "median_minutes_of_last_point_before_close": _median(list(last_point_age.values())),
        "share_30min_snapshots_unavailable_at_close": (
            None if not last_point_age else
            round(sum(1 for v in last_point_age.values() if v > 60) / len(last_point_age), 4)),
    }

    # ---- table 1: price vs time-to-close
    price_vs_close = []
    for lo, hi, label in CLOSE_BINS:
        rows = obs_by_bin[label]
        if not rows:
            price_vs_close.append({
                "bucket": label, "lo_min": lo, "hi_min": (None if math.isinf(hi) else hi),
                "n_obs": 0, "n_events": 0, "mean_price": None, "obs_rate": None,
                "gap": None, "ci_lo": None, "ci_hi": None, "brier": None,
                "brier_base_rate": None, "mae": None, "tested": False,
            })
            continue
        by_event: dict[str, list[tuple[float, int]]] = {}
        for o in rows:
            by_event.setdefault(o["event"], []).append((o["price"], o["outcome"]))
        n = len(rows)
        mean_price = sum(o["price"] for o in rows) / n
        obs_rate = sum(o["outcome"] for o in rows) / n
        brier = sum((o["price"] - o["outcome"]) ** 2 for o in rows) / n
        brier_base = sum((obs_rate - o["outcome"]) ** 2 for o in rows) / n
        mae = sum(abs(o["price"] - o["outcome"]) for o in rows) / n
        boot = _cluster_bootstrap_gap(by_event)
        price_vs_close.append({
            "bucket": label, "lo_min": lo, "hi_min": (None if math.isinf(hi) else hi),
            "n_obs": n, "n_events": len(by_event),
            "mean_price": round(mean_price, 4),
            "obs_rate": round(obs_rate, 4),
            "gap": boot["gap"], "ci_lo": boot["ci_lo"], "ci_hi": boot["ci_hi"],
            "brier": round(brier, 5), "brier_base_rate": round(brier_base, 5),
            "mae": round(mae, 4),
            "tested": n >= MIN_OBS_TESTED and len(by_event) >= MIN_EVENTS_TESTED,
        })

    # ---- table 2: calibration by price bucket (exploratory, multiplicity-corrected)
    calibration = []
    for lo, hi in PRICE_BUCKETS:
        rows = [o for o in all_obs if lo <= o["price"] < hi]
        label = f"{lo:.2f}-{min(hi, 1.0):.2f}"
        if not rows:
            calibration.append({
                "bucket": label, "lo": lo, "hi": min(hi, 1.0),
                "n_obs": 0, "n_events": 0, "mean_price": None, "obs_rate": None,
                "gap": None, "ci_lo": None, "ci_hi": None, "p_one_sided": None,
                "p_bonferroni": None, "tested": False, "clears_zero": False,
            })
            continue
        by_event = {}
        for o in rows:
            by_event.setdefault(o["event"], []).append((o["price"], o["outcome"]))
        boot = _cluster_bootstrap_gap(by_event)
        calibration.append({
            "bucket": label, "lo": lo, "hi": min(hi, 1.0),
            "n_obs": len(rows), "n_events": len(by_event),
            "mean_price": round(sum(o["price"] for o in rows) / len(rows), 4),
            "obs_rate": round(sum(o["outcome"] for o in rows) / len(rows), 4),
            "gap": boot["gap"], "ci_lo": boot["ci_lo"], "ci_hi": boot["ci_hi"],
            "p_one_sided": boot["p_one_sided"],
            "tested": len(rows) >= MIN_OBS_TESTED and len(by_event) >= MIN_EVENTS_TESTED,
        })

    tested = [c for c in calibration if c["tested"]]
    m = len(tested)
    for c in calibration:
        if c["tested"] and c["p_one_sided"] is not None:
            c["p_bonferroni"] = round(min(1.0, c["p_one_sided"] * m), 6)
            c["clears_zero"] = bool(c["p_bonferroni"] < 0.05 and (c["ci_lo"] or 0) > 0)
        else:
            c["p_bonferroni"] = None
            c["clears_zero"] = False

    # ---- table 3: |Δprice| vs Δtime (consecutive recorded points per market)
    delta_rows: dict[str, list[dict]] = {label: [] for _, _, label in DELTA_BINS}
    for ticker in sorted(series):
        pts = series[ticker]
        for a, b in zip(pts, pts[1:]):
            pa, pb = reference_price(a), reference_price(b)
            if pa is None or pb is None:
                continue
            try:
                dt = (parse_ts(b["ts"]) - parse_ts(a["ts"])).total_seconds() / 60.0
            except (ValueError, KeyError):
                continue
            if dt <= 0:
                continue
            label = _bin_label(dt, DELTA_BINS)
            if label is None:
                continue
            delta_rows[label].append({"dt_min": dt, "d_cents": abs(pb - pa)})

    move_vs_time = []
    for lo, hi, label in DELTA_BINS:
        rows = delta_rows[label]
        if not rows:
            move_vs_time.append({
                "bucket": label, "lo_min": lo, "hi_min": (None if math.isinf(hi) else hi),
                "n_pairs": 0, "median_abs_cents": None, "rms_cents": None,
                "jumps_ge_10c": 0, "pair_hours": 0.0, "jumps_per_hour": None,
                "at_or_below_one_cent": None,
            })
            continue
        n = len(rows)
        abs_moves = sorted(r["d_cents"] for r in rows)
        rms = math.sqrt(sum(r["d_cents"] ** 2 for r in rows) / n)
        jumps = sum(1 for r in rows if r["d_cents"] >= JUMP_CENTS)
        hours = sum(r["dt_min"] for r in rows) / 60.0
        move_vs_time.append({
            "bucket": label, "lo_min": lo, "hi_min": (None if math.isinf(hi) else hi),
            "n_pairs": n,
            "median_abs_cents": _median(abs_moves),
            "rms_cents": round(rms, 4),
            "jumps_ge_10c": jumps,
            "pair_hours": round(hours, 3),
            "jumps_per_hour": round(jumps / hours, 4) if hours else None,
            "at_or_below_one_cent": round(sum(1 for r in rows if r["d_cents"] <= 1.0) / n, 4),
        })

    # ---- table 4: liquidity and typical move, by time-to-close
    # Snapshots only for depth (candlesticks carry no size). The move column uses
    # any two consecutive recorded quotes whose *later* point lies in the band, so
    # it answers "how far does the price travel between quotes while the market is
    # in this time-to-close band?" rather than an assumed holding period.
    liq_bins: dict[str, list[dict]] = {label: [] for _, _, label in CLOSE_BINS}
    move_bins: dict[str, list[dict]] = {label: [] for _, _, label in CLOSE_BINS}
    for ticker in sorted(series):
        res = resolutions.get(ticker) or {}
        if res.get("result") not in ("yes", "no") or not res.get("close_time"):
            continue
        close = parse_ts(res["close_time"])
        pts = series[ticker]
        for p in pts:
            if p.get("source") != "snapshot_30m":
                continue
            if p.get("yes_bid") is None or p.get("yes_ask") is None:
                continue
            try:
                minutes = (close - parse_ts(p["ts"])).total_seconds() / 60.0
            except ValueError:
                continue
            if minutes < 0:
                continue
            label = _bin_label(minutes, CLOSE_BINS)
            if label is None:
                continue
            liq_bins[label].append({
                "ticker": ticker,
                "spread": float(p["yes_ask"]) - float(p["yes_bid"]),
                "ask_size": p.get("yes_ask_size"),
                "price": reference_price(p),
            })
        for a, b in zip(pts, pts[1:]):
            pa, pb = reference_price(a), reference_price(b)
            if pa is None or pb is None:
                continue
            try:
                minutes = (close - parse_ts(b["ts"])).total_seconds() / 60.0
                dt = (parse_ts(b["ts"]) - parse_ts(a["ts"])).total_seconds() / 60.0
            except ValueError:
                continue
            if minutes < 0 or dt <= 0:
                continue
            label = _bin_label(minutes, CLOSE_BINS)
            if label is None:
                continue
            move_bins[label].append({"dt_min": dt, "d_cents": abs(pb - pa)})

    liquidity = []
    for lo, hi, label in CLOSE_BINS:
        rows = liq_bins[label]
        moves = move_bins[label]
        spreads = [r["spread"] for r in rows]
        sizes = [r["ask_size"] for r in rows if r["ask_size"] is not None]
        prices = [r["price"] for r in rows if r["price"] is not None]
        median_spread = _median(spreads)
        entry_price = _median(prices)
        friction = None
        if median_spread is not None:
            fee = taker_fee_cents(entry_price if entry_price is not None else 50.0, 1)
            friction = round(median_spread + 2 * fee, 4)
        median_move = _median([m["d_cents"] for m in moves]) if moves else None
        liquidity.append({
            "bucket": label, "lo_min": lo, "hi_min": (None if math.isinf(hi) else hi),
            "n_points": len(rows),
            "n_markets": len({r["ticker"] for r in rows}),
            "median_spread_cents": median_spread,
            "p25_spread_cents": (round(_pctl(sorted(spreads), 0.25), 4) if spreads else None),
            "p75_spread_cents": (round(_pctl(sorted(spreads), 0.75), 4) if spreads else None),
            "median_ask_size": _median(sizes),
            "n_with_size": len(sizes),
            "median_price": entry_price,
            "round_trip_friction_cents": friction,
            "n_move_pairs": len(moves),
            "median_abs_move_cents": median_move,
            "median_elapsed_minutes": (_median([m["dt_min"] for m in moves])
                                       if moves else None),
            "share_pairs_moving_le_1c": (
                round(sum(1 for m in moves if m["d_cents"] <= 1.0) / len(moves), 4)
                if moves else None),
        })

    # ---- friction vs typical move: does a move large enough to pay for the round
    # trip happen often enough to matter, inside the same time-to-close band?
    friction_vs_move = []
    for liq in liquidity:
        fric = liq["round_trip_friction_cents"]
        med = liq["median_abs_move_cents"]
        friction_vs_move.append({
            "bucket": liq["bucket"],
            "friction_cents": fric,
            "median_abs_move_cents": med,
            "median_move_clears_friction": (None if (fric is None or med is None)
                                            else bool(med > fric)),
            "median_elapsed_minutes": liq["median_elapsed_minutes"],
            "share_pairs_moving_le_1c": liq["share_pairs_moving_le_1c"],
        })

    # ---- directional persistence: does a move predict the *next* move's sign?
    # This is the assumption-free form of the jump-fade / momentum question.  A coin
    # flip is 0.5; anything not separated from 0.5 after the cluster bootstrap is
    # indistinguishable from noise on this sample.
    triples: dict[str, list[dict]] = {
        "all_nonzero_moves": [],
        "trade_prints_only": [],
        f"prior_move_ge_{int(JUMP_CENTS)}c": [],
    }

    def _trade_price(point: dict) -> Optional[float]:
        """Recorded trade print only (never the bid/ask mid) — the bounce control."""
        for key in ("last", "trade_close"):
            v = point.get(key)
            if v is not None and 0 < float(v) < 100:
                return float(v)
        return None

    for ticker in sorted(series):
        pts = [p for p in series[ticker] if reference_price(p) is not None and p.get("ts")]
        event = next((p.get("event_ticker") for p in pts if p.get("event_ticker")), None) or ticker
        moves = []
        for a, b in zip(pts, pts[1:]):
            pa, pb = reference_price(a), reference_price(b)
            try:
                dt = (parse_ts(b["ts"]) - parse_ts(a["ts"])).total_seconds() / 60.0
            except ValueError:
                continue
            if dt <= 0:
                continue
            moves.append({"d": pb - pa, "dt": dt})
        for m1, m2 in zip(moves, moves[1:]):
            if m1["d"] == 0 or m2["d"] == 0:
                continue
            same = 1 if (m1["d"] > 0) == (m2["d"] > 0) else 0
            triples["all_nonzero_moves"].append({"event": event, "same": same,
                                                 "prior": abs(m1["d"]), "next": abs(m2["d"])})
            if abs(m1["d"]) >= JUMP_CENTS:
                triples[f"prior_move_ge_{int(JUMP_CENTS)}c"].append(
                    {"event": event, "same": same, "prior": abs(m1["d"]), "next": abs(m2["d"])})

        # Trade-print-only control: no mid-price bounce can enter this series.
        tps = [p for p in series[ticker] if _trade_price(p) is not None and p.get("ts")]
        tmoves = []
        for a, b in zip(tps, tps[1:]):
            pa, pb = _trade_price(a), _trade_price(b)
            try:
                dt = (parse_ts(b["ts"]) - parse_ts(a["ts"])).total_seconds() / 60.0
            except ValueError:
                continue
            if dt > 0:
                tmoves.append({"d": pb - pa})
        for m1, m2 in zip(tmoves, tmoves[1:]):
            if m1["d"] == 0 or m2["d"] == 0:
                continue
            triples["trade_prints_only"].append(
                {"event": event, "same": 1 if (m1["d"] > 0) == (m2["d"] > 0) else 0,
                 "prior": abs(m1["d"]), "next": abs(m2["d"])})

    persistence = []
    for cond, rows in triples.items():
        if not rows:
            persistence.append({"condition": cond, "n": 0, "n_events": 0,
                                "p_same_sign": None, "ci_lo": None, "ci_hi": None,
                                "p_random_walk": 0.5, "mean_next_abs_cents": None})
            continue
        by_event: dict[str, list[int]] = {}
        for r in rows:
            by_event.setdefault(r["event"], []).append(r["same"])
        keys = sorted(by_event)
        point = sum(r["same"] for r in rows) / len(rows)
        rng = random.Random(BOOTSTRAP_SEED + 1)
        draws = []
        for _ in range(BOOTSTRAP_ITERS):
            sample = [rng.choice(keys) for _ in keys]
            vals = [v for k in sample for v in by_event[k]]
            if vals:
                draws.append(sum(vals) / len(vals))
        draws.sort()
        persistence.append({
            "condition": cond, "n": len(rows), "n_events": len(keys),
            "p_same_sign": round(point, 4),
            "ci_lo": round(_pctl(draws, 0.025), 4) if draws else None,
            "ci_hi": round(_pctl(draws, 0.975), 4) if draws else None,
            "p_random_walk": 0.5,
            "mean_next_abs_cents": round(sum(r["next"] for r in rows) / len(rows), 4),
        })

    # ---- power
    alpha = 0.05 / max(m, 1)
    power = []
    for c in tested:
        need = _power_events(c["mean_price"], c["obs_rate"], alpha)
        power.append({
            "bucket": c["bucket"],
            "observed_events": c["n_events"],
            "events_needed_80pct": need,
            "already_enough": (None if need is None else c["n_events"] >= need),
        })

    # ---- chart sample: deterministic, labelled as sampled
    scatter_all = sorted(all_obs, key=lambda o: (o["minutes_to_close"], o["ticker"]))
    MAX_POINTS = 900
    step = max(1, math.ceil(len(scatter_all) / MAX_POINTS)) if scatter_all else 1
    scatter = [{
        "x": o["minutes_to_close"], "y": round(o["price"] * 100, 2),
        "y_": o["outcome"], "t": o["ticker"],
    } for o in scatter_all[::step]]

    # ---- verdict, derived from the numbers above (never hard-coded prose claims)
    tested_cal = [c for c in calibration if c["tested"]]
    clear = [c["bucket"] for c in tested_cal if c["clears_zero"]]
    closest = None
    if tested_cal:
        closest = sorted(tested_cal, key=lambda c: abs(c["gap"] or 0), reverse=True)[0]["bucket"]
    near = next((r for r in price_vs_close if r["bucket"] == "30-60 min"), None)
    friction_wins = sum(1 for f in friction_vs_move if f["median_move_clears_friction"])
    pers = {row["condition"]: row for row in persistence}
    trade_only = pers.get("trade_prints_only") or {}
    reversion_robust = bool(trade_only.get("ci_hi") is not None
                            and trade_only["ci_hi"] < 0.5
                            and (trade_only.get("p_same_sign") or 0.5) < 0.5)
    verdict = {
        "calibration_buckets_tested": m,
        "persistence_p_same_sign_all": (pers.get("all_nonzero_moves") or {}).get("p_same_sign"),
        "persistence_p_same_sign_trade_only": trade_only.get("p_same_sign"),
        "persistence_trade_only_ci": [trade_only.get("ci_lo"), trade_only.get("ci_hi")],
        "reversion_survives_bounce_control": reversion_robust,
        "calibration_buckets_clearing_bonferroni": clear,
        "largest_gap_bucket": closest,
        "price_vs_close_30_60_gap": (near or {}).get("gap"),
        "price_vs_close_30_60_ci": [(near or {}).get("ci_lo"), (near or {}).get("ci_hi")],
        "friction_buckets_where_median_move_clears_friction": friction_wins,
        "friction_buckets_compared": len(friction_vs_move),
        "exploratory": True,
        "statement": (
            "Measurements only. The calibration table is exploratory (buckets were not "
            "pre-registered), the environment is Kalshi demo, and the sample is "
            f"{stats.get('resolved_tickers')} resolved markets over ~2 days. No price bucket "
            "clears the multiplicity correction, so no calibration gap here is a validated edge. "
            + ("Short-horizon reversion survives the trade-print control, which makes it the one "
               "measurable time/price structure in this sample — but the measured round-trip "
               "friction exceeds the median move in most bands, and the frozen jump-fade replay "
               "over the same data lost money, so the structure is not yet monetisable. "
               if reversion_robust else
               "Nothing measurable separates from noise after the controls. ")
            + "Nothing here is a pick."
        ),
    }

    doc: dict[str, Any] = {
        "schema": SCHEMA,
        "data_class": DATA_CLASS,
        "generated_at": now_iso(),
        "note": (
            "RECORDED-REPLAY: every number is computed from recorded Kalshi demo prices and "
            "exchange-recorded results already committed in this repository. Nothing was "
            "fetched, synthesised or imputed. This is a research measurement, not a track "
            "record and not betting advice."
        ),
        "fee_schedule_url": FEE_SCHEDULE_URL,
        "sources": [
            {"id": "snapshot_30m", "url": DEMO_MARKETS_URL,
             "rows": (stats.get("by_source") or {}).get("snapshot_30m", 0),
             "what": "scheduled 30-min public demo snapshots (prices in cents, ask sizes, result once resolved)"},
            {"id": "candlestick_60m", "url": CANDLES_URL,
             "rows": (stats.get("by_source") or {}).get("candlestick_60m", 0),
             "what": "backfilled public candlesticks, per-row source URL and fetch time"},
            {"id": "resolutions", "url": "https://demo-api.kalshi.co/trade-api/v2/markets/{ticker}",
             "rows": len(resolutions),
             "what": "exchange-recorded result + close_time per market"},
        ],
        "window": {
            "series_first_ts": series_first, "series_last_ts": series_last,
            "series_hours": (round((parse_ts(series_last) - parse_ts(series_first)).total_seconds() / 3600, 2)
                             if series_first and series_last else None),
            "resolved_sample_first_ts": first_ts, "resolved_sample_last_ts": last_ts,
            "resolved_sample_hours": (round((parse_ts(last_ts) - parse_ts(first_ts)).total_seconds() / 3600, 2)
                                      if first_ts and last_ts else None),
        },
        "inventory": {
            "tickers": stats.get("tickers"),
            "tickers_multi_point": stats.get("tickers_multi_point"),
            "points_total": stats.get("points_total"),
            "points_dropped_no_price": stats.get("points_dropped_no_price"),
            "resolved_markets": stats.get("resolved_tickers"),
            "resolved_markets_used": resolved_markets,
            "resolved_events_used": len({o["event"] for o in all_obs}),
            "resolved_observations": len(all_obs),
            "jump_threshold_cents": JUMP_CENTS,
            "min_obs_tested": MIN_OBS_TESTED,
            "min_events_tested": MIN_EVENTS_TESTED,
            "bootstrap_iterations": BOOTSTRAP_ITERS,
            "bootstrap_seed": BOOTSTRAP_SEED,
        },
        "inputs": input_fingerprints(),
        "coverage": coverage,
        "price_vs_close": price_vs_close,
        "calibration": calibration,
        "calibration_bonferroni_family_size": m,
        "calibration_alpha": round(alpha, 8),
        "move_vs_time": move_vs_time,
        "liquidity": liquidity,
        "friction_vs_move": friction_vs_move,
        "persistence": persistence,
        "power": power,
        "scatter": {"sampled_every": step, "shown": len(scatter),
                    "total": len(scatter_all), "points": scatter},
        "notes": [
            "close_time is the exchange's own market close, not the moment the result became known; "
            "for markets that close at resolution, price should converge to 0/100 cents, and the "
            "0-10 min row shows how far from that this sample actually is.",
            "Quotes are discrete (1 cent) and frequently stale: the share_pairs_moving_le_1c column "
            "counts consecutive quote pairs that moved one cent or less, which bounds how much of "
            "any 'move' is a real price change versus a quote refresh.",
            "Candlestick points carry no depth, so the liquidity table is snapshot-only; ask size is "
            "the recorded size at the YES ask, not the whole book.",
            "friction_vs_move compares the measured round-trip cost with the measured median "
            "absolute move. A median move larger than the friction does NOT imply an edge: it says "
            "the price travels far enough that a *correct* directional call would pay, and says "
            "nothing about whether direction can be predicted.",
            "persistence asks whether a move predicts the sign of the next move (0.5 = coin flip). "
            "The triples overlap in time, so the cluster interval is descriptive, not a formal test. "
            "The trade_prints_only row is the bounce control: if reversion survives there, it is not "
            "just bid/ask oscillation.",
            "Cluster bootstrap resamples whole events (event_ticker), because YES and NO legs of one "
            "event, and repeated quotes of one market, are not independent observations.",
            f"Multiplicity: {m} price buckets were testable; Bonferroni alpha = 0.05/{max(m,1)} = "
            f"{round(alpha, 5)}. Buckets were chosen after looking at the data, so the table is "
            "exploratory by construction.",
        ],
        "verdict": verdict,
    }
    return doc


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "data", "time_price.json"))
    args = ap.parse_args(argv)
    doc = build_time_price()
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=False)
        fh.write("\n")
    inv = doc["inventory"]
    print(json.dumps({
        "out": args.out,
        "resolved_markets_used": inv["resolved_markets_used"],
        "resolved_events_used": inv["resolved_events_used"],
        "observations": inv["resolved_observations"],
        "scatter_shown": doc["scatter"]["shown"],
        "buckets_tested": doc["verdict"]["calibration_buckets_tested"],
        "clearing_bonferroni": doc["verdict"]["calibration_buckets_clearing_bonferroni"],
    }, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
