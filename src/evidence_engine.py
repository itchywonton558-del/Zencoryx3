"""Fail-closed helpers for pre-registered sports-market experiments.

This module does not ingest sports data or make picks by itself. Inputs must be
archived, sourced observations produced by an independently reviewed adapter.
"""
from __future__ import annotations

import math
import random
import re
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_OFFICIAL_HOSTS = (
    "nba.com",
    "nfl.com",
    "ncaa.com",
    "stats.ncaa.org",
    "draftkings.com",
    "kalshi.com",
    "kalshi.co",
)


def parse_utc(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp and require a timezone."""
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def is_official_https_url(value: str) -> bool:
    """Check transport and official-domain suffix; this is not online verification."""
    try:
        parsed = urlparse(value)
    except (TypeError, ValueError):
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    return (
        parsed.scheme == "https"
        and bool(host)
        and any(host == domain or host.endswith("." + domain) for domain in _OFFICIAL_HOSTS)
    )


def no_vig_probabilities(decimal_odds: Sequence[float]) -> list[float]:
    """Proportionally remove the overround from a complete two-way/multi-way market."""
    if len(decimal_odds) < 2:
        raise ValueError("At least two outcome prices are required")
    if any(not math.isfinite(float(odd)) or float(odd) <= 1.0 for odd in decimal_odds):
        raise ValueError("Decimal odds must be finite and greater than 1")
    implied = [1.0 / float(odd) for odd in decimal_odds]
    total = sum(implied)
    if total <= 0:
        raise ValueError("Invalid implied probability total")
    return [probability / total for probability in implied]


def expected_value_per_unit(probability: float, decimal_odds: float, fee_per_unit: float = 0.0) -> float:
    """Expected net return per unit staked at decimal odds, after a flat fee."""
    if not 0.0 <= probability <= 1.0:
        raise ValueError("Probability must be in [0, 1]")
    if not math.isfinite(decimal_odds) or decimal_odds <= 1.0:
        raise ValueError("Decimal odds must be finite and greater than 1")
    if not math.isfinite(fee_per_unit) or fee_per_unit < 0.0:
        raise ValueError("Fee must be finite and non-negative")
    return probability * decimal_odds - 1.0 - fee_per_unit


def logloss_weighted_blend(model_probability: float, market_probability: float,
                           model_oos_logloss: float, market_oos_logloss: float) -> dict[str, float]:
    """Blend probabilities with inverse-loss weights; losses must be prior-only OOS."""
    values = (model_probability, market_probability)
    if any(not math.isfinite(value) or not 0.0 <= value <= 1.0 for value in values):
        raise ValueError("Probabilities must be finite and in [0, 1]")
    if any(not math.isfinite(value) or value <= 0.0 for value in (model_oos_logloss, market_oos_logloss)):
        raise ValueError("Out-of-sample log losses must be positive and finite")
    model_weight = market_oos_logloss / (model_oos_logloss + market_oos_logloss)
    market_weight = model_oos_logloss / (model_oos_logloss + market_oos_logloss)
    blended = model_weight * model_probability + market_weight * market_probability
    return {
        "model_weight": model_weight,
        "market_weight": market_weight,
        "blended_probability": blended,
        "model_market_disagreement": model_probability - market_probability,
        "absolute_disagreement": abs(model_probability - market_probability),
    }


def _validate_correlation_matrix(matrix: Sequence[Sequence[float]], tolerance: float = 1e-10) -> list[list[float]]:
    """Validate and copy a symmetric positive-semidefinite correlation matrix."""
    n = len(matrix)
    if n == 0 or any(len(row) != n for row in matrix):
        raise ValueError("Correlation matrix must be non-empty and square")
    copied = [[float(value) for value in row] for row in matrix]
    for i in range(n):
        if not math.isfinite(copied[i][i]) or abs(copied[i][i] - 1.0) > 1e-8:
            raise ValueError("Correlation matrix diagonal must equal 1")
        for j in range(n):
            value = copied[i][j]
            if not math.isfinite(value) or value < -1.0 or value > 1.0:
                raise ValueError("Correlations must be finite and in [-1, 1]")
            if abs(value - copied[j][i]) > 1e-8:
                raise ValueError("Correlation matrix must be symmetric")

    # Semidefinite Cholesky (zero pivots are allowed only when the remaining
    # entries are consistent). This rejects impossible pairwise-rho collections.
    lower = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            residual = copied[i][j] - sum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                if residual < -tolerance:
                    raise ValueError("Correlation matrix is not positive semidefinite")
                lower[i][j] = math.sqrt(max(0.0, residual))
            elif lower[j][j] > tolerance:
                lower[i][j] = residual / lower[j][j]
            elif abs(residual) > 1e-8:
                raise ValueError("Correlation matrix is not positive semidefinite")
    return copied


def _cholesky_psd(matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    """Return a lower triangular factor after validation."""
    copied = _validate_correlation_matrix(matrix)
    n = len(copied)
    lower = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            residual = copied[i][j] - sum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                lower[i][j] = math.sqrt(max(0.0, residual))
            elif lower[j][j] > 1e-10:
                lower[i][j] = residual / lower[j][j]
            else:
                lower[i][j] = 0.0
    return lower


def pearson_correlation(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right) or len(left) < 2:
        raise ValueError("Residual series must have equal length of at least two")
    left_mean = sum(left) / len(left)
    right_mean = sum(right) / len(right)
    left_centered = [value - left_mean for value in left]
    right_centered = [value - right_mean for value in right]
    left_ss = sum(value * value for value in left_centered)
    right_ss = sum(value * value for value in right_centered)
    if left_ss <= 0 or right_ss <= 0:
        raise ValueError("Correlation is undefined for a constant residual series")
    return sum(a * b for a, b in zip(left_centered, right_centered)) / math.sqrt(left_ss * right_ss)


def correlation_matrix_from_residuals(columns: Sequence[Sequence[float]], shrinkage: float = 20.0) -> list[list[float]]:
    """Estimate a prior-only residual correlation matrix shrunk toward identity.

    The function cannot determine whether inputs are truly out-of-sample; the
    caller must preserve their timestamps and enforce that provenance separately.
    """
    n_columns = len(columns)
    if n_columns == 0:
        raise ValueError("At least one residual series is required")
    n_observations = len(columns[0])
    if n_observations < 2 or any(len(column) != n_observations for column in columns):
        raise ValueError("Residual columns must have equal length of at least two")
    if not math.isfinite(shrinkage) or shrinkage < 0:
        raise ValueError("Shrinkage must be finite and non-negative")
    shrink_factor = n_observations / (n_observations + shrinkage)
    matrix = []
    for i, left in enumerate(columns):
        row = []
        for j, right in enumerate(columns):
            if i == j:
                row.append(1.0)
            else:
                row.append(pearson_correlation(left, right) * shrink_factor)
        matrix.append(row)
    return _validate_correlation_matrix(matrix)


def _normal_ppf(probability: float) -> float:
    """Acklam's inverse standard-normal CDF approximation."""
    if not 0.0 < probability < 1.0:
        raise ValueError("Normal inverse CDF requires 0 < p < 1")
    a = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00)
    low = 0.02425
    high = 1.0 - low
    if probability < low:
        q = math.sqrt(-2.0 * math.log(probability))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    if probability > high:
        q = math.sqrt(-2.0 * math.log(1.0 - probability))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    q = probability - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
        (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)


