"""Robustness statistics and frozen promotion gates for recorded replay."""
from __future__ import annotations

import math
import random
from collections import defaultdict

from .data import parse_ts
from .specs import SPECS_DIR, sha256_file


def net_pnl(trades: list[dict]) -> float | None:
    graded = [t for t in trades if t.get("graded")]
    if not graded:
        return None
    return round(sum(float(t["pnl_cents"]) for t in graded), 4)


def pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if sx == 0 or sy == 0:
        return None
    covariance = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return round(covariance / (sx * sy), 6)


def nearest_rank(sorted_values: list[float], q: float) -> float | None:
    if not sorted_values or not 0 < q < 1:
        return None
    index = max(0, math.ceil(q * len(sorted_values)) - 1)
    return round(sorted_values[min(index, len(sorted_values) - 1)], 4)


def cluster_bootstrap(trades: list[dict], resamples: int = 10_000,
                      seed: int = 20261218, k_strategies: int = 2) -> dict:
    """Resample event clusters, never individual correlated contracts."""
    graded = [t for t in trades if t.get("graded")]
    clusters: dict[str, float] = defaultdict(float)
    for trade in graded:
        clusters[str(trade.get("event_cluster") or trade["ticker"])] += float(trade["pnl_cents"])
    values = list(clusters.values())
    base = {
        "n_trades": len(graded), "n_clusters": len(values),
        "resamples": resamples, "seed": seed, "unit": "event_ticker",
        "percentile": "nearest rank",
    }
    if len(values) < 2:
        return {**base, "mean": None, "lower_95": None, "upper_95": None,
                "ci95_lb": None, "ci95_ub": None, "bonferroni_lb": None,
                "bonferroni_k": k_strategies}
    rng = random.Random(seed)
    totals = []
    for _ in range(resamples):
        totals.append(sum(values[rng.randrange(len(values))] for _ in values))
    totals.sort()
    return {
        **base,
        "mean": round(sum(totals) / len(totals), 4),
        "lower_95": nearest_rank(totals, 0.05),
        "upper_95": nearest_rank(totals, 0.95),
        "ci95_lb": nearest_rank(totals, 0.025),
        "ci95_ub": nearest_rank(totals, 0.975),
        "bonferroni_lb": nearest_rank(totals, 0.05 / k_strategies),
        "bonferroni_k": k_strategies,
    }


def chronological_split(trades: list[dict], min_half: int = 10) -> dict:
    graded = sorted(
        (t for t in trades if t.get("graded")),
        key=lambda t: (parse_ts(t["entry_ts"]), t.get("ticker") or "", t.get("strategy_id") or ""),
    )
    midpoint = len(graded) // 2
    first, second = graded[:midpoint], graded[midpoint:]
    enough = len(first) >= min_half and len(second) >= min_half
    return {
        "first_half_n": len(first), "second_half_n": len(second),
        "first_half_pnl": round(sum(float(t["pnl_cents"]) for t in first), 4) if enough else None,
        "second_half_pnl": round(sum(float(t["pnl_cents"]) for t in second), 4) if enough else None,
        "split_at": second[0]["entry_ts"] if enough and second else None,
        "min_half": min_half,
    }


def concentration(trades: list[dict]) -> dict:
    graded = [t for t in trades if t.get("graded")]
    by_topic: dict[str, float] = defaultdict(float)
    for trade in graded:
        by_topic[str(trade.get("topic") or "UNKNOWN")] += float(trade["pnl_cents"])
    positive_total = sum(value for value in by_topic.values() if value > 0)
    top_topic = max(by_topic, key=by_topic.get) if by_topic else None
    top_value = by_topic.get(top_topic, 0.0) if top_topic else 0.0
    share = top_value / positive_total if positive_total > 0 and top_value > 0 else None
    net = net_pnl(graded)
    best = max((float(t["pnl_cents"]) for t in graded), default=None)
    without_best = round(net - best, 4) if net is not None and best is not None else None
    return {
        "topics": len(by_topic), "top_topic": top_topic,
        "top_topic_pnl_cents": round(top_value, 4) if top_topic else None,
        "positive_topic_pnl_cents": round(positive_total, 4),
        "top_topic_share": round(share, 6) if share is not None else None,
        "best_trade_pnl_cents": best,
        "net_without_best_trade_cents": without_best,
        "by_topic": [{"topic": key, "pnl_cents": round(value, 4)}
                     for key, value in sorted(by_topic.items())],
    }


def descriptive_z(trades: list[dict]) -> float | None:
    values = [float(t["pnl_cents"]) for t in trades if t.get("graded")]
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    if variance <= 0:
        return None
    return round(mean / math.sqrt(variance / len(values)), 6)


