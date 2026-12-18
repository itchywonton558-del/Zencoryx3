"""Independent, offline execution-correct time-price replay.

The input is committed recorded demo snapshots and exchange resolution records.
No function in this module retrieves data, reads credentials, places orders, or
authorizes a bet. The protocol and its detached SHA-256 sidecar are required.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from marketlab.fees import settlement_pnl_cents, taker_fee_cents

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL_PATH = Path(__file__).with_name("protocol.json")
DEFAULT_TICKS = ROOT / "data/site/kalshi/ticks.jsonl"
DEFAULT_RESOLUTIONS = ROOT / "data/marketlab/resolutions.json"
STRATEGIES = ("fade", "momentum_control")


class ReplayError(ValueError):
    """A protocol, input, or accounting invariant was violated."""


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    body = json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def parse_ts(value: Any, field: str = "timestamp") -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ReplayError(f"{field}: timezone-aware ISO timestamp required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ReplayError(f"{field}: invalid ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ReplayError(f"{field}: explicit timezone required")
    return parsed.astimezone(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def number(value: Any) -> float | None:
    """Return a finite JSON number, or None; booleans and strings are not numbers."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def load_protocol(path: str | Path = PROTOCOL_PATH) -> dict[str, Any]:
    path = Path(path)
    sidecar = Path(str(path) + ".sha256")
    if not path.is_file() or not sidecar.is_file():
        raise ReplayError("frozen protocol and SHA-256 sidecar are both required")
    expected = sidecar.read_text(encoding="utf-8").strip().split()[0]
    actual = sha256_file(path)
    if actual != expected:
        raise ReplayError("protocol SHA-256 sidecar mismatch")
    try:
        protocol = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ReplayError("protocol JSON is invalid") from exc
    if not isinstance(protocol, dict):
        raise ReplayError("protocol must be an object")
    parse_ts(protocol.get("frozen_at"), "protocol.frozen_at")
    output = protocol.get("output_contract") or {}
    if (output.get("publishable") is not False
            or output.get("trading_authorized") is not False
            or output.get("strategy_promotion") != "not_implemented"
            or output.get("decision") != "NO_BET"):
        raise ReplayError("protocol must permanently refuse bets, trading, and promotion")
    if not protocol.get("folds") or protocol.get("holdout_fold") not in {
            fold.get("id") for fold in protocol["folds"]}:
        raise ReplayError("protocol must define a valid holdout fold")
    protocol["_sha256"] = actual
    return protocol


def _valid_url(value: Any, hosts: set[str]) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return (parsed.scheme == "https" and parsed.hostname in hosts
            and not parsed.username and not parsed.password)


def _is_sports(ticker: str, protocol: dict[str, Any]) -> bool:
    prefixes = tuple(protocol["universe"]["sports_prefixes"])
    return ticker.startswith(prefixes)


def _point(raw: dict[str, Any], protocol: dict[str, Any], index: int) -> dict[str, Any]:
    """Validate one snapshot row without repairing or imputing missing values."""
    point = dict(raw)
    point["_index"] = index
    try:
        point["_dt"] = parse_ts(raw.get("ts"), "ts")
        point["_close_dt"] = parse_ts(raw.get("close_time"), "close_time")
    except ReplayError:
        point.update(valid=False, reason="missing_or_invalid_timestamp")
        return point
    if point["_close_dt"] <= point["_dt"]:
        point.update(valid=False, reason="post_close_or_invalid_close")
        return point
    if protocol["universe"]["require_status_active"] and raw.get("status") != "active":
        point.update(valid=False, reason="status_not_active")
        return point
    bid = number(raw.get("yes_bid"))
    ask = number(raw.get("yes_ask"))
    if bid is None or ask is None or not (0 <= bid <= ask <= 100):
        point.update(valid=False, reason="invalid_yes_book")
        return point
    point["mid_cents"] = (bid + ask) / 2.0
    point["valid"] = True
    point["reason"] = None
    return point


