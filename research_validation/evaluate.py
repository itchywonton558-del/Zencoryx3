"""Cost-aware holdout diagnostics. Never authorizes a bet or certifies provenance.

Usage: python -m research_validation.evaluate INPUT.json HOLDOUT_START [--seed N]
See README.md for the explicit schema, limitations and test data.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import random
from typing import Any
from urllib.parse import urlparse


def timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field}: expected an ISO-8601 timestamp with timezone")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field}: invalid timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field}: timezone required")
    return parsed.astimezone(timezone.utc)


def number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{field}: expected a finite number")
    return float(value)


def validate(row: Any) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise ValueError("row must be an object")
    for field in ("pick_id", "strategy_id", "game_id", "prereg_sha256"):
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise ValueError(f"{field}: required nonempty string")
    digest = row["prereg_sha256"]
    if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError("prereg_sha256: expected lowercase SHA-256 hex")
    if row.get("data_class") not in ("OBSERVED", "SIMULATED"):
        raise ValueError("data_class must be OBSERVED or SIMULATED")
    for field in ("price_source", "result_source"):
        value = row.get(field)
        if not isinstance(value, str):
            raise ValueError(f"{field}: HTTPS URL required (not proof of provenance)")
        url = urlparse(value)
        if url.scheme != "https" or not url.netloc or url.username or url.password:
            raise ValueError(f"{field}: HTTPS URL required (not proof of provenance)")
    times = {field: timestamp(row.get(field), field) for field in (
        "frozen_at", "inputs_available_at", "quote_at", "decision_at", "event_start_at",
        "settled_at", "result_observed_at")}
    if not (times["frozen_at"] < times["decision_at"] < times["event_start_at"] <= times["settled_at"] <= times["result_observed_at"]):
        raise ValueError("timestamps: freeze < decision < start <= settlement <= observation required")
    if times["inputs_available_at"] > times["decision_at"] or times["quote_at"] > times["decision_at"]:
        raise ValueError("timestamps: input and quote must be available by decision")
    price = number(row.get("price"), "price")
    fee = number(row.get("fee"), "fee")
    if not 0 < price < 1 or fee < 0:
        raise ValueError("price must be strictly between 0 and 1 and fee must be nonnegative")
    quantity = row.get("quantity")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        raise ValueError("quantity must be a positive integer")
    for field in ("model_probability", "market_probability"):
        p = number(row.get(field), field)
        if not 0 < p < 1:
            raise ValueError(f"{field}: must be strictly between 0 and 1")
    if row.get("outcome") not in ("win", "loss", "void"):
        raise ValueError("outcome must be win, loss, or void")
    return {**row, "_times": times}


def _scores(rows: list[dict[str, Any]], key: str) -> dict[str, float] | None:
    if not rows:
        return None
    scores = []
    for row in rows:
        p = row[key]
        y = 1 if row["outcome"] == "win" else 0
        scores.append(((p-y)**2, -(y*math.log(p)+(1-y)*math.log1p(-p))))
    return {"brier": sum(s[0] for s in scores)/len(scores),
            "log_loss": sum(s[1] for s in scores)/len(scores)}


def evaluate(rows: list[dict[str, Any]], holdout_start: str, *, seed: int = 0,
             resamples: int = 5000) -> dict[str, Any]:
    """Return diagnostics only; input labels/URLs/hashes are *not* verified evidence."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("at least one row is required")
    if isinstance(resamples, bool) or not isinstance(resamples, int) or resamples < 100:
        raise ValueError("at least 100 bootstrap resamples required")
    boundary = timestamp(holdout_start, "holdout_start")
    checked = [validate(row) for row in rows]
    ids = [row["pick_id"] for row in checked]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate pick_id")
    if (len({row["strategy_id"] for row in checked}) != 1
            or len({row["prereg_sha256"] for row in checked}) != 1
            or len({row["_times"]["frozen_at"] for row in checked}) != 1):
        raise ValueError("evaluate exactly one frozen strategy per run")
    if len({row["data_class"] for row in checked}) != 1:
        raise ValueError("do not mix simulated and observed rows")
    # Requiring the claimed freeze before the boundary is not proof of preregistration.
    if any(row["_times"]["frozen_at"] >= boundary for row in checked):
        raise ValueError("strategy freeze must precede the holdout boundary")
    selected = [r for r in checked if r["_times"]["decision_at"] >= boundary]
    if not selected:
        raise ValueError("no decisions in the requested holdout")
    by_day: dict[str, list[float]] = {}
    staked = pnl = 0.0
    for r in selected:
        stake = r["price"] * r["quantity"]
        payout = (r["quantity"] if r["outcome"] == "win" else
                  stake if r["outcome"] == "void" else 0.0)
        profit = payout - stake - r["fee"]
        staked += stake
        pnl += profit
        day = r["_times"]["event_start_at"].date().isoformat()
        cluster = by_day.setdefault(day, [0.0, 0.0])
        cluster[0] += profit
        cluster[1] += stake
    days = list(by_day.values())
    ci = None
    if len(days) >= 2:
        rng = random.Random(seed)
        samples = []
        for _ in range(resamples):
            draw = [rng.choice(days) for _ in days]
            samples.append(sum(d[0] for d in draw) / sum(d[1] for d in draw))
        samples.sort()
        ci = [samples[int((resamples-1)*0.025)], samples[int((resamples-1)*0.975)]]
    graded = [r for r in selected if r["outcome"] != "void"]
    return {
        "strategy_id": checked[0]["strategy_id"], "data_class": checked[0]["data_class"],
        "holdout_start_utc": boundary.isoformat(), "holdout_rows": len(selected),
        "pre_holdout_rows_excluded": len(checked) - len(selected),
        "wins": sum(r["outcome"] == "win" for r in selected),
        "losses": sum(r["outcome"] == "loss" for r in selected),
        "voids": sum(r["outcome"] == "void" for r in selected),
        "staked": staked, "net_pnl_after_recorded_fees": pnl, "roi": pnl/staked,
        "model_scores": _scores(graded, "model_probability"),
        "market_scores": _scores(graded, "market_probability"),
        "event_day_clusters_utc": len(days), "cluster_bootstrap_roi_95pct": ci,
        "bootstrap_seed": seed, "bootstrap_resamples": resamples,
        "publishable": False, "trading_authorized": False,
        "limitations": ["Input source URLs, outcomes, fees and claimed freeze are not independently verified.",
                        "Time order does not prove holdout isolation or complete records.",
                        "Day-cluster bootstrap is descriptive, not a promotion or multiple-testing test.",
                        "Binary unit-payout contracts only; no parlay correlation or sportsbook-specific rules."],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("holdout_start", help="ISO-8601 timestamp with timezone")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        result = evaluate(payload, args.holdout_start, seed=args.seed)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        parser.exit(2, f"input rejected: {exc}\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