def gate(status: str, detail: str, **values: object) -> dict:
    return {"status": status, "detail": detail, **values}


def evaluate_gates(spec: dict, result: dict, bootstrap: dict,
                   k_strategies: int) -> tuple[dict, dict]:
    trades = result["trades"]
    graded = [t for t in trades if t.get("graded")]
    n = len(graded)
    net = net_pnl(graded)
    checked = sum(t.get("fill_quality") == "liquidity_checked" for t in graded)
    unverified = n - checked
    unverified_share = unverified / n if n else None
    stress = float(spec["thresholds"]["adverse_slippage_stress_cents"])
    stressed = (round(net - sum(stress * int(t["contracts"]) for t in graded), 4)
                if net is not None else None)
    split = chronological_split(graded)
    concentration_row = concentration(graded)
    gates: dict[str, dict] = {}

    preflight = result.get("preflight") or {}
    preflight_ok = preflight.get("specs_and_inputs_verified") is True
    provenance_ok = preflight_ok and not result.get("errors")
    if not preflight_ok:
        provenance_detail = "spec/input hash preflight is not attested"
    elif result.get("errors"):
        provenance_detail = f"{len(result['errors'])} provenance/timing errors"
    else:
        provenance_detail = "spec/input hashes verified; no replay provenance errors"
    gates["G0_provenance"] = gate(
        "pass" if provenance_ok else "fail", provenance_detail,
        specs_and_inputs_verified=preflight_ok,
        errors=result.get("errors", [])[:20],
    )
    need = 30
    gates["G1_sample"] = gate(
        "pass" if n >= need else "not_evaluable",
        f"{n} graded; required >= {need}", n=n, required=need,
    )
    if n < need or checked < need:
        liquidity_status = "not_evaluable"
    elif unverified_share is not None and unverified_share > 0.50:
        liquidity_status = "fail"
    else:
        liquidity_status = "pass"
    gates["G2_liquidity"] = gate(
        liquidity_status,
        f"displayed-depth={checked}; unverified={unverified}/{n}",
        displayed_depth=checked, liquidity_unverified=unverified,
        unverified_share=unverified_share,
    )
    gates["G3_net_pnl"] = gate(
        "not_evaluable" if net is None else ("pass" if net > 0 else "fail"),
        "no graded trades" if net is None else f"net {net:+.4f}c", net_pnl_cents=net,
    )
    gates["G4_slippage"] = gate(
        "not_evaluable" if stressed is None else ("pass" if stressed > 0 else "fail"),
        f"net after {stress:g}c adverse entry stress: {stressed}",
        stressed_net_pnl_cents=stressed,
    )
    # G1 owns the frozen minimum-sample rule. G5/G6 evaluate their lower bounds
    # whenever bootstrap estimation is computable; no extra cluster cutoff is added.
    lower = bootstrap.get("lower_95")
    gates["G5_cluster_bootstrap"] = gate(
        "not_evaluable" if lower is None else ("pass" if lower > 0 else "fail"),
        f"one-sided 95% event-cluster lower bound {lower}; G1 separately assesses sample size",
        lower_95=lower, n_clusters=bootstrap.get("n_clusters"),
    )
    bonferroni = bootstrap.get("bonferroni_lb")
    gates["G6_multiple_testing"] = gate(
        "not_evaluable" if bonferroni is None else ("pass" if bonferroni > 0 else "fail"),
        f"Bonferroni alpha=0.05/{k_strategies} lower bound {bonferroni}; G1 separately assesses sample size",
        bonferroni_lb=bonferroni, n_clusters=bootstrap.get("n_clusters"),
    )
    halves_evalable = split["first_half_pnl"] is not None and split["second_half_pnl"] is not None
    halves_pass = (halves_evalable and split["first_half_pnl"] > 0
                   and split["second_half_pnl"] > 0)
    gates["G7_chronological"] = gate(
        "not_evaluable" if not halves_evalable else ("pass" if halves_pass else "fail"),
        f"first={split['first_half_pnl']}, second={split['second_half_pnl']}", **split,
    )
    share = concentration_row["top_topic_share"]
    without_best = concentration_row["net_without_best_trade_cents"]
    if n == 0:
        concentration_status = "not_evaluable"
    elif (concentration_row["topics"] < 3 or share is None or share > 0.80
          or without_best is None or without_best <= 0):
        concentration_status = "fail"
    else:
        concentration_status = "pass"
    gates["G8_concentration"] = gate(
        concentration_status,
        f"topics={concentration_row['topics']}; top share={share}; without best={without_best}",
        **concentration_row,
    )
    promising_keys = ("G0_provenance", "G1_sample", "G2_liquidity", "G3_net_pnl",
                      "G4_slippage", "G5_cluster_bootstrap", "G7_chronological",
                      "G8_concentration")
    promising = all(gates[key]["status"] == "pass" for key in promising_keys)
    robust = promising and gates["G6_multiple_testing"]["status"] == "pass"
    promotion = {
        "promising": promising, "robust": robust,
        "rule": spec["gates"]["promotion"],
        "not_evaluable_counts_as_pass": False,
    }
    return gates, promotion


