#!/usr/bin/env python3
"""Evaluate a pre-registered strategy on settled, provenance-linked observations.

This offline tool does not fetch feeds, place orders, or decide whether a bet
is suitable. It fails closed unless the immutable pre-registration hash matches
all rows and sample-size, calibration, CLV, and clustered ROI gates pass.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def load_rows(path: Path, prereg_hash: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                required = {
                    "strategy_id", "prereg_sha256", "placed_at", "event_start_at",
                    "settled_at", "event_id", "sport", "side", "market_p_entry",
                    "market_p_close", "model_p", "outcome", "settlement", "stake", "net_profit",
                    "source_urls",
                }
                missing = required - row.keys()
                if missing:
                    raise ValueError(f"missing fields: {', '.join(sorted(missing))}")
                if row["prereg_sha256"] != prereg_hash:
                    raise ValueError("pre-registration hash mismatch")
                if row["side"] not in {"YES", "NO"}:
                    raise ValueError("side must be YES or NO")
                numbers = [row[k] for k in ("market_p_entry", "market_p_close", "model_p", "stake", "net_profit")]
                if any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in numbers):
                    raise ValueError("probabilities, stake and P&L values must be finite numbers")
                if any(not 0 <= row[k] <= 1 for k in ("market_p_entry", "market_p_close", "model_p")):
                    raise ValueError("probabilities must be in [0, 1]")
                if row["settlement"] not in {"win", "loss", "push", "void"}:
                    raise ValueError("settlement must be win, loss, push or void")
                if row["settlement"] in {"win", "loss"}:
                    expected = 1 if row["settlement"] == "win" else 0
                    if row["outcome"] != expected:
                        raise ValueError("binary outcome must agree with the win/loss settlement")
                elif row["outcome"] is not None:
                    raise ValueError("push and void outcomes must be null")
                if row["stake"] <= 0:
                    raise ValueError("stake must be positive")
                if not row["event_id"] or not row["sport"]:
                    raise ValueError("event_id and sport must be non-empty")
                if not isinstance(row["source_urls"], list) or not row["source_urls"] or any(
                    not isinstance(url, str) or not url.startswith("https://") for url in row["source_urls"]
                ):
                    raise ValueError("each row needs at least one https source URL")
                placed = parse_time(row["placed_at"])
                start = parse_time(row["event_start_at"])
                settled = parse_time(row["settled_at"])
                if not placed < start < settled:
                    raise ValueError("timestamps must satisfy placed_at < event_start_at < settled_at")
                row["_placed"] = placed
                row["_day"] = placed.date().isoformat()
                row["_market_p"] = row["market_p_entry"] if row["side"] == "YES" else 1 - row["market_p_entry"]
                row["_close_p"] = row["market_p_close"] if row["side"] == "YES" else 1 - row["market_p_close"]
                rows.append(row)
            except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
                raise ValueError(f"{path}:{line_number}: {error}") from error
    if not rows:
        raise ValueError("no settled observations found")
    ids = {row["strategy_id"] for row in rows}
    if len(ids) != 1:
        raise ValueError("input must contain one strategy_id only")
    return rows


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def brier(probabilities: list[float], outcomes: list[int]) -> float:
    if len(probabilities) != len(outcomes) or not probabilities:
        raise ValueError("Brier score needs equally-sized, non-empty arrays")
    return statistics.mean((p - y) ** 2 for p, y in zip(probabilities, outcomes))


def clustered_roi_interval(rows: list[dict[str, Any]], iterations: int, seed: int) -> tuple[float, float]:
    clusters: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        clusters[row["_day"]].append(row)
    days = list(clusters.values())
    rng = random.Random(seed)
    estimates: list[float] = []
    for _ in range(iterations):
        sample = [rng.choice(days) for _ in days]
        stake = sum(row["stake"] for day in sample for row in day)
        if stake:
            estimates.append(sum(row["net_profit"] for day in sample for row in day) / stake)
    estimates.sort()
    return estimates[int(.025 * (len(estimates) - 1))], estimates[int(.975 * (len(estimates) - 1))]


def evaluate(rows: list[dict[str, Any]], min_bets: int, min_days: int, min_span_days: int,
             iterations: int, seed: int) -> dict[str, Any]:
    decisive = [row for row in rows if row["settlement"] in {"win", "loss"}]
    if not decisive:
        raise ValueError("no decisive win/loss observations available for probability scoring")
    outcomes = [int(row["outcome"]) for row in decisive]
    model_probs = [float(row["model_p"]) for row in decisive]
    market_probs = [float(row["_market_p"]) for row in decisive]
    eps = 1e-12
    model_logloss = statistics.mean(-y * math.log(max(eps, p)) - (1-y) * math.log(max(eps, 1-p)) for p, y in zip(model_probs, outcomes))
    market_logloss = statistics.mean(-y * math.log(max(eps, p)) - (1-y) * math.log(max(eps, 1-p)) for p, y in zip(market_probs, outcomes))
    model_brier = brier(model_probs, outcomes)
    market_brier = brier(market_probs, outcomes)
    stake = sum(float(row["stake"]) for row in rows)
    profit = sum(float(row["net_profit"]) for row in rows)
    roi = profit / stake
    clv = statistics.mean((row["_close_p"] - row["_market_p"]) for row in decisive)
    days = {row["_day"] for row in decisive}
    dates = [row["_placed"] for row in decisive]
    span = (max(dates) - min(dates)).days
    roi_low, roi_high = clustered_roi_interval(rows, iterations, seed)
    gates = {
        "minimum_settled_win_loss_bets": len(decisive) >= min_bets,
        "minimum_distinct_entry_days": len(days) >= min_days,
        "minimum_calendar_span_days": span >= min_span_days,
        "model_brier_beats_entry_market": model_brier < market_brier,
        "model_logloss_beats_entry_market": model_logloss < market_logloss,
        "positive_mean_closing_line_value": clv > 0,
        "positive_95pct_clustered_roi_lower_bound": roi_low > 0,
    }
    return {
        "status": "PASS" if all(gates.values()) else "FAIL",
        "strategy_id": rows[0]["strategy_id"],
        "placed_positions": len(rows),
        "decisive_win_loss_bets": len(decisive),
        "pushes": sum(row["settlement"] == "push" for row in rows),
        "voids": sum(row["settlement"] == "void" for row in rows),
        "distinct_entry_days": len(days),
        "calendar_span_days": span,
        "total_stake": round(stake, 6),
        "net_profit": round(profit, 6),
        "roi": round(roi, 6),
        "clustered_roi_95pct_interval": [round(roi_low, 6), round(roi_high, 6)],
        "mean_clv_probability_points": round(clv, 6),
        "model_brier": round(model_brier, 6),
        "entry_market_brier": round(market_brier, 6),
        "model_log_loss": round(model_logloss, 6),
        "entry_market_log_loss": round(market_logloss, 6),
        "gates": gates,
        "warning": "Historical evaluation only; this is not proof of future profitability. Validate data rights, settlement rules, fees and execution separately.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prereg", type=Path, required=True, help="Frozen JSON pre-registration file")
    parser.add_argument("--observations", type=Path, required=True, help="Settled observations in JSONL format")
    parser.add_argument("--min-bets", type=int, default=200)
    parser.add_argument("--min-days", type=int, default=30)
    parser.add_argument("--min-span-days", type=int, default=180)
    parser.add_argument("--bootstrap-iterations", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=20261217)
    args = parser.parse_args()
    try:
        if not args.prereg.is_file() or not args.observations.is_file():
            raise ValueError("pre-registration and observation files must exist")
        prereg = json.loads(args.prereg.read_text(encoding="utf-8"))
        prereg_fields = {"strategy_id", "signal", "thresholds", "universe", "settlement_rule", "registered_at"}
        if not isinstance(prereg, dict) or prereg_fields - prereg.keys():
            raise ValueError(f"pre-registration must contain: {', '.join(sorted(prereg_fields))}")
        if not all(prereg.get(field) for field in prereg_fields):
            raise ValueError("all required pre-registration fields must be non-empty")
        registered_at = parse_time(prereg["registered_at"])
        if args.bootstrap_iterations < 1000 or args.min_bets < 1 or args.min_days < 1 or args.min_span_days < 0:
            raise ValueError("invalid gate parameters; bootstrap iterations must be >= 1000")
        digest = sha256_file(args.prereg)
        rows = load_rows(args.observations, digest)
        if rows[0]["strategy_id"] != prereg["strategy_id"]:
            raise ValueError("strategy_id does not match pre-registration")
        if any(registered_at >= row["_placed"] for row in rows):
            raise ValueError("pre-registration must be timestamped before every observation entry")
        report = evaluate(rows, args.min_bets, args.min_days, args.min_span_days, args.bootstrap_iterations, args.seed)
        report["prereg_sha256"] = digest
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["status"] == "PASS" else 2
    except (ValueError, OSError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "BLOCKED", "error": str(error)}, indent=2), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
