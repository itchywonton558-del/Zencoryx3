"""Independent, fail-closed diagnostics for recorded one-contract replays.

This module does not place orders, authorize bets, tune frozen strategies, or
fetch network resources. It recomputes PnL arithmetic, checks entry time against
recorded market close, separates verified from unverified liquidity, bootstraps
UTC-day clusters, reports a market-null luck diagnostic, and computes pairwise
return correlations. A research pass is never trading authorization.

Usage:
  python -m research_validation.cluster_audit --current-replay \
    --out data/review/cluster_audit_775dff50_after.json
  python -m research_validation.cluster_audit --replay-doc /tmp/replay.json \
    --out data/review/cluster_audit_775dff50_before.json

Input URLs and timestamps are evidence fields, not proof that this run fetched
those URLs. Missing evidence remains null and produces an irregularity.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "cluster-audit/1"
OFFICIAL_MARKETS_URL = "https://demo-api.kalshi.co/trade-api/v2/markets"
FEE_SCHEDULE_URL = "https://kalshi.com/docs/kalshi-fee-schedule.pdf"
OFFICIAL_HOSTS = {"demo-api.kalshi.co", "external-api.demo.kalshi.co"}
NOISE_BAND_Z = 3.0
MIN_VERIFIED_SAMPLE = 30
MAX_CONCENTRATION_SHARE = 0.80


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str | None:
    try:
        return sha256_bytes(path.read_bytes())
    except OSError:
        return None


def parse_ts(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}: timezone-aware ISO-8601 timestamp required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field}: invalid timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field}: timezone required")
    return parsed.astimezone(timezone.utc)


def finite_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field}: finite number required")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{field}: finite number required")
    return result


def official_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = urlparse(value)
        return (parsed.scheme == "https" and parsed.hostname in OFFICIAL_HOSTS
                and not parsed.username and not parsed.password)
    except ValueError:
        return False


def flatten_trades(replay_doc: dict) -> list[dict]:
    """Validate and flatten a full replay document; malformed rows fail the audit."""
    if not isinstance(replay_doc, dict) or not isinstance(replay_doc.get("results"), list):
        raise ValueError("replay document must contain a results list")
    rows: list[dict] = []
    for result in replay_doc["results"]:
        if not isinstance(result, dict) or not isinstance(result.get("trades"), list):
            raise ValueError("each replay result must contain a trades list")
        spec = result.get("spec") or {}
        for original in result["trades"]:
            if not isinstance(original, dict):
                raise ValueError("trade row must be an object")
            row = dict(original)
            row.setdefault("strategy_id", spec.get("id"))
            for field in ("strategy_id", "ticker", "entry_ts", "side", "fill_quality"):
                if not isinstance(row.get(field), str) or not row[field]:
                    raise ValueError(f"trade {field}: nonempty string required")
            if row["side"] not in ("yes", "no"):
                raise ValueError("trade side must be yes or no")
            if (isinstance(row.get("contracts"), bool)
                    or not isinstance(row.get("contracts"), int)
                    or row.get("contracts") != 1):
                raise ValueError("this audit accepts only the replay's one-contract rows")
            price = finite_number(row.get("entry_price_cents"), "entry_price_cents")
            fee = finite_number(row.get("fee_cents"), "fee_cents")
            if not 0 < price < 100 or fee < 0:
                raise ValueError("trade price/fee outside valid binary-contract bounds")
            entry = parse_ts(row["entry_ts"], "entry_ts")
            row["_entry"] = entry
            row["_day"] = entry.date().isoformat()
            row["_price"] = price
            row["_fee"] = fee
            row["_observation_status"] = "NOT_SETTLED"
            if not isinstance(row.get("graded"), bool):
                raise ValueError("trade graded must be a boolean")
            graded = row["graded"]
            row["_graded"] = graded
            if not graded and (row.get("result") in ("yes", "no") or row.get("pnl_cents") is not None):
                raise ValueError("open trade carries a result or PnL; grading state is inconsistent")
            if graded:
                if row.get("result") not in ("yes", "no"):
                    raise ValueError("graded trade requires an observed yes/no result")
                # Derive observation validity from timestamps, never trust a
                # self-reported status field. Missing evidence is not a pass.
                observed = row.get("settlement_observed_at")
                if not observed:
                    row["_observation_status"] = "UNVERIFIED_MISSING"
                else:
                    try:
                        observed_dt = parse_ts(observed, "settlement_observed_at")
                        row["_observation_status"] = (
                            "VERIFIED_AFTER_ENTRY" if observed_dt > entry
                            else "INVALID_NOT_AFTER_ENTRY"
                        )
                    except ValueError:
                        row["_observation_status"] = "UNVERIFIED_INVALID"
                pnl = finite_number(row.get("pnl_cents"), "pnl_cents")
                expected = (100.0 if row["result"] == row["side"] else 0.0) - price - fee
                if abs(pnl - expected) > 0.011:
                    raise ValueError(
                        f"PnL arithmetic mismatch for {row['strategy_id']} {row['ticker']}: "
                        f"recorded {pnl}, recomputed {expected}"
                    )
                row["_pnl"] = pnl
            else:
                row["_pnl"] = None
            rows.append(row)
    return rows


def load_resolutions(path: Path) -> dict[str, dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    markets = doc.get("markets") if isinstance(doc, dict) else None
    if not isinstance(markets, dict):
        raise ValueError("resolutions document must contain a markets object")
    return {str(k): v for k, v in markets.items() if isinstance(v, dict)}


def close_time_audit(rows: Iterable[dict], resolutions: dict[str, dict]) -> dict:
    violations: list[dict] = []
    missing_close = 0
    invalid_close = 0
    graded_violations = 0
    invalid_graded_pnl = 0.0
    missing_close_by_strategy: dict[str, int] = defaultdict(int)
    for row in rows:
        resolution = resolutions.get(row["ticker"]) or {}
        raw_close = resolution.get("close_time") or row.get("close_time")
        source = resolution.get("source_url") or row.get("settlement_source")
        if raw_close is None:
            missing_close += 1
            missing_close_by_strategy[row["strategy_id"]] += 1
            continue
        try:
            close = parse_ts(raw_close, "close_time")
        except ValueError:
            invalid_close += 1
            if row["_graded"]:
                graded_violations += 1
                invalid_graded_pnl += row["_pnl"]
            violations.append({
                "strategy_id": row["strategy_id"], "ticker": row["ticker"],
                "entry_ts": row["entry_ts"], "close_time": raw_close,
                "reason": "invalid_close_time", "graded": row["_graded"],
                "pnl_cents": row["_pnl"], "source_url": source if official_url(source) else None,
                "flag": "UNVERIFIED_CLOSE_TIME",
            })
            continue
        if row["_entry"] >= close:
            graded_violations += int(row["_graded"])
            invalid_graded_pnl += row["_pnl"] or 0.0
            violations.append({
                "strategy_id": row["strategy_id"], "ticker": row["ticker"],
                "entry_ts": row["entry_ts"], "close_time": raw_close,
                "seconds_at_or_after_close": (row["_entry"] - close).total_seconds(),
                "reason": "entry_at_or_after_close", "graded": row["_graded"],
                "pnl_cents": row["_pnl"], "source_url": source if official_url(source) else None,
                "flag": "INVALID_PRECLOSE_FILL" if official_url(source) else "INVALID_FILL_SOURCE_UNVERIFIED",
            })
    return {
        "violations": violations,
        "count": len(violations),
        "graded_count": graded_violations,
        "invalid_graded_pnl_cents": round(invalid_graded_pnl, 4),
        "missing_close_rows": missing_close,
        "missing_close_by_strategy": dict(sorted(missing_close_by_strategy.items())),
        "invalid_close_rows": invalid_close,
    }


def settlement_observation_audit(rows: Iterable[dict]) -> dict:
    """Fail closed on result evidence that is missing or not after entry."""
    counts = {"graded": 0, "verified_after_entry": 0, "missing": 0,
              "invalid": 0, "not_after_entry": 0}
    violations: list[dict] = []
    for row in rows:
        if not row["_graded"]:
            continue
        counts["graded"] += 1
        status = row["_observation_status"]
        if status == "VERIFIED_AFTER_ENTRY":
            counts["verified_after_entry"] += 1
            continue
        key = ("missing" if status == "UNVERIFIED_MISSING" else
               "invalid" if status == "UNVERIFIED_INVALID" else "not_after_entry")
        counts[key] += 1
        violations.append({
            "strategy_id": row["strategy_id"], "ticker": row["ticker"],
            "entry_ts": row["entry_ts"],
            "settlement_observed_at": row.get("settlement_observed_at"),
            "status": status, "pnl_cents": row["_pnl"],
            "source_url": (row.get("settlement_source")
                           if official_url(row.get("settlement_source")) else None),
        })
    return {**counts, "unverified_rows": len(violations), "violations": violations}


def _percentile(sorted_values: list[float], q: float) -> float:
    # Nearest-rank percentile; deterministic and independent of report.py.
    index = max(0, min(len(sorted_values) - 1, math.ceil(q * len(sorted_values)) - 1))
    return sorted_values[index]


def cluster_bootstrap(rows: list[dict], *, resamples: int, seed: int,
                      bonferroni_k: int = 1) -> dict:
    """Resample whole UTC-entry-day clusters, preserving within-day dependence."""
    if isinstance(resamples, bool) or not isinstance(resamples, int) or resamples < 100:
        raise ValueError("at least 100 bootstrap resamples required")
    if bonferroni_k < 1:
        raise ValueError("bonferroni_k must be positive")
    by_day: dict[str, float] = defaultdict(float)
    for row in rows:
        by_day[row["_day"]] += row["_pnl"]
    names = sorted(by_day)
    base = {
        "clusters": len(names), "resamples": resamples, "seed": seed,
        "ci95_lb": None, "ci95_ub": None, "bonferroni_lb": None,
        "bonferroni_alpha": 0.05 / bonferroni_k,
        "method": "nearest-rank percentile bootstrap of total PnL over UTC entry-day clusters",
    }
    if len(names) < 2:
        base["reason"] = "fewer than two UTC-day clusters"
        return base
    values = [by_day[name] for name in names]
    rng = random.Random(seed)
    totals = sorted(sum(values[rng.randrange(len(values))] for _ in values)
                    for _ in range(resamples))
    base.update({
        "ci95_lb": round(_percentile(totals, 0.025), 4),
        "ci95_ub": round(_percentile(totals, 0.975), 4),
        "bonferroni_lb": round(_percentile(totals, 0.05 / bonferroni_k), 4),
    })
    return base


def luck_diagnostic(rows: list[dict]) -> dict:
    """Market-null z diagnostic; not a skill certificate or team-level estimate.

    Null: the purchased side's ask is its true probability. Expected net is then
    exactly negative the recorded fee. UTC days are independent clusters; within-
    day dependence is left arbitrary in the cluster variance diagnostic.
    """
    centered_by_day: dict[str, float] = defaultdict(float)
    centered_total = 0.0
    iid_variance = 0.0
    for row in rows:
        q = row["_price"] / 100.0
        centered = row["_pnl"] + row["_fee"]  # actual - E[net | null] = pnl + fee
        centered_total += centered
        centered_by_day[row["_day"]] += centered
        iid_variance += 10000.0 * q * (1.0 - q)
    cluster_sums = list(centered_by_day.values())
    cluster_variance = sum(value * value for value in cluster_sums)

    def zscore(variance: float) -> float | None:
        return round(centered_total / math.sqrt(variance), 4) if variance > 0 else None

    iid_z = zscore(iid_variance)
    cluster_z = zscore(cluster_variance) if len(cluster_sums) >= 2 else None
    return {
        "null": "purchased-side ask is the true probability; expected net equals negative fee",
        "expected_net_cents": round(-sum(row["_fee"] for row in rows), 4),
        "centered_net_cents": round(centered_total, 4),
        "iid_z": iid_z,
        "utc_day_cluster_z": cluster_z,
        "noise_band_abs_z": NOISE_BAND_Z,
        "outside_noise_band": (abs(cluster_z) > NOISE_BAND_Z
                               if cluster_z is not None else None),
        "team_z": None,
        "team_flag": "UNVERIFIED: source rows do not provide a verified team mapping; not inferred",
        "interpretation": "diagnostic only; a z-score alone does not establish skill or causation",
    }


def _net(rows: list[dict]) -> float:
    return round(sum(row["_pnl"] for row in rows), 4)


def _split(rows: list[dict]) -> dict:
    ordered = sorted(rows, key=lambda row: (row["_entry"], row["ticker"]))
    if len(ordered) < 10:
        return {"first_n": 0, "second_n": len(ordered), "first_net_cents": None,
                "second_net_cents": None, "reason": "fewer than 10 graded rows"}
    mid = len(ordered) // 2
    first, second = ordered[:mid], ordered[mid:]
    return {"first_n": len(first), "second_n": len(second),
            "first_net_cents": _net(first), "second_net_cents": _net(second),
            "split_at": second[0]["entry_ts"], "reason": None}


def _concentration(rows: list[dict]) -> dict:
    if not rows:
        return {"top_day_gross_win_share": None, "top_topic_gross_win_share": None,
                "best_trade_gross_win_share": None, "net_without_best_day_cents": None,
                "net_without_best_trade_cents": None}
    net = _net(rows)
    by_day: dict[str, float] = defaultdict(float)
    by_topic: dict[str, float] = defaultdict(float)
    day_net: dict[str, float] = defaultdict(float)
    gross_win = 0.0
    for row in rows:
        day_net[row["_day"]] += row["_pnl"]
        if row["_pnl"] > 0:
            gross_win += row["_pnl"]
            by_day[row["_day"]] += row["_pnl"]
            by_topic[row.get("topic") or "UNKNOWN"] += row["_pnl"]
    best_trade = max(row["_pnl"] for row in rows)
    best_day = max(day_net.values())

    def share(values: dict[str, float]) -> float | None:
        return round(max(values.values()) / gross_win, 6) if values and gross_win > 0 else None

    return {
        "top_day_gross_win_share": share(by_day),
        "top_topic_gross_win_share": share(by_topic),
        "best_trade_gross_win_share": (round(best_trade / gross_win, 6)
                                       if best_trade > 0 and gross_win > 0 else None),
        "net_without_best_day_cents": round(net - best_day, 4),
        "net_without_best_trade_cents": round(net - best_trade, 4),
        "gross_positive_pnl_cents": round(gross_win, 4),
        "limit": MAX_CONCENTRATION_SHARE,
    }


def _provenance(rows: list[dict]) -> dict:
    gaps = defaultdict(int)
    wrong_host = 0
    for row in rows:
        provenance = row.get("provenance") or {}
        entry_url = provenance.get("url")
        settlement_url = row.get("settlement_source")
        if not entry_url:
            gaps["entry_url_missing"] += 1
        elif not official_url(entry_url):
            wrong_host += 1
        if not provenance.get("fetched_at"):
            gaps["entry_retrieval_time_missing"] += 1
        if not settlement_url:
            gaps["settlement_url_missing"] += 1
        elif not official_url(settlement_url):
            wrong_host += 1
        if not row.get("settlement_observed_at"):
            gaps["settlement_observation_time_missing"] += 1
        else:
            try:
                parse_ts(row["settlement_observed_at"], "settlement_observed_at")
            except ValueError:
                gaps["settlement_observation_time_invalid"] += 1
    return {"gaps": dict(sorted(gaps.items())), "nonofficial_url_rows": wrong_host,
            "status": "FAIL" if wrong_host else ("NOT_EVALUABLE" if gaps else "PASS")}


def summarize_strategy(strategy_id: str, rows: list[dict], *, resamples: int,
                       seed: int, bonferroni_k: int, close: dict) -> dict:
    graded = [row for row in rows if row["_graded"]]
    liquidity_checked = []
    for row in graded:
        if row["fill_quality"] != "liquidity_checked":
            continue
        try:
            if finite_number(row.get("size_at_ask"), "size_at_ask") >= 1:
                liquidity_checked.append(row)
        except ValueError:
            # A claimed checked fill without numeric depth is not verified.
            continue
    observation = settlement_observation_audit(graded)
    verified = [row for row in liquidity_checked
                if row["_observation_status"] == "VERIFIED_AFTER_ENTRY"]
    unverified = [row for row in graded if row not in liquidity_checked]
    observation_unverified = [row for row in graded
                              if row["_observation_status"] != "VERIFIED_AFTER_ENTRY"]
    close_ids = {(v["strategy_id"], v["ticker"], v["entry_ts"])
                 for v in close["violations"]}
    valid_graded = [row for row in graded
                    if (row["strategy_id"], row["ticker"], row["entry_ts"]) not in close_ids]
    entry_stake = round(sum(row["_price"] for row in graded), 4)
    fees = round(sum(row["_fee"] for row in graded), 4)
    capital = round(entry_stake + fees, 4)
    net = _net(graded) if graded else None
    boot = cluster_bootstrap(graded, resamples=resamples, seed=seed,
                             bonferroni_k=bonferroni_k) if graded else {
        "clusters": 0, "ci95_lb": None, "ci95_ub": None, "bonferroni_lb": None}
    verified_boot = (cluster_bootstrap(verified, resamples=resamples, seed=seed + 1,
                                      bonferroni_k=bonferroni_k)
                     if verified else {"clusters": 0, "ci95_lb": None, "bonferroni_lb": None})
    split = _split(verified)
    concentration = _concentration(verified)
    provenance = _provenance(graded)
    strategy_close = {
        "all_rows": sum(v["strategy_id"] == strategy_id for v in close["violations"]),
        "graded_rows": sum(v["strategy_id"] == strategy_id and v["graded"]
                           for v in close["violations"]),
        "missing_close_rows": close["missing_close_by_strategy"].get(strategy_id, 0),
    }
    verified_net = _net(verified) if verified else None
    checks = {
        "preclose_evidence": "FAIL" if strategy_close["all_rows"] else (
            "NOT_EVALUABLE" if strategy_close["missing_close_rows"] else "PASS"),
        "provenance": provenance["status"],
        "settlement_observation": (
            "FAIL" if observation["invalid"] or observation["not_after_entry"] else
            "NOT_EVALUABLE" if observation["missing"] else "PASS"
        ),
        "fill_coverage": "PASS" if not unverified else "NOT_EVALUABLE",
        "verified_sample": "PASS" if len(verified) >= MIN_VERIFIED_SAMPLE else "NOT_EVALUABLE",
        "positive_verified_pnl": ("NOT_EVALUABLE" if verified_net is None else
                                  "PASS" if verified_net > 0 else "FAIL"),
        "verified_cluster_ci": ("NOT_EVALUABLE" if verified_boot.get("ci95_lb") is None else
                                "PASS" if verified_boot["ci95_lb"] > 0 else "FAIL"),
        "verified_bonferroni_ci": ("NOT_EVALUABLE" if verified_boot.get("bonferroni_lb") is None
                                   else "PASS" if verified_boot["bonferroni_lb"] > 0 else "FAIL"),
        "chronological_halves": ("NOT_EVALUABLE" if split["first_net_cents"] is None else
                                 "PASS" if min(split["first_net_cents"],
                                               split["second_net_cents"]) > 0 else "FAIL"),
        "concentration": ("NOT_EVALUABLE" if len(verified) < MIN_VERIFIED_SAMPLE
                          or concentration["top_day_gross_win_share"] is None
                          or concentration["top_topic_gross_win_share"] is None else
                          "PASS" if max(concentration["top_day_gross_win_share"],
                                        concentration["top_topic_gross_win_share"])
                          <= MAX_CONCENTRATION_SHARE else "FAIL"),
    }
    # This dictionary is itself a published diagnostic row; keep its provenance
    # explicit for the repository-wide row auditor as well as the strategy row.
    checks["source_url"] = OFFICIAL_MARKETS_URL
    if any(value == "FAIL" for value in checks.values()) or (net is not None and net <= 0):
        status = "FAIL"
    elif any(value == "NOT_EVALUABLE" for value in checks.values()):
        status = "NOT_EVALUABLE"
    else:
        status = "RESEARCH_PASS_ONLY"
    return {
        "strategy_id": strategy_id,
        "status": status,
        "trading_authorized": False,
        "publishable_as_bet": False,
        "source_url": OFFICIAL_MARKETS_URL,
        "fee_schedule_url": FEE_SCHEDULE_URL,
        "source_note": "aggregate of recorded rows; official endpoints were not re-fetched by this audit",
        "counts": {"all_trades": len(rows), "graded": len(graded),
                   "open": len(rows) - len(graded),
                   "liquidity_checked_graded": len(liquidity_checked),
                   "liquidity_unverified_graded": len(unverified),
                   "observation_unverified_graded": len(observation_unverified),
                   "fully_verified_graded": len(verified),
                   "valid_preclose_graded": len(valid_graded)},
        "all_recorded_graded": {
            "net_pnl_cents": net, "entry_stake_cents": entry_stake,
            "fees_cents": fees, "capital_at_risk_including_fees_cents": capital,
            "roi_on_entry_stake": round(net / entry_stake, 6) if net is not None and entry_stake else None,
            "roi_on_capital_including_fees": round(net / capital, 6) if net is not None and capital else None,
            "net_excluding_close_violations_cents": _net(valid_graded) if valid_graded else None,
            "utc_day_cluster_bootstrap": boot,
            "luck": luck_diagnostic(graded) if graded else None,
        },
        "liquidity_checked_only": {
            "net_pnl_cents": verified_net,
            "entry_stake_cents": round(sum(row["_price"] for row in verified), 4),
            "fees_cents": round(sum(row["_fee"] for row in verified), 4),
            "utc_day_cluster_bootstrap": verified_boot,
            "chronological_split": split,
            "concentration": concentration,
            "luck": luck_diagnostic(verified) if verified else None,
        },
        "close_time": strategy_close,
        "settlement_observation": {k: v for k, v in observation.items() if k != "violations"},
        "settlement_observation_violations": observation["violations"],
        "provenance": provenance,
        "independent_checks_not_frozen_gates": checks,
        "limitations": [
            "UTC-day clustering is conservative but does not prove event-level independence.",
            "Liquidity-checked rows are a subset, not a correction or reweighting of unverified fills.",
            "Bootstrap and z diagnostics do not prove a stable future edge or exchange execution.",
            "Freeze chronology and complete history require Git/exchange evidence outside this computation.",
        ],
    }


def pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    dx = [x - mx for x in xs]
    dy = [y - my for y in ys]
    denominator = math.sqrt(sum(x * x for x in dx) * sum(y * y for y in dy))
    if denominator == 0:
        return None
    return round(sum(x * y for x, y in zip(dx, dy)) / denominator, 6)


def correlation_audit(strategies: list[str], rows: list[dict], close: dict) -> list[dict]:
    invalid = {(v["strategy_id"], v["ticker"], v["entry_ts"]) for v in close["violations"]}
    eligible = [row for row in rows if row["_graded"]
                and row["_observation_status"] == "VERIFIED_AFTER_ENTRY"
                and (row["strategy_id"], row["ticker"], row["entry_ts"]) not in invalid]
    output = []
    for i, left in enumerate(strategies):
        for right in strategies[i + 1:]:
            a = [row for row in eligible if row["strategy_id"] == left]
            b = [row for row in eligible if row["strategy_id"] == right]
            for unit, key in (("ticker", "ticker"), ("utc_day", "_day")):
                av: dict[str, float] = defaultdict(float)
                bv: dict[str, float] = defaultdict(float)
                for row in a:
                    av[row[key]] += row["_pnl"]
                for row in b:
                    bv[row[key]] += row["_pnl"]
                common = sorted(set(av) & set(bv))
                value = pearson([av[k] for k in common], [bv[k] for k in common])
                output.append({
                    "a": left, "b": right, "unit": unit, "common": len(common),
                    "pearson": value,
                    "reason": None if value is not None else "fewer than two common units or zero variance",
                    "source_url": OFFICIAL_MARKETS_URL,
                    "note": "descriptive pairwise correlation of valid recorded graded PnL; not independence proof",
                })
    return output


def build_audit(replay_doc: dict, resolutions: dict[str, dict], *, label: str,
                resamples: int = 5000, seed: int = 20261218,
                source_meta: dict | None = None) -> dict:
    rows = flatten_trades(replay_doc)
    if not rows:
        raise ValueError("audit requires at least one complete trade row; empty input is not a pass")
    close = close_time_audit(rows, resolutions)
    strategies = sorted({row["strategy_id"] for row in rows})
    summaries = [summarize_strategy(strategy_id,
                                    [row for row in rows if row["strategy_id"] == strategy_id],
                                    resamples=resamples, seed=seed + i * 1009,
                                    bonferroni_k=len(strategies), close=close)
                 for i, strategy_id in enumerate(strategies)]
    graded = [row for row in rows if row["_graded"]]
    observation = settlement_observation_audit(graded)
    irregularities = []
    if observation["invalid"] or observation["not_after_entry"]:
        irregularities.append({
            "id": "SETTLE-001", "severity": "critical",
            "count": observation["invalid"] + observation["not_after_entry"],
            "detail": "graded result observation is invalid or not strictly after entry",
            "source_url": OFFICIAL_MARKETS_URL,
        })
    if observation["missing"]:
        irregularities.append({
            "id": "SETTLE-002", "severity": "high", "count": observation["missing"],
            "detail": "graded result observation time is missing; ordering is unverified",
            "source_url": OFFICIAL_MARKETS_URL,
        })
    if close["count"]:
        irregularities.append({"id": "CLOSE-001", "severity": "critical",
                               "count": close["count"],
                               "detail": "recorded entries at/after close or with invalid close evidence",
                               "source_url": OFFICIAL_MARKETS_URL})
    if close["missing_close_rows"]:
        irregularities.append({"id": "CLOSE-002", "severity": "high",
                               "count": close["missing_close_rows"],
                               "detail": "close time missing; pre-close execution cannot be proven",
                               "source_url": OFFICIAL_MARKETS_URL})
    for summary in summaries:
        prov = summary["provenance"]
        if prov["status"] != "PASS":
            irregularities.append({"id": f"PROV-{summary['strategy_id']}", "severity": "high",
                                   "count": sum(prov["gaps"].values()) + prov["nonofficial_url_rows"],
                                   "detail": "entry/settlement provenance incomplete or nonofficial",
                                   "source_url": OFFICIAL_MARKETS_URL})
        if summary["counts"]["liquidity_unverified_graded"]:
            irregularities.append({"id": f"LIQ-{summary['strategy_id']}", "severity": "high",
                                   "count": summary["counts"]["liquidity_unverified_graded"],
                                   "detail": "graded fills without recorded ask depth; excluded from checked-only metrics",
                                   "source_url": OFFICIAL_MARKETS_URL})
    return {
        "schema": SCHEMA,
        "generated_at": now_iso(),
        "label": label,
        "data_class": "RECORDED-REPLAY-AUDIT",
        "trading_authorized": False,
        "publishable_as_bet": False,
        "source": source_meta or {},
        "official_sources": [OFFICIAL_MARKETS_URL, FEE_SCHEDULE_URL],
        "source_note": "URLs identify recorded evidence; this offline audit did not re-fetch them",
        "coverage": {"trades": len(rows), "graded": len(graded),
                     "open": len(rows) - len(graded), "strategies": len(strategies)},
        "totals": {"net_pnl_cents": _net(graded) if graded else None,
                   "research_pass_only": sum(s["status"] == "RESEARCH_PASS_ONLY" for s in summaries),
                   "trading_authorized": 0},
        "close_time_audit": {k: v for k, v in close.items() if k != "violations"},
        "close_time_violations": close["violations"],
        "settlement_observation_audit": {k: v for k, v in observation.items() if k != "violations"},
        "settlement_observation_violations": observation["violations"],
        "strategies": summaries,
        "correlations": correlation_audit(strategies, rows, close),
        "irregularities": irregularities,
        "methodology": {
            "cluster": "UTC entry day; whole clusters resampled with replacement",
            "multiple_testing": "Bonferroni lower bootstrap quantile at alpha=0.05/k across audited strategies",
            "luck_null": "purchased-side ask is true probability; expected net is negative fee",
            "concentration": "gross winning PnL by UTC day and observed topic; limit 0.80",
            "verified_fill": "fill_quality=liquidity_checked and recorded size_at_ask>=1",
            "settlement_observation": "graded result timestamp must be strictly after entry; missing/invalid evidence cannot pass",
            "status": "RESEARCH_PASS_ONLY never authorizes trading; FAIL includes nonpositive all-recorded net",
        },
        "limitations": [
            "No network verification, order placement, account authentication, or real-money inference.",
            "Recorded demo prices are play-money evidence, not DraftKings prices or realizable sportsbook edge.",
            "Open trades are excluded from PnL; selective settlement can still bias a small resolved sample.",
            "Team-level luck and causal jump attribution remain blank when verified mappings are absent.",
            "A complete replay document is required; the published report's truncated trade sample is insufficient.",
        ],
    }


def current_replay() -> dict:
    from marketlab.replay import replay_all
    from marketlab.series import build_series, load_resolutions
    from marketlab.strategies import load_specs
    series, stats = build_series()
    doc = replay_all(specs=load_specs(), series=series, resolutions=load_resolutions())
    doc["series_stats"] = stats
    return doc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--replay-doc", type=Path, help="complete replay JSON, not a truncated report")
    source.add_argument("--current-replay", action="store_true", help="rebuild offline from current recorded inputs")
    parser.add_argument("--resolutions", type=Path,
                        default=ROOT / "data/marketlab/resolutions.json")
    parser.add_argument("--report", type=Path, default=ROOT / "data/marketlab/report.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--label", default="CURRENT_REPLAY")
    parser.add_argument("--resamples", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=20261218)
    parser.add_argument("--replay-code-sha256")
    parser.add_argument("--replay-code-ref")
    parser.add_argument("--inputs-fingerprint",
                        help="content hash shared by a controlled before/after pair")
    args = parser.parse_args(argv)
    try:
        if args.replay_doc:
            raw = args.replay_doc.read_bytes()
            replay_doc = json.loads(raw)
            replay_sha = sha256_bytes(raw)
            replay_ref = str(args.replay_doc)
        else:
            replay_doc = current_replay()
            raw = json.dumps(replay_doc, sort_keys=True).encode()
            replay_sha = sha256_bytes(raw)
            replay_ref = "current offline marketlab replay"
        code_path = ROOT / "marketlab/replay.py"
        meta = {
            "replay_ref": args.replay_code_ref or replay_ref,
            "replay_doc_sha256": replay_sha,
            "replay_code_sha256": args.replay_code_sha256 or sha256_file(code_path),
            "report_path": str(args.report),
            "report_sha256": sha256_file(args.report),
            "resolutions_path": str(args.resolutions),
            "resolutions_sha256": sha256_file(args.resolutions),
            "inputs_fingerprint": args.inputs_fingerprint,
        }
        result = build_audit(replay_doc, load_resolutions(args.resolutions),
                             label=args.label, resamples=args.resamples,
                             seed=args.seed, source_meta=meta)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False,
                                       allow_nan=False) + "\n", encoding="utf-8")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(2, f"audit rejected: {exc}\n")
    print(json.dumps({"out": str(args.out), "coverage": result["coverage"],
                      "close_time_audit": result["close_time_audit"],
                      "totals": result["totals"]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