def grouped_pnl(trades: list[dict], key: str) -> list[dict]:
    groups: dict[str, dict] = {}
    for trade in trades:
        if not trade.get("graded"):
            continue
        name = str(trade.get(key) or "UNKNOWN")
        row = groups.setdefault(name, {key: name, "n": 0, "pnl_cents": 0.0})
        row["n"] += 1
        row["pnl_cents"] = round(row["pnl_cents"] + float(trade["pnl_cents"]), 4)
    return sorted(groups.values(), key=lambda row: row["pnl_cents"])


def strategy_summary(result: dict, bootstrap: dict, gates: dict,
                     promotion: dict) -> dict:
    spec = result["spec"]
    trades = result["trades"]
    graded = [t for t in trades if t.get("graded")]
    net = net_pnl(graded)
    staked = round(sum(float(t["entry_price_cents"]) * int(t["contracts"]) for t in graded), 4)
    fees = round(sum(float(t["fee_cents"]) for t in graded), 4)
    stress = float(spec["thresholds"]["adverse_slippage_stress_cents"])
    stressed = (round(net - sum(stress * int(t["contracts"]) for t in graded), 4)
                if net is not None else None)
    spec_path = SPECS_DIR / f"{spec['id']}.json"
    return {
        "id": spec["id"], "title": spec["title"], "frozen_at": spec["frozen_at"],
        "spec_sha256": sha256_file(spec_path), "signal": spec["signal"],
        "thresholds": spec["thresholds"], "settlement_rule": spec["settlement_rule"],
        "stats": result["stats"], "n_trades": len(trades),
        "n_graded": len(graded), "n_open": sum(not t.get("graded") for t in trades),
        "n_skips": len(result["skips"]),
        "net_pnl_cents": net, "staked_cents": staked, "fees_cents": fees,
        "total_cost_cents": round(staked + fees, 4),
        "returned_cents": round(staked + fees + net, 4) if net is not None else None,
        "roi_on_entry_stake": round(net / staked, 8) if net is not None and staked > 0 else None,
        "roi_on_total_cost": round(net / (staked + fees), 8) if net is not None and staked + fees > 0 else None,
        "stressed_net_pnl_cents": stressed,
        "settlement_wins": sum(t.get("settlement_win") is True for t in graded),
        "settlement_losses": sum(t.get("settlement_win") is False for t in graded),
        "profitable_trades": sum(t.get("profitable") is True for t in graded),
        "descriptive_mean_pnl_z": descriptive_z(graded),
        "bootstrap": bootstrap, "chronological_split": chronological_split(graded),
        "concentration": concentration(graded), "gates": gates, "promotion": promotion,
        "by_topic": grouped_pnl(graded, "topic"),
        "by_fill_quality": grouped_pnl(graded, "fill_quality"),
        "by_side": grouped_pnl(graded, "side"),
    }


def _correlation_record(a: dict, b: dict, key_fn, label: str) -> dict:
    def mapped(result: dict) -> dict[str, float]:
        out: dict[str, float] = defaultdict(float)
        for trade in result["trades"]:
            if trade.get("graded"):
                out[str(key_fn(trade))] += float(trade["pnl_cents"])
        return out
    left, right = mapped(a), mapped(b)
    common = sorted(set(left) & set(right))
    record = {"comparison": label, "common": len(common)}
    if len(common) < 5:
        record.update({"pearson": None, "reason": "fewer than 5 common observations"})
    else:
        value = pearson([left[key] for key in common], [right[key] for key in common])
        record.update({"pearson": value,
                       "reason": None if value is not None else "zero variance"})
    return record


def utc_entry_day(trade: dict) -> str:
    return parse_ts(trade["entry_ts"]).date().isoformat()


def strategy_correlations(results: list[dict]) -> list[dict]:
    rows = []
    for index, left in enumerate(results):
        for right in results[index + 1:]:
            rows.append({
                "a": left["spec"]["id"], "b": right["spec"]["id"],
                "per_ticker": _correlation_record(left, right, lambda t: t["ticker"], "ticker"),
                "per_utc_entry_day": _correlation_record(left, right, utc_entry_day, "UTC entry day"),
            })
    return rows
