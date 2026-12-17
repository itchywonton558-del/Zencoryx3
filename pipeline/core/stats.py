"""Statistics core — pure standard library, no numpy/scipy.

Every function here is unit-tested in ``tests/test_stats.py`` against closed-form values
or against published quantiles, because a mis-specified confidence interval is exactly how
a "profitable" strategy gets published that isn't profitable.
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence

# --------------------------------------------------------------------------------------
# basic distribution functions
# --------------------------------------------------------------------------------------

_SQRT2 = math.sqrt(2.0)


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / _SQRT2))


def norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


# Acklam's rational approximation, refined by one Halley step -> ~1e-12 relative error.
_A = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
      1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
_B = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
      6.680131188771972e+01, -1.328068155288572e+01)
_C = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
      -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
_D = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
      3.754408661907416e+00)
_P_LOW = 0.02425


def norm_ppf(p: float) -> float:
    """Inverse standard normal CDF (Acklam + one Halley refinement)."""
    if not 0.0 < p < 1.0:
        raise ValueError("p must be in (0, 1)")
    if p < _P_LOW:
        q = math.sqrt(-2.0 * math.log(p))
        x = (((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]) / \
            ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0)
    elif p <= 1.0 - _P_LOW:
        q = p - 0.5
        r = q * q
        x = (((((_A[0] * r + _A[1]) * r + _A[2]) * r + _A[3]) * r + _A[4]) * r + _A[5]) * q / \
            (((((_B[0] * r + _B[1]) * r + _B[2]) * r + _B[3]) * r + _B[4]) * r + 1.0)
    else:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        x = -(((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]) / \
            ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0)
    # Halley refinement
    e = norm_cdf(x) - p
    u = e * math.sqrt(2.0 * math.pi) * math.exp(x * x / 2.0)
    return x - u / (1.0 + x * u / 2.0)


# --------------------------------------------------------------------------------------
# proportions, intervals, tests
# --------------------------------------------------------------------------------------

def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion.

    Used instead of the normal approximation because strategy samples are small and
    hit rates sit near 0.5-0.8, where Wald intervals under-cover badly.
    """
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = (z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def wilson_lower(k: int, n: int, z: float = 1.96) -> float:
    return wilson_interval(k, n, z)[0]


def binom_pmf(k: int, n: int, p: float) -> float:
    if k < 0 or k > n:
        return 0.0
    return math.comb(n, k) * (p ** k) * ((1 - p) ** (n - k))


def binom_sf(k: int, n: int, p: float) -> float:
    """P(X >= k) for X ~ Binomial(n, p) — the one-sided "is this luck?" p-value."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    return min(1.0, sum(binom_pmf(i, n, p) for i in range(k, n + 1)))


def two_sided_binom_p(k: int, n: int, p: float = 0.5) -> float:
    """Exact two-sided binomial p-value (doubled smaller tail, capped at 1)."""
    lower = sum(binom_pmf(i, n, p) for i in range(0, k + 1))
    upper = sum(binom_pmf(i, n, p) for i in range(k, n + 1))
    return min(1.0, 2.0 * min(lower, upper))


def luck_z(wins: int, probabilities: Sequence[float]) -> dict[str, float]:
    """Was the result better than the model says, by more than noise?

    z = (W - Σp) / sqrt(Σ p(1-p)). Positive z = lucky/under-priced model, negative = unlucky.
    A strategy whose profit depends on a large positive z is a strategy that leaned on luck.
    """
    n = len(probabilities)
    if n == 0:
        return {"wins": 0.0, "expected": 0.0, "z": 0.0, "p_value": 1.0, "n": 0.0}
    expected = sum(probabilities)
    var = sum(p * (1.0 - p) for p in probabilities)
    if var <= 0:
        return {"wins": float(wins), "expected": expected, "z": 0.0, "p_value": 1.0, "n": float(n)}
    z = (wins - expected) / math.sqrt(var)
    p_value = 2.0 * (1.0 - norm_cdf(abs(z)))
    return {"wins": float(wins), "expected": expected, "z": z, "p_value": p_value, "n": float(n)}


def within_noise_band(z: float, band: float = 2.0) -> bool:
    """The publication filter: a team/player outside ±band is not allowed to carry a strategy."""
    return abs(z) <= band


def z_test_proportion(k: int, n: int, p0: float) -> float:
    if n == 0:
        return 0.0
    p = k / n
    se = math.sqrt(p0 * (1 - p0) / n)
    return 0.0 if se == 0 else (p - p0) / se


def required_n(edge: float, p0: float, z_alpha: float = 1.96, power_z: float = 0.84) -> int:
    """Sample size to detect ``edge`` above ``p0`` at 5% / 80% power (normal approx)."""
    if edge <= 0:
        return 10 ** 9
    return int(math.ceil(((z_alpha * math.sqrt(p0 * (1 - p0))
                           + power_z * math.sqrt((p0 + edge) * (1 - p0 - edge))) / edge) ** 2))


# --------------------------------------------------------------------------------------
# shrinkage
# --------------------------------------------------------------------------------------

def empirical_bayes_beta(rows: Iterable[tuple[float, float]]) -> tuple[float, float]:
    """Method-of-moments Beta prior for rate data.

    ``rows`` are (makes, attempts). Returns (alpha, beta) such that
    ``(makes + alpha) / (attempts + alpha + beta)`` shrinks small samples hard toward the
    league mean and barely touches big samples. This is what keeps a 12-game hot streak
    from being priced as skill.
    """
    rs = [(float(m), float(a)) for m, a in rows if a > 0]
    if not rs:
        return (1.0, 1.0)
    rates = [m / a for m, a in rs]
    mu = sum(rates) / len(rates)
    if len(rates) > 1:
        var = sum((r - mu) ** 2 for r in rates) / (len(rates) - 1)
    else:
        var = mu * (1 - mu) / 2.0
    mu = min(max(mu, 1e-6), 1 - 1e-6)
    var = max(var, 1e-9)
    common = mu * (1 - mu) / var - 1.0
    common = max(common, 1e-3)
    alpha = mu * common
    beta = (1 - mu) * common
    return (alpha, beta)


def shrink_rate(makes: float, attempts: float, alpha: float, beta: float,
                prior_mean: float | None = None) -> float:
    if prior_mean is not None:
        # weight = attempts / (attempts + k) with k implied by prior strength
        k = alpha + beta
        return (attempts * (makes / attempts if attempts else prior_mean) + k * prior_mean) / \
               (attempts + k)
    return (makes + alpha) / (attempts + alpha + beta)


# --------------------------------------------------------------------------------------
# correlation
# --------------------------------------------------------------------------------------

def phi_from_2x2(n11: float, n10: float, n01: float, n00: float) -> float:
    """Pearson correlation of two binary variables from their 2x2 counts."""
    n = n11 + n10 + n01 + n00
    if n == 0:
        return 0.0
    num = n11 * n00 - n10 * n01
    den = math.sqrt((n11 + n10) * (n01 + n00) * (n11 + n01) * (n10 + n00))
    return 0.0 if den == 0 else num / den


def pearson(xs: Sequence[float], ys: Sequence[float]) -> float:
    n = min(len(xs), len(ys))
    if n < 2:
        return 0.0
    mx = sum(xs[:n]) / n
    my = sum(ys[:n]) / n
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs[:n]))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys[:n]))
    if sx == 0 or sy == 0:
        return 0.0
    return sum((xs[i] - mx) * (ys[i] - my) for i in range(n)) / (sx * sy)


def shrinkage_rho(rho: float, n: int, rho_prior: float = 0.0, strength: float = 30.0) -> float:
    """Shrink an estimated ρ toward a prior using an effective-sample-size weight."""
    w = n / (n + strength)
    return w * rho + (1.0 - w) * rho_prior


def bivariate_normal_cdf(a: float, b: float, rho: float) -> float:
    """P(X<=a, Y<=b) for standard bivariate normal with correlation ``rho``.

    Computed as ∫ φ(x) Φ((b - ρx)/sqrt(1-ρ²)) dx with composite Simpson on [-9, a].
    Accurate to <1e-7 for |ρ| <= 0.99, which is far past the ρ magnitudes we price.
    """
    if rho == 0.0:
        return norm_cdf(a) * norm_cdf(b)
    rho = max(min(rho, 0.995), -0.995)
    lo = min(-9.0, a - 9.0)
    if a <= lo + 1e-12:
        return 0.0
    n = 4000
    h = (a - lo) / n
    s = norm_pdf(lo) * norm_cdf((b - rho * lo) / math.sqrt(1 - rho * rho))
    s += norm_pdf(a) * norm_cdf((b - rho * a) / math.sqrt(1 - rho * rho))
    for i in range(1, n):
        x = lo + i * h
        f = norm_pdf(x) * norm_cdf((b - rho * x) / math.sqrt(1 - rho * rho))
        s += f * (4 if i % 2 else 2)
    return max(0.0, min(1.0, s * h / 3.0))


# --------------------------------------------------------------------------------------
# pricing / evaluation
# --------------------------------------------------------------------------------------

def breakeven_prob(price: float, fee_per_contract: float = 0.0) -> float:
    """Probability needed to break even buying one contract at ``price`` (pays 1 on YES)."""
    if not 0.0 <= price <= 1.0:
        raise ValueError("price must be in [0,1]")
    return min(1.0, price + fee_per_contract)


def edge(p: float, price: float, fee_per_contract: float = 0.0) -> float:
    return p - breakeven_prob(price, fee_per_contract)


def expected_value(p: float, price: float, fee_per_contract: float = 0.0) -> float:
    """EV per contract in dollars, holding to resolution.

    A YES contract pays $1 or $0 and costs ``price`` plus fees, so
    EV = p - (price + fee) — identical to :func:`edge`, which is the point: at these prices
    "edge" and "expected value per contract" are the same number, and quoting two different
    ones is how a losing strategy gets a second life.
    """
    return p - (price + fee_per_contract)


def kelly_fraction(p: float, price: float, fee_per_contract: float = 0.0) -> float:
    """Fraction of bankroll to stake (Kelly) for a binary contract bought at ``price``."""
    cost = price + fee_per_contract
    if cost <= 0 or cost >= 1:
        return 0.0
    payoff = 1.0 - fee_per_contract
    b = (payoff - cost) / cost
    if b <= 0:
        return 0.0
    f = (p * b - (1 - p)) / b
    return max(0.0, min(1.0, f))


def brier(probs: Sequence[float], outcomes: Sequence[int]) -> float:
    n = min(len(probs), len(outcomes))
    if n == 0:
        return float("nan")
    return sum((probs[i] - outcomes[i]) ** 2 for i in range(n)) / n


def log_loss(probs: Sequence[float], outcomes: Sequence[int]) -> float:
    n = min(len(probs), len(outcomes))
    if n == 0:
        return float("nan")
    eps = 1e-12
    tot = 0.0
    for i in range(n):
        p = min(max(probs[i], eps), 1 - eps)
        tot += -(outcomes[i] * math.log(p) + (1 - outcomes[i]) * math.log(1 - p))
    return tot / n


def blend_weight_by_logloss(p_model: Sequence[float], p_market: Sequence[float],
                            y: Sequence[int]) -> dict[str, float]:
    """Market-anchored prior weight from measured out-of-sample log-loss.

    Returns the weight ``w`` on the model in ``w*model + (1-w)*market`` chosen on a grid,
    together with both standalone log-losses so the choice is auditable rather than
    hand-waved. If the model does not beat the market, w collapses to 0 by construction.
    """
    grid = [i / 100 for i in range(0, 101)]
    best_w, best_ll = 0.0, float("inf")
    for w in grid:
        blended = [w * m + (1 - w) * k for m, k in zip(p_model, p_market)]
        ll = log_loss(blended, y)
        if ll < best_ll:
            best_ll, best_w = ll, w
    return {
        "w_model": best_w,
        "logloss_blend": best_ll,
        "logloss_model": log_loss(p_model, y),
        "logloss_market": log_loss(p_market, y),
    }


def binned_calibration(probs: Sequence[float], outcomes: Sequence[int], bins: int = 10
                       ) -> list[dict[str, float]]:
    """Reliability table: predicted vs realised in equal-width probability bins."""
    out: list[dict[str, float]] = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(probs) if lo <= p < hi or (b == bins - 1 and p == 1.0)]
        if not idx:
            continue
        out.append({
            "bin_lo": lo, "bin_hi": hi, "n": float(len(idx)),
            "predicted": sum(probs[i] for i in idx) / len(idx),
            "realised": sum(outcomes[i] for i in idx) / len(idx),
        })
    return out
