"""Regression tests for the repository-only 9-of-10 evidence audit."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from tools.prop_9of10_audit_92aac27c import (
    american_break_even_probability,
    approximate_required_n,
    beta_integer_cdf,
    beta_integer_quantile,
    build_audit,
    familywise_at_least_one,
    probability_at_least,
)


def test_nine_of_ten_null_tail_is_exact() -> None:
    # C(10,9) + C(10,10), each outcome sequence has probability 1/1024.
    assert probability_at_least(9, 10, 0.5) == pytest.approx(11 / 1024, abs=1e-15)


def test_multiple_screening_illustration_is_monotone_and_bounded() -> None:
    p_one = 11 / 1024
    p_10 = familywise_at_least_one(p_one, 10)
    p_100 = familywise_at_least_one(p_one, 100)
    assert 0.0 <= p_10 < p_100 < 1.0
    assert p_100 == pytest.approx(0.6604147079381696)
    assert familywise_at_least_one(p_one, 0) == 0.0
    assert familywise_at_least_one(1.0, 3) == 1.0


def test_uniform_prior_posterior_for_nine_of_ten() -> None:
    # Beta(1,1) prior plus 9 successes and 1 miss gives Beta(10,2).
    assert beta_integer_cdf(0.5, 1, 1) == pytest.approx(0.5)
    lo = beta_integer_quantile(0.025, 10, 2)
    hi = beta_integer_quantile(0.975, 10, 2)
    assert lo == pytest.approx(0.5872200830116172, abs=1e-12)
    assert hi == pytest.approx(0.9771688017000404, abs=1e-12)
    assert lo < 10 / 12 < hi


def test_american_odds_break_even_calculation() -> None:
    assert american_break_even_probability(-110) == pytest.approx(110 / 210)
    assert american_break_even_probability(150) == pytest.approx(100 / 250)
    for invalid in (0, -0.5, True):
        with pytest.raises(ValueError):
            american_break_even_probability(invalid)  # type: ignore[arg-type]


def test_sample_size_example_is_explicitly_large_for_a_small_edge() -> None:
    p0 = american_break_even_probability(-110)
    n = approximate_required_n(p0, 0.55, alpha=0.05, power=0.80)
    assert n == 2243
    assert n > 200  # a 200-bet floor alone does not establish this modest example edge


def test_current_repository_snapshot_fails_closed() -> None:
    root = Path(__file__).resolve().parents[1]
    report = build_audit(root)
    repo = report["repository_evidence"]
    readiness = report["readiness"]

    assert report["schema"] == "prop_9of10_evidence_audit/1"
    assert repo["pre_registration"]["status"] == "hypothesis_only"
    assert repo["pre_registration"]["settlement_rule_verified"] is False
    assert repo["picks"]["feed_status"] == "not_connected"
    assert repo["picks"]["rows"] == 0
    assert repo["player_logs"]["feed_status"] == "not_connected"
    assert repo["player_logs"]["games"] == 0
    assert repo["draftkings_reference"]["api_configured"] is False
    assert repo["draftkings_reference"]["snapshot_files_found"] == []
    probe = repo["draftkings_reference"]["latest_recorded_probe"]
    assert probe["attempts"] == 5
    assert probe["error_status_counts"] == {"403": 5}
    assert probe["registry_note_needs_reconciliation"] is True
    assert repo["prospective_9of10_validation_report"]["present"] is False
    assert repo["marketlab_recorded_replay"]["data_class"] == "RECORDED-REPLAY"
    assert repo["marketlab_recorded_replay"]["contains_9of10_strategy_id"] is False
    assert repo["marketlab_recorded_replay"]["applicable_as_draftkings_9of10_evidence"] is False
    assert readiness["data_presence_gates_pass"] is False
    assert readiness["publication_authorized_by_this_audit"] is False
    assert "NO_DRAFTKINGS_PRICE_SNAPSHOT" in readiness["blocking_reasons"]
    assert "PLAYER_GAME_LOGS_UNAVAILABLE" in readiness["blocking_reasons"]
    assert "SETTLEMENT_RULE_UNVERIFIED" in readiness["blocking_reasons"]


def _write_json(root: Path, relative: str, payload: dict) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_missing_inputs_are_reported_and_blocked(tmp_path: Path) -> None:
    report = build_audit(tmp_path)
    assert report["input_errors"]
    assert report["readiness"]["data_presence_gates_pass"] is False
    assert "AUDIT_INPUTS_MISSING_OR_INVALID" in report["readiness"]["blocking_reasons"]
    assert report["readiness"]["publication_authorized_by_this_audit"] is False


def test_audit_does_not_treat_a_replay_as_prop_evidence(tmp_path: Path) -> None:
    _write_json(tmp_path, "data/strategies/props_9of10.json", {
        "strategy_id": "props_9of10",
        "registration_status": "hypothesis_only",
        "settlement_rule_verified": False,
        "thresholds": {"minimum_history_games": 20},
        "gates": {"min_settled_bets": 200, "walk_forward_folds": 4},
    })
    _write_json(tmp_path, "data/picks.json", {"feed_status": "not_connected", "picks": []})
    _write_json(tmp_path, "data/player-logs.json", {"feed_status": "not_connected", "games": []})
    _write_json(tmp_path, "data/marketlab/report.json", {
        "data_class": "RECORDED-REPLAY",
        "generated_at": "2026-12-17T00:00:00Z",
        "totals": {"trades": 10, "graded": 5, "open": 5, "net_pnl_cents": 0, "roi": 0, "robust": 0},
        "strategies": [{"id": "jump_fade_v1"}],
    })
    _write_json(tmp_path, "data/sources.json", {"sources": {"draftkings_props": {"url": "https://sportsbook.draftkings.com/", "api": ""}}})
    _write_json(tmp_path, "docs/data/sources.json", {"validated": 0, "datasets": []})

    report = build_audit(tmp_path)
    marketlab = report["repository_evidence"]["marketlab_recorded_replay"]
    assert marketlab["trades"] == 10
    assert marketlab["contains_9of10_strategy_id"] is False
    assert marketlab["applicable_as_draftkings_9of10_evidence"] is False
    assert report["readiness"]["publication_authorized_by_this_audit"] is False


def test_probability_functions_reject_invalid_arguments() -> None:
    with pytest.raises(ValueError):
        probability_at_least(11, 10, 0.5)
    with pytest.raises(ValueError):
        probability_at_least(1, 2, 1.1)
    with pytest.raises(ValueError):
        familywise_at_least_one(-0.1, 10)
    with pytest.raises(ValueError):
        beta_integer_quantile(0.5, 0, 2)
    with pytest.raises(ValueError):
        approximate_required_n(0.6, 0.5)


def test_binomial_tail_endpoints() -> None:
    assert probability_at_least(0, 10, 0.4) == 1.0
    assert probability_at_least(1, 10, 0.0) == 0.0
    assert probability_at_least(10, 10, 1.0) == 1.0
    assert math.isfinite(beta_integer_cdf(0.5, 10, 2))
