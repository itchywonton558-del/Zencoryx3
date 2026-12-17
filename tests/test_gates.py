"""The gate stack must reject a null and pass a genuine edge — tested both ways."""

import pytest

from pipeline.core.gates import StrategyResult, evaluate, leaderboard
from pipeline.sim.strategy_lab import THRESHOLDS


def good(**over) -> StrategyResult:
    base = dict(strategy_id="S", bets=400, wins=260, staked=180.0, returned=260.0,
                avg_price=0.55, fee_per_contract=0.01, oos_bets=150, oos_wins=98,
                max_abs_luck_z=1.1, prereg_sha256="a" * 64, prereg_verified=True,
                parlay_quotes_missing_rho=0, unverified_inputs=0, seals_before_start=True,
                data_class="OBSERVED")
    base.update(over)
    return StrategyResult(**base)


def test_a_clean_observed_result_is_publishable():
    out = evaluate(good(), THRESHOLDS)
    assert out["publishable"], [g for g in out["gates"] if not g["passed"]]
    assert out["passed"] == out["total"]


def test_simulated_data_is_never_publishable():
    out = evaluate(good(data_class="SIMULATED"), THRESHOLDS)
    assert not out["publishable"]
    g0 = next(g for g in out["gates"] if g["name"] == "G0_observed_data")
    assert g0["passed"] is False


def test_small_sample_fails():
    out = evaluate(good(bets=40, wins=26, oos_bets=12, oos_wins=8), THRESHOLDS)
    assert not out["publishable"]
    assert any(g["name"] == "G1_sample_size" and not g["passed"] for g in out["gates"])


def test_hit_rate_at_the_price_fails_the_edge_gate():
    # 55% hit rate at a 55c price is break-even, not an edge
    out = evaluate(good(wins=220, avg_price=0.55), THRESHOLDS)
    assert not out["publishable"]
    assert any(g["name"] == "G2_wilson_edge" and not g["passed"] for g in out["gates"])


def test_fees_can_kill_an_edge():
    thin = evaluate(good(wins=250, oos_wins=95), THRESHOLDS)     # +7.5 pts gross
    with_fees = evaluate(good(wins=250, oos_wins=95, fee_per_contract=0.05), THRESHOLDS)
    assert thin["publishable"] is True
    assert with_fees["publishable"] is False


def test_out_of_sample_must_be_sufficient_and_positive():
    bad_share = evaluate(good(oos_bets=20), THRESHOLDS)
    assert not bad_share["publishable"]
    bad_edge = evaluate(good(oos_bets=150, oos_wins=60), THRESHOLDS)   # 40%
    assert not bad_edge["publishable"]


def test_luck_band_blocks_a_hot_team():
    out = evaluate(good(max_abs_luck_z=2.6), THRESHOLDS)
    assert not out["publishable"]
    gate = next(g for g in out["gates"] if g["name"] == "G4_luck_band")
    assert "leans on noise" in gate["reasons"][0]


def test_missing_prereg_blocks():
    assert not evaluate(good(prereg_verified=False), THRESHOLDS)["publishable"]


def test_parlay_without_rho_blocks():
    assert not evaluate(good(parlay_quotes_missing_rho=3), THRESHOLDS)["publishable"]


def test_unverified_inputs_block():
    assert not evaluate(good(unverified_inputs=1), THRESHOLDS)["publishable"]


def test_look_ahead_blocks():
    assert not evaluate(good(seals_before_start=False), THRESHOLDS)["publishable"]


def test_leaderboard_ranks_gated_quality_above_raw_roi():
    strong = evaluate(good(strategy_id="gated", wins=255), THRESHOLDS)
    high_roi_but_lucky = evaluate(good(strategy_id="lucky", wins=290,
                                       max_abs_luck_z=3.4), THRESHOLDS)
    board = leaderboard([high_roi_but_lucky, strong])
    assert board[0]["strategy_id"] == "gated"
    assert board[0]["rank"] == 1
    assert board[1]["tier"] in ("B_near", "C_failing")
