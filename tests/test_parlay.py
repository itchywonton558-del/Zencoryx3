"""Parlay pricing: independence must be an assumption you can see, not a default."""

import pytest

from pipeline.core.parlay import (estimate_rho, naive_product, parlay_prob_2leg,
                                  parlay_prob_mc, price_parlay)


def test_naive_product():
    assert naive_product([0.5, 0.5]) == pytest.approx(0.25)
    assert naive_product([]) == 1.0


def test_two_leg_independence_matches_product():
    assert parlay_prob_2leg(0.6, 0.7, 0.0) == pytest.approx(0.42, abs=1e-6)


def test_positive_rho_raises_probability_for_above_even_legs():
    p = 0.6
    indep = parlay_prob_2leg(p, p, 0.0)
    corr = parlay_prob_2leg(p, p, 0.5)
    assert corr > indep


def test_negative_rho_lowers_probability():
    p = 0.6
    assert parlay_prob_2leg(p, p, -0.4) < parlay_prob_2leg(p, p, 0.0)


def test_mc_matches_exact_when_uncorrelated():
    mc = parlay_prob_mc([0.6, 0.6], 0.0, n=20000, seed=11)
    assert mc == pytest.approx(0.36, abs=0.01)


def test_mc_matches_exact_two_leg_with_rho():
    mc = parlay_prob_mc([0.6, 0.6], 0.5, n=20000, seed=12)
    assert mc == pytest.approx(parlay_prob_2leg(0.6, 0.6, 0.5), abs=0.012)


def test_estimate_rho_shrinks_toward_prior():
    rows = [(1, 1)] * 8 + [(0, 0)] * 2          # perfect agreement in 10 observations
    out = estimate_rho(rows, prior=0.0, strength=30.0)
    assert out["raw_rho"] == pytest.approx(1.0, abs=1e-9)
    assert out["rho"] < 0.30                     # 10 observations cannot buy rho ~ 1


def test_estimate_rho_grows_with_sample():
    small = estimate_rho([(1, 1)] * 8 + [(0, 0)] * 2)
    big = estimate_rho([(1, 1)] * 800 + [(0, 0)] * 200)
    assert big["rho"] > small["rho"]


def test_price_parlay_shows_naive_and_correlated():
    out = price_parlay([0.62, 0.62], corr=0.4, price=0.40)
    assert out["naive_prob"] == pytest.approx(0.3844, abs=1e-9)
    assert out["correlated_prob"] > out["naive_prob"]
    assert out["naive_vs_correlated"] > 0
    assert out["price"] == 0.40


def test_price_parlay_flags_naive_only_when_correlation_kills_it():
    # p=0.62 each, price 0.40: naive 0.3844 < 0.40 -> neither clears; with strong rho it clears
    both = price_parlay([0.62, 0.62], corr=0.9, price=0.36)
    assert both["flag"] in ("BOTH_CLEAR", "CORRELATED_ONLY")


def test_parlay_without_price_publishes_no_edge():
    out = price_parlay([0.62, 0.55], corr=0.2)
    assert "edge_naive" not in out and "ev_correlated" not in out
