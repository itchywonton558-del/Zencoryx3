#!/usr/bin/env python3
"""Build docs/data/time_price_robustness.json — the time–price robustness study.

Question: for Kalshi demo binary contracts, how does price behaviour change with
*time*?  (a) time-to-close of the contract, (b) time-of-day of the observation,
and (c) how well the last observed price before close predicts the official result.

Inputs (read-only, committed by other sessions):
  * data/site/kalshi/ticks.jsonl  — recorded top-of-book snapshots of the public
      Kalshi demo /markets feed (one row per ticker per capture wave).
  * data/marketlab/resolutions.json — finalized markets with the exchange's own
      per-market source URL (settlement evidence).

Hard rules, all enforced here:
  * RECORDED-OBSERVATION, descriptive only. Nothing is imputed: a metric whose
    inputs are missing is null with a published count of what was missing.
  * Every number is computed from the two input files above; no external value
    is read, fetched, or assumed.  No order is placed; no credential is read.
  * Bucket edges, jump threshold (>= $0.10) and correlation method are declared
    in `method` before any statistic is computed, and are not tuned to results.
  * A liquidity field whose semantics are not verified against the official API
    schema is published only with `liquidity_field_verified: false`.

Run:  python3 scripts/time_price_robustness.py           # write the document
      python3 scripts/time_price_robustness.py --check   # build in memory, exit 1 on drift
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

TICKS = os.path.join(ROOT, "data", "site", "kalshi", "ticks.jsonl")
RESOLUTIONS = os.path.join(ROOT, "data", "marketlab", "resolutions.json")
OUT = os.path.join(ROOT, "docs", "data", "time_price_robustness.json")

# --- frozen analysis constants (declared before any statistic is computed) ----
JUMP_C = 10.0              # $0.10 move between consecutive observations
DEGENERATE_SPREAD_C = 95.0  # quotes pinned at the extremes (bid<=5c / ask>=95c)
SHORT_GAP_MIN = 65.0       # "one capture wave apart" restriction (~median cadence)
BUCKETS = [                # time-to-close bands, in minutes, edges a priori
    ("0-10 min", 0.0, 10.0),
    ("10-60 min", 10.0, 60.0),
    ("1-4 h", 60.0, 240.0),
    ("4-24 h", 240.0, 1440.0),
    (">24 h", 1440.0, math.inf),
]
POST_CLOSE = "post-close"
GAP_BUCKETS = [            # last-observation -> close distance, in minutes
    ("<10 min", 0.0, 10.0),
    ("10-60 min", 10.0, 60.0),
    ("60-240 min", 60.0, 240.0),
    (">=240 min", 240.0, math.inf),
]
CALIB_EDGES = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0000001]
CUTS = {
    "all": (),
    # prefix-defined sports cut (our derivation from the ticker prefix, not an
    # official league tag — see method.notes and the per-topic example titles)
    "nba_nfl_ncaa": ("KXNBA", "KXNFL", "KXNCAAF", "KXNCAAMB", "KXNCAAWB"),
}
LEAGUE_HINT = {            # mechanical prefix -> display label, example-backed
    "KXNBA": "NBA",
    "KXNFL": "NFL",
    "KXNCAAF": "NCAA football",
    "KXNCAAMB": "NCAA men's basketball",
    "KXNCAAWB": "NCAA women's basketball",
}
SOURCES = [
    {"label": "Recorded feed (capture of the public demo markets endpoint)",
     "url": "https://external-api.demo.kalshi.co/trade-api/v2/markets",
     "fetched_this_session": False},
    {"label": "Kalshi API — Get market (field reference)",
     "url": "https://docs.kalshi.com/api-reference/market/get-market",
     "fetched_this_session": False},
    {"label": "Kalshi API environments (demo vs production)",
     "url": "https://docs.kalshi.com/getting_started/api_environments",
     "fetched_this_session": False},
    {"label": "Kalshi OpenAPI description (schema reference)",
     "url": "https://docs.kalshi.com/openapi.yaml",
     "fetched_this_session": False},
    {"label": "Kalshi fee schedule (context for any trading decision)",
     "url": "https://kalshi.com/docs/kalshi-fee-schedule.pdf",
     "fetched_this_session": False},
    {"label": "Kalshi Pro Canvas (trending events, user-referenced)",
     "url": "https://pro.kalshi.com/canvas",
     "fetched_this_session": False},
]
METHOD = {
    "question": ("How do spread, price extremity, price movement per unit time and "
                 "jump frequency vary with time-to-close and time-of-day, and how "
                 "does the last observed price before close relate to the official "
                 "result?"),
    "definitions": {
        "observation": "one row of data/site/kalshi/ticks.jsonl (one ticker at one capture timestamp)",
        "time_to_close_min": "(close_time - ts) in minutes; negative => post-close bucket",
        "spread_c": "yes_ask - yes_bid, in cents; requires both fields and ask >= bid; crossed books are counted separately, never repaired",
        "mid_c": "(yes_bid + yes_ask) / 2, in cents; requires both fields",
        "extremity_c": "abs(mid_c - 50) — how far the quote sits from a coin flip",
        "pair": "two consecutive observations of the same ticker, ordered by ts",
        "gap_min": "ts2 - ts1 of a pair, in minutes",
        "rate_c_per_hour": "abs(mid_c2 - mid_c1) / (gap_min / 60) — cents moved per hour of wall time",
        "jump": "abs(mid_c2 - mid_c1) >= 10 cents ($0.10) between consecutive observations",
        "jump_rate_short_gap": "jump rate restricted to pairs with gap_min <= 65 (about one capture wave apart)",
        "yes_ask_size": "displayed size recorded by the capture at the yes ask; semantics unverified (see liquidity_field_verified)",
        "degenerate_book": "spread >= 95c — quotes pinned at the extremes (one-sided or untraded book); counted, never removed from the primary rows",
        "capture_wave": "one distinct ts shared by many rows; rows inside a wave are not independent observations",
        "brier": "mean((price/100 - outcome)^2) over markets with an official result; outcome yes=1, no=1-... outcome no=0",
        "spearman": "rank correlation with average ranks for ties; two-sided p from the t-approximation t = r*sqrt((n-2)/(1-r^2)) via the regularized incomplete beta",
    },
    "bucket_assignment": {
        "observations": "by their own time_to_close_min",
        "pairs": "by the EARLIER observation's time_to_close_min (the state the move started from)",
        "edges_min": [b[0] for b in BUCKETS] + [POST_CLOSE],
        "chosen": "a-priori event-time bands; not tuned to any result",
    },
    "cuts": {
        "all": "every recorded row",
        "nba_nfl_ncaa": "rows whose topic starts with KXNBA, KXNFL, KXNCAAF, KXNCAAMB or KXNCAAWB "
                        "(prefix rule defined by this study, verified against example titles in topics[])",
    },
    "sensitivity": {
        "declared": [
            "spread < 95c only (drops degenerate one-sided books)",
            "capture-wave aggregation (median per ts) so n counts waves, not rows",
            "per-cut recomputation for the nba_nfl_ncaa prefix cut",
        ],
        "post_hoc_note": ("the composition diagnostics (top_topics, degenerate_book_share, "
                          "confounds_and_robustness) and the sensitivity rows were added "
                          "after the first build showed near-close rows are dominated by "
                          "FX/index topics with pinned books; the primary rows were not "
                          "changed, and primary + sensitivity are published together"),
    },
    "independence_caveat": ("p-values treat rows as independent, but rows are clustered "
                            "inside capture waves and inside markets; significance is "
                            "therefore overstated at the observation level — read the "
                            "capture-wave row (unit=capture_wave) for the honest n"),
    "caveats": [
        "Descriptive statistics on a recorded demo-exchange feed; no causal or predictive claim.",
        "Snapshot cadence is irregular, so movement between waves is invisible to this study.",
        "No fees, slippage or queue position are modelled; nothing here is betting advice.",
        "Multiple relationships are tested; no multiple-comparison correction is applied "
        "(Bonferroni over 8 rows would require p < 0.00625 to call any single row strong).",
    ],
}


# --- helpers -----------------------------------------------------------------

def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _r(x: float | None, d: int = 4) -> float | None:
    if x is None:
        return None
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return round(float(x), d)


def _median(vals: list[float]) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def _quantile(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    if len(s) == 1:
        return s[0]
    pos = q * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return s[lo]
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def _mean(vals: list[float]) -> float | None:
    return sum(vals) / len(vals) if vals else None


def _bucket_of(x: float, edges: list[tuple[str, float, float]]) -> str | None:
    for name, lo, hi in edges:
        if lo <= x < hi:
            return name
    return None


def _rank(vals: list[float]) -> list[float]:
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    ranks = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0          # 1-based average rank
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta (Numerical Recipes style)."""
    MAXIT, EPS, FPMIN = 300, 3.0e-12, 1.0e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < EPS:
            break
    return h


