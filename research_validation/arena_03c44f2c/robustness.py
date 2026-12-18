"""Independent, offline robustness diagnostics for ``marketlab`` replay output.

This module never retrieves data, reads credentials, places orders, or promotes a
strategy. The CLI supplies a *full* offline replay because the published display
table is truncated. Every output refuses trading and bet publication by contract.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import random
from typing import Any, Iterable, Optional

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL_PATH = Path(__file__).with_name("protocol.json")
PROTOCOL_SIDECAR_PATH = Path(str(PROTOCOL_PATH) + ".sha256")
UNCERTAINTY_METHODS = ("event_cluster", "day_cluster", "moving_block_day")


class ProtocolError(RuntimeError):
    """The frozen diagnostic protocol is missing, malformed, or changed."""


class TradeError(ValueError):
    """A replay row is inconsistent or cannot be accounted for safely."""


def sha256_file(path: os.PathLike[str] | str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    body = json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def _finite(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TradeError(f"{field}: finite number required")
    result = float(value)
    if not math.isfinite(result):
        raise TradeError(f"{field}: finite number required")
    return result


def parse_timestamp(value: Any, field: str = "timestamp") -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise TradeError(f"{field}: timezone-aware ISO-8601 timestamp required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise TradeError(f"{field}: invalid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise TradeError(f"{field}: explicit timezone required")
    return parsed.astimezone(timezone.utc)


def validate_protocol(protocol: dict) -> None:
    if not isinstance(protocol, dict):
        raise ProtocolError("protocol must be an object")
    for key in ("protocol_id", "frozen_at", "diagnostic_thresholds",
                "diagnostic_gates", "output_contract"):
        if key not in protocol:
            raise ProtocolError(f"protocol missing {key}")
    parse_timestamp(protocol["frozen_at"], "protocol.frozen_at")
    thresholds = protocol["diagnostic_thresholds"]
    if not isinstance(thresholds, dict):
        raise ProtocolError("diagnostic_thresholds must be an object")
    for key in ("min_graded_trades", "min_event_clusters", "min_day_clusters",
                "chronological_folds", "min_trades_per_fold",
                "shared_day_correlation_min_days", "bootstrap_resamples",
                "bootstrap_seed", "moving_block_days"):
        value = thresholds.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ProtocolError(f"diagnostic_thresholds.{key}: positive integer required")
    for key in ("min_settlement_coverage", "confidence_level"):
        value = thresholds.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not 0 < float(value) < 1:
            raise ProtocolError(f"diagnostic_thresholds.{key}: value in (0,1) required")
    alpha = thresholds.get("familywise_alpha")
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) \
            or not 0 < float(alpha) < 1:
        raise ProtocolError("diagnostic_thresholds.familywise_alpha: value in (0,1) required")
    if thresholds["bootstrap_resamples"] < 100:
        raise ProtocolError("at least 100 bootstrap resamples are required")
    if thresholds["chronological_folds"] < 2:
        raise ProtocolError("at least two chronological folds are required")
    output = protocol["output_contract"]
    if output.get("trading_authorized") is not False \
            or output.get("publishable_as_bet") is not False \
            or output.get("strategy_promotion") != "not_implemented":
        raise ProtocolError("protocol must permanently refuse trading, bets, and promotion")


def load_protocol(path: os.PathLike[str] | str = PROTOCOL_PATH) -> dict:
    """Load a protocol only when its detached SHA-256 sidecar matches."""
    path = Path(path)
    sidecar = Path(str(path) + ".sha256")
    if not path.is_file() or not sidecar.is_file():
        raise ProtocolError("frozen protocol and SHA-256 sidecar are both required")
    expected = sidecar.read_text(encoding="utf-8").strip().split()[0]
    actual = sha256_file(path)
    if actual != expected:
        raise ProtocolError(f"protocol hash mismatch: sidecar={expected} actual={actual}")
    try:
        protocol = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"protocol JSON invalid: {exc}") from exc
    validate_protocol(protocol)
    protocol["_sha256"] = actual
    protocol["_path"] = str(path)
    return protocol


def normalize_trade(raw: dict, expected_strategy: Optional[str] = None) -> dict:
    """Validate one row and independently recompute its settlement accounting.

    Fees are total row fees in cents; price is per contract. Open rows must carry
    null PnL and no final yes/no result. No outcome or team is inferred.
    """
    if not isinstance(raw, dict):
        raise TradeError("trade must be an object")
    strategy = raw.get("strategy_id")
    if not isinstance(strategy, str) or not strategy:
        raise TradeError("strategy_id: nonempty string required")
    if expected_strategy is not None and strategy != expected_strategy:
        raise TradeError(f"strategy mismatch: row={strategy} result={expected_strategy}")
    ticker = raw.get("ticker")
    if not isinstance(ticker, str) or not ticker:
        raise TradeError("ticker: nonempty string required")
    side = raw.get("side")
    if side not in ("yes", "no"):
        raise TradeError("side: yes/no required")
    graded = raw.get("graded")
    if type(graded) is not bool:
        raise TradeError("graded: boolean required")
    price = _finite(raw.get("entry_price_cents"), "entry_price_cents")
    fee = _finite(raw.get("fee_cents"), "fee_cents")
    contracts = _finite(raw.get("contracts"), "contracts")
    if not 0 < price < 100 or fee < 0 or contracts <= 0:
        raise TradeError("require 0<price<100, fee>=0, contracts>0")
    entry_dt = parse_timestamp(raw.get("entry_ts"), "entry_ts")
    settlement_dt: Optional[datetime] = None
    if raw.get("settlement_observed_at") is not None:
        settlement_dt = parse_timestamp(raw.get("settlement_observed_at"),
                                        "settlement_observed_at")
        if settlement_dt < entry_dt:
            raise TradeError("settlement_observed_at cannot precede entry_ts")
    result = raw.get("result")
    pnl: Optional[float]
    if graded:
        if result not in ("yes", "no"):
            raise TradeError("graded trade requires result yes/no")
        pnl = _finite(raw.get("pnl_cents"), "pnl_cents")
        payoff = 100.0 * contracts if result == side else 0.0
        expected = payoff - price * contracts - fee
        if abs(pnl - expected) > 0.001:
            raise TradeError(
                f"PnL mismatch for {ticker}: recorded={pnl} recomputed={expected}")
    else:
        if result in ("yes", "no"):
            raise TradeError("ungraded trade cannot carry a final yes/no result")
        if raw.get("pnl_cents") is not None:
            raise TradeError("ungraded trade must have null pnl_cents")
        if settlement_dt is not None:
            raise TradeError("ungraded trade cannot carry settlement_observed_at")
        pnl = None
    event = raw.get("event_ticker")
    if not isinstance(event, str) or not event.strip():
        event = None
    settlement_source = raw.get("settlement_source")
    if settlement_source is not None and not isinstance(settlement_source, str):
        raise TradeError("settlement_source: string or null required")
    fill_quality = raw.get("fill_quality")
    if not isinstance(fill_quality, str) or not fill_quality:
        fill_quality = "unrecorded"
    topic = raw.get("topic")
    if not isinstance(topic, str) or not topic:
        topic = "UNKNOWN"
    return {
        **raw,
        "strategy_id": strategy,
        "ticker": ticker,
        "side": side,
        "graded": graded,
        "entry_price_cents": price,
        "fee_cents": fee,
        "contracts": contracts,
        "pnl_cents": pnl,
        "result": result,
        "event_ticker": event,
        "settlement_source": settlement_source,
        "fill_quality": fill_quality,
        "topic": topic,
        "_entry_dt": entry_dt,
        "_settlement_dt": settlement_dt,
        "_day": entry_dt.date().isoformat(),
        "_stake_cents": price * contracts,
    }


def _round(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(float(value), 6)


def percentile(sorted_values: list[float], q: float) -> float:
    """Linear-interpolated percentile of an already sorted nonempty list."""
    if not sorted_values or not 0 <= q <= 1:
        raise ValueError("percentile requires nonempty values and q in [0,1]")
    position = (len(sorted_values) - 1) * q
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return sorted_values[lower]
    weight = position - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


def derived_seed(base_seed: int, strategy_id: str, method: str) -> int:
    body = f"{base_seed}:{strategy_id}:{method}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(body).digest()[:8], "big")


def _bootstrap_summary(totals: list[float], *, seed: int, resamples: int,
                       confidence: float, familywise_alpha: float,
                       strategies_tested: int, method: str,
                       block_days: Optional[int] = None) -> dict:
    """Percentile bootstrap of total PnL over pre-aggregated independent units."""
    n_units = len(totals)
    base = {
        "method": method,
        "clusters": n_units,
        "seed": seed,
        "resamples": resamples,
        "confidence_level": confidence,
        "familywise_alpha": familywise_alpha,
        "strategies_tested": strategies_tested,
        "ci_lb": None,
        "ci_ub": None,
        "familywise_lower": None,
        "mean_total_pnl_cents": None,
        "block_days": block_days,
    }
    if n_units < 2 or (block_days is not None and n_units <= block_days):
        # block_length == n_units makes every circular draw contain every unit
        # exactly once, producing a false zero-width interval.
        base["reason"] = "insufficient independent units for this diagnostic"
        return base
    rng = random.Random(seed)
    samples: list[float] = []
    if block_days is None:
        for _ in range(resamples):
            samples.append(sum(totals[rng.randrange(n_units)] for _ in range(n_units)))
    else:
        # Circular moving-block bootstrap over chronological day totals. Each
        # draw has n_units days and preserves within-day and short-range order.
        blocks_needed = math.ceil(n_units / block_days)
        for _ in range(resamples):
            draw: list[float] = []
            for _ in range(blocks_needed):
                start = rng.randrange(n_units)
                draw.extend(totals[(start + offset) % n_units]
                            for offset in range(block_days))
            samples.append(sum(draw[:n_units]))
    samples.sort()
    tail = (1.0 - confidence) / 2.0
    family_q = familywise_alpha / strategies_tested
    base.update({
        "ci_lb": _round(percentile(samples, tail)),
        "ci_ub": _round(percentile(samples, 1.0 - tail)),
        "familywise_lower": _round(percentile(samples, family_q)),
        "familywise_quantile": family_q,
        "mean_total_pnl_cents": _round(sum(samples) / resamples),
    })
    return base


def clustered_uncertainty(trades: list[dict], cluster: str, *, seed: int,
                          resamples: int, confidence: float,
                          familywise_alpha: float, strategies_tested: int,
                          moving_block_days: Optional[int] = None) -> dict:
    if cluster not in ("event_ticker", "_day"):
        raise ValueError("cluster must be event_ticker or _day")
    grouped: dict[str, float] = {}
    for trade in trades:
        key = trade[cluster] or "UNKNOWN"
        grouped[key] = grouped.get(key, 0.0) + float(trade["pnl_cents"])
    keys = sorted(grouped)
    totals = [grouped[key] for key in keys]
    method = "moving_block_day" if moving_block_days is not None else (
        "event_cluster" if cluster == "event_ticker" else "day_cluster")
    return _bootstrap_summary(
        totals, seed=seed, resamples=resamples, confidence=confidence,
        familywise_alpha=familywise_alpha, strategies_tested=strategies_tested,
        method=method, block_days=moving_block_days)


def chronological_folds(trades: list[dict], folds: int) -> list[dict]:
    rows = sorted(trades, key=lambda row: (row["_entry_dt"], row["ticker"]))
    if folds < 2:
        raise ValueError("at least two folds required")
    quotient, remainder = divmod(len(rows), folds)
    output = []
    offset = 0
    for index in range(folds):
        size = quotient + (1 if index < remainder else 0)
        selected = rows[offset:offset + size]
        offset += size
        output.append({
            "fold": index + 1,
            "n": len(selected),
            "start": selected[0]["entry_ts"] if selected else None,
            "end": selected[-1]["entry_ts"] if selected else None,
            "net_pnl_cents": _round(sum(float(t["pnl_cents"]) for t in selected)),
        })
    return output


def max_drawdown(trades: list[dict]) -> Optional[float]:
    """Realized-equity drawdown ordered by settlement observation, not entry.

    Eventually known PnL must not be recognized at entry time. If any graded row
    lacks a settlement observation timestamp, the metric is unavailable (null).
    """
    if not trades or any(row.get("_settlement_dt") is None for row in trades):
        return None
    rows = sorted(trades, key=lambda row: (
        row["_settlement_dt"], row["_entry_dt"], row["ticker"]))
    equity = peak = drawdown = 0.0
    for trade in rows:
        equity += float(trade["pnl_cents"])
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    return _round(drawdown)


def execution_stress(trades: list[dict], slippage_cents: float,
                     fee_multiplier: float) -> float:
    if slippage_cents < 0 or fee_multiplier < 0:
        raise ValueError("stress inputs must be nonnegative")
    total = 0.0
    for trade in trades:
        additional = (slippage_cents * float(trade["contracts"])
                      + float(trade["fee_cents"]) * (fee_multiplier - 1.0))
        total += float(trade["pnl_cents"]) - additional
    return _round(total) or 0.0


def _gate(status: str, detail: str) -> dict:
    return {"status": status, "detail": detail}


def _group_summary(trades: list[dict], key: str) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for trade in trades:
        groups.setdefault(str(trade.get(key) or "UNKNOWN"), []).append(trade)
    output = []
    for name, rows in groups.items():
        staked = sum(float(t["_stake_cents"]) for t in rows)
        net = sum(float(t["pnl_cents"]) for t in rows)
        output.append({
            key: name,
            "n": len(rows),
            "net_pnl_cents": _round(net),
            "staked_cents": _round(staked),
            "roi_on_recorded_stake": _round(net / staked) if staked else None,
            "event_clusters": len({t["event_ticker"] or "UNKNOWN" for t in rows}),
            "day_clusters": len({t["_day"] for t in rows}),
        })
    return sorted(output, key=lambda row: row[key])


def evaluate_strategy(result: dict, protocol: dict, strategies_tested: int) -> dict:
    spec = result.get("spec") or {}
    strategy_id = spec.get("id")
    if not isinstance(strategy_id, str) or not strategy_id:
        raise TradeError("each replay result requires spec.id")
    raw_trades = result.get("trades")
    if not isinstance(raw_trades, list):
        raise TradeError(f"{strategy_id}: trades must be a list")
    trades = [normalize_trade(row, strategy_id) for row in raw_trades]
    graded = [row for row in trades if row["graded"]]
    open_rows = [row for row in trades if not row["graded"]]
    thresholds = protocol["diagnostic_thresholds"]
    n_graded, n_open, n_all = len(graded), len(open_rows), len(trades)
    net = sum(float(t["pnl_cents"]) for t in graded)
    staked = sum(float(t["_stake_cents"]) for t in graded)
    open_best = sum(100.0 * float(t["contracts"]) - float(t["_stake_cents"])
                    - float(t["fee_cents"]) for t in open_rows)
    open_worst = sum(-float(t["_stake_cents"]) - float(t["fee_cents"])
                     for t in open_rows)
    coverage = n_graded / n_all if n_all else 0.0
    source_stamped = sum(bool(t.get("settlement_source")) for t in graded)
    events = {t["event_ticker"] or "UNKNOWN" for t in graded}
    unknown_events = sum(t["event_ticker"] is None for t in graded)
    days = {t["_day"] for t in graded}

    uncertainty: dict[str, dict] = {}
    for method in UNCERTAINTY_METHODS:
        seed = derived_seed(thresholds["bootstrap_seed"], strategy_id, method)
        if method == "event_cluster":
            uncertainty[method] = clustered_uncertainty(
                graded, "event_ticker", seed=seed,
                resamples=thresholds["bootstrap_resamples"],
                confidence=thresholds["confidence_level"],
                familywise_alpha=thresholds["familywise_alpha"],
                strategies_tested=strategies_tested)
        else:
            uncertainty[method] = clustered_uncertainty(
                graded, "_day", seed=seed,
                resamples=thresholds["bootstrap_resamples"],
                confidence=thresholds["confidence_level"],
                familywise_alpha=thresholds["familywise_alpha"],
                strategies_tested=strategies_tested,
                moving_block_days=(thresholds["moving_block_days"]
                                   if method == "moving_block_day" else None))

    folds = chronological_folds(graded, thresholds["chronological_folds"])
    stresses = []
    for slippage in thresholds["adverse_slippage_cents_per_contract"]:
        for multiplier in thresholds["fee_multipliers"]:
            stresses.append({
                "adverse_slippage_cents_per_contract": slippage,
                "fee_multiplier": multiplier,
                "net_pnl_cents": execution_stress(graded, float(slippage), float(multiplier)),
            })
    combined = thresholds["combined_stress"]
    combined_net = execution_stress(
        graded, float(combined["adverse_slippage_cents_per_contract"]),
        float(combined["fee_multiplier"]))

    gates: dict[str, dict] = {}
    minimum_n = thresholds["min_graded_trades"]
    gates["G1_graded_sample"] = (
        _gate("pass", f"{n_graded} graded >= {minimum_n}") if n_graded >= minimum_n
        else _gate("not_evaluable", f"{n_graded} graded < {minimum_n}"))
    if not n_all:
        gates["G2_settlement_coverage"] = _gate("not_evaluable", "no replay trades")
    elif n_graded == 0:
        gates["G2_settlement_coverage"] = _gate("not_evaluable", "no graded settlements")
    elif coverage < thresholds["min_settlement_coverage"] or source_stamped != n_graded:
        gates["G2_settlement_coverage"] = _gate(
            "fail", f"coverage={coverage:.4f}, source-stamped={source_stamped}/{n_graded}; "
                    f"required>={thresholds['min_settlement_coverage']} and every graded row sourced")
    else:
        gates["G2_settlement_coverage"] = _gate(
            "pass", f"coverage={coverage:.4f}; every graded row has a settlement source stamp")
    if unknown_events:
        gates["G3_independent_clusters"] = _gate(
            "fail", f"{unknown_events} graded rows lack event_ticker; independence cannot be established")
    elif len(events) < thresholds["min_event_clusters"] \
            or len(days) < thresholds["min_day_clusters"]:
        gates["G3_independent_clusters"] = _gate(
            "not_evaluable", f"events={len(events)}/{thresholds['min_event_clusters']}, "
                             f"days={len(days)}/{thresholds['min_day_clusters']}")
    else:
        gates["G3_independent_clusters"] = _gate(
            "pass", f"events={len(events)}, UTC entry days={len(days)}, no unknown event ids")
    event_lower = uncertainty["event_cluster"]["familywise_lower"]
    day_lower = uncertainty["day_cluster"]["familywise_lower"]
    if gates["G3_independent_clusters"]["status"] != "pass" \
            or event_lower is None or day_lower is None:
        gates["G4_clustered_lower_bounds"] = _gate(
            "not_evaluable", "independent-cluster minimums or bootstrap bounds unavailable")
    elif event_lower > 0 and day_lower > 0:
        gates["G4_clustered_lower_bounds"] = _gate(
            "pass", f"event FW lower={event_lower:+.4f}c; day FW lower={day_lower:+.4f}c")
    else:
        gates["G4_clustered_lower_bounds"] = _gate(
            "fail", f"event FW lower={event_lower:+.4f}c; day FW lower={day_lower:+.4f}c; both must be >0")
    minimum_fold_n = thresholds["min_trades_per_fold"]
    if n_graded < thresholds["chronological_folds"] * minimum_fold_n:
        gates["G5_chronological_folds"] = _gate(
            "not_evaluable", f"need at least {thresholds['chronological_folds'] * minimum_fold_n} graded rows")
    elif all(fold["n"] >= minimum_fold_n and (fold["net_pnl_cents"] or 0) > 0
             for fold in folds):
        gates["G5_chronological_folds"] = _gate("pass", "every chronological fold is populated and positive")
    else:
        gates["G5_chronological_folds"] = _gate(
            "fail", "one or more chronological folds is unpopulated or non-positive")
    if n_graded < minimum_n:
        gates["G6_combined_execution_stress"] = _gate(
            "not_evaluable", f"{n_graded} graded < {minimum_n}")
    elif combined_net > 0:
        gates["G6_combined_execution_stress"] = _gate(
            "pass", f"combined frozen stress net={combined_net:+.4f}c")
    else:
        gates["G6_combined_execution_stress"] = _gate(
            "fail", f"combined frozen stress net={combined_net:+.4f}c <=0")

    wins = sum(float(t["pnl_cents"]) > 0 for t in graded)
    losses = sum(float(t["pnl_cents"]) < 0 for t in graded)
    pushes = n_graded - wins - losses
    drawdown = max_drawdown(graded)
    settlement_timestamped = sum(t["_settlement_dt"] is not None for t in graded)
    return {
        "strategy_id": strategy_id,
        "frozen_at": spec.get("frozen_at"),
        "data_class": "RECORDED-REPLAY",
        "n_trades": n_all,
        "n_graded": n_graded,
        "n_open": n_open,
        "settlement_coverage": _round(coverage),
        "source_stamped_graded": source_stamped,
        "settlement_timestamped_graded": settlement_timestamped,
        "observed_net_pnl_cents": _round(net),
        "recorded_staked_cents": _round(staked),
        "roi_on_recorded_stake": _round(net / staked) if staked else None,
        "wins": wins,
        "losses": losses,
        "pushes": pushes,
        "win_rate": _round(wins / n_graded) if n_graded else None,
        "max_drawdown_cents": drawdown,
        "max_drawdown_basis": ("settlement_observed_at" if drawdown is not None
                               else "unavailable_missing_settlement_observation"),
        "open_position_bounds": {
            "observed_plus_all_open_best_cents": _round(net + open_best),
            "observed_plus_all_open_worst_cents": _round(net + open_worst),
            "meaning": "Arithmetic settlement scenarios only, not a confidence interval or forecast; open rows may be censored rather than merely pending.",
        },
        "clusters": {
            "event": len(events),
            "utc_entry_day": len(days),
            "unknown_event_graded_rows": unknown_events,
        },
        "uncertainty": uncertainty,
        "chronological_folds": folds,
        "execution_stress": stresses,
        "combined_execution_stress_net_cents": _round(combined_net),
        "by_topic": _group_summary(graded, "topic"),
        "by_fill_quality": _group_summary(graded, "fill_quality"),
        "gates": gates,
        "all_diagnostic_gates_pass": all(g["status"] == "pass" for g in gates.values()),
        "strategy_promotion": "not_implemented",
        "publishable_as_bet": False,
        "trading_authorized": False,
        "certification": "not_certified",
    }


def pearson(xs: list[float], ys: list[float]) -> Optional[float]:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    mean_x, mean_y = sum(xs) / len(xs), sum(ys) / len(ys)
    dx = [x - mean_x for x in xs]
    dy = [y - mean_y for y in ys]
    denominator = math.sqrt(sum(x * x for x in dx) * sum(y * y for y in dy))
    if denominator == 0:
        return None
    return _round(sum(x * y for x, y in zip(dx, dy)) / denominator)


def strategy_correlations(normalized_results: list[dict], minimum_days: int) -> list[dict]:
    """Day-level return correlation and ticker overlap for every strategy pair."""
    output = []
    for left in range(len(normalized_results)):
        for right in range(left + 1, len(normalized_results)):
            a, b = normalized_results[left], normalized_results[right]
            a_id = a["spec"]["id"]
            b_id = b["spec"]["id"]
            a_trades = [normalize_trade(t, a_id) for t in a["trades"]]
            b_trades = [normalize_trade(t, b_id) for t in b["trades"]]
            a_graded = [t for t in a_trades if t["graded"]]
            b_graded = [t for t in b_trades if t["graded"]]
            a_days: dict[str, float] = {}
            b_days: dict[str, float] = {}
            for trade in a_graded:
                a_days[trade["_day"]] = a_days.get(trade["_day"], 0.0) + float(trade["pnl_cents"])
            for trade in b_graded:
                b_days[trade["_day"]] = b_days.get(trade["_day"], 0.0) + float(trade["pnl_cents"])
            shared_days = sorted(set(a_days) & set(b_days))
            correlation = None
            reason = None
            if len(shared_days) < minimum_days:
                reason = f"only {len(shared_days)} shared UTC entry days; need >= {minimum_days}"
            else:
                correlation = pearson([a_days[d] for d in shared_days],
                                      [b_days[d] for d in shared_days])
                if correlation is None:
                    reason = "zero variance in one leg"
            a_tickers = {t["ticker"] for t in a_trades}
            b_tickers = {t["ticker"] for t in b_trades}
            union = a_tickers | b_tickers
            output.append({
                "a": a_id,
                "b": b_id,
                "shared_utc_entry_days": len(shared_days),
                "shared_day_pearson": correlation,
                "correlation_reason": reason,
                "shared_tickers": len(a_tickers & b_tickers),
                "ticker_overlap_jaccard": _round(len(a_tickers & b_tickers) / len(union)) if union else None,
                "interpretation_limit": "Conditional on both strategies trading that day; zero-fill portfolio correlation and causal dependence are not estimated.",
            })
    return output


def evaluate_replay(replay_doc: dict, protocol: dict) -> dict:
    """Evaluate every full replay result; never use a truncated display table."""
    validate_protocol(protocol)
    results = replay_doc.get("results")
    if not isinstance(results, list) or not results:
        raise TradeError("replay_doc.results must be a nonempty list")
    results = sorted(results, key=lambda result: (result.get("spec") or {}).get("id") or "")
    k = len(results)
    strategies = [evaluate_strategy(result, protocol, k) for result in results]
    correlations = strategy_correlations(
        results, protocol["diagnostic_thresholds"]["shared_day_correlation_min_days"])
    total_trades = sum(s["n_trades"] for s in strategies)
    total_graded = sum(s["n_graded"] for s in strategies)
    return {
        "schema": "arena-03c44f2c-replay-robustness/1",
        "data_class": "RECORDED-REPLAY",
        "protocol": {
            "protocol_id": protocol["protocol_id"],
            "frozen_at": protocol["frozen_at"],
            "sha256": protocol.get("_sha256") or canonical_sha256(
                {k: v for k, v in protocol.items() if not k.startswith("_")}),
            "prior_results_disclosed": protocol.get("prior_results_disclosed"),
            "preregistration_limit": protocol.get("preregistration_limit"),
        },
        "totals": {
            "strategies": k,
            "trades": total_trades,
            "graded": total_graded,
            "open": total_trades - total_graded,
            "settlement_coverage": _round(total_graded / total_trades) if total_trades else 0.0,
            "all_diagnostic_gates_pass": sum(s["all_diagnostic_gates_pass"] for s in strategies),
        },
        "aggregate_warning": "Strategy results overlap. Do not sum them as independent portfolio PnL or treat the count of diagnostic passes as promotion.",
        "strategies": strategies,
        "correlations": correlations,
        "luck_adjustment": protocol["luck_adjustment"],
        "strategy_promotion": "not_implemented",
        "publishable_as_bet": False,
        "trading_authorized": False,
        "certification": "not_certified",
        "limitations": [
            "Recorded replay uses simulated fills at recorded quotes; it is not an executable track record.",
            "Settlement source stamps and official results are inherited from replay inputs and are not independently refetched here.",
            "Open-position bounds are arithmetic scenarios and expose censoring; they are not confidence intervals.",
            "Bootstrap intervals are descriptive and can be unreliable with few clusters, nonstationarity, or unmodeled cross-day dependence.",
            "Familywise correction covers only the strategies in this replay, not all research degrees of freedom or previously tried ideas.",
            "Chronological folds are diagnostics, not proof of an untouched holdout or walk-forward training process.",
            "No team-level luck z-score is computed without verified team mappings and ex-ante expected probabilities.",
        ],
    }


def fresh_offline_replay() -> dict:
    """Build a full replay solely from committed local files; no network or keys."""
    from marketlab.replay import replay_all
    from marketlab.series import build_series, load_resolutions
    from marketlab.strategies import load_specs

    specs = load_specs()  # verifies every frozen spec sidecar
    series, series_stats = build_series()
    resolutions = load_resolutions()
    document = replay_all(specs=specs, series=series, resolutions=resolutions)
    document["series_stats"] = series_stats
    return document


def committed_input_paths() -> list[Path]:
    """Return every local input that can change the fresh offline replay."""
    from marketlab import series as market_series
    from marketlab import strategies as market_strategies

    paths = [Path(market_series.TICKS_PATH), Path(market_series.RESOLUTIONS_PATH),
             PROTOCOL_PATH, PROTOCOL_SIDECAR_PATH]
    candles = Path(market_series.CANDLES_DIR)
    if candles.is_dir():
        paths.extend(path for path in candles.iterdir() if path.is_file())
    specs = Path(market_strategies.SPECS_DIR)
    if specs.is_dir():
        paths.extend(path for path in specs.iterdir() if path.is_file())
    return sorted(set(paths), key=lambda path: str(path))


def fingerprint_inputs(paths: Iterable[os.PathLike[str] | str]) -> dict:
    """Hash each input and a combined path+content manifest."""
    files = []
    missing = []
    combined = hashlib.sha256()
    for raw_path in sorted((Path(path) for path in paths), key=lambda path: str(path)):
        try:
            relative = raw_path.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            relative = raw_path.name
        if not raw_path.is_file():
            missing.append(relative)
            combined.update(f"MISSING\0{relative}\0".encode("utf-8"))
            continue
        digest = sha256_file(raw_path)
        size = raw_path.stat().st_size
        files.append({"path": relative, "sha256": digest, "bytes": size})
        combined.update(f"{relative}\0{digest}\0{size}\0".encode("utf-8"))
    return {
        "algorithm": "sha256",
        "combined_sha256": combined.hexdigest(),
        "file_count": len(files),
        "missing": missing,
        "files": files,
    }