def estimate_joint_probability(marginal_probabilities: Sequence[float],
                                correlation_matrix: Sequence[Sequence[float]],
                                draws: int = 100_000,
                                seed: int = 731_991) -> dict[str, float | int]:
    """Price the all-win event with a deterministic Gaussian-copula simulation."""
    probabilities = [float(value) for value in marginal_probabilities]
    if not probabilities or len(probabilities) > 8:
        raise ValueError("Parlays must contain between one and eight legs")
    if any(not math.isfinite(value) or value <= 0.0 or value >= 1.0 for value in probabilities):
        raise ValueError("Each calibrated marginal probability must be strictly between 0 and 1")
    if len(correlation_matrix) != len(probabilities):
        raise ValueError("Correlation matrix dimension must match the legs")
    if draws < 10_000:
        raise ValueError("At least 10,000 draws are required for this estimator")
    factor = _cholesky_psd(correlation_matrix)
    thresholds = [_normal_ppf(1.0 - probability) for probability in probabilities]
    rng = random.Random(seed)
    successes = 0
    n = len(probabilities)
    for _ in range(draws):
        independent = [rng.gauss(0.0, 1.0) for _ in range(n)]
        correlated = [sum(factor[i][j] * independent[j] for j in range(i + 1)) for i in range(n)]
        if all(correlated[i] > thresholds[i] for i in range(n)):
            successes += 1
    joint = successes / draws
    standard_error = math.sqrt(joint * (1.0 - joint) / draws)
    return {
        "joint_probability": joint,
        "naive_product_probability": math.prod(probabilities),
        "monte_carlo_standard_error": standard_error,
        "draws": draws,
        "seed": seed,
    }


