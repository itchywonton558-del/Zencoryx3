#!/usr/bin/env python3
"""Holdout evaluator for the FROZEN pre-registration timeprice_jumpfade_far_v1.

Protocol (do not change after seeing results):
  1. Verify the pre-registration bytes against its .sha256 sidecar — the rule
     evaluated here is exactly the rule frozen BEFORE the holdout was opened.
  2. Rebuild the recorded series with scripts/timeprice_analysis.py helpers
     (same quote filter, same split seed).
  3. Evaluate the rule on HOLDOUT tickers only. Explore aggregates never enter
     this document; the analysis document must not contain holdout aggregates
     (validate() enforces that) and this evaluator must not read them.
  4. Grade ONLY against official results recorded in
     data/marketlab/resolutions.json (GET /markets/{ticker} per row). Events
     without an official result are reported as awaiting_grading and never
     counted as P&L.
  5. Apply gates G1..G5 exactly as frozen. Verdict:
       INCONCLUSIVE if G1 (power floor) fails;
       APPROVED if all gates pass (paper/demo use only);
       REJECTED otherwise.
  6. Write docs/data/timeprice_eval.json with full provenance.

Usage:
  python3 scripts/timeprice_eval.py            # evaluate + write
  python3 scripts/timeprice_eval.py --check    # build in memory, validate, no write

Sources (official):
  Kalshi demo markets  https://external-api.demo.kalshi.co/trade-api/v2/markets
  Kalshi fee schedule  https://kalshi.com/docs/kalshi-fee-schedule.pdf
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import random
import sys
from typing import Any, Dict, List, Optional, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import scripts.timeprice_analysis as T  # noqa: E402  (shared loaders/split)
from marketlab.fees import settlement_pnl_cents, taker_fee_cents  # noqa: E402

PREREG_PATH = os.path.join(ROOT, "data", "strategies",
                           "timeprice_jumpfade_far_v1.json")
PREREG_SHA_PATH = os.path.join(ROOT, "data", "strategies",
                               "timeprice_jumpfade_far_v1.sha256")
OUT_PATH = os.path.join(ROOT, "docs", "data", "timeprice_eval.json")

SCHEMA = "timeprice_eval/1"
BOOTSTRAP_SEED = 20261218
BOOTSTRAP_RESAMPLES = 10000


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_prereg() -> Tuple[dict, str]:
    """Load the frozen pre-registration and verify its sidecar hash."""
    with open(PREREG_PATH, encoding="utf-8") as f:
        prereg = json.load(f)
    with open(PREREG_SHA_PATH, encoding="utf-8") as f:
        expected = f.read().split()[0].strip().lower()
    actual = _sha256_file(PREREG_PATH)
    if actual != expected:
        raise SystemExit(
            f"pre-registration hash mismatch: sidecar {expected} != {actual} "
            "-- the frozen rule changed; refusing to evaluate")
    if prereg.get("status") != "frozen_before_holdout":
        raise SystemExit("pre-registration is not in frozen_before_holdout state")
    return prereg, actual


def detect_events(series: Dict[str, List[dict]], resolutions: dict,
                  prereg: dict) -> Tuple[List[dict], dict]:
    """Apply the frozen signal to HOLDOUT tickers only."""
    th = prereg["thresholds"]
    jump_c = float(th["jump_cents"])
    far_t2c = float(th["far_t2c_min"])
    max_gap = float(th["max_gap_min"])
    lo, hi = float(th["entry_min_c"]), float(th["entry_max_c"])

    events: List[dict] = []
    stats = {"holdout_tickers_with_series": 0, "holdout_points": 0,
             "signal_events": 0, "skipped_entry_band": 0,
             "one_per_ticker": 0}
    for ticker in sorted(series):
        if T.split_of(ticker) != "holdout":
            continue
        pts = series[ticker]
        stats["holdout_tickers_with_series"] += 1
        stats["holdout_points"] += len(pts)
        taken = False
        for i in range(1, len(pts)):
            prev, cur = pts[i - 1], pts[i]
            gap = (cur["ts"] - prev["ts"]).total_seconds() / 60.0
            if not (0.0 < gap <= max_gap):
                continue
            d_mid = round(cur["mid"] - prev["mid"], 4)
            if abs(d_mid) < jump_c:
                continue
            if cur["t2c_min"] <= far_t2c:
                continue
            # First qualifying signal per ticker (frozen: one event per ticker).
            stats["signal_events"] += 1
            if taken:
                stats["one_per_ticker"] += 1
                break
            taken = True
            if d_mid > 0:
                side, entry = "no", round(100.0 - cur["bid"], 4)
            else:
                side, entry = "yes", round(cur["ask"], 4)
            event = {
                "ticker": ticker,
                "ts": cur["ts"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "prev_ts": prev["ts"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "gap_min": round(gap, 2),
                "t2c_min": cur["t2c_min"],
                "d_mid_cents": d_mid,
                "faded_side": side,
                "entry_cents": entry,
                "price_source": cur.get("source") or "snapshot_30m",
            }
            if not (lo <= entry <= hi):
                # Frozen rule: the FIRST qualifying event per ticker only —
                # if its entry is out of band the ticker contributes no trade
                # (no second signal is sought).
                stats["skipped_entry_band"] += 1
                event["skipped"] = "entry_outside_band"
                events.append(event)
                break
            fee = taker_fee_cents(entry, int(th["contracts_per_event"]))
            event["fee_cents"] = fee
            info = resolutions.get(ticker) or {}
            result = str(info.get("result") or "").lower()
            if result in ("yes", "no"):
                event["result"] = result
                event["settlement_source"] = info.get("source_url")
                event["pnl_cents"] = settlement_pnl_cents(
                    side, entry, fee, result)
                event["staked_cents"] = entry
                event["graded"] = True
            else:
                event["graded"] = False
                event["awaiting_official_result"] = True
            events.append(event)
            break  # first qualifying event only
    return events, stats


def _bootstrap_ci(values: List[float], seed: int, resamples: int
                  ) -> Tuple[Optional[float], Optional[float]]:
    """Two-sided 90% CI of the mean via percentile bootstrap."""
    if not values:
        return None, None
    rng = random.Random(seed)
    n = len(values)
    means = []
    for _ in range(resamples):
        s = 0.0
        for _ in range(n):
            s += values[rng.randrange(n)]
        means.append(s / n)
    means.sort()
    lo = means[int(0.05 * (resamples - 1))]
    hi = means[int(0.95 * (resamples - 1))]
    return round(lo, 4), round(hi, 4)


def apply_gates(events: List[dict], prereg: dict) -> Tuple[dict, str, dict]:
    graded = [e for e in events
              if e.get("graded") and "pnl_cents" in e]
    graded.sort(key=lambda e: e["ts"])
    g = prereg["gates"]
    n = len(graded)
    net = round(sum(e["pnl_cents"] for e in graded), 4)
    staked = round(sum(e["staked_cents"] for e in graded), 4)
    roi = round(net / staked, 6) if staked else None

    gates: Dict[str, dict] = {}
    g1_pass = n >= 10
    gates["G1_power_floor"] = {
        "passed": g1_pass,
        "detail": f"n_graded={n} (floor 10) -- {g['G1_power_floor']}",
    }
    if not g1_pass:
        for name in ("G2_positive_net", "G3_bootstrap",
                     "G4_time_consistency", "G5_roi_floor"):
            gates[name] = {"passed": None,
                           "detail": "not run — G1 power floor failed"}
        return gates, "INCONCLUSIVE", {
            "n_graded": n, "net_pnl_cents": net, "staked_cents": staked,
            "roi": roi,
        }

    g2 = net > 0
    gates["G2_positive_net"] = {
        "passed": bool(g2),
        "detail": f"net_pnl_cents={net} (floor > 0) -- {g['G2_positive_net']}",
    }

    lo, hi = _bootstrap_ci([e["pnl_cents"] for e in graded],
                           BOOTSTRAP_SEED, BOOTSTRAP_RESAMPLES)
    g3 = lo is not None and lo > 0
    gates["G3_bootstrap"] = {
        "passed": bool(g3),
        "detail": (f"bootstrap 90% CI of mean pnl/event = [{lo}, {hi}] cents "
                   f"(seed {BOOTSTRAP_SEED}, {BOOTSTRAP_RESAMPLES} resamples); "
                   f"lower bound > 0 required -- {g['G3_bootstrap']}"),
    }

    half = (n + 1) // 2
    first = round(sum(e["pnl_cents"] for e in graded[:half]), 4)
    second = round(sum(e["pnl_cents"] for e in graded[half:]), 4)
    g4 = first > 0 and second > 0
    gates["G4_time_consistency"] = {
        "passed": bool(g4),
        "detail": (f"first half net={first}c (n={half}), second half net="
                   f"{second}c (n={n - half}); both > 0 required -- "
                   f"{g['G4_time_consistency']}"),
    }

    g5 = roi is not None and roi >= 0.05
    gates["G5_roi_floor"] = {
        "passed": bool(g5),
        "detail": f"roi={roi} (floor >= 0.05) -- {g['G5_roi_floor']}",
    }

    if all(gates[k]["passed"] for k in gates):
        verdict = "APPROVED"
    else:
        verdict = "REJECTED"
    return gates, verdict, {
        "n_graded": n, "net_pnl_cents": net, "staked_cents": staked,
        "roi": roi, "first_half_net_cents": first,
        "second_half_net_cents": second, "bootstrap_ci90_cents": [lo, hi],
        "wins": sum(1 for e in graded if e["pnl_cents"] > 0),
        "losses": sum(1 for e in graded if e["pnl_cents"] < 0),
    }


def build() -> dict:
    prereg, prereg_sha = load_prereg()
    resolutions_doc = json.load(open(T.RESOLUTIONS_PATH, encoding="utf-8"))
    resolutions = resolutions_doc.get("markets") or {}
    tick_rows = T._load_jsonl(T.TICKS_PATH)
    candle_rows, candle_files = T._load_candles(resolutions)
    series, _ = T._build_series(tick_rows + candle_rows)

    events, stats = detect_events(series, resolutions, prereg)
    graded = [e for e in events if e.get("graded")]
    awaiting = [e for e in events if not e.get("graded")
                and e.get("skipped") is None]
    skipped = [e for e in events if e.get("skipped")]
    gates, verdict, summary = apply_gates(events, prereg)

    sources = [
        {"path": "data/site/kalshi/ticks.jsonl",
         "sha256": T._sha256_file(T.TICKS_PATH)[0]},
        {"path": "data/marketlab/resolutions.json",
         "sha256": T._sha256_file(T.RESOLUTIONS_PATH)[0]},
        {"path": "data/marketlab/candles/*.jsonl", "files": candle_files},
        {"path": os.path.relpath(PREREG_PATH, ROOT).replace(os.sep, "/"),
         "sha256": prereg_sha},
    ]
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "data_class": "RECORDED-HOLDOUT-EVAL",
        "strategy_id": prereg["strategy_id"],
        "prereg": {
            "path": "data/strategies/timeprice_jumpfade_far_v1.json",
            "sha256": prereg_sha,
            "frozen_at": prereg["frozen_at"],
            "sidecar_verified": True,
        },
        "note": ("Holdout evaluation of the frozen rule. Explore aggregates "
                 "never enter this document. Ungraded events are reported, "
                 "never counted. APPROVED = paper/demo use only; not a "
                 "live-money claim, not betting advice."),
        "sources": sources,
        "universe": {
            **stats,
            "events_total": len(events),
            "events_graded": len(graded),
            "events_awaiting_official_result": len(awaiting),
            "events_skipped_entry_band": len(skipped),
            "grading_pool": "data/marketlab/resolutions.json (official results)",
        },
        "summary": summary,
        "gates": gates,
        "verdict": verdict,
        "events": events,
        "sources_official": {
            "kalshi_demo_markets": "https://external-api.demo.kalshi.co/trade-api/v2/markets",
            "kalshi_fees": "https://kalshi.com/docs/kalshi-fee-schedule.pdf",
            "kalshi_api_keys": "https://docs.kalshi.com/getting_started/api_keys",
        },
    }


def validate(doc: dict) -> List[str]:
    problems: List[str] = []
    if doc.get("schema") != SCHEMA:
        problems.append(f"schema != {SCHEMA}")
    if doc.get("verdict") not in ("APPROVED", "REJECTED", "INCONCLUSIVE"):
        problems.append("verdict not in {APPROVED, REJECTED, INCONCLUSIVE}")
    pre = doc.get("prereg") or {}
    if not pre.get("sha256") or not pre.get("sidecar_verified"):
        problems.append("prereg sidecar not verified")
    # Sidecar must still match the file on disk right now.
    if os.path.exists(PREREG_PATH):
        if _sha256_file(PREREG_PATH) != open(PREREG_SHA_PATH).read().split()[0]:
            problems.append("prereg file no longer matches sidecar")
    uni = doc.get("universe") or {}
    if uni.get("events_graded", 0) > uni.get("events_total", 0):
        problems.append("graded > total events")
    gates = doc.get("gates") or {}
    verdict = doc.get("verdict")
    if verdict == "APPROVED" and not all(
            gates.get(k, {}).get("passed") for k in
            ("G1_power_floor", "G2_positive_net", "G3_bootstrap",
             "G4_time_consistency", "G5_roi_floor")):
        problems.append("APPROVED without all gates passing")
    if verdict == "INCONCLUSIVE" and gates.get("G1_power_floor", {}).get("passed"):
        problems.append("INCONCLUSIVE despite G1 passing")
    # Every event must sit on the holdout split (no explore leakage).
    for e in doc.get("events", []):
        if T.split_of(e.get("ticker", "")) != "holdout":
            problems.append(f"non-holdout ticker in events: {e.get('ticker')}")
            break
        if e.get("graded") and "pnl_cents" not in e:
            problems.append(f"graded event missing pnl: {e.get('ticker')}")
            break
        if not e.get("graded") and "pnl_cents" in e:
            problems.append(f"ungraded event carries pnl: {e.get('ticker')}")
            break
    # P&L must re-derive from the frozen fee model.
    for e in doc.get("events", []):
        if not e.get("graded"):
            continue
        fee = taker_fee_cents(e["entry_cents"], 1)
        expect = settlement_pnl_cents(e["faded_side"], e["entry_cents"],
                                      fee, e["result"])
        if abs(expect - e["pnl_cents"]) > 1e-6:
            problems.append(f"pnl mismatch on {e.get('ticker')}")
            break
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
        print(f"check ok: verdict={doc['verdict']} "
              f"graded={doc['universe']['events_graded']}/"
              f"{doc['universe']['events_total']} "
              f"prereg={doc['prereg']['sha256'][:16]}")
        return 0
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, sort_keys=True, allow_nan=False)
        f.write("\n")
    print(f"wrote {os.path.relpath(OUT_PATH, ROOT)}: verdict={doc['verdict']} "
          f"graded={doc['universe']['events_graded']}/"
          f"{doc['universe']['events_total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