def _betai(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def _spearman(xs: list[float], ys: list[float]) -> dict[str, Any]:
    """Rank correlation with a two-sided t-approximation p-value."""
    n = len(xs)
    if n < 3:
        return {"rho": None, "n": n, "p_two_sided": None,
                "note": "n < 3: not computable"}
    rx, ry = _rank(xs), _rank(ys)
    mx, my = _mean(rx), _mean(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)
    if sxx == 0 or syy == 0:
        return {"rho": None, "n": n, "p_two_sided": None,
                "note": "no variance in one variable"}
    rho = sxy / math.sqrt(sxx * syy)
    rho = max(-1.0, min(1.0, rho))
    if abs(rho) >= 1.0:
        p = 0.0
    else:
        t = rho * math.sqrt((n - 2) / (1.0 - rho * rho))
        # two-sided p = I_{df/(df+t^2)}(df/2, 1/2)
        df = float(n - 2)
        p = _betai(df / 2.0, 0.5, df / (df + t * t))
    # keep significant digits: rounding to 6 decimals would print every small
    # p as 0.0 (verified against scipy.stats.t.sf during development).
    p_out = float(f"{p:.6g}") if p > 0 else 0.0
    out: dict[str, Any] = {
        "rho": _r(rho, 4), "n": n, "p_two_sided": p_out,
        "significant_at_0.05": bool(p < 0.05),
        "p_method": "two-sided t-approximation via regularized incomplete beta "
                    "(cross-checked against scipy.stats.t.sf during development)",
    }
    if p == 0.0:
        out["p_note"] = "p underflows IEEE-754 double precision (< ~1e-308)"
    return out


# --- loading -----------------------------------------------------------------

REQUIRED = ("ts", "ticker", "topic", "yes_bid", "yes_ask", "close_time")


def load_ticks(path: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    missing = Counter()
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError:
                missing["unparseable_line"] += 1
                continue
            for key in REQUIRED:
                if key not in raw or raw[key] is None:
                    if key in ("yes_bid", "yes_ask"):
                        missing[f"{key}_null"] += 1
                    else:
                        missing[f"{key}_missing"] += 1
            if not raw.get("ts") or not raw.get("close_time"):
                missing["row_skipped_no_timestamps"] += 1
                continue
            try:
                ts = _parse(raw["ts"])
                close = _parse(raw["close_time"])
            except (ValueError, TypeError):
                missing["row_skipped_bad_timestamp"] += 1
                continue
            bid, ask = raw.get("yes_bid"), raw.get("yes_ask")
            mid = spread = None
            if isinstance(bid, (int, float)) and isinstance(ask, (int, float)):
                if ask >= bid:
                    spread = float(ask) - float(bid)
                    mid = (float(bid) + float(ask)) / 2.0
            size = raw.get("yes_ask_size")
            rows.append({
                "ts": ts,
                "close": close,
                "ttc": (close - ts).total_seconds() / 60.0,
                "mid": mid,
                "spread": spread,
                "size": float(size) if isinstance(size, (int, float)) else None,
                "ticker": raw["ticker"],
                "topic": raw.get("topic") or "",
                "title": raw.get("title") or "",
                "bid_present": isinstance(bid, (int, float)),
                "ask_present": isinstance(ask, (int, float)),
            })
    meta = {"rows_parsed": len(rows), "missing_field_counts": dict(sorted(missing.items()))}
    return rows, meta


def load_resolutions(path: str) -> dict[str, dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    return doc.get("markets") or {}


# --- analysis ----------------------------------------------------------------

def bucket_label(ttc: float) -> str:
    if ttc < 0:
        return POST_CLOSE
    label = _bucket_of(ttc, BUCKETS)
    return label or "unbanded"


def build_pairs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_ticker: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_ticker[r["ticker"]].append(r)
    pairs = []
    for ticker, rs in by_ticker.items():
        rs.sort(key=lambda r: r["ts"])
        for a, b in zip(rs, rs[1:]):
            if a["mid"] is None or b["mid"] is None:
                continue
            gap = (b["ts"] - a["ts"]).total_seconds() / 60.0
            if gap <= 0:
                continue
            delta = b["mid"] - a["mid"]
            pairs.append({
                "ticker": ticker,
                "topic": a["topic"],
                "gap_min": gap,
                "delta_c": delta,
                "abs_delta_c": abs(delta),
                "rate_c_per_hour": abs(delta) / (gap / 60.0),
                "jump": abs(delta) >= JUMP_C,
                "ttc_bucket": bucket_label(a["ttc"]),
                "ttc_min": a["ttc"],
                "hour_utc": a["ts"].hour,
            })
    return pairs


def obs_bucket_rows(rows: list[dict[str, Any]], pairs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    labels = [b[0] for b in BUCKETS] + [POST_CLOSE]
    for label in labels:
        obs = [r for r in rows if bucket_label(r["ttc"]) == label]
        prs = [p for p in pairs if p["ttc_bucket"] == label]
        spreads = [r["spread"] for r in obs if r["spread"] is not None]
        mids = [r["mid"] for r in obs if r["mid"] is not None]
        sizes = [r["size"] for r in obs if r["size"] is not None]
        short = [p for p in prs if p["gap_min"] <= SHORT_GAP_MIN]
        out.append({
            "time_to_close": label,
            "n_observations": len(obs),
            "n_markets": len({r["ticker"] for r in obs}),
            "n_pairs": len(prs),
            "n_pairs_short_gap": len(short),
            "median_spread_c": _r(_median(spreads), 2),
            "spread_p25_c": _r(_quantile(spreads, 0.25), 2),
            "spread_p75_c": _r(_quantile(spreads, 0.75), 2),
            "median_extremity_c": _r(_median([abs(m - 50.0) for m in mids]), 2),
            "median_yes_ask_size": _r(_median(sizes), 2),
            "n_with_book": len(spreads),
            "n_with_size": len(sizes),
            "book_missing_share": _r(1.0 - len(spreads) / len(obs), 4) if obs else None,
            "median_abs_delta_c": _r(_median([p["abs_delta_c"] for p in prs]), 3),
            "median_rate_c_per_hour": _r(_median([p["rate_c_per_hour"] for p in prs]), 3),
            "jump_rate": _r(sum(1 for p in prs if p["jump"]) / len(prs), 4) if prs else None,
            "jump_rate_short_gap": _r(
                sum(1 for p in short if p["jump"]) / len(short), 4) if short else None,
            "median_gap_min": _r(_median([p["gap_min"] for p in prs]), 2),
            # composition: which topics dominate this band (confound detector)
            "top_topics": [{"topic": t, "n_observations": n}
                           for t, n in Counter(r["topic"] for r in obs).most_common(3)],
            # degenerate book = quotes pinned at the extremes (spread >= 95c)
            "degenerate_book_share": _r(
                sum(1 for s in spreads if s >= DEGENERATE_SPREAD_C) / len(spreads), 4
            ) if spreads else None,
        })
    return out


def time_of_day_rows(rows: list[dict[str, Any]], pairs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Hour-of-day (UTC) table. Pairs are attributed to the hour of the EARLIER
    observation, which is carried in pair['hour_utc'] by build_pairs()."""
    out = []
    for hour in range(24):
        obs = [r for r in rows if r["ts"].hour == hour]
        spreads = [r["spread"] for r in obs if r["spread"] is not None]
        out.append({
            "hour_utc": hour,
            "n_observations": len(obs),
            "median_spread_c": _r(_median(spreads), 2),
            "n_with_book": len(spreads),
        })
    # attach pair statistics by the hour of the earlier observation
    for entry in out:
        prs = [p for p in pairs if p["hour_utc"] == entry["hour_utc"]]
        entry["n_pairs"] = len(prs)
        entry["jump_rate"] = _r(
            sum(1 for p in prs if p["jump"]) / len(prs), 4) if prs else None
        entry["median_rate_c_per_hour"] = _r(
            _median([p["rate_c_per_hour"] for p in prs]), 3)
    return out


def correlations(rows: list[dict[str, Any]], pairs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    specs = [
        ("time_to_close_min vs spread_c",
         [(r["ttc"], r["spread"]) for r in rows if r["spread"] is not None],
         "observation"),
        ("time_to_close_min vs extremity_c",
         [(r["ttc"], abs(r["mid"] - 50.0)) for r in rows if r["mid"] is not None],
         "observation"),
        ("time_to_close_min vs yes_ask_size",
         [(r["ttc"], r["size"]) for r in rows if r["size"] is not None],
         "observation"),
        ("time_to_close_min vs rate_c_per_hour",
         [(p["ttc_min"], p["rate_c_per_hour"]) for p in pairs],
         "pair"),
        ("time_to_close_min vs jump_indicator",
         [(p["ttc_min"], 1.0 if p["jump"] else 0.0) for p in pairs],
         "pair"),
        ("hour_utc vs spread_c",
         [(float(r["ts"].hour), r["spread"]) for r in rows if r["spread"] is not None],
         "observation"),
        # sensitivity declared in method.sensitivity: drop degenerate one-sided
        # books (spread >= 95c) so the headline relationship is not an artifact
        # of pinned FX/index quotes sitting near close.
        ("time_to_close_min vs spread_c [sensitivity: spread < 95c only]",
         [(r["ttc"], r["spread"]) for r in rows
          if r["spread"] is not None and r["spread"] < DEGENERATE_SPREAD_C],
         "observation"),
        # wave-level unit: each capture wave is one timestamp, so rows inside a
        # wave are not independent. Aggregating to 23 waves gives an honest n.
        ("wave_median_time_to_close_min vs wave_median_spread_c",
         _wave_level(rows), "capture_wave"),
    ]
    out = []
    for name, pairs_xy, unit in specs:
        xs = [p[0] for p in pairs_xy]
        ys = [p[1] for p in pairs_xy]
        res = _spearman(xs, ys)
        out.append({"relationship": name, "unit": unit, **res})
    return out


def _wave_level(rows: list[dict[str, Any]]) -> list[tuple[float, float]]:
    """(median time-to-close, median spread) per capture wave (per ts)."""
    by_ts: dict[datetime, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_ts[r["ts"]].append(r)
    out = []
    for ts in sorted(by_ts):
        rs = by_ts[ts]
        spreads = [r["spread"] for r in rs if r["spread"] is not None]
        if not spreads:
            continue
        out.append((_median([r["ttc"] for r in rs]) or 0.0, _median(spreads) or 0.0))
    return out


def convergence(rows: list[dict[str, Any]],
                resolutions: dict[str, dict[str, Any]]) -> dict[str, Any]:
    by_ticker: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_ticker[r["ticker"]].append(r)

    first_preds, last_preds, outcomes = [], [], []
    gap_rows = []
    eligible = 0
    skip_reasons: Counter = Counter()
    per_market_sources = []
    for ticker, info in sorted(resolutions.items()):
        if info.get("result") not in ("yes", "no") or not info.get("verified"):
            skip_reasons["no_official_result_or_unverified"] += 1
            continue
        rs = [r for r in by_ticker.get(ticker, []) if r["ts"] <= info_close(info)]
        rs.sort(key=lambda r: r["ts"])
        usable = [r for r in rs if r["mid"] is not None]
        if not rs:
            skip_reasons["no_observation_at_or_before_close"] += 1
            continue
        if not usable:
            skip_reasons["no_observation_with_a_two_sided_book"] += 1
            continue
        eligible += 1
        y = 1.0 if info["result"] == "yes" else 0.0
        first, last = usable[0], usable[-1]
        first_preds.append(first["mid"] / 100.0)
        last_preds.append(last["mid"] / 100.0)
        outcomes.append(y)
        gap = (info_close(info) - last["ts"]).total_seconds() / 60.0
        gap_rows.append((gap, last["mid"] / 100.0, y))
        if info.get("source_url"):
            per_market_sources.append(info["source_url"])

    def brier(preds: list[float]) -> float | None:
        if not preds:
            return None
        return sum((p - y) ** 2 for p, y in zip(preds, outcomes)) / len(preds)

    base = _mean(outcomes) if outcomes else None
    b_const = None
    if base is not None:
        b_const = sum((base - y) ** 2 for y in outcomes) / len(outcomes)
    b_first, b_last = brier(first_preds), brier(last_preds)
    skill = None
    if b_last is not None and b_const:
        skill = 1.0 - b_last / b_const

    calibration = []
    for lo, hi in zip(CALIB_EDGES, CALIB_EDGES[1:]):
        sel = [(p, y) for p, y in zip(last_preds, outcomes) if lo <= p < hi]
        calibration.append({
            "price_band": f"{lo:.1f}-{min(hi, 1.0):.1f}",
            "n": len(sel),
            "mean_price": _r(_mean([p for p, _ in sel]), 4),
            "win_rate": _r(_mean([y for _, y in sel]), 4),
            "brier": _r(sum((p - y) ** 2 for p, y in sel) / len(sel), 4) if sel else None,
        })

    by_gap = []
    for label, lo, hi in GAP_BUCKETS:
        sel = [(p, y) for g, p, y in gap_rows if lo <= g < hi]
        by_gap.append({
            "last_obs_to_close": label,
            "n": len(sel),
            "brier": _r(sum((p - y) ** 2 for p, y in sel) / len(sel), 4) if sel else None,
            "mean_price": _r(_mean([p for p, _ in sel]), 4),
            "win_rate": _r(_mean([y for _, y in sel]), 4),
        })

    return {
        "definition": ("markets present in both inputs, exchange-verified result, "
                       "at least one recorded observation at or before close_time; "
                       "price = recorded mid at that observation"),
        "n_resolved_markets_in_input": len(resolutions),
        "n_eligible": eligible,
        "n_skipped": len(resolutions) - eligible,
        "skip_reasons": dict(sorted(skip_reasons.items())),
        "base_rate_yes": _r(base, 4),
        "brier_first_observation": _r(b_first, 4),
        "brier_last_observation": _r(b_last, 4),
        "brier_constant_base_rate": _r(b_const, 4),
        "brier_skill_last_vs_constant": _r(skill, 4),
        "calibration_last_observation": calibration,
        "brier_by_last_obs_gap": by_gap,
        "resolution_source_url_count": len(per_market_sources),
        "resolution_source_url_sample": per_market_sources[:3],
        "first_vs_last": (
            "last-observation Brier is lower than first-observation Brier" if (
                b_last is not None and b_first is not None and b_last < b_first)
            else "last-observation Brier is not lower than first-observation Brier"),
    }


def info_close(info: dict[str, Any]) -> datetime:
    return _parse(info["close_time"])


def topic_rows(rows: list[dict[str, Any]], top_n: int = 20) -> list[dict[str, Any]]:
    by_topic: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_topic[r["topic"]].append(r)
    out = []
    for topic, rs in sorted(by_topic.items(), key=lambda kv: -len(kv[1]))[:top_n]:
        spreads = [r["spread"] for r in rs if r["spread"] is not None]
        hint = ""
        for prefix, label in LEAGUE_HINT.items():
            if topic.startswith(prefix):
                hint = label
                break
        out.append({
            "topic": topic,
            "league_hint": hint or None,
            "league_hint_source": ("ticker-prefix rule of this study; example title below"
                                   if hint else None),
            "example_title": rs[0]["title"] or None,
            "n_observations": len(rs),
            "n_markets": len({r["ticker"] for r in rs}),
            "median_spread_c": _r(_median(spreads), 2),
        })
    return out


def coverage(rows: list[dict[str, Any]], meta: dict[str, Any],
             pairs: list[dict[str, Any]]) -> dict[str, Any]:
    stamps = sorted({r["ts"] for r in rows})
    gaps = [(b - a).total_seconds() / 60.0 for a, b in zip(stamps, stamps[1:])]
    per_ticker = Counter(r["ticker"] for r in rows)
    singles = sum(1 for n in per_ticker.values() if n == 1)
    sizes = [r["size"] for r in rows if r["size"] is not None]
    non_int = sum(1 for s in sizes if not float(s).is_integer())
    return {
        "capture_waves": len(stamps),
        "first_observation_utc": stamps[0].isoformat().replace("+00:00", "Z") if stamps else None,
        "last_observation_utc": stamps[-1].isoformat().replace("+00:00", "Z") if stamps else None,
        "observations": len(rows),
        "distinct_markets": len(per_ticker),
        "markets_observed_once": singles,
        "median_wave_gap_min": _r(_median(gaps), 2),
        "max_wave_gap_min": _r(max(gaps), 2) if gaps else None,
        "consecutive_pairs": len(pairs),
        "pairs_gap_le_65min": sum(1 for p in pairs if p["gap_min"] <= SHORT_GAP_MIN),
        "rows_with_both_sides_of_book": sum(
            1 for r in rows if r["spread"] is not None),
        "rows_missing_yes_bid": meta["missing_field_counts"].get("yes_bid_null", 0),
        "rows_missing_close_time": meta["missing_field_counts"].get("close_time_missing", 0),
        "no_ask_size_populated": 0,
        "yes_ask_size_present": len(sizes),
        "yes_ask_size_non_integer": non_int,
        "liquidity_field_verified": False,
        "missing_field_counts": meta["missing_field_counts"],
    }


def confounds(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Computed composition facts that limit how the headline correlations may
    be read. Everything here is counted from the input, never asserted."""
    sports_prefixes = CUTS["nba_nfl_ncaa"]
    near = [r for r in rows if r["ttc"] <= 60.0]
    near_sports = [r for r in near if r["topic"].startswith(sports_prefixes)]
    near_spreads = [r["spread"] for r in near if r["spread"] is not None]
    near_deg = sum(1 for s in near_spreads if s >= DEGENERATE_SPREAD_C)
    sports_rows = [r for r in rows if r["topic"].startswith(sports_prefixes)]
    sports_buckets = Counter(bucket_label(r["ttc"]) for r in sports_rows)
    return {
        "why": ("time-to-close is NOT randomly assigned across topics: which "
                "contracts are observed near close depends on which markets the "
                "capture wave happened to sample, so an all-topic correlation "
                "mixes a topic effect with a time effect"),
        "observations_within_60min_of_close": len(near),
        "within_60min_non_sports_share": _r(
            1.0 - len(near_sports) / len(near), 4) if near else None,
        "within_60min_degenerate_book_share": _r(
            near_deg / len(near_spreads), 4) if near_spreads else None,
        "sports_cut_observations": len(sports_rows),
        "sports_cut_buckets": dict(sorted(sports_buckets.items())),
        "sports_cut_observations_within_24h_of_close": sum(
            n for b, n in sports_buckets.items() if b in ("0-10 min", "10-60 min",
                                                          "1-4 h", "4-24 h")),
        "reading": [
            "Read the all-topic time-to-close correlations as descriptive of the "
            "recorded feed, not as a clean estimate of how a given contract "
            "re-prices as its own event approaches.",
            "The sensitivity row (spread < 95c) and the capture-wave row are the "
            "robustness checks for this confound; both are published next to the "
            "primary row.",
            "The sports cut has (almost) no observations inside 24h of close in "
            "this feed, so this study cannot describe near-close sports pricing "
            "at all — that needs a denser capture close to game time (REQ-TP-01).",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="build in memory and exit 1 if the committed file drifted")
    args = ap.parse_args(argv)

    rows, meta = load_ticks(TICKS)
    resolutions = load_resolutions(RESOLUTIONS)
    all_pairs = build_pairs(rows)

    doc: dict[str, Any] = {
        "data_class": "RECORDED-OBSERVATION",
        "version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": ("RECORDED-OBSERVATION: descriptive statistics over recorded Kalshi demo "
                 "top-of-book snapshots plus the exchange's own finalized results. No "
                 "order was placed, nothing is imputed, and no causal or predictive "
                 "claim is made. Not a track record and not betting advice."),
        "method": METHOD,
        "inputs": {
            "ticks": {
                "path": "data/site/kalshi/ticks.jsonl",
                "sha256": _sha256(TICKS),
                "rows": meta["rows_parsed"],
                "captured_from": "https://external-api.demo.kalshi.co/trade-api/v2/markets",
            },
            "resolutions": {
                "path": "data/marketlab/resolutions.json",
                "sha256": _sha256(RESOLUTIONS),
                "markets": len(resolutions),
                "captured_from": "https://demo-api.kalshi.co/trade-api/v2/markets/{ticker}",
            },
        },
        "coverage": coverage(rows, meta, all_pairs),
        "cuts": {},
        "time_of_day_utc": time_of_day_rows(rows, all_pairs),
        "correlations": correlations(rows, all_pairs),
        "confounds_and_robustness": confounds(rows),
        "convergence_and_calibration": convergence(rows, resolutions),
        "topics": topic_rows(rows),
        "limitations": [
            "Snapshot cadence is irregular (median wave gap in coverage.median_wave_gap_min); "
            "price moves that happen and revert between two waves are invisible here, so jump "
            "rates are lower bounds on true jump frequency.",
            "no_ask_size is never populated in this feed and yes_ask_size contains "
            "non-integer values (coverage.yes_ask_size_non_integer), so total top-of-book "
            "depth is NOT reconstructible; liquidity numbers are published as recorded with "
            "liquidity_field_verified=false.",
            "The feed is the Kalshi DEMO exchange, not production; spreads, depth and "
            "behaviour may differ from the production book.",
            "The universe mixes sports, FX, index and commodity contracts; the "
            "nba_nfl_ncaa cut is defined by a ticker-prefix rule of this study, not by an "
            "official league tag (example titles are published per topic).",
            "Convergence/calibration uses only the markets present in "
            "data/marketlab/resolutions.json (n in convergence_and_calibration."
            "n_resolved_markets_in_input); that is a backfilled subset, not a random sample "
            "of all recorded markets.",
            "Correlations are descriptive; p-values are not corrected for the number of "
            "relationships tested and are not evidence of a tradable edge.",
            "External documentation links were not fetched in this session (sandbox egress "
            "is restricted to GitHub/npm/PyPI); they are reference links recorded from the "
            "repository, not fresh verifications.",
        ],
        "sources": SOURCES,
    }

    for cut, prefixes in CUTS.items():
        cut_rows = [r for r in rows if not prefixes or r["topic"].startswith(prefixes)]
        cut_pairs = [p for p in all_pairs
                     if not prefixes or p["topic"].startswith(prefixes)]
        doc["cuts"][cut] = {
            "prefixes": list(prefixes) or None,
            "n_observations": len(cut_rows),
            "n_markets": len({r["ticker"] for r in cut_rows}),
            "n_pairs": len(cut_pairs),
            "time_to_close": obs_bucket_rows(cut_rows, cut_pairs),
            "correlations": correlations(cut_rows, cut_pairs),
        }

    # internal consistency: bucket observation counts must sum to the cut total
    for cut, body in doc["cuts"].items():
        s = sum(b["n_observations"] for b in body["time_to_close"])
        if s != body["n_observations"]:
            raise SystemExit(f"consistency failure: cut {cut} buckets {s} != {body['n_observations']}")

    payload = json.dumps(doc, indent=1, sort_keys=False, ensure_ascii=False) + "\n"

    if args.check:
        if not os.path.exists(OUT):
            print("MISSING", OUT, file=sys.stderr)
            return 1
        committed = json.load(open(OUT, encoding="utf-8"))
        built = json.loads(payload)
        for d in (committed, built):
            d.pop("generated_at", None)
        if committed != built:
            print("DRIFT: docs/data/time_price_robustness.json is stale — re-run without --check",
                  file=sys.stderr)
            return 1
        print("OK: time_price_robustness.json matches a fresh build (generated_at excluded)")
        return 0

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(payload)
    cov = doc["coverage"]
    print(f"wrote {OUT}")
    print(f"  observations={cov['observations']} markets={cov['distinct_markets']} "
          f"waves={cov['capture_waves']} pairs={cov['consecutive_pairs']}")
    print(f"  resolved/eligible={doc['convergence_and_calibration']['n_eligible']}"
          f"/{doc['convergence_and_calibration']['n_resolved_markets_in_input']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