def price_parlay(marginal_probabilities: Sequence[float],
                 correlation_matrix: Sequence[Sequence[float]],
                 quoted_decimal_odds: float | None = None,
                 fee_per_unit: float = 0.0,
                 draws: int = 100_000,
                 seed: int = 731_991) -> dict[str, Any]:
    """Return rho-adjusted fair price beside the naive product price."""
    estimate = estimate_joint_probability(marginal_probabilities, correlation_matrix, draws, seed)
    probability = float(estimate["joint_probability"])
    naive = float(estimate["naive_product_probability"])
    result: dict[str, Any] = {
        **estimate,
        "rho_adjusted_fair_decimal_odds": (1.0 / probability) if probability > 0.0 else None,
        "naive_product_fair_decimal_odds": (1.0 / naive) if naive > 0.0 else None,
        "quoted_decimal_odds": quoted_decimal_odds,
        "net_expected_value_per_unit": None,
    }
    if quoted_decimal_odds is not None:
        result["net_expected_value_per_unit"] = expected_value_per_unit(
            probability, float(quoted_decimal_odds), fee_per_unit
        )
    return result


def _sign(value: Any) -> int | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number == 0:
        return None
    return 1 if number > 0 else -1


def _valid_source_record(record: Mapping[str, Any], start: datetime) -> bool:
    url = record.get("url")
    retrieved = parse_utc(record.get("retrieved_at_utc"))
    digest = record.get("sha256")
    return (
        record.get("verified_official") is True
        and isinstance(url, str)
        and is_official_https_url(url)
        and retrieved is not None
        and retrieved < start
        and isinstance(digest, str)
        and bool(_SHA256_RE.fullmatch(digest.lower()))
    )


