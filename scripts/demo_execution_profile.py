#!/usr/bin/env python3
"""Execution profile of Kalshi DEMO orders from data/demo/trades.jsonl.

Read-only: no network, no orders. Reports counts that are defined from the
rows themselves, so a reviewer can recompute them:

  * orders_attempted   rows whose `order` is not null
  * rejected           status == "rejected" (error text kept as a class)
  * resting            status == "resting"
  * filled_open        status == "filled" (filled, not yet settled)
  * filled_settled     status == "settled" (filled AND settled; the only
                       rows with a position outcome)
  * no_fill            status == "no_fill" (never filled; may still carry
                       settled=true and a market result, which is NOT a trade result)
  * fill_rate          (filled_open + filled_settled) / (orders_attempted - rejected)

Price bands use `price_cents` on filled rows only. With so few filled rows the
bands are reported with their n and are not evidence of any edge.
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

TRADES = Path("data/demo/trades.jsonl")
OUT = Path("reports/demo_execution_profile.json")
BANDS = [(0, 25), (25, 50), (50, 75), (75, 100)]


def error_class(err: str | None) -> str | None:
    if not err:
        return None
    if "mutations disabled" in err:
        return "mutations_disabled"
    if "insufficient_shard_balance" in err:
        return "insufficient_shard_balance"
    if err.startswith("HTTP 404"):
        return "http_404_other"
    return "other"


def profile(rows: list[dict]) -> dict:
    attempted = [r for r in rows if r.get("order") is not None]
    status = collections.Counter(r.get("status") for r in rows)
    rejected = status.get("rejected", 0)
    filled_open = status.get("filled", 0)
    filled_settled = status.get("settled", 0)
    denom = len(attempted) - rejected
    errors = collections.Counter(error_class(r.get("error")) for r in rows if r.get("error"))
    bands = []
    filled = [r for r in rows if r.get("status") in ("filled", "settled")
              and r.get("price_cents") is not None]
    for lo, hi in BANDS:
        sel = [r for r in filled if lo <= float(r["price_cents"]) < hi or
               (hi == 100 and float(r["price_cents"]) == 100)]
        bands.append({"price_cents": f"{lo}-{hi}", "n": len(sel)})
    settled_rows = [r for r in rows if r.get("settled") is True]
    return {
        "schema": "demo_execution_profile/1",
        "rows": len(rows),
        "orders_attempted": len(attempted),
        "status_counts": dict(sorted(status.items(), key=lambda kv: str(kv[0]))),
        "rejected": rejected,
        "resting": status.get("resting", 0),
        "filled_open": filled_open,
        "filled_settled": filled_settled,
        "no_fill": status.get("no_fill", 0),
        "fill_rate": round((filled_open + filled_settled) / denom, 4) if denom > 0 else None,
        "fill_rate_denominator": denom,
        "error_classes": dict(errors),
        "settled_flag_true_rows": len(settled_rows),
        "settled_flag_true_but_not_filled": sum(
            1 for r in settled_rows if r.get("status") != "settled"),
        "filled_price_bands": bands,
        "strategies": dict(collections.Counter(r.get("strategy_id") for r in rows)),
        "caveat": ("Small sample. Position outcomes come only from status == settled. "
                   "The settled flag on no_fill rows is a market result, not a trade result."),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--trades", type=Path, default=TRADES)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    rows = [json.loads(line) for line in args.trades.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    out = profile(rows)
    out["source"] = str(args.trades)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"rows={out['rows']} attempted={out['orders_attempted']} "
          f"filled_settled={out['filled_settled']} fill_rate={out['fill_rate']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