def load_snapshots(path: str | Path, protocol: dict[str, Any]) -> tuple[dict[str, list[dict]], dict[str, Any]]:
    """Load and validate snapshots, preserving invalid rows as pair barriers."""
    path = Path(path)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    stats: dict[str, Any] = {
        "path": str(path), "sha256": sha256_file(path), "raw_rows": 0,
        "invalid_json_rows": 0, "missing_identity_rows": 0,
        "duplicate_identical_rows": 0, "conflicting_duplicate_timestamps": 0,
        "valid_points": 0, "invalid_points": 0,
    }
    with path.open(encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if not line.strip():
                continue
            stats["raw_rows"] += 1
            try:
                raw = json.loads(line)
            except json.JSONDecodeError:
                stats["invalid_json_rows"] += 1
                continue
            if not isinstance(raw, dict) or not raw.get("ticker") or not raw.get("ts"):
                stats["missing_identity_rows"] += 1
                continue
            try:
                parse_ts(raw["ts"], "ts")
            except ReplayError:
                stats["missing_identity_rows"] += 1
                continue
            grouped[str(raw["ticker"])].append(raw)

    series: dict[str, list[dict]] = {}
    for ticker, rows in grouped.items():
        rows.sort(key=lambda row: (parse_ts(row["ts"], "ts"), row.get("_index", 0)))
        # Group exact capture timestamps. Conflicting duplicates are a hard
        # barrier rather than an opportunity to choose a convenient quote.
        by_ts: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            by_ts[row["ts"]].append(row)
        points: list[dict] = []
        for ts, duplicates in by_ts.items():
            canonical = {canonical_sha256(row) for row in duplicates}
            if len(canonical) > 1:
                stats["conflicting_duplicate_timestamps"] += 1
                points.append({"ts": ts, "ticker": ticker, "valid": False,
                               "reason": "conflicting_duplicate_timestamp"})
                continue
            if len(duplicates) > 1:
                stats["duplicate_identical_rows"] += len(duplicates) - 1
            points.append(_point(duplicates[0], protocol, duplicates[0].get("_index", 0)))
        points.sort(key=lambda point: parse_ts(point["ts"], "ts"))
        series[ticker] = points
        stats["valid_points"] += sum(point["valid"] for point in points)
        stats["invalid_points"] += sum(not point["valid"] for point in points)
    stats["tickers"] = len(series)
    return series, stats


def load_resolutions(path: str | Path) -> tuple[dict[str, dict], dict[str, Any]]:
    path = Path(path)
    doc = json.loads(path.read_text(encoding="utf-8"))
    markets = doc.get("markets") or {}
    if isinstance(markets, dict):
        rows = list(markets.items())
    elif isinstance(markets, list):
        rows = [(row.get("ticker"), row) for row in markets if isinstance(row, dict)]
    else:
        raise ReplayError("resolutions.markets must be an object or array")
    clean = {ticker: row for ticker, row in rows
             if isinstance(ticker, str) and isinstance(row, dict)}
    stats = {"path": str(path), "sha256": sha256_file(path),
             "rows": len(rows), "usable_rows": len(clean)}
    return clean, stats


def fold_for(ts: datetime, protocol: dict[str, Any]) -> str:
    for fold in protocol["folds"]:
        start = fold.get("start")
        end = fold.get("end")
        if ((start is None or ts >= parse_ts(start, "fold.start"))
                and (end is None or ts < parse_ts(end, "fold.end"))):
            return fold["id"]
    return "outside_frozen_folds"


def bucket_for(current: dict, protocol: dict[str, Any]) -> tuple[str | None, float | None]:
    hours = (current["_close_dt"] - current["_dt"]).total_seconds() / 3600.0
    for bucket in protocol["time_to_close_buckets_hours"]:
        maximum = bucket["max"]
        if hours >= bucket["min"] and (maximum is None or hours < maximum):
            return bucket["id"], hours
    return None, hours


def settlement_for(ticker: str, entry: datetime, protocol: dict[str, Any],
                   resolutions: dict[str, dict]) -> dict[str, Any]:
    """Grade only with explicit, time-ordered settlement provenance."""
    resolution = resolutions.get(ticker) or {}
    result = resolution.get("result")
    if result not in ("yes", "no"):
        return {"graded": False, "reason": "no_explicit_resolution"}
    if protocol["settlement"]["require_verified_finalized"]:
        if resolution.get("verified") is not True or resolution.get("status") != "finalized":
            return {"graded": False, "reason": "resolution_not_verified_finalized"}
    try:
        close = parse_ts(resolution.get("close_time"), "resolution.close_time")
        observed = parse_ts(resolution.get("fetched_at"), "resolution.fetched_at")
    except ReplayError:
        return {"graded": False, "reason": "settlement_timestamp_missing"}
    if not (entry < close <= observed):
        return {"graded": False, "reason": "settlement_not_observed_after_close"}
    source = resolution.get("source_url")
    sports = _is_sports(ticker, protocol)
    if sports:
        hosts = set(protocol["settlement"]["official_sports_hosts"])
        final_score = resolution.get("final_score")
        score_ok = (isinstance(final_score, dict)
                    and number(final_score.get("home")) is not None
                    and number(final_score.get("away")) is not None)
        if (not _valid_url(source, hosts) or not score_ok
                or resolution.get("settlement_rule_verified") is not True):
            return {"graded": False, "reason": "sports_official_final_or_rule_unverified"}
    else:
        hosts = set(protocol["settlement"]["exchange_hosts"])
        if not _valid_url(source, hosts):
            return {"graded": False, "reason": "exchange_source_unverified"}
    return {"graded": True, "result": result, "settled_at": iso(close),
            "result_observed_at": iso(observed), "settlement_source": source,
            "settlement_status": "verified_recorded_final"}


def _side_for(strategy: str, delta: float) -> str:
    if strategy == "fade":
        return "no" if delta > 0 else "yes"
    return "yes" if delta > 0 else "no"


def _skip(reason: str, ticker: str, ts: str, strategy: str) -> dict[str, Any]:
    return {"strategy": strategy, "ticker": ticker, "ts": ts, "reason": reason}


def replay(protocol: dict[str, Any], ticks_path: str | Path = DEFAULT_TICKS,
           resolutions_path: str | Path = DEFAULT_RESOLUTIONS) -> dict[str, Any]:
    """Run the frozen replay and return a complete, non-authorizing research artifact."""
    series, tick_stats = load_snapshots(ticks_path, protocol)
    resolutions, resolution_stats = load_resolutions(resolutions_path)
    trades: list[dict[str, Any]] = []
    skips: list[dict[str, Any]] = []
    entered: set[tuple[str, str]] = set()
    signal_pairs = 0

    for ticker, points in sorted(series.items()):
        for previous, current in zip(points, points[1:]):
            if not previous.get("valid") or not current.get("valid"):
                skips.append(_skip("invalid_quote_or_status_barrier", ticker,
                                   current.get("ts", ""), "all"))
                continue
            gap_min = (current["_dt"] - previous["_dt"]).total_seconds() / 60.0
            if gap_min <= 0 or gap_min > protocol["signal"]["max_gap_minutes"]:
                skips.append(_skip("gap_outside_frozen_window", ticker,
                                   current["ts"], "all"))
                continue
            delta = current["mid_cents"] - previous["mid_cents"]
            if abs(delta) < protocol["signal"]["jump_cents"]:
                skips.append(_skip("below_jump_threshold", ticker, current["ts"], "all"))
                continue
            signal_pairs += 1
            bucket, hours_to_close = bucket_for(current, protocol)
            for strategy in STRATEGIES:
                key = (strategy, ticker)
                if key in entered:
                    continue
                side = _side_for(strategy, delta)
                ask = number(current.get(f"{side}_ask"))
                size = number(current.get(f"{side}_ask_size"))
                if ask is None or not (0 < ask < 100):
                    skips.append(_skip("no_valid_side_ask", ticker, current["ts"], strategy))
                    continue
                if size is None:
                    skips.append(_skip("liquidity_unverified", ticker, current["ts"], strategy))
                    continue
                if size < protocol["execution"]["require_ask_size_at_least"]:
                    skips.append(_skip("no_displayed_liquidity", ticker, current["ts"], strategy))
                    continue
                settlement = settlement_for(ticker, current["_dt"], protocol, resolutions)
                fee = taker_fee_cents(ask, protocol["execution"]["contracts"])
                graded = settlement["graded"]
                pnl = (settlement_pnl_cents(side, ask, fee, settlement["result"])
                       if graded else None)
                trade = {
                    "strategy_id": f"time_price_{strategy}_51abf57f",
                    "strategy": strategy,
                    "ticker": ticker,
                    "event_ticker": current.get("event_ticker") or ticker,
                    "topic": current.get("topic") or "UNKNOWN",
                    "entry_ts": current["ts"],
                    "decision_at": current["ts"],
                    "quote_at": current["ts"],
                    "inputs_available_at": current["ts"],
                    "side": side,
                    "entry_price_cents": ask,
                    "entry_price_source": f"snapshot.{side}_ask",
                    "opposite_side_price_derived": False,
                    "fee_cents": fee,
                    "contracts": protocol["execution"]["contracts"],
                    "size_at_ask": size,
                    "fill_quality": "liquidity_checked",
                    "signal_previous_ts": previous["ts"],
                    "signal_mid_previous_cents": previous["mid_cents"],
                    "signal_mid_current_cents": current["mid_cents"],
                    "signal_delta_cents": delta,
                    "gap_minutes": gap_min,
                    "time_to_close_hours": hours_to_close,
                    "time_to_close_bucket": bucket,
                    "fold": fold_for(current["_dt"], protocol),
                    "graded": graded,
                    "result": settlement.get("result") if graded else None,
                    "settled_at": settlement.get("settled_at"),
                    "result_observed_at": settlement.get("result_observed_at"),
                    "settlement_source": settlement.get("settlement_source"),
                    "settlement_status": settlement.get("settlement_status", "ungraded"),
                    "settlement_skip_reason": settlement.get("reason"),
                    "pnl_cents": round(pnl, 4) if pnl is not None else None,
                }
                trades.append(trade)
                entered.add(key)

    trades.sort(key=lambda trade: (trade["entry_ts"], trade["strategy"], trade["ticker"]))
    input_hashes = {"ticks": tick_stats["sha256"], "resolutions": resolution_stats["sha256"]}
    for trade in trades:
        trade["input_sha256"] = input_hashes
    skip_counts = Counter(skip["reason"] for skip in skips)
    result = {
        "schema": "arena-51abf57f-time-price-replay/1",
        "protocol_id": protocol["protocol_id"],
        "protocol_sha256": protocol["_sha256"],
        "evaluator_path": "research_validation/arena_51abf57f/replay.py",
        "evaluator_sha256": sha256_file(__file__),
        "protocol_frozen_at": protocol["frozen_at"],
        "preregistration_limit": protocol["preregistration_limit"],
        "data_class": "RECORDED-REPLAY",
        "publishable": False,
        "trading_authorized": False,
        "strategy_promotion": "not_implemented",
        "decision": "NO_BET",
        "inputs": {"ticks": tick_stats, "resolutions": resolution_stats},
        "method": {
            "signal": protocol["signal"], "execution": protocol["execution"],
            "settlement": protocol["settlement"], "folds": protocol["folds"],
            "holdout_fold": protocol["holdout_fold"],
            "time_to_close_buckets_hours": protocol["time_to_close_buckets_hours"],
        },
        "counts": {
            "snapshot_rows": tick_stats["raw_rows"], "tickers": tick_stats["tickers"],
            "jump_pairs": signal_pairs, "entered_trades": len(trades),
            "graded_trades": sum(trade["graded"] for trade in trades),
            "unresolved_or_unverified_trades": sum(not trade["graded"] for trade in trades),
            "skip_counts": dict(sorted(skip_counts.items())),
        },
        "trades": trades,
        "trade_sha256": canonical_sha256(trades),
    }
    result.update(aggregate_result(result, protocol))
    return result


def wilson95(wins: int, total: int) -> list[float | None]:
    if total <= 0:
        return [None, None]
    z = 1.959964
    p = wins / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return [round(max(0.0, center - margin), 6), round(min(1.0, center + margin), 6)]


def percentile(values: list[float], q: float) -> float:
    if not values:
        raise ValueError("empty percentile input")
    values = sorted(values)
    position = (len(values) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return values[lower]
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def bootstrap_daily(trades: list[dict], protocol: dict[str, Any]) -> dict[str, Any]:
    thresholds = protocol["diagnostic_thresholds"]
    days: dict[str, float] = defaultdict(float)
    for trade in trades:
        if trade["graded"]:
            day = parse_ts(trade["entry_ts"], "entry_ts").date().isoformat()
            days[day] += trade["pnl_cents"]
    totals = [days[day] for day in sorted(days)]
    result: dict[str, Any] = {"method": "UTC_entry_day_cluster", "days": len(totals),
                              "seed": thresholds["bootstrap_seed"],
                              "resamples": thresholds["bootstrap_resamples"],
                              "ci95": None, "familywise_lower": None}
    if len(totals) < 2:
        result["reason"] = "fewer than two independent day clusters"
        return result
    rng = random.Random(thresholds["bootstrap_seed"])
    samples = []
    for _ in range(thresholds["bootstrap_resamples"]):
        samples.append(sum(totals[rng.randrange(len(totals))] for _ in totals))
    result["ci95"] = [round(percentile(samples, 0.025), 6),
                      round(percentile(samples, 0.975), 6)]
    family_q = thresholds["familywise_alpha"] / len(STRATEGIES)
    result["familywise_lower"] = round(percentile(samples, family_q), 6)
    return result


def aggregate(trades: list[dict], protocol: dict[str, Any]) -> dict[str, Any]:
    graded = [trade for trade in trades if trade["graded"]]
    entered = len(trades)
    stake = sum(trade["entry_price_cents"] * trade["contracts"] for trade in graded)
    pnl = sum(trade["pnl_cents"] for trade in graded)
    wins = sum(trade["result"] == trade["side"] for trade in graded)
    event_clusters = len({trade["event_ticker"] or trade["ticker"] for trade in graded})
    day_clusters = len({parse_ts(trade["entry_ts"], "entry_ts").date().isoformat()
                        for trade in graded})
    return {
        "entered": entered, "graded": len(graded),
        "unresolved_or_unverified": entered - len(graded),
        "settlement_coverage": (len(graded) / entered if entered else None),
        "wins": wins, "losses": len(graded) - wins,
        "win_rate": (wins / len(graded) if graded else None),
        "wilson95_win_rate": wilson95(wins, len(graded)),
        "staked_cents": round(stake, 4) if graded else None,
        "net_pnl_cents": round(pnl, 4) if graded else None,
        "roi": (pnl / stake if stake else None),
        "event_clusters": event_clusters, "day_clusters": day_clusters,
        "bootstrap": bootstrap_daily(graded, protocol),
    }


def stress_results(trades: list[dict], protocol: dict[str, Any]) -> list[dict[str, Any]]:
    graded = [trade for trade in trades if trade["graded"]]
    holdout = protocol["holdout_fold"]
    scenarios = list(dict.fromkeys(
        (slippage, multiplier)
        for slippage in protocol["execution"]["slippage_scenarios_cents_per_contract"]
        for multiplier in protocol["execution"]["fee_multipliers"]))
    combined = protocol["execution"]["combined_stress"]
    combined_key = (combined["slippage_cents_per_contract"], combined["fee_multiplier"])
    if combined_key not in scenarios:
        scenarios.append(combined_key)
    holdout_graded = [trade for trade in graded if trade["fold"] == holdout]
    output = []
    for slippage, multiplier in scenarios:
        def adjusted(trade: dict) -> float:
            return (trade["pnl_cents"] - slippage * trade["contracts"]
                    - trade["fee_cents"] * (multiplier - 1.0))
        output.append({
            "slippage_cents_per_contract": slippage, "fee_multiplier": multiplier,
            "net_pnl_cents": (round(sum(adjusted(trade) for trade in graded), 4)
                              if graded else None),
            "holdout_net_pnl_cents": (round(sum(adjusted(trade) for trade in holdout_graded), 4)
                                      if holdout_graded else None),
        })
    return output


def pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    denominator = math.sqrt(sum((x - mean_x) ** 2 for x in xs)
                            * sum((y - mean_y) ** 2 for y in ys))
    return numerator / denominator if denominator else None


def correlation_result(trades: list[dict], protocol: dict[str, Any]) -> dict[str, Any]:
    by_strategy: dict[str, dict[str, float]] = {}
    tickers: dict[str, set[str]] = {}
    for strategy in STRATEGIES:
        daily: dict[str, float] = defaultdict(float)
        tickers[strategy] = set()
        for trade in trades:
            if trade["strategy"] == strategy and trade["graded"]:
                day = parse_ts(trade["entry_ts"], "entry_ts").date().isoformat()
                daily[day] += trade["pnl_cents"]
                tickers[strategy].add(trade["ticker"])
        by_strategy[strategy] = daily
    shared = sorted(set(by_strategy["fade"]) & set(by_strategy["momentum_control"]))
    minimum = protocol["diagnostic_thresholds"]["shared_day_correlation_min_days"]
    result: dict[str, Any] = {"shared_utc_entry_days": len(shared),
                              "pearson": None, "reason": None}
    if len(shared) < minimum:
        result["reason"] = f"fewer than {minimum} shared day clusters"
    else:
        value = pearson([by_strategy["fade"][day] for day in shared],
                        [by_strategy["momentum_control"][day] for day in shared])
        result["pearson"] = round(value, 6) if value is not None else None
        if value is None:
            result["reason"] = "zero variance in a shared-day series"
    union = tickers["fade"] | tickers["momentum_control"]
    intersection = tickers["fade"] & tickers["momentum_control"]
    result["ticker_overlap_jaccard"] = (len(intersection) / len(union) if union else None)
    return result


def diagnostic_gates(result: dict[str, Any], protocol: dict[str, Any]) -> dict[str, Any]:
    thresholds = protocol["diagnostic_thresholds"]
    strategies = result["strategies"]
    overall = strategies["fade"]["overall"]
    holdout = strategies["fade"]["holdout"]
    folds = strategies["fade"]["folds"]
    combined = next(row for row in strategies["fade"]["stress"]
                    if row["slippage_cents_per_contract"] == 2
                    and row["fee_multiplier"] == 2.0)
    def status(ok: bool, missing: bool = False) -> str:
        return "not_evaluable" if missing else ("pass" if ok else "fail")
    gates = {
        "G0_protocol_hash": {"status": "pass"},
        "G1_graded_sample": {"status": status(overall["graded"] >= thresholds["min_graded_trades"],
                                               overall["graded"] == 0)},
        "G2_settlement_coverage": {"status": status(
            overall["settlement_coverage"] is not None
            and overall["settlement_coverage"] >= thresholds["min_settlement_coverage"],
            overall["entered"] == 0)},
        "G3_independent_clusters": {"status": status(
            overall["event_clusters"] >= thresholds["min_event_clusters"]
            and overall["day_clusters"] >= thresholds["min_day_clusters"],
            overall["graded"] == 0)},
        "G4_holdout_positive_with_uncertainty": {"status": status(
            holdout["graded"] >= thresholds["min_graded_per_fold"]
            and holdout["net_pnl_cents"] is not None and holdout["net_pnl_cents"] > 0
            and holdout["bootstrap"]["familywise_lower"] is not None
            and holdout["bootstrap"]["familywise_lower"] > 0,
            holdout["graded"] == 0 or holdout["bootstrap"]["familywise_lower"] is None)},
        "G5_all_folds_populated_and_positive": {"status": status(
            all(fold["graded"] >= thresholds["min_graded_per_fold"]
                and fold["net_pnl_cents"] is not None and fold["net_pnl_cents"] > 0
                for fold in folds.values()),
            any(fold["graded"] == 0 for fold in folds.values()))},
        "G6_combined_execution_stress_positive": {"status": status(
            combined["net_pnl_cents"] is not None and combined["net_pnl_cents"] > 0
            and combined["holdout_net_pnl_cents"] is not None
            and combined["holdout_net_pnl_cents"] > 0,
            overall["graded"] == 0)},
        "G7_actual_side_ask_execution": {"status": (
            "not_evaluable" if not result["trades"] else
            "pass" if all(trade["entry_price_source"] == f"snapshot.{trade['side']}_ask"
                          and trade["opposite_side_price_derived"] is False
                          for trade in result["trades"]) else "fail")},
        "G8_team_luck_z_score": {"status": "not_evaluable",
                                  "reason": "verified team mapping and ex-ante expectations are absent"},
        "promotion": {"promising": False, "reason": "research-only protocol; no promotion is implemented"},
    }
    return gates


def aggregate_result(result: dict[str, Any], protocol: dict[str, Any]) -> dict[str, Any]:
    strategies: dict[str, Any] = {}
    for strategy in STRATEGIES:
        rows = [trade for trade in result["trades"] if trade["strategy"] == strategy]
        folds = {fold["id"]: aggregate([trade for trade in rows if trade["fold"] == fold["id"]],
                                      protocol)
                 for fold in protocol["folds"]}
        strategies[strategy] = {
            "folds": folds,
            "overall": aggregate(rows, protocol),
            "holdout": aggregate([trade for trade in rows
                                  if trade["fold"] == protocol["holdout_fold"]], protocol),
            "by_time_to_close_bucket": {
                bucket["id"]: aggregate([trade for trade in rows
                                          if trade["time_to_close_bucket"] == bucket["id"]], protocol)
                for bucket in protocol["time_to_close_buckets_hours"]
            },
            "stress": stress_results(rows, protocol),
        }
    output = {
        "strategies": strategies,
        "correlation": correlation_result(result["trades"], protocol),
        "luck_team_z_scores": {
            "status": "not_computed",
            "reason": "verified team mapping and ex-ante expected probabilities are absent",
        },
        "estimator_disagreement": {
            "status": "not_applicable",
            "reason": "this is a market time-price replay, not a player-prop estimator pair",
        },
        "execution_audit": {
            "actual_side_ask_rows": sum(trade["entry_price_source"] == f"snapshot.{trade['side']}_ask"
                                         for trade in result["trades"]),
            "derived_opposite_price_rows": sum(trade["opposite_side_price_derived"]
                                                for trade in result["trades"]),
            "sports_rows_left_ungraded": sum(_is_sports(trade["ticker"], protocol)
                                              and not trade["graded"] for trade in result["trades"]),
            "sports_rows_without_explicit_resolution": sum(
                _is_sports(trade["ticker"], protocol) and not trade["graded"]
                and trade["settlement_skip_reason"] == "no_explicit_resolution"
                for trade in result["trades"]),
            "sports_rows_official_final_or_rule_unverified": sum(
                _is_sports(trade["ticker"], protocol) and not trade["graded"]
                and trade["settlement_skip_reason"] == "sports_official_final_or_rule_unverified"
                for trade in result["trades"]),
        },
    }
    output["diagnostic_gates"] = diagnostic_gates(
        {**output, "trades": result["trades"]}, protocol)
    return output


def render_report(result: dict[str, Any]) -> str:
    """Render a compact, source-linked research report from the result artifact."""
    lines = [
        "# Independent time–price execution replay — `arena-51abf57f`",
        "",
        f"**Decision:** `{result['decision']}` · **Data class:** `{result['data_class']}` · "
        f"**Trading authorized:** `{str(result['trading_authorized']).lower()}`",
        "",
        "This is an offline, recorded-replay robustness check, not a live account track record "
        "or a bet recommendation. The protocol was frozen before this session's first evaluation; "
        "existing published summaries had already been inspected, so it is not prospective pre-registration.",
        "",
        "## Evidence boundary",
        "",
        "- This replay performs no network request, reads no credentials, invokes no order endpoint, and places no order.",
        "- Kalshi read-only authentication **succeeded** in protected-main GitHub Actions run `50410598299` (authentication step exit 0 at `2026-12-18T23:29:35Z`). The workflow sends one signed GET to `/portfolio/balance`; it has no order step. This is authentication evidence only, not balance, fill, or profit evidence. No credential or balance value is reproduced here, and no orders were placed by this session.",
        "- The recorded resolution links are provenance pointers, not freshly fetched official verification in this offline run.",
        "",
        "## Inputs and frozen method",
        "",
        "| Input | SHA-256 | Rows |",
        "|---|---|---:|",
        f"| `data/site/kalshi/ticks.jsonl` | `{result['inputs']['ticks']['sha256']}` | {result['inputs']['ticks']['raw_rows']} |",
        f"| `data/marketlab/resolutions.json` | `{result['inputs']['resolutions']['sha256']}` | {result['inputs']['resolutions']['rows']} |",
        "",
        f"Protocol: `{result['protocol_id']}` · SHA-256 `{result['protocol_sha256']}` · "
        f"frozen `{result['protocol_frozen_at']}`. Evaluator SHA-256: `{result['evaluator_sha256']}`.",
        "",
        "The signal uses only the current and previous snapshot YES mid. Fade and momentum control "
        "enter at the actual current-row `yes_ask` or `no_ask`; missing/zero displayed size is skipped. "
        "Tick result fields are never used as settlement evidence.",
        "",
        "## Recorded replay results",
        "",
        "PnL values are cents after the recorded entry fee. Blank PnL means there are no verified graded rows; "
        "zero is never substituted. Aggregate rows are reproducible from the two input files above; "
        "unresolved or unverified positions are excluded from PnL and counted separately.",
        "",
        "| Strategy | Fold | Entered | Graded | Coverage | Wins | Net PnL (cents) | ROI | Event/day clusters |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for strategy in STRATEGIES:
        doc = result["strategies"][strategy]
        for fold, values in doc["folds"].items():
            coverage = values["settlement_coverage"]
            roi = values["roi"]
            lines.append(
                f"| {strategy} | {fold} | {values['entered']} | {values['graded']} | "
                f"{coverage if coverage is not None else 'blank'} | {values['wins']} | "
                f"{values['net_pnl_cents'] if values['net_pnl_cents'] is not None else 'blank'} | "
                f"{roi if roi is not None else 'blank'} | "
                f"{values['event_clusters']}/{values['day_clusters']} |")
    lines.extend([
        "",
        "Source for every aggregate row: [recorded snapshots](../data/site/kalshi/ticks.jsonl) and "
        "[recorded resolutions](../data/marketlab/resolutions.json). No sports final score or account fill is inferred.",
        "",
        "## Execution stress (recorded graded rows)",
        "",
        "| Strategy | Slippage (cents/contract) | Fee multiplier | Net PnL (cents) | Holdout net PnL (cents) |",
        "|---|---:|---:|---:|---:|",
    ])
    for strategy in STRATEGIES:
        for row in result["strategies"][strategy]["stress"]:
            lines.append(f"| {strategy} | {row['slippage_cents_per_contract']} | "
                         f"{row['fee_multiplier']} | "
                         f"{row['net_pnl_cents'] if row['net_pnl_cents'] is not None else 'blank'} | "
                         f"{row['holdout_net_pnl_cents'] if row['holdout_net_pnl_cents'] is not None else 'blank'} |")
    lines.extend([
        "",
        "Fee context for manual review: [Kalshi fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf). "
        "Stress scenarios are sensitivity calculations, not predicted fills.",
        "",
        "## Robustness critique and missing information",
        "",
        f"- Evaluability: {result['counts']['graded_trades']}/{result['counts']['entered_trades']} entered positions have verified recorded settlement; "
        f"{result['counts']['unresolved_or_unverified_trades']} remain ungraded or unverified. No profitability inference is made from an empty or tiny sample.",
        f"- Execution audit: {result['execution_audit']['actual_side_ask_rows']} actual-side-ask rows; "
        f"{result['execution_audit']['derived_opposite_price_rows']} derived-opposite-price rows.",
        f"- Sports entries left ungraded: {result['execution_audit']['sports_rows_left_ungraded']} "
        f"({result['execution_audit']['sports_rows_without_explicit_resolution']} without an explicit resolution; "
        f"{result['execution_audit']['sports_rows_official_final_or_rule_unverified']} with official final/rule provenance unverified).",
        f"- Fade/momentum shared-day Pearson correlation: {result['correlation']['pearson'] if result['correlation']['pearson'] is not None else 'blank'} "
        f"({result['correlation']['shared_utc_entry_days']} shared days; {result['correlation']['reason'] or 'computed'}).",
        "- Team luck z-scores: **not computed** because verified team mapping and ex-ante expected probabilities are absent.",
        "- Capture cadence is irregular; rows within a market and within a capture wave are not independent.",
        "- Diagnostic gates are descriptive and never promote a strategy. Missing values remain blank or explicit skips.",
        "- Official sports result links and exchange market links are manual-review pointers; this session did not fetch them.",
        "",
        "## Flagged for Review",
        "",
        f"- **Censoring:** {result['counts']['unresolved_or_unverified_trades']} of {result['counts']['entered_trades']} entered positions lack verified recorded settlement; no win/loss or profit inference is made for them. Sources: [snapshots](../data/site/kalshi/ticks.jsonl), [resolutions](../data/marketlab/resolutions.json).",
        "- **Existing D2 execution irregularity:** the prior momentum control derives a price as `100 - fade_ask`; this session uses the recorded opposite-side ask instead and does not edit D2. [Prior D2 report](../reports/time-price-2026-12-18-d32410b4.md).",
        "- **Sports provenance:** official final-score and contract-rule fields are required for the scoped sports prefixes; missing fields remain ungraded rather than inferred. [Recorded resolutions](../data/marketlab/resolutions.json).",
        "- **Authentication provenance:** earlier dispatch attempts were rate-limited, but protected-main run [50410598299](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410598299) subsequently succeeded using the GET-only workflow. No secret or balance value is included; no order workflow was dispatched. [Workflow source](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/kalshi_readonly_auth.yml).",
        "- **Execution context:** [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) and [fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf) are manual-review links; this offline run did not fetch their current contents.",
        "",
        "## Reproducibility and source links",
        "",
        f"- [Frozen protocol](../research_validation/arena_51abf57f/protocol.json) · [detached SHA-256](../research_validation/arena_51abf57f/protocol.json.sha256)",
        "- [Machine-readable result](../research_validation/arena_51abf57f/results/replay.json) · [session claim and checks](https://github.com/itchywonton558-del/Zencoryx3/pull/192)",
        "",
        "## Diagnostic gates",
        "",
        "| Gate | Status |",
        "|---|---|",
    ])
    for name, gate in result["diagnostic_gates"].items():
        if name == "promotion":
            continue
        lines.append(f"| {name} | {gate['status']} |")
    lines.extend([
        "",
        "**Promotion:** `not_implemented`; **publishable:** `false`; **trading authorized:** `false`.",
        "",
    ])
    return "\n".join(lines)
