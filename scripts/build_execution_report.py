"""Execution-quality report — why the demo account's orders do and do not fill.

The project's binding question is no longer "is there a signal?" but "can we get
filled at a price that leaves anything?"  The committed demo trade log already
answers the second half, and nobody has cut it yet.

Inputs (committed, OBSERVED, no network, no credentials):

  * ``data/demo/trades.jsonl``  — one row per candidate the scheduled demo runner
    acted on: status, ticker, topic, side, ``price_cents``, ``fee_usd``, depth at
    the ask (``size_at_ask``), minutes since the triggering jump (``gap_min``),
    the jump size (``jump_delta_c``), the order payload the exchange returned
    (``order``), the settled ``result``/``pnl_usd``, and any ``error`` string.
  * ``data/demo/summary.json``  — the runner's own aggregate for the same pass.

What is computed, and why each cut is phrased the way it is
-----------------------------------------------------------
1. **Status partition.** Every row lands in exactly one class and the counts must
   sum to the file length. Rejections are separated from market outcomes because
   two different things appear in ``error``: an *environment* gate
   (``order/account mutations disabled`` — the runner was keyless) and an
   *account* gate (``insufficient_shard_balance`` — the venue refused). Neither is
   a no-fill, and folding them into a fill rate would understate execution.
2. **Fill rate.** Denominator = rows where an order object actually came back
   (``order`` present), i.e. the venue accepted the submission. Numerator = rows
   that filled (``filled`` + ``settled``; ``resting`` is not a fill). Wilson 95%
   intervals, because 6/72 must not be quoted as a point estimate without one.
3. **Fill rate by topic**, same denominator rule, with the topic count beside it so
   a 1-of-1 topic cannot be read as a 100% success rate.
4. **Depth at entry.** ``size_at_ask`` is the recorded depth available at the price
   we crossed. Rows are bucketed and the fill rate per bucket is reported — the
   hypothesis "thin books don't fill" is stated and then tested descriptively
   (no p-values: the sample is far too small, and that is said on the page).
5. **Time since jump (``gap_min``).** The strategy is a jump fade, so how long
   after the jump we act is a design parameter. Fill rate per bucket is reported
   with the same caution.
6. **P&L decomposition.** Settled rows only: gross = net + fees, so fee drag is
   visible; plus a leave-one-out test that removes the single best winner, because
   a positive total resting on one trade is not evidence of an edge.
7. **Verdict.** Derived from the numbers (never hard-coded prose), and it refuses
   promotion while the venue's own gate says the sample is insufficient.

Output: ``docs/data/execution_quality.json``.

Run: ``python3 scripts/build_execution_report.py [--check]``
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from datetime import datetime, timezone
from typing import Any, Optional

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TRADES_PATH = os.path.join(ROOT, "data", "demo", "trades.jsonl")
SUMMARY_PATH = os.path.join(ROOT, "data", "demo", "summary.json")
OUT_PATH = os.path.join(ROOT, "docs", "data", "execution_quality.json")

SCHEMA = "execution_quality/1"
DATA_CLASS = "OBSERVED"

FILLED = {"filled", "settled"}
SUBMITTED = {"filled", "settled", "resting", "no_fill"}

# Rejection classes, matched on the verbatim error text the runner recorded.
REJECTION_CLASSES = (
    ("environment_gate", "order/account mutations disabled"),
    ("account_gate", "insufficient_shard_balance"),
)

DEPTH_BUCKETS = ((0, 5), (5, 25), (25, 100), (100, 500), (500, float("inf")))
GAP_BUCKETS = ((0, 3), (3, 10), (10, 30), (30, float("inf")))


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_trades(path: str = TRADES_PATH) -> list[dict]:
    rows: list[dict] = []
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def wilson(k: int, n: int, z: float = 1.959963985) -> dict:
    """Wilson score interval. Returns None bounds when n == 0 — never 0% or 100%."""
    if n <= 0:
        return {"n": 0, "k": 0, "rate": None, "lo": None, "hi": None}
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    margin = (z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / denom
    return {
        "n": n, "k": k, "rate": round(p, 4),
        "lo": round(max(0.0, centre - margin), 4),
        "hi": round(min(1.0, centre + margin), 4),
    }


def classify(row: dict) -> str:
    """Exactly one class per row. Order matters: an error beats a status."""
    err = (row.get("error") or "")
    for name, needle in REJECTION_CLASSES:
        if needle in err:
            return name
    status = row.get("status") or "unknown"
    if status in FILLED:
        return "filled"
    if status == "resting":
        return "resting"
    if status == "no_fill":
        return "no_fill"
    if status == "rejected":
        return "rejected_other"
    return "other"


def _bucket(value: Optional[float], buckets) -> Optional[str]:
    if value is None:
        return None
    for lo, hi in buckets:
        if lo <= value < hi:
            hi_label = "∞" if math.isinf(hi) else f"{hi:g}"
            return f"{lo:g}–{hi_label}"
    return None


def _median(vals: list[float]) -> Optional[float]:
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    mid = n // 2
    return round(s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2, 4)


def build_report(trades_path: str = TRADES_PATH,
                 summary_path: str = SUMMARY_PATH) -> dict:
    rows = load_trades(trades_path)
    summary: dict = {}
    if os.path.exists(summary_path):
        try:
            summary = json.load(open(summary_path, encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            summary = {}

    for r in rows:
        r["_class"] = classify(r)

    counts = {c: sum(1 for r in rows if r["_class"] == c) for c in
              ("filled", "resting", "no_fill", "environment_gate", "account_gate",
               "rejected_other", "other")}
    status_counts: dict[str, int] = {}
    for r in rows:
        s = r.get("status") or "unknown"
        status_counts[s] = status_counts.get(s, 0) + 1

    submitted = [r for r in rows if isinstance(r.get("order"), dict)]
    fills = [r for r in submitted if r["status"] in FILLED]
    fill_rate = wilson(len(fills), len(submitted))

    # ---- rejections, verbatim
    rejections = []
    for name, needle in list(REJECTION_CLASSES) + [("other", None)]:
        subset = [r for r in rows
                  if (r["_class"] == name) or (name == "other" and r["_class"] in
                                               ("rejected_other", "other"))]
        if not subset:
            continue
        messages = sorted({(r.get("error") or "").strip() for r in subset if r.get("error")})
        rejections.append({
            "class": name,
            "count": len(subset),
            "order_submitted": False,
            "topics": sorted({r.get("topic") for r in subset if r.get("topic")}),
            "first_ts": min((r.get("ts") or "") for r in subset) or None,
            "last_ts": max((r.get("ts") or "") for r in subset) or None,
            "messages_verbatim": messages[:3],
            "messages_truncated": max(0, len(messages) - 3),
        })

    # ---- by topic
    topics: dict[str, dict] = {}
    for r in rows:
        t = r.get("topic") or "UNKNOWN"
        d = topics.setdefault(t, {"topic": t, "rows": 0, "submitted": 0, "fills": 0,
                                  "resting": 0, "no_fill": 0, "rejected": 0,
                                  "settled": 0, "won": 0, "net_usd": 0.0,
                                  "fees_usd": 0.0})
        d["rows"] += 1
        if isinstance(r.get("order"), dict):
            d["submitted"] += 1
        if r["status"] in FILLED:
            d["fills"] += 1
        elif r["status"] == "resting":
            d["resting"] += 1
        elif r["status"] == "no_fill":
            d["no_fill"] += 1
        if r["_class"] in ("environment_gate", "account_gate", "rejected_other", "other"):
            d["rejected"] += 1
        if r["status"] == "settled":
            d["settled"] += 1
            if r.get("result") == r.get("side"):
                d["won"] += 1
            if isinstance(r.get("pnl_usd"), (int, float)):
                d["net_usd"] += float(r["pnl_usd"])
            if isinstance(r.get("fee_usd"), (int, float)):
                d["fees_usd"] += float(r["fee_usd"])
    by_topic = []
    for d in sorted(topics.values(), key=lambda x: (-x["rows"], x["topic"])):
        w = wilson(d["fills"], d["submitted"])
        by_topic.append({
            "topic": d["topic"], "rows": d["rows"], "submitted": d["submitted"],
            "fills": d["fills"], "fill_rate": w["rate"],
            "fill_rate_ci": [w["lo"], w["hi"]],
            "resting": d["resting"], "no_fill": d["no_fill"], "rejected": d["rejected"],
            "settled": d["settled"], "won": d["won"],
            "net_usd": round(d["net_usd"], 4), "fees_usd": round(d["fees_usd"], 4),
        })

    # ---- instrumentation coverage
    # The pending questions ("do thin books fill?", "does acting later help?") need
    # depth and timing on the rows that did NOT fill. This measures whether the log
    # actually carries them, and says so instead of computing a rate from survivors.
    def coverage(field: str) -> dict:
        have = [r for r in submitted if r.get(field) is not None]
        return {
            "field": field,
            "submitted": len(submitted),
            "recorded": len(have),
            "share": (round(len(have) / len(submitted), 4) if submitted else None),
            "recorded_by_status": dict(sorted(
                {s: sum(1 for r in have if r["status"] == s)
                 for s in sorted({r["status"] for r in have})}.items())),
            "missing_by_status": dict(sorted(
                {s: sum(1 for r in submitted
                        if r["status"] == s and r.get(field) is None)
                 for s in sorted({r["status"] for r in submitted})}.items())),
        }

    instrument = {
        "fields": [coverage(f) for f in
                   ("size_at_ask", "gap_min", "jump_delta_c", "price_cents", "fee_usd")],
        "analyzable": False,
        "reason": None,
    }
    depth_cov = instrument["fields"][0]
    gap_cov = instrument["fields"][1]
    instrument["analyzable"] = bool(depth_cov["share"] and depth_cov["share"] >= 0.5)
    if not instrument["analyzable"]:
        instrument["reason"] = (
            f"Depth is recorded on only {depth_cov['recorded']} of {depth_cov['submitted']} "
            f"submitted orders and delay on only {gap_cov['recorded']}, and every recorded row "
            "is either a fill or a pre-submission rejection — the "
            f"{counts['no_fill']} no-fill and {counts['resting']} resting rows carry neither. "
            "So the sample that would answer \"do thin books fail to fill?\" is empty: any rate "
            "computed here is conditioned on having filled, and is reported as descriptive only. "
            "Fix: record size_at_ask, gap_min and the limit price on every candidate at order "
            "time, whether or not it fills."
        )

    # ---- depth / delay, on whatever rows carry them (descriptive, small n)
    def cut(field: str, buckets) -> list[dict]:
        out = []
        for lo, hi in buckets:
            subset = [r for r in submitted
                      if r.get(field) is not None and lo <= float(r[field]) < hi]
            fills_here = sum(1 for r in subset if r["status"] in FILLED)
            w = wilson(fills_here, len(subset))
            label = f"{lo:g}–{'∞' if math.isinf(hi) else f'{hi:g}'}"
            out.append({
                "bucket": label, "submitted": len(subset), "fills": fills_here,
                "fill_rate": w["rate"], "fill_rate_ci": [w["lo"], w["hi"]],
                "informative": len(subset) >= 5,
                "median_abs_jump_c": _median([abs(float(r.get("jump_delta_c") or 0))
                                              for r in subset]),
            })
        return out

    depth = cut("size_at_ask", DEPTH_BUCKETS)
    gap = cut("gap_min", GAP_BUCKETS)
    submitted_depth = _median([float(r["size_at_ask"]) for r in submitted
                               if r.get("size_at_ask") is not None])
    submitted_gap = _median([float(r["gap_min"]) for r in submitted
                             if r.get("gap_min") is not None])

    # ---- counterfactual direction
    # A no-fill row still records how the market resolved. That is enough to ask the
    # one question that decides whether fill failure is costly or protective: did the
    # side we wanted come in? It is NOT enough for P&L — unfilled rows carry no price.
    def directional(subset: list[dict]) -> dict:
        known = [r for r in subset if r.get("result") in ("yes", "no")
                 and r.get("side") in ("yes", "no")]
        hits = [r for r in known if r["result"] == r["side"]]
        w = wilson(len(hits), len(known))
        return {
            "rows": len(subset), "resolved": len(known), "side_correct": len(hits),
            "rate": w["rate"], "ci": [w["lo"], w["hi"]], "priced": False,
        }

    counterfactual = {
        "question": "Of the orders we did not get filled, how often was the side we wanted "
                    "the winning side?",
        "filled": directional([r for r in rows if r["status"] in FILLED]),
        "unfilled": directional([r for r in rows if r["status"] == "no_fill"]),
        "resting": directional([r for r in rows if r["status"] == "resting"]),
        "no_price_caveat": (
            "Unfilled rows carry no limit price, so this is a direction count, not a return. "
            "It says whether fill failure filtered winners or losers; it cannot size the "
            "money left on the table and no ROI is computed from it."
        ),
        "by_topic_unfilled": [
            dict({"topic": t}, **{k: v for k, v in directional(
                [r for r in rows if r["status"] == "no_fill" and r.get("topic") == t]).items()
                if k in ("rows", "resolved", "side_correct")})
            for t in sorted({r.get("topic") for r in rows if r["status"] == "no_fill"})
        ],
    }
    unf = counterfactual["unfilled"]
    fil = counterfactual["filled"]
    counterfactual["reading"] = (
        f"Filled orders were on the winning side {fil['side_correct']} of {fil['resolved']}; "
        f"unfilled ones would have been on the winning side {unf['side_correct']} of "
        f"{unf['resolved']} ({((unf['rate'] or 0) * 100):.1f}%). "
        + ("Fill failure mostly kept us out of losing positions, so the fill rate is not the "
           "thing that lost money — the selection is."
           if (unf["rate"] is not None and fil["rate"] is not None and unf["rate"] < fil["rate"])
           else "Fill failure mostly kept us out of winning positions, so execution is costing "
                "us selection we would otherwise have had.")
    )

    # ---- P&L decomposition (settled only)
    settled = [r for r in rows if r["status"] == "settled"]
    net = round(sum(float(r.get("pnl_usd") or 0) for r in settled), 4)
    fees = round(sum(float(r.get("fee_usd") or 0) for r in settled), 4)
    gross = round(net + fees, 4)
    pnls = [(float(r.get("pnl_usd") or 0), r) for r in settled]
    best = max(pnls, key=lambda x: x[0]) if pnls else (None, None)
    net_ex_best = round(net - (best[0] or 0), 4) if pnls else None
    wins = sum(1 for p, _ in pnls if p > 0)
    win_rate = wilson(wins, len(settled))

    pnl = {
        "settled_rows": len(settled),
        "wins": wins,
        "win_rate": win_rate["rate"],
        "win_rate_ci": [win_rate["lo"], win_rate["hi"]],
        "fees_usd": fees,
        "gross_pnl_usd": gross,
        "net_pnl_usd": net,
        "fee_drag_share_of_gross": (round(fees / gross, 4) if gross > 0 else None),
        "best_trade": ({
            "ticker": best[1].get("ticker"),
            "net_usd": round(best[0], 4),
            "topic": best[1].get("topic"),
            "ts": best[1].get("ts"),
        } if best[1] else None),
        "net_pnl_excluding_best_usd": net_ex_best,
        "best_trade_flips_sign": (net_ex_best is not None and net > 0 > net_ex_best),
    }

    # ---- window + provenance
    ts_all = sorted(r.get("ts") for r in rows if r.get("ts"))
    first_ts, last_ts = (ts_all[0], ts_all[-1]) if ts_all else (None, None)
    inputs = {
        "trades_path": "data/demo/trades.jsonl",
        "trades_sha256": _sha256(trades_path) if os.path.exists(trades_path) else None,
        "trades_rows": len(rows),
        "summary_path": "data/demo/summary.json",
        "summary_sha256": _sha256(summary_path) if os.path.exists(summary_path) else None,
        "summary_generated_at": summary.get("generated_at"),
        "summary_trades_total": summary.get("trades_total"),
        "summary_settled_total": summary.get("settled_total"),
        "summary_gate_status": summary.get("gate_status"),
        "summary_auth_ok": (summary.get("probe") or {}).get("auth_ok"),
        "summary_http_status": (summary.get("probe") or {}).get("http_status"),
        "summary_balance_cents": (summary.get("probe") or {}).get("balance_cents"),
    }

    fill_shortfall = len(submitted) - len(fills)
    gate_insufficient = str(summary.get("gate_status") or "").startswith("insufficient sample")
    verdict = {
        "orders_submitted": len(submitted),
        "fills": len(fills),
        "fill_rate": fill_rate["rate"],
        "fill_rate_ci": [fill_rate["lo"], fill_rate["hi"]],
        "unfilled_or_resting": fill_shortfall,
        "account_gate_rejections": counts["account_gate"],
        "environment_gate_rejections": counts["environment_gate"],
        "sample_gate_says_insufficient": gate_insufficient,
        "promotable": False,
        "statement": (
            f"{len(fills)} of {len(submitted)} submitted orders filled "
            f"({(fill_rate['rate'] or 0) * 100:.1f}%, Wilson 95% "
            f"[{(fill_rate['lo'] or 0) * 100:.1f}%, {(fill_rate['hi'] or 0) * 100:.1f}%]); "
            f"{counts['no_fill']} never filled and {counts['resting']} are still resting. "
            f"The venue refused {counts['account_gate']} order(s) on shard balance and the runner "
            f"refused {counts['environment_gate']} because it had no order permission. "
            f"Settled P&L is {net:+.2f} USD on {len(settled)} trade(s)"
            + (f", and it turns negative ({net_ex_best:+.2f} USD) without the single best trade"
               if pnl["best_trade_flips_sign"] else "")
            + ". " + counterfactual["reading"]
            + " Nothing here is promotable and no profitability is claimed."
        ),
    }

    return {
        "schema": SCHEMA,
        "data_class": DATA_CLASS,
        "generated_at": now_iso(),
        "note": (
            "Computed only from the committed demo trade log and the runner's own summary. "
            "No network, no credentials, no orders. Amounts are demo money in USD; "
            "fill rates are descriptive and the sample is small."
        ),
        "inputs": inputs,
        "window": {"first_ts": first_ts, "last_ts": last_ts, "rows": len(rows)},
        "status_counts": dict(sorted(status_counts.items())),
        "class_counts": counts,
        "fill_rate": fill_rate,
        "by_topic": by_topic,
        "rejections": rejections,
        "instrumentation": instrument,
        "depth_at_entry": {
            "median_size_at_ask": submitted_depth,
            "buckets": depth,
            "field": "size_at_ask (recorded depth at the ask we crossed)",
            "informative": instrument["analyzable"],
        },
        "time_since_jump": {
            "median_gap_min": submitted_gap,
            "buckets": gap,
            "field": "gap_min (minutes between the triggering jump and our order)",
            "informative": instrument["analyzable"],
        },
        "counterfactual_direction": counterfactual,
        "settled_rows": [
            {
                "ticker": r.get("ticker"),
                "topic": r.get("topic"),
                "side": r.get("side"),
                "count": r.get("count"),
                "price_cents": r.get("price_cents"),
                "fee_usd": r.get("fee_usd"),
                "pnl_usd": r.get("pnl_usd"),
                "result": r.get("result"),
                "settled_at": r.get("settled_at"),
                "ts": r.get("ts"),
                "source": r.get("source"),
            }
            for r in sorted(settled, key=lambda x: (x.get("ts") or ""))
        ],
        "pnl": pnl,
        "verdict": verdict,
        "notes": [
            "Denominator of every fill rate is the set of rows where the exchange returned an "
            "order object — a submission the venue accepted. Rows refused before that point are "
            "counted as rejections, never as no-fills.",
            "resting is not a fill: those orders were live and unfilled when the row was written.",
            "Wilson intervals are reported for every rate; no rate is quoted without one, and a "
            "bucket with fewer than 5 submissions is not evidence either way.",
            "size_at_ask is the depth recorded at the moment of the order, so it can only support "
            "a descriptive reading of the thin-book hypothesis — not a causal one.",
            "The single best settled trade is called out because a positive total that depends on "
            "one trade is a warning, not a result.",
            "Depth and delay are recorded only on fills and pre-submission rejections, so the "
            "thin-book and late-entry hypotheses are untested here; the report says so rather "
            "than computing a fill rate over rows that already filled.",
            "Unfilled rows carry no limit price, so their outcome is reported as a direction count "
            "with an interval, never as money.",
        ],
    }


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Build the demo execution-quality report.")
    ap.add_argument("--out", default=OUT_PATH)
    ap.add_argument("--check", action="store_true",
                    help="fail (exit 1) if the committed document differs from a fresh build")
    args = ap.parse_args(argv)

    doc = build_report()
    if args.check:
        if not os.path.exists(args.out):
            print(json.dumps({"status": "missing", "path": args.out}))
            return 1
        committed = json.load(open(args.out, encoding="utf-8"))
        same = {k: v for k, v in committed.items() if k != "generated_at"} == \
               {k: v for k, v in doc.items() if k != "generated_at"}
        print(json.dumps({"status": "ok" if same else "stale", "path": args.out}))
        return 0 if same else 1

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
        fh.write("\n")
    print(json.dumps({
        "out": args.out,
        "rows": doc["window"]["rows"],
        "submitted": doc["verdict"]["orders_submitted"],
        "fills": doc["verdict"]["fills"],
        "fill_rate": doc["verdict"]["fill_rate"],
        "net_usd": doc["pnl"]["net_pnl_usd"],
    }, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
