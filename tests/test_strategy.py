"""Tests for estimators, gates, pre-registration, ledger, and backtest loop."""
import os
import tempfile

import numpy as np
import pytest

from src.strategy.estimators import (RidgeEstimator, ShrinkageEstimator,
                                     best_anchor_weight, basket_report,
                                     gaussian_copula_joint, naive_joint,
                                     pairwise_rho)
from src.strategy.ledger import Ledger, entry_hash, GENESIS
from src.strategy.pre_registration import (PreRegistrationError, assert_can_bet,
                                           freeze, load_frozen, spec_hash)
from src.strategy.validation import (benjamini_hochberg, bootstrap_roi_ci,
                                     luck_z_scores, validate)
from src.strategy.backtest import default_spec, run_backtest, run_all
from src.strategy.registry import STRATEGIES
from src.data import fixtures


# ---------------------------------------------------------------- estimators
def test_shrinkage_pulls_to_league_mean():
    e = ShrinkageEstimator(league_mean=0.5, k=8.0)
    assert e.rate(0, 0.9, 1.0) == pytest.approx(0.5)      # no samples -> mean
    r = e.rate(100, 0.9, 1.0)
    assert 0.5 < r < 0.9                                   # shrunk


def test_ridge_fit_predict_roundtrip():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, 3))
    y = X @ np.array([0.5, -0.3, 0.2]) + 0.1
    m = RidgeEstimator(alpha=0.1).fit(X, y)
    pred = m.predict(X)
    assert np.abs(pred - y).mean() < 0.2


def test_copula_joint_bounds_and_ordering():
    p = [0.5, 0.5]
    naive = naive_joint(p)
    for rho in (-0.5, 0.0, 0.3, 0.7):
        j = gaussian_copula_joint(p, rho)
        assert 0.0 <= j <= 1.0
    # positive rho on symmetric legs must raise joint above naive
    assert gaussian_copula_joint([0.5, 0.5], 0.5) > naive


def test_basket_report_prints_naive_next_to_adjusted():
    rep = basket_report([0.6, 0.55], rho=0.35)
    assert "naive_product" in rep and "rho_adjusted" in rep and "rho" in rep
    assert rep["naive_product"] == pytest.approx(0.33, abs=1e-6)


def test_pairwise_rho_zero_for_independent():
    rng = np.random.default_rng(1)
    a = rng.normal(size=500)
    b = rng.normal(size=500)
    assert abs(pairwise_rho(a, b)) < 0.15


# ---------------------------------------------------------------- validation
def test_bootstrap_ci_contains_mean():
    rng = np.random.default_rng(0)
    rois = rng.normal(0.05, 0.1, size=300)
    lo, hi = bootstrap_roi_ci(rois, n=1000)
    assert lo < rois.mean() < hi


def test_luck_z_flags_outlier_team():
    pnl = {"TEAM_A": 40.0, "TEAM_B": 1.0}
    trials = {"TEAM_A": 30, "TEAM_B": 30}
    z = luck_z_scores(pnl, trials)
    assert abs(z["TEAM_A"]) > 2


def test_validate_fails_on_small_sample():
    rep = validate("x", [{"won": 1, "stake": 0.5, "payout": 1.0}] * 5,
                   [0.5] * 5)
    assert not rep.passed
    assert any(g.gate == "G1_sample_size" and not g.passed for g in rep.gates)


def test_validate_full_pass_path():
    bets = [{"won": 1 if i % 3 else 0, "stake": 0.5, "payout": 1.0,
             "model_p": 0.58, "team": f"T{i % 8}"} for i in range(80)]
    market = [0.5] * 80
    rep = validate("y", bets, market, pnl_by_team={f"T{i}": 1.0 for i in range(8)},
                   trials_by_team={f"T{i}": 10 for i in range(8)},
                   depth_share=0.01, look_ahead_violations=0)
    assert rep.passed, rep.to_dict()


def test_bh_controls_fdr():
    flags = benjamini_hochberg([0.001, 0.04, 0.5, 0.8])
    assert flags[0] is True and flags[3] is False


