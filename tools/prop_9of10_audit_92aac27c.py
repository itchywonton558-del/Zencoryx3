#!/usr/bin/env python3
"""Read-only evidence and selection-bias audit for the 9-of-10 player-prop idea.

This utility deliberately uses only tracked repository JSON and standard-library
math. It performs no network requests, does not read environment variables, does
not load credentials, and cannot place orders. The probability examples are
hypothetical; they are not sports data, picks, or a profitability claim.

Run from the repository root:
    python3 tools/prop_9of10_audit_92aac27c.py
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from statistics import NormalDist
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "prop_9of10_evidence_audit/1"


def probability_at_least(k_min: int, n: int, p: float) -> float:
    """Exact binomial tail P(X >= k_min) for a small, integer-n example."""
    if n < 0 or k_min < 0 or k_min > n:
        raise ValueError("require 0 <= k_min <= n")
    if not 0.0 <= p <= 1.0:
        raise ValueError("p must be in [0, 1]")
    if k_min == 0:
        return 1.0
    if p == 0.0:
        return 0.0
    if p == 1.0:
        return 1.0
    return math.fsum(
        math.comb(n, k) * p**k * (1.0 - p) ** (n - k)
        for k in range(k_min, n + 1)
    )


def familywise_at_least_one(single_candidate_probability: float, candidates: int) -> float:
    """Independent-screen illustration: P(at least one qualifying candidate)."""
    if not 0.0 <= single_candidate_probability <= 1.0:
        raise ValueError("single-candidate probability must be in [0, 1]")
    if candidates < 0:
        raise ValueError("candidates must be non-negative")
    if candidates == 0 or single_candidate_probability == 0.0:
        return 0.0
    if single_candidate_probability == 1.0:
        return 1.0
    return -math.expm1(candidates * math.log1p(-single_candidate_probability))


def beta_integer_cdf(x: float, alpha: int, beta: int) -> float:
    """CDF for integer-shape Beta(alpha, beta), using a finite binomial sum."""
    if alpha < 1 or beta < 1:
        raise ValueError("alpha and beta must be positive integers")
    if not 0.0 <= x <= 1.0:
        raise ValueError("x must be in [0, 1]")
    if x == 0.0:
        return 0.0
    if x == 1.0:
        return 1.0
    n = alpha + beta - 1
    return math.fsum(
        math.comb(n, j) * x**j * (1.0 - x) ** (n - j)
        for j in range(alpha, n + 1)
    )


def beta_integer_quantile(q: float, alpha: int, beta: int, iterations: int = 100) -> float:
    """Bisection quantile for integer-shape Beta(alpha, beta)."""
    if not 0.0 <= q <= 1.0:
        raise ValueError("q must be in [0, 1]")
    if iterations < 1:
        raise ValueError("iterations must be positive")
    if q == 0.0:
        return 0.0
    if q == 1.0:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(iterations):
        mid = (lo + hi) / 2.0
        if beta_integer_cdf(mid, alpha, beta) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def american_break_even_probability(american_odds: int) -> float:
    """No-push break-even win probability for American odds, before other costs."""
    if not isinstance(american_odds, int) or isinstance(american_odds, bool) or american_odds == 0:
        raise ValueError("American odds must be a non-zero integer")
    if american_odds < 0:
        magnitude = abs(american_odds)
        return magnitude / (magnitude + 100.0)
    return 100.0 / (american_odds + 100.0)


def approximate_required_n(p0: float, p1: float, alpha: float = 0.05,
                           power: float = 0.80) -> int:
    """Normal-approximation n for one-sided H0:p=p0 vs H1:p=p1 > p0.

    This is only a transparent planning illustration. It assumes independent
    Bernoulli outcomes, one fixed comparison, and no clustering or multiplicity.
    """
    if not 0.0 < p0 < p1 < 1.0:
        raise ValueError("require 0 < p0 < p1 < 1")
    if not 0.0 < alpha < 0.5 or not 0.5 < power < 1.0:
        raise ValueError("require 0 < alpha < 0.5 and 0.5 < power < 1")
    nd = NormalDist()
    z_alpha = nd.inv_cdf(1.0 - alpha)
    z_power = nd.inv_cdf(power)
    numerator = (z_alpha * math.sqrt(p0 * (1.0 - p0))
                 + z_power * math.sqrt(p1 * (1.0 - p1)))
    return math.ceil((numerator / (p1 - p0)) ** 2)


def _load_json(root: Path, relative_path: str) -> tuple[dict[str, Any], str | None]:
    path = root / relative_path
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, f"missing:{relative_path}"
    except (OSError, json.JSONDecodeError) as exc:
        return {}, f"invalid:{relative_path}:{type(exc).__name__}"
    if not isinstance(value, dict):
        return {}, f"invalid:{relative_path}:expected_object"
    return value, None


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def build_audit(root: Path = ROOT) -> dict[str, Any]:
    """Summarize repository readiness and hypothetical statistical diagnostics."""
    input_paths = {
        "preregistration": "data/strategies/props_9of10.json",
        "picks": "data/picks.json",
        "player_logs": "data/player-logs.json",
        "marketlab": "data/marketlab/report.json",
        "sources": "data/sources.json",
        "published_source_status": "docs/data/sources.json",
    }
    loaded: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for name, relative in input_paths.items():
        value, error = _load_json(root, relative)
        loaded[name] = value
        if error:
            errors.append(error)

    # This is intentionally an optional evidence artifact. Its absence is a
    # publication blocker, not a parser error: the current repo has no audited
    # prospective 9-of-10 validation report.
    validation_path = "data/props/9of10_validation.json"
    validation_file = root / validation_path
    prop_validation: dict[str, Any] = {}
    if validation_file.exists():
        prop_validation, error = _load_json(root, validation_path)
        if error:
            errors.append(error)

    # The latest probe is only a record of attempted requests; it is not proof
    # of current endpoint coverage and never counts as a priced market snapshot.
    dk_probe_path = "data/strategy_lab/dk_probe.json"
    dk_probe_file = root / dk_probe_path
    dk_probe: dict[str, Any] = {}
    if dk_probe_file.exists():
        dk_probe, error = _load_json(root, dk_probe_path)
        if error:
            errors.append(error)

    prereg = loaded["preregistration"]
    picks = loaded["picks"]
    player_logs = loaded["player_logs"]
    marketlab = loaded["marketlab"]
    source_registry = loaded["sources"]
    published_sources = loaded["published_source_status"]

    pick_rows = _as_list(picks.get("picks"))
    game_rows = _as_list(player_logs.get("games"))
    market_totals = marketlab.get("totals")
    if not isinstance(market_totals, dict):
        market_totals = {}
    market_strategies = [
        str(item.get("id"))
        for item in _as_list(marketlab.get("strategies"))
        if isinstance(item, dict) and item.get("id") is not None
    ]
    normalized_strategy_ids = {sid.lower() for sid in market_strategies}
    has_9of10_marketlab_strategy = any(
        "9of10" in sid or "9_of_10" in sid or "props_9of10" in sid
        for sid in normalized_strategy_ids
    )
    validation_report_present = validation_file.is_file() and bool(prop_validation)

    sources = source_registry.get("sources")
    if not isinstance(sources, dict):
        sources = {}
    dk_source = sources.get("draftkings_props")
    if not isinstance(dk_source, dict):
        dk_source = {}
    dk_probe_results = _as_list(dk_probe.get("results"))
    dk_probe_error_status_counts: dict[str, int] = {}
    for result in dk_probe_results:
        if not isinstance(result, dict):
            continue
        match = re.search(r"HTTP Error (\d{3})", str(result.get("error", "")))
        if match:
            status_code = match.group(1)
            previous_count = dk_probe_error_status_counts.get(status_code, 0)
            dk_probe_error_status_counts[status_code] = previous_count + 1
    dk_source_note = str(dk_source.get("note", ""))
    registry_note_mentions_ci_fetch = "ci fetch" in dk_source_note.lower()
    latest_probe_has_403 = dk_probe_error_status_counts.get("403", 0) > 0
    blockers: list[str] = []
    if not prereg:
        blockers.append("PREREGISTRATION_MISSING")
    if prereg.get("registration_status") != "validated":
        blockers.append("STRATEGY_NOT_VALIDATED")
    if prereg.get("settlement_rule_verified") is not True:
        blockers.append("SETTLEMENT_RULE_UNVERIFIED")
    if picks.get("feed_status") != "connected":
        blockers.append("PICKS_FEED_NOT_CONNECTED")
    if not pick_rows:
        blockers.append("NO_CURRENT_PICK_ROWS")
    if player_logs.get("feed_status") != "connected" or not game_rows:
        blockers.append("PLAYER_GAME_LOGS_UNAVAILABLE")
    dk_snapshot_dir = root / "data" / "dk_snapshots"
    dk_snapshot_files = sorted(
        p.relative_to(root).as_posix()
        for p in dk_snapshot_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in {".json", ".jsonl", ".csv"}
    ) if dk_snapshot_dir.exists() else []
    if not dk_snapshot_files:
        blockers.append("NO_DRAFTKINGS_PRICE_SNAPSHOT")
    if not validation_report_present:
        blockers.append("NO_PROSPECTIVE_9OF10_VALIDATION_REPORT")
    if errors:
        blockers.append("AUDIT_INPUTS_MISSING_OR_INVALID")

    null_tail = probability_at_least(9, 10, 0.5)
    screens = []
    for candidate_count in (10, 50, 100, 250, 500, 1000):
        screens.append({
            "candidates": candidate_count,
            "familywise_at_least_one": familywise_at_least_one(null_tail, candidate_count),
        })

    # Uniform Beta(1, 1) prior + 9 observed successes / 1 failure -> Beta(10, 2).
    posterior_alpha, posterior_beta = 10, 2
    posterior_interval = [
        beta_integer_quantile(0.025, posterior_alpha, posterior_beta),
        beta_integer_quantile(0.975, posterior_alpha, posterior_beta),
    ]
    p0_minus_110 = american_break_even_probability(-110)
    p1_example = 0.55

    return {
        "schema": SCHEMA,
        "scope": "repository-only; read-only; no external fetches, credentials, or order placement",
        "input_errors": errors,
        "repository_evidence": {
            "pre_registration": {
                "path": "data/strategies/props_9of10.json",
                "strategy_id": prereg.get("strategy_id"),
                "status": prereg.get("registration_status"),
                "settlement_rule_verified": prereg.get("settlement_rule_verified"),
                "minimum_history_games": (prereg.get("thresholds") or {}).get("minimum_history_games")
                if isinstance(prereg.get("thresholds"), dict) else None,
                "min_settled_bets": (prereg.get("gates") or {}).get("min_settled_bets")
                if isinstance(prereg.get("gates"), dict) else None,
                "walk_forward_folds": (prereg.get("gates") or {}).get("walk_forward_folds")
                if isinstance(prereg.get("gates"), dict) else None,
            },
            "picks": {
                "path": "data/picks.json",
                "feed_status": picks.get("feed_status"),
                "generated_at": picks.get("generated_at"),
                "rows": len(pick_rows),
            },
            "player_logs": {
                "path": "data/player-logs.json",
                "feed_status": player_logs.get("feed_status"),
                "games": len(game_rows),
            },
            "draftkings_reference": {
                "registry_path": "data/sources.json",
                "url": dk_source.get("url"),
                "api_configured": bool(dk_source.get("api")),
                "registry_note_mentions_ci_fetch": registry_note_mentions_ci_fetch,
                "snapshot_files_found": dk_snapshot_files,
                "latest_recorded_probe": {
                    "path": dk_probe_path,
                    "timestamp": dk_probe.get("ts"),
                    "attempts": len(dk_probe_results),
                    "error_status_counts": dict(sorted(dk_probe_error_status_counts.items())),
                    "evidence_is_historical_only": True,
                    "registry_note_needs_reconciliation": (
                        registry_note_mentions_ci_fetch and latest_probe_has_403
                    ),
                },
                "published_source_status_path": "docs/data/sources.json",
                "published_validated_source_count": published_sources.get("validated"),
            },
            "prospective_9of10_validation_report": {
                "expected_path": validation_path,
                "present": validation_report_present,
            },
            "marketlab_recorded_replay": {
                "path": "data/marketlab/report.json",
                "data_class": marketlab.get("data_class"),
                "generated_at": marketlab.get("generated_at"),
                "trades": market_totals.get("trades"),
                "graded": market_totals.get("graded"),
                "open": market_totals.get("open"),
                "net_pnl_cents": market_totals.get("net_pnl_cents"),
                "roi": market_totals.get("roi"),
                "robust_strategy_count": market_totals.get("robust"),
                "strategy_ids": market_strategies,
                "contains_9of10_strategy_id": has_9of10_marketlab_strategy,
                "applicable_as_draftkings_9of10_evidence": False,
                "reason": "Kalshi recorded-market replay uses simulated fills and other strategy IDs; it is not a DraftKings player-prop test.",
            },
        },
        "illustrative_statistics": {
            "warning": "Hypothetical math only; iid assumptions are not asserted for real sports outcomes.",
            "null_model": "10 independent Bernoulli trials with p=0.5",
            "threshold": "at least 9 clears out of 10",
            "single_candidate_probability": null_tail,
            "screening_scenarios": screens,
            "posterior_after_9_of_10": {
                "prior": "Beta(1, 1)",
                "posterior": "Beta(10, 2)",
                "mean": posterior_alpha / (posterior_alpha + posterior_beta),
                "credible_interval_95_equal_tail": posterior_interval,
                "warning": "Not a current-line probability forecast; ignores selection, covariates, prices, pushes and dependence.",
            },
            "price_example": {
                "american_odds": -110,
                "break_even_probability_no_push": p0_minus_110,
                "illustrative_true_probability": p1_example,
                "approx_required_independent_bets_for_80pct_power": approximate_required_n(
                    p0_minus_110, p1_example, alpha=0.05, power=0.80
                ),
                "method": "normal approximation; one-sided alpha=0.05; 80% power; no clustering or multiple-testing adjustment",
            },
        },
        "readiness": {
            "data_presence_gates_pass": not blockers,
            "blocking_reasons": blockers,
            "publication_authorized_by_this_audit": False,
            "decision": "BLOCKED: this repository snapshot does not establish an independently verified DraftKings player-prop edge. This audit is diagnostic only and never authorizes an order.",
        },
    }


def main() -> None:
    print(json.dumps(build_audit(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