def assess_publishability(registration: Mapping[str, Any], evidence: Mapping[str, Any],
                          now_utc: datetime | None = None) -> dict[str, Any]:
    """Evaluate a strict, fail-closed set of publication gates.

    `evidence` is expected to be built from archived source records and a
    chronological validation report. Missing information always fails closed.
    """
    start = parse_utc(evidence.get("scheduled_start_utc"))
    registered_at = parse_utc(registration.get("registered_at_utc"))
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    first_bet = parse_utc(registration.get("first_bet_at_utc"))
    signal = registration.get("signal") or {}
    validations = registration.get("validation_gates") or {}

    gates: dict[str, bool] = {}
    gates["schedule_known"] = start is not None and start > now
    gates["registration_frozen_before_tip"] = (
        registration.get("registration_status") == "locked_pre_bet"
        and registration.get("eligible_for_trading") is False
        and first_bet is None
        and registered_at is not None
        and start is not None
        and registered_at < start
    )

    source_records = evidence.get("source_records")
    gates["source_provenance"] = (
        isinstance(source_records, list)
        and len(source_records) > 0
        and start is not None
        and all(isinstance(record, Mapping) and _valid_source_record(record, start) for record in source_records)
    )

    freshness = evidence.get("freshness")
    required_freshness = ("schedule", "team_stats", "injury_report", "market_price")
    freshness_ok = isinstance(freshness, Mapping)
    if freshness_ok:
        for name in required_freshness:
            item = freshness.get(name)
            retrieved = parse_utc(item.get("retrieved_at_utc")) if isinstance(item, Mapping) else None
            max_age = item.get("max_age_seconds") if isinstance(item, Mapping) else None
            if (retrieved is None or start is None or retrieved >= start or
                    not isinstance(max_age, (int, float)) or max_age <= 0 or
                    (now - retrieved).total_seconds() > max_age):
                freshness_ok = False
                break
    gates["freshness"] = bool(freshness_ok)

    price_time = parse_utc(evidence.get("price_timestamp_utc"))
    gates["price_before_tip"] = price_time is not None and start is not None and price_time < start

    direction_1 = evidence.get("estimator_1_direction")
    direction_2 = evidence.get("estimator_2_direction")
    gates["independent_estimators_agree"] = bool(
        direction_1 and direction_2 and direction_1 == direction_2
        and evidence.get("estimators_independently_versioned") is True
    )
    disagreement = evidence.get("estimator_disagreement")
    max_disagreement = signal.get("maximum_estimator_line_disagreement_points")
    if max_disagreement is None:
        max_disagreement = signal.get("maximum_estimator_probability_disagreement")
    gates["disagreement_within_preregistered_limit"] = (
        isinstance(disagreement, (int, float))
        and isinstance(max_disagreement, (int, float))
        and math.isfinite(float(disagreement))
        and math.isfinite(float(max_disagreement))
        and abs(float(disagreement)) <= float(max_disagreement)
    )

    luck = evidence.get("team_luck_z_scores")
    luck_limit = signal.get("team_luck_noise_band_z", 2.0)
    gates["team_luck_within_noise_band"] = (
        isinstance(luck, Mapping)
        and len(luck) > 0
        and isinstance(luck_limit, (int, float))
        and all(
            isinstance(value, (int, float))
            and math.isfinite(float(value))
            and abs(float(value)) <= float(luck_limit)
            for value in luck.values()
        )
    )

    minimum_n = validations.get("minimum_time_ordered_oos_settled_bets")
    minimum_seasons = validations.get("minimum_distinct_seasons")
    oos_n = evidence.get("time_ordered_oos_settled_bets")
    seasons = evidence.get("distinct_seasons")
    roi_interval = evidence.get("net_roi_bootstrap_95pct")
    gates["out_of_sample_volume"] = (
        isinstance(oos_n, int) and isinstance(minimum_n, int) and oos_n >= minimum_n
        and isinstance(seasons, int) and isinstance(minimum_seasons, int) and seasons >= minimum_seasons
    )
    gates["positive_net_roi_confidence_bound"] = (
        isinstance(roi_interval, (list, tuple)) and len(roi_interval) == 2
        and all(isinstance(value, (int, float)) and math.isfinite(float(value)) for value in roi_interval)
        and float(roi_interval[0]) > float(validations.get("minimum_bootstrap_roi_95pct_lower_bound_after_vig_and_fees", 0.0))
    )
    model_loss = evidence.get("model_oos_logloss")
    market_loss = evidence.get("market_oos_logloss")
    gates["beats_market_logloss"] = (
        validations.get("must_beat_closing_market_log_loss") is True
        and isinstance(model_loss, (int, float)) and isinstance(market_loss, (int, float))
        and math.isfinite(float(model_loss)) and math.isfinite(float(market_loss))
        and float(model_loss) < float(market_loss)
    )

    edge = evidence.get("edge_probability")
    edge_min = signal.get("minimum_absolute_edge_probability")
    quoted_odds = evidence.get("quoted_decimal_odds")
    fee = evidence.get("fee_per_unit", 0.0)
    ev = None
    try:
        probability = evidence.get("selected_probability")
        if isinstance(probability, (int, float)) and isinstance(quoted_odds, (int, float)):
            ev = expected_value_per_unit(float(probability), float(quoted_odds), float(fee))
    except (TypeError, ValueError):
        ev = None
    gates["positive_price_edge"] = (
        isinstance(edge, (int, float)) and isinstance(edge_min, (int, float))
        and float(edge) >= float(edge_min)
        and ev is not None and ev > 0.0
        and evidence.get("exact_market_rules_archived") is True
    )

    gates["leakage_and_multiple_testing"] = (
        evidence.get("leakage_audit_passed") is True
        and evidence.get("multiple_testing_adjusted") is True
    )
    gates["rotation_coverage"] = evidence.get("rotation_shares_verified") is True

    leg_count = evidence.get("leg_count")
    if not isinstance(leg_count, int) or leg_count < 1:
        gates["measured_correlation"] = False
    elif leg_count > 1:
        try:
            _validate_correlation_matrix(evidence.get("correlation_matrix", []))
            enough_pairs = evidence.get("minimum_correlation_pair_observations_met") is True
            gates["measured_correlation"] = enough_pairs
        except (TypeError, ValueError):
            gates["measured_correlation"] = False
    else:
        gates["measured_correlation"] = True

    blocked = [name for name, passed in gates.items() if not passed]
    return {
        "publishable": not blocked,
        "gates": gates,
        "blocked_by": blocked,
        "computed_net_ev_per_unit": ev,
        "evaluated_at_utc": now.isoformat().replace("+00:00", "Z"),
    }


def fractional_kelly_stake(bankroll: float, probability: float, decimal_odds: float,
                           fraction: float = 0.25, cap_fraction: float = 0.01) -> float:
    """Return a conservative Kelly stake, or zero for non-positive edge."""
    if not math.isfinite(bankroll) or bankroll <= 0:
        raise ValueError("Bankroll must be positive and finite")
    if not 0.0 <= probability <= 1.0 or decimal_odds <= 1.0:
        raise ValueError("Invalid probability or decimal odds")
    if not 0.0 <= fraction <= 1.0 or not 0.0 <= cap_fraction <= 1.0:
        raise ValueError("Fraction and cap must be in [0, 1]")
    net_odds = decimal_odds - 1.0
    full_kelly = (probability * decimal_odds - 1.0) / net_odds
    if full_kelly <= 0.0:
        return 0.0
    return bankroll * min(full_kelly * fraction, cap_fraction)
