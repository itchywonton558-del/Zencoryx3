"""Statistics must be right before anything built on them can be believed."""

import math

import pytest

from pipeline.core import stats as S


def test_norm_cdf_known_values():
    assert S.norm_cdf(0.0) == pytest.approx(0.5, abs=1e-12)
    assert S.norm_cdf(1.959963984540054) == pytest.approx(0.975, abs=1e-9)
    assert S.norm_cdf(-1.0) == pytest.approx(0.15865525393145707, abs=1e-12)


def test_norm_ppf_inverts_cdf():
    for p in (0.001, 0.025, 0.1, 0.5, 0.75, 0.975, 0.999):
        assert S.norm_cdf(S.norm_ppf(p)) == pytest.approx(p, abs=1e-9)


def test_norm_ppf_known_quantiles():
    assert S.norm_ppf(0.975) == pytest.approx(1.959963984540054, abs=1e-6)  # 95% two-sided
    assert S.norm_ppf(0.5) == pytest.approx(0.0, abs=1e-12)
    assert S.norm_ppf(0.84) == pytest.approx(0.994457883209753, abs=1e-5)


def test_wilson_interval_brackets_nine_of_ten():
    lo, hi = S.wilson_interval(9, 10)
    assert lo == pytest.approx(0.5958, abs=0.002)
    assert hi > 0.95
    # the point of the exercise: a 9/10 run does not certify a 60% rate
    assert lo < 0.61


def test_wilson_interval_degenerate_cases():
    assert S.wilson_interval(0, 0) == (0.0, 1.0)
    lo, hi = S.wilson_interval(0, 10)
    assert lo == 0.0 and 0.0 < hi < 0.35


def test_binomial_pmf_sums_to_one():
    assert sum(S.binom_pmf(k, 17, 0.3) for k in range(18)) == pytest.approx(1.0, abs=1e-12)


def test_binomial_survival_matches_hand_calculation():
    # P(X >= 9) for n=10, p=0.5 is 11/1024
    assert S.binom_sf(9, 10, 0.5) == pytest.approx(11 / 1024, abs=1e-12)
    # P(X >= 9) for n=10, p=0.6 = C(10,9)*.6^9*.4 + .6^10
    hand = math.comb(10, 9) * 0.6 ** 9 * 0.4 + 0.6 ** 10
    assert S.binom_sf(9, 10, 0.6) == pytest.approx(hand, abs=1e-12)


def test_two_sided_binom_p_is_bounded():
    assert 0.0 <= S.two_sided_binom_p(10, 10, 0.5) <= 1.0
    assert S.two_sided_binom_p(5, 10, 0.5) == pytest.approx(1.0, abs=1e-9)


def test_luck_z_zero_when_exactly_as_expected():
    probs = [0.5] * 100
    out = S.luck_z(50, probs)
    assert out["z"] == pytest.approx(0.0, abs=1e-12)
    assert out["expected"] == pytest.approx(50.0)


def test_luck_z_detects_hot_streak():
    out = S.luck_z(70, [0.5] * 100)   # 20 wins above expectation
    assert out["z"] == pytest.approx(4.0, abs=1e-9)
    assert out["p_value"] < 1e-3


def test_within_noise_band():
    assert S.within_noise_band(1.9) and not S.within_noise_band(2.1)


def test_bivariate_normal_cdf_closed_form():
    # Sheppard's formula for a=b=0: 1/4 + arcsin(rho)/(2*pi)
    for rho in (-0.5, 0.0, 0.3, 0.5, 0.8):
        expected = 0.25 + math.asin(rho) / (2 * math.pi)
        assert S.bivariate_normal_cdf(0.0, 0.0, rho) == pytest.approx(expected, abs=1e-6)


def test_bivariate_normal_cdf_independence_matches_product():
    assert S.bivariate_normal_cdf(0.7, -0.4, 0.0) == pytest.approx(
        S.norm_cdf(0.7) * S.norm_cdf(-0.4), abs=1e-12)


def test_bivariate_normal_cdf_high_correlation_approaches_min_marginal():
    got = S.bivariate_normal_cdf(0.5, 1.5, 0.99)
    assert got == pytest.approx(S.norm_cdf(0.5), abs=0.01)


def test_empirical_bayes_shrinks_small_samples():
    rows = [(60, 100)] * 30 + [(9, 10)]
    a, b = S.empirical_bayes_beta(rows)
    shrunk = S.shrink_rate(9, 10, a, b)
    assert abs(shrunk - 0.6) < 0.2           # pulled toward the league rate
    assert shrunk < 0.9                       # and not the raw 90%


def test_phi_from_2x2_perfect_agreement():
    assert S.phi_from_2x2(10, 0, 0, 10) == pytest.approx(1.0)
    assert S.phi_from_2x2(10, 0, 0, 10) == pytest.approx(1.0)
    assert S.phi_from_2x2(5, 5, 5, 5) == pytest.approx(0.0)


def test_breakeven_and_ev():
    assert S.breakeven_prob(0.55, 0.01) == pytest.approx(0.56)
    assert S.expected_value(0.60, 0.55) == pytest.approx(0.05)
    assert S.expected_value(0.50, 0.55) == pytest.approx(-0.05)


def test_kelly_fraction_known_value():
    # p=0.6 at price 0.5 → b=1, f = (0.6*1 - 0.4)/1 = 0.2
    assert S.kelly_fraction(0.6, 0.5) == pytest.approx(0.2, abs=1e-9)
    assert S.kelly_fraction(0.4, 0.5) == 0.0


def test_log_loss_and_brier():
    assert S.brier([1.0, 0.0], [1, 0]) == pytest.approx(0.0)
    assert S.brier([0.0, 1.0], [1, 0]) == pytest.approx(1.0)
    assert S.log_loss([0.5, 0.5], [1, 0]) == pytest.approx(math.log(2))


def test_blend_weight_collapses_to_market_when_model_is_worse():
    y = [1, 1, 0, 0, 1, 0]
    market = [0.9, 0.8, 0.2, 0.1, 0.85, 0.15]      # good
    model = [0.1, 0.2, 0.8, 0.9, 0.15, 0.85]       # exactly backwards
    out = S.blend_weight_by_logloss(model, market, y)
    assert out["w_model"] == pytest.approx(0.0, abs=0.02)
    assert out["logloss_market"] < out["logloss_model"]


def test_required_n_is_finite_and_positive():
    n = S.required_n(0.03, 0.55)
    assert isinstance(n, int) and 1000 < n < 100000


def test_binned_calibration_rows_sum_to_sample():
    probs = [0.1, 0.2, 0.3, 0.9, 0.95]
    outcomes = [0, 0, 1, 1, 1]
    rows = S.binned_calibration(probs, outcomes, bins=5)
    assert sum(r["n"] for r in rows) == len(probs)