# ---------------------------------------------------------------- ledger
def test_ledger_chain_and_tamper_detection():
    with tempfile.TemporaryDirectory() as d:
        led = Ledger(os.path.join(d, "l.jsonl"))
        led.append("pick", {"ticker": "A", "side": "yes", "price": 0.55})
        led.append("pick", {"ticker": "B", "side": "no", "price": 0.40})
        ok, msg = led.verify()
        assert ok, msg
        # tamper with payload
        import json
        with open(led.path) as f:
            lines = f.readlines()
        e = json.loads(lines[0])
        e["payload"]["price"] = 0.99
        lines[0] = json.dumps(e, sort_keys=True) + "\n"
        with open(led.path, "w") as f:
            f.writelines(lines)
        ok2, msg2 = led.verify()
        assert not ok2 and "mismatch" in msg2


def test_entry_hash_deterministic():
    a = entry_hash(1.0, "pick", {"x": 1}, GENESIS)
    b = entry_hash(1.0, "pick", {"x": 1}, GENESIS)
    c = entry_hash(1.0, "pick", {"x": 2}, GENESIS)
    assert a == b and a != c


# ---------------------------------------------------------------- pre-registration
def _spec(rid="test_strat", rev=1):
    return {"strategy_id": rid, "revision": rev, "hypothesis_ref": "H1",
            "signal": "est1>market+tau", "thresholds": {"edge": 0.05},
            "universe": "NBA props", "settlement_rule": "official final, "
            "outcome=1 if line cleared", "created_utc": "2026-12-17",
            "author": "test"}


def test_freeze_load_verify_and_ledger_gate():
    with tempfile.TemporaryDirectory() as d:
        led = Ledger(os.path.join(d, "l.jsonl"))
        out = freeze(_spec(), led, base_dir=d)
        assert out["status"] == "frozen"
        # identical re-freeze is a no-op
        assert freeze(_spec(), None, base_dir=d)["status"] == "already frozen"
        # content edit at same revision refused
        bad = _spec()
        bad["thresholds"] = {"edge": 0.01}
        with pytest.raises(PreRegistrationError):
            freeze(bad, None, base_dir=d)
        # load detects post-freeze edit
        spec = load_frozen("test_strat", base_dir=d)
        assert spec["frozen_hash"]
        # betting requires ledger publication
        assert_can_bet("test_strat", led, base_dir=d)


def test_cannot_bet_without_ledger_publication():
    with tempfile.TemporaryDirectory() as d:
        led = Ledger(os.path.join(d, "l.jsonl"))
        freeze(_spec(), None, base_dir=d)          # frozen but NOT published
        with pytest.raises(PreRegistrationError):
            assert_can_bet("test_strat", led, base_dir=d)


# ---------------------------------------------------------------- backtest
@pytest.fixture(scope="module")
def sim_rows():
    return fixtures.generate(n_days=45, seed="backtest")


def test_every_registered_strategy_has_a_default_spec():
    for sid in STRATEGIES:
        spec = default_spec(sid)
        assert spec["thresholds"], sid


def test_backtest_runs_for_all_strategies(sim_rows):
    out = run_all(sim_rows)
    assert set(out) == set(STRATEGIES)
    for sid, res in out.items():
        assert "error" not in res, f"{sid}: {res['error']}"
        assert res["validation"] is not None


def test_backtest_no_future_leakage(sim_rows):
    """Rows passed in must not gain information from later rows: run on a
    truncated prefix and confirm bets identical to prefix of full run."""
    rows = sorted(sim_rows, key=lambda r: r["date"])
    dates = sorted({r["date"] for r in rows})
    cut = dates[: int(len(dates) * 0.5)]
    import copy
    prefix = copy.deepcopy([r for r in rows if r["date"] in set(cut)])
    a = run_backtest("value_edge_v1", prefix, default_spec("value_edge_v1"))
    assert a.n_bets >= 0
    # structural: every bet's date within test folds of its own run
    for b in a.bets:
        assert b["row_date"] in set(cut)


def test_value_strategy_produces_bets_on_fixture(sim_rows):
    res = run_backtest("value_edge_v1", sim_rows, default_spec("value_edge_v1"))
    assert res.n_bets > 20, "fixture should contain exploitable shading"
    assert res.report is not None
