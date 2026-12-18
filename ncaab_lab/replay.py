"""Chronological, no-same-date-lookahead NCAAB spread research replay."""
from __future__ import annotations

import json
import math
import random
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable

from .models import (
    ModelUnavailable,
    fit_margin_ratings,
    fit_offense_defense,
    measured_home_advantage,
    project_total_from_possessions,
)
from .prereg import verify as verify_prereg
from .provenance import Game, LoadedResults, inspect_upcoming_rows, load_verified_results

ROOT = Path(__file__).resolve().parents[1]
RESULTS_PATH = ROOT / "data/results/ncaa_results_web.json"
GAME_LOG_ROOT = ROOT / "data/game_logs"
PREREG_PATH = Path(__file__).resolve().parent / "specs/ncaab_game_lines_v1.json"
OUTPUT_PATH = Path(__file__).resolve().parent / "report.json"
REPORT_PATH = ROOT / "reports/ncaab-line-research-2026-12-18-e8a8c909.md"

MODEL_KEYS = ("margin_rating", "offense_defense")
MODEL_LABELS = {
    "margin_rating": "Opponent-adjusted margin rating",
    "offense_defense": "Regularized offense/prevention",
}
LEAGUE_SOURCES = {
    "ncaab_m": {
        "label": "NCAA Division I men's basketball",
        "scoreboard": "https://www.ncaa.com/scoreboard/basketball-men/d1",
        "stats": "https://www.ncaa.com/stats/basketball-men/d1/current",
    },
    "ncaab_w": {
        "label": "NCAA Division I women's basketball",
        "scoreboard": "https://www.ncaa.com/scoreboard/basketball-women/d1",
        "stats": "https://www.ncaa.com/stats/basketball-women/d1/current",
    },
}
DRAFTKINGS_SOURCE = "https://sportsbook.draftkings.com/"


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _week_key(value: date) -> str:
    iso = value.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 2:
        return None
    mx, my = mean(xs), mean(ys)
    dx = [x - mx for x in xs]
    dy = [y - my for y in ys]
    ssx = sum(x * x for x in dx)
    ssy = sum(y * y for y in dy)
    if ssx <= 0 or ssy <= 0:
        return None
    return sum(x * y for x, y in zip(dx, dy)) / math.sqrt(ssx * ssy)


def _percentile(sorted_values: list[float], q: float) -> float | None:
    if not sorted_values:
        return None
    q = min(1.0, max(0.0, q))
    pos = q * (len(sorted_values) - 1)
    lower = int(math.floor(pos))
    upper = int(math.ceil(pos))
    if lower == upper:
        return sorted_values[lower]
    frac = pos - lower
    return sorted_values[lower] * (1 - frac) + sorted_values[upper] * frac


def _cluster_bootstrap(
    predictions: list[dict[str, Any]], model_key: str, *, seed: int, replicates: int = 4000,
    familywise_alpha: float = 0.05, comparisons: int = 4,
) -> dict[str, Any]:
    """Paired bootstrap of MAE improvement, resampling calendar-week blocks."""
    by_week: dict[str, list[float]] = defaultdict(list)
    for row in predictions:
        error = abs(float(row["actual_margin"]) - float(row[model_key]))
        baseline_error = abs(float(row["actual_margin"]) - float(row["baseline_margin"]))
        by_week[row["week"]].append(baseline_error - error)
    week_means = {week: mean(values) for week, values in sorted(by_week.items()) if values}
    blocks = list(week_means.values())
    if not blocks:
        return {"week_blocks": 0, "replicates": replicates, "ci95": [None, None],
                "familywise_lower_bound": None, "familywise_alpha_per_cell": familywise_alpha / comparisons}
    rng = random.Random(seed)
    n = len(blocks)
    boot_means = sorted(mean(blocks[rng.randrange(n)] for _ in range(n)) for _ in range(replicates))
    alpha = familywise_alpha / comparisons
    return {
        "week_blocks": n,
        "replicates": replicates,
        "ci95": [round(_percentile(boot_means, 0.025), 5), round(_percentile(boot_means, 0.975), 5)],
        "familywise_lower_bound": round(_percentile(boot_means, alpha), 5),
        "familywise_alpha_per_cell": alpha,
        "block_means": {week: round(value, 5) for week, value in week_means.items()},
        "resampling_unit": "ISO calendar week (paired game-level absolute-error improvement aggregated within week)",
    }


def _normal_two_sided_p(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def _team_luck(predictions: list[dict[str, Any]], model_key: str) -> dict[str, Any]:
    """Per-team OOS residual z diagnostics with a familywise Bonferroni correction."""
    values: dict[str, list[float]] = defaultdict(list)
    source_dates: dict[str, set[str]] = defaultdict(set)
    for row in predictions:
        game: Game = row["_game"]
        if model_key == "margin_rating":
            residual = row["actual_margin"] - row["margin_rating"]
            values[game.home_team].append(float(residual))
            values[game.away_team].append(float(-residual))
        else:
            values[game.home_team].append(float(game.home_score - row["home_points_b"]))
            values[game.away_team].append(float(game.away_score - row["away_points_b"]))
        source_dates[game.home_team].add(game.schedule_source)
        source_dates[game.away_team].add(game.schedule_source)

    measurable = sum(len(team_values) >= 5 for team_values in values.values())
    tests = max(measurable, 1)
    teams: list[dict[str, Any]] = []
    for team, residuals in sorted(values.items()):
        n = len(residuals)
        avg = mean(residuals)
        if n < 5:
            sd = None
            z = None
            p = None
            adjusted_p = None
            status = "UNMEASURED"
        else:
            sd = math.sqrt(sum((value - avg) ** 2 for value in residuals) / (n - 1))
            if sd == 0:
                z = 0.0 if avg == 0 else math.copysign(float("inf"), avg)
                p = 1.0 if avg == 0 else 0.0
            else:
                z = avg / (sd / math.sqrt(n))
                p = _normal_two_sided_p(z)
            adjusted_p = min(1.0, p * tests)
            status = "OUTSIDE_NOISE_BAND" if adjusted_p < 0.05 else "IN_NOISE_BAND"
        if z is None:
            z_value: float | str | None = None
        elif math.isfinite(z):
            z_value = round(z, 5)
        else:
            z_value = "+Infinity" if z > 0 else "-Infinity"
        teams.append({
            "team": team,
            "games": n,
            "mean_oos_residual_points": round(avg, 5),
            "residual_sd_points": None if sd is None else round(sd, 5),
            "luck_z": z_value,
            "raw_two_sided_p": None if p is None else round(p, 8),
            "bonferroni_adjusted_p": None if adjusted_p is None else round(adjusted_p, 8),
            "noise_band_status": status,
            "source_urls": sorted(source_dates[team]),
        })
    outliers = sum(row["noise_band_status"] == "OUTSIDE_NOISE_BAND" for row in teams)
    measured_share = measurable / max(len(teams), 1)
    if outliers:
        gate = "fail"
    elif measured_share < 0.80:
        gate = "not_evaluable"
    else:
        gate = "pass"
    return {
        "method": "team-level signed OOS residual mean / standard error; normal-reference p; Bonferroni over measurable teams",
        "team_count": len(teams),
        "measurable_team_count": measurable,
        "measurable_share": round(measured_share, 5),
        "outlier_team_count": outliers,
        "gate": gate,
        "teams": teams,
    }


def _team_concentration(predictions: list[dict[str, Any]], model_key: str) -> dict[str, Any]:
    """Report whether MAE improvements are concentrated in a small number of teams."""
    totals: dict[str, float] = defaultdict(float)
    for row in predictions:
        game: Game = row["_game"]
        model_error = abs(row["actual_margin"] - row[model_key])
        baseline_error = abs(row["actual_margin"] - row["baseline_margin"])
        contribution = (baseline_error - model_error) / 2.0
        totals[game.home_team] += contribution
        totals[game.away_team] += contribution
    positive = {team: value for team, value in totals.items() if value > 0}
    gross_positive = sum(positive.values())
    if gross_positive <= 0:
        return {"max_positive_team_share": None, "team": None, "gate": "not_evaluable"}
    team, value = max(positive.items(), key=lambda pair: pair[1])
    share = value / gross_positive
    return {
        "max_positive_team_share": round(share, 5),
        "team": team,
        "team_positive_contribution": round(value, 5),
        "gross_positive_contribution": round(gross_positive, 5),
        "gate": "pass" if share <= 0.25 else "fail",
        "limit": 0.25,
    }


def _chronological_halves(predictions: list[dict[str, Any]], model_key: str) -> dict[str, Any]:
    weeks: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in predictions:
        weeks[row["week"]].append(row)
    ordered = sorted(weeks)
    if len(ordered) < 2:
        return {"first_half_improvement": None, "second_half_improvement": None, "gate": "not_evaluable"}
    midpoint = len(ordered) // 2
    groups = (ordered[:midpoint], ordered[midpoint:])
    means = []
    for group in groups:
        diffs = []
        for week in group:
            for row in weeks[week]:
                model_error = abs(row["actual_margin"] - row[model_key])
                baseline_error = abs(row["actual_margin"] - row["baseline_margin"])
                diffs.append(baseline_error - model_error)
        means.append(mean(diffs) if diffs else None)
    if None in means:
        gate = "not_evaluable"
    else:
        gate = "pass" if all(value >= 0 for value in means) else "fail"
    return {
        "first_half_improvement": None if means[0] is None else round(means[0], 5),
        "second_half_improvement": None if means[1] is None else round(means[1], 5),
        "first_half_weeks": groups[0],
        "second_half_weeks": groups[1],
        "gate": gate,
    }


def _metrics(predictions: list[dict[str, Any]], model_key: str, *, seed: int) -> dict[str, Any]:
    if not predictions:
        return {"oos_games": 0, "mae_points": None, "baseline_mae_points": None,
                "mae_improvement_points": None, "skill_gates": {"overall": "not_evaluable"}}
    actual = [float(row["actual_margin"]) for row in predictions]
    forecast = [float(row[model_key]) for row in predictions]
    baseline = [float(row["baseline_margin"]) for row in predictions]
    errors = [y - p for y, p in zip(actual, forecast)]
    mae = mean(abs(value) for value in errors)
    rmse = math.sqrt(mean(value * value for value in errors))
    baseline_mae = mean(abs(y - p) for y, p in zip(actual, baseline))
    improvement = baseline_mae - mae
    boot = _cluster_bootstrap(predictions, model_key, seed=seed)
    luck = _team_luck(predictions, model_key)
    concentration = _team_concentration(predictions, model_key)
    halves = _chronological_halves(predictions, model_key)
    sample_gate = "pass" if len(predictions) >= 500 else "not_evaluable"
    block_gate = "pass" if boot["week_blocks"] >= 20 else "not_evaluable"
    lower = boot["familywise_lower_bound"]
    ci_gate = "pass" if lower is not None and lower > 0 else ("fail" if lower is not None else "not_evaluable")
    if sample_gate == "pass" and block_gate == "pass" and ci_gate == "pass" and halves["gate"] == "pass" and luck["gate"] == "pass" and concentration["gate"] == "pass":
        overall = "pass"
    elif "fail" in (ci_gate, halves["gate"], luck["gate"], concentration["gate"]):
        overall = "fail"
    else:
        overall = "not_evaluable"
    return {
        "oos_games": len(predictions),
        "oos_game_dates": len({row["date"] for row in predictions}),
        "week_blocks": boot["week_blocks"],
        "mean_signed_error_points": round(mean(errors), 5),
        "mae_points": round(mae, 5),
        "rmse_points": round(rmse, 5),
        "baseline_mae_points": round(baseline_mae, 5),
        "mae_improvement_points": round(improvement, 5),
        "mean_absolute_estimator_disagreement_points": round(mean(row["disagreement_points"] for row in predictions), 5),
        "median_absolute_estimator_disagreement_points": round(median(row["disagreement_points"] for row in predictions), 5),
        "p90_absolute_estimator_disagreement_points": round(_percentile(sorted(row["disagreement_points"] for row in predictions), 0.90), 5),
        "bootstrap_week_block": boot,
        "chronological_halves": halves,
        "team_luck": luck,
        "team_concentration": concentration,
        "skill_gates": {
            "sample_500_games": sample_gate,
            "week_block_20": block_gate,
            "familywise_mae_improvement_lcb_gt_zero": ci_gate,
            "both_chronological_halves_nonnegative": halves["gate"],
            "team_luck_noise_band": luck["gate"],
            "team_concentration_le_25pct": concentration["gate"],
            "overall": overall,
        },
    }


def walk_forward(loaded: LoadedResults, *, min_prior_games: int = 100,
                 min_team_games: int = 3, prior_games: float = 5.0,
                 iterations: int = 40) -> dict[str, Any]:
    """Generate internal OOS predictions; no same-date result enters its own fit."""
    league_results: dict[str, Any] = {}
    public_predictions: list[dict[str, Any]] = []
    for league in sorted(LEAGUE_SOURCES):
        games = [game for game in loaded.games if game.league == league]
        dates = sorted({game.date for game in games})
        predictions = {key: [] for key in (*MODEL_KEYS, "baseline_margin")}
        all_prediction_records: list[dict[str, Any]] = []
        skipped = {"insufficient_prior_league_games": 0, "insufficient_home_rate": 0,
                   "team_prior_shortfall": 0, "fit_unavailable": 0}
        for target_date in dates:
            history = [game for game in games if game.date < target_date]
            test_games = [game for game in games if game.date == target_date]
            if len(history) < min_prior_games:
                skipped["insufficient_prior_league_games"] += len(test_games)
                continue
            try:
                hca = measured_home_advantage(history, min_games=min_prior_games)
                ratings = fit_margin_ratings(history, hca.home_advantage_points, prior_games=prior_games,
                                             iterations=iterations)
                league_mean, attack, prevention, team_counts = fit_offense_defense(
                    history, hca.home_advantage_points, prior_games=prior_games, iterations=iterations
                )
            except ModelUnavailable:
                skipped["fit_unavailable"] += len(test_games)
                continue
            for game in test_games:
                if min(team_counts.get(team, 0) for team in (game.home_team, game.away_team)) < min_team_games:
                    skipped["team_prior_shortfall"] += 1
                    continue
                spread_a = ratings[game.home_team] - ratings[game.away_team] + hca.home_advantage_points
                half_hca = hca.home_advantage_points / 2.0
                home_points_b = league_mean + attack[game.home_team] - prevention[game.away_team] + half_hca
                away_points_b = league_mean + attack[game.away_team] - prevention[game.home_team] - half_hca
                spread_b = home_points_b - away_points_b
                row = {
                    "league": league,
                    "date": game.date.isoformat(),
                    "week": _week_key(game.date),
                    "game_id": game.game_id,
                    "home_team": game.home_team,
                    "away_team": game.away_team,
                    "actual_margin": game.margin,
                    "margin_rating": spread_a,
                    "offense_defense": spread_b,
                    "baseline_margin": hca.home_advantage_points,
                    "home_points_b": home_points_b,
                    "away_points_b": away_points_b,
                    "home_win_rate": hca.measured_home_win_rate,
                    "home_advantage_points": hca.home_advantage_points,
                    "history_games": len(history),
                    "history_max_date": max(prior.date for prior in history).isoformat(),
                    "disagreement_points": abs(spread_a - spread_b),
                    "source_urls": game.source_urls(),
                    "retrieved_at": game.retrieved_at,
                    "_game": game,
                }
                row["margin_residual_a"] = game.margin - spread_a
                row["margin_residual_b"] = game.margin - spread_b
                all_prediction_records.append(row)
                for key in predictions:
                    predictions[key].append(row)
        all_prediction_records.sort(key=lambda row: (row["date"], row["game_id"]))
        for row in all_prediction_records:
            game = row["_game"]
            public_predictions.append({
                "league": row["league"],
                "game_date": row["date"],
                "game_id": row["game_id"],
                "home_team": row["home_team"],
                "away_team": row["away_team"],
                "data_class": "OBSERVED_HISTORICAL",
                "prediction_cutoff": row["date"],
                "history_max_date": row["history_max_date"],
                "history_games": row["history_games"],
                "home_win_rate_from_prior_games": round(row["home_win_rate"], 6),
                "measured_home_advantage_points": round(row["home_advantage_points"], 5),
                "spread_estimate_home_minus_away_model_a": round(row["margin_rating"], 5),
                "spread_estimate_home_minus_away_model_b": round(row["offense_defense"], 5),
                "primary_confidence_disagreement_points": round(row["disagreement_points"], 5),
                "baseline_spread_home_minus_away": round(row["baseline_margin"], 5),
                "actual_final_margin_home_minus_away": row["actual_margin"],
                "total_projection": None,
                "total_projection_status": "BLOCKED_NO_VERIFIED_POSSESSIONS_AND_PPP",
                "bet_eligible": False,
                "source_urls": {
                    "scoreboard": game.schedule_source,
                    "gamecenter": game.verified_source,
                    "boxscore": game.box_source_url,
                },
                "source_retrieved_at": game.retrieved_at,
                "source_sha256": {
                    "scoreboard": game.scoreboard_sha256,
                    "gamecenter": game.game_gql_sha256,
                    "boxscore": game.box_sha256,
                },
            })
        metrics = {
            key: _metrics(predictions[key], key, seed=20261218 + (0 if league == "ncaab_m" else 100) + i)
            for i, key in enumerate(MODEL_KEYS)
        }
        model_errors_a = [row["margin_residual_a"] for row in all_prediction_records]
        model_errors_b = [row["margin_residual_b"] for row in all_prediction_records]
        corr = _pearson(model_errors_a, model_errors_b)
        league_results[league] = {
            "label": LEAGUE_SOURCES[league]["label"],
            "official_sources": [LEAGUE_SOURCES[league]["scoreboard"], LEAGUE_SOURCES[league]["stats"]],
            "accepted_final_games": loaded.accepted_counts[league],
            "oos_predictions": len(all_prediction_records),
            "first_oos_date": all_prediction_records[0]["date"] if all_prediction_records else None,
            "last_oos_date": all_prediction_records[-1]["date"] if all_prediction_records else None,
            "skipped": skipped,
            "oos_residual_correlation_between_estimators": None if corr is None else round(corr, 5),
            "estimator_independence": "NOT_ASSUMED_SHARED_OFFICIAL_RESULTS; empirical residual correlation is reported, not treated as independent evidence",
            "models": metrics,
            "market_quotes_observed": 0,
            "profitability_status": "NOT_EVALUABLE_NO_AUTHORIZED_DRAFTKINGS_QUOTES_OR_EXECUTABLE_PRICE_HISTORY",
            "bet_eligible": False,
        }
    leaderboard: list[dict[str, Any]] = []
    for league in sorted(league_results):
        for model_key in MODEL_KEYS:
            model = league_results[league]["models"][model_key]
            skill_gate = model.get("skill_gates", {}).get("overall", "not_evaluable")
            leaderboard.append({
                "league": league,
                "estimator": model_key,
                "oos_games": model.get("oos_games", 0),
                "mae_points": model.get("mae_points"),
                "baseline_mae_points": model.get("baseline_mae_points"),
                "mae_improvement_points": model.get("mae_improvement_points"),
                "familywise_lower_bound": model.get("bootstrap_week_block", {}).get("familywise_lower_bound"),
                "skill_gate": skill_gate,
                "research_rank": None,
                "reward_eligible": False,
                "bet_eligible": False,
                "profitability_status": "NOT_EVALUABLE_NO_AUTHORIZED_DRAFTKINGS_QUOTES_OR_EXECUTABLE_PRICE_HISTORY",
                "source_urls": league_results[league]["official_sources"],
            })
    eligible = [row for row in leaderboard if row["skill_gate"] == "pass"]
    eligible.sort(key=lambda row: (-(row["familywise_lower_bound"] or 0.0), row["league"], row["estimator"]))
    for rank, row in enumerate(eligible, 1):
        row["research_rank"] = rank

    return {
        "generated_at": _iso_now(),
        "data_class": "OBSERVED_HISTORICAL_REPLAY",
        "decision": "NO_BET",
        "leaderboard": leaderboard,
        "walk_forward_predictions": public_predictions,
        "prediction_kind": "historical out-of-sample game spread estimates only; not current picks",
        "input_artifact": {
            "path": "data/results/ncaa_results_web.json",
            "sha256": loaded.artifact_sha256,
            "generated_at": loaded.generated_at,
            "accepted_final_games": loaded.accepted_counts,
            "rejected_rows": loaded.rejected_rows,
            "nonbasketball_rows_excluded": loaded.nonbasketball_rows,
        },
        "preregistration": verify_prereg(PREREG_PATH),
        "method": {
            "walk_forward": "expanding window by date; strict date < target date, so all same-date games are held out together",
            "baseline": "home-rate-only spread using the prior same-league home-designated win rate and robust logistic margin scale; not an identified venue effect",
            "primary_confidence": "absolute point disagreement between the two estimators; not a probability and not a blended line",
            "total_formula": "shared possessions × (home PPP + away PPP)",
            "total_status": "BLOCKED: official possessions/pace and PPP values are not present in the normalized result rows used by this research input; points-per-game fallback is prohibited",
            "future_schedule_status": "BLOCKED_UNLESS_ROW_LEVEL_PROVENANCE_GATE_PASSES",
            "fee_or_roi": "not measured; no sportsbook quotes were supplied",
            "parlays": "blocked; no timestamped licensed market prices or validated event-return covariance",
        },
        "leagues": league_results,
    }


def audit_game_log_pace_fields(root: str | Path = GAME_LOG_ROOT) -> dict[str, Any]:
    """Inspect committed NCAA player-log schemas for explicit pace/possession fields."""
    root = Path(root)
    searched_files = 0
    rows = 0
    keys: set[str] = set()
    for league in ("ncaab_m", "ncaab_w"):
        for path in sorted((root / league).glob("*.jsonl")):
            searched_files += 1
            with path.open(encoding="utf-8") as stream:
                for line in stream:
                    if not line.strip():
                        continue
                    rows += 1
                    try:
                        doc = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(doc, dict):
                        keys.update(doc)
    possession_aliases = {"possessions", "team_possessions", "offensive_possessions", "pace"}
    ppp_aliases = {"points_per_possession", "offensive_rating", "ppp"}
    offensive_rebound_aliases = {"offensive_rebounds", "offensive_rebound", "orb"}
    return {
        "files_scanned": searched_files,
        "rows_scanned": rows,
        "explicit_possession_fields_found": sorted(keys & possession_aliases),
        "explicit_ppp_fields_found": sorted(keys & ppp_aliases),
        "offensive_rebound_fields_found": sorted(keys & offensive_rebound_aliases),
        "pace_inputs_complete": bool(keys & possession_aliases) and bool(keys & ppp_aliases),
        "observed_keys": sorted(keys),
    }


def audit_home_court_measurement(document: dict[str, Any], loaded: LoadedResults,
                                 predictions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Summarize home-designated results without mislabeling them as a venue effect.

    Descriptive rates use only provenance-valid ``Game`` rows. The optional OOS
    prediction audit contains the preregistered, strictly prior-only mapped
    offsets; the full-archive summary is explicitly not a model input.
    """
    rows = document.get("rows") if isinstance(document.get("rows"), list) else []
    venue_keys = {"venue", "venue_id", "neutral_site", "is_neutral", "neutral", "site_location"}
    predictions = predictions or []
    out: dict[str, Any] = {}
    for league, source in LEAGUE_SOURCES.items():
        raw_league_rows = [row for row in rows if isinstance(row, dict) and row.get("league") == league]
        venue_fields = sorted({key for row in raw_league_rows for key in venue_keys if key in row})
        games = [game for game in loaded.games if game.league == league]
        wins = sum(game.home_score > game.away_score for game in games)
        margins = [float(game.margin) for game in games]
        prior_offsets_by_date: dict[str, float] = {}
        for row in predictions:
            if row.get("league") == league:
                offset = row.get("measured_home_advantage_points")
                target_date = row.get("game_date")
                if isinstance(offset, (int, float)) and isinstance(target_date, str):
                    prior_offsets_by_date[target_date] = float(offset)
        offsets = list(prior_offsets_by_date.values())
        out[league] = {
            "official_final_games": len(games),
            "raw_home_designated_win_rate_all_archive": None if not games else round(wins / len(games), 6),
            "raw_home_designated_mean_margin_all_archive_points": None if not margins else round(mean(margins), 5),
            "full_archive_summary_used_as_model_input": False,
            "venue_or_neutral_fields_seen": venue_fields,
            "oos_prediction_dates_with_prior_offset": len(offsets),
            "prior_mapped_offset_first_oos_points": None if not offsets else round(offsets[0], 5),
            "prior_mapped_offset_min_points": None if not offsets else round(min(offsets), 5),
            "prior_mapped_offset_max_points": None if not offsets else round(max(offsets), 5),
            "interpretation": "The full-archive home-designated rate is descriptive only. The model uses its preregistered prior-only window, but neither quantity isolates venue advantage without neutral-site and opponent-selection controls.",
            "status": "UNIDENTIFIED_VENUE_EFFECT_NO_NEUTRAL_SITE_FIELD" if not venue_fields else "VENUE_FIELDS_PRESENT_REQUIRES_VALIDATION",
            "source_url": source["scoreboard"],
        }
    return out


def build_research_report(results_path: str | Path = RESULTS_PATH,
                          game_log_root: str | Path = GAME_LOG_ROOT) -> dict[str, Any]:
    loaded = load_verified_results(results_path)
    report = walk_forward(loaded)
    doc = json.loads(Path(results_path).read_text(encoding="utf-8"))
    report["home_court_audit"] = audit_home_court_measurement(doc, loaded, report.get("walk_forward_predictions", []))
    report["method"]["home_court_status"] = "prior-only home-designated win-rate mapping is preregistered but is not an identified venue effect; the input schema has no neutral-site field and does not control opponent selection"
    upcoming_audit = inspect_upcoming_rows(doc)
    pace_audit = audit_game_log_pace_fields(game_log_root)
    report["future_schedule_audit"] = upcoming_audit
    report["pace_input_audit"] = pace_audit
    if upcoming_audit["publishable"]:
        report["method"]["future_schedule_status"] = "PROVENANCE_PRESENT_REQUIRES_FRESHNESS_AND_MODEL_RUN"
    else:
        report["method"]["future_schedule_status"] = "BLOCKED: " + upcoming_audit["reason"]
    if pace_audit["pace_inputs_complete"]:
        report["method"]["total_status"] = "INPUT_FIELDS_PRESENT_REQUIRES_SEPARATE_SOURCE_VALIDATION"
    else:
        report["method"]["total_status"] = (
            "BLOCKED: official possessions/pace and PPP inputs not present in the scanned "
            "committed NCAA player-game-log schemas; points-per-game fallback is prohibited"
        )
    for league, summary in report["leagues"].items():
        summary["pace_input_audit"] = pace_audit
        summary["future_schedule_audit"] = upcoming_audit
    return report


def _fmt(value: Any, digits: int = 3) -> str:
    return "—" if value is None else f"{float(value):.{digits}f}"


def render_markdown(report: dict[str, Any]) -> str:
    """Render a source-linked human report without claiming live verification."""
    lines = [
        "# NCAA men's and women's basketball line-origin research",
        "",
        f"**As of:** {report['generated_at']} · **Decision:** {report['decision']} · **Class:** {report['data_class']}",
        "",
        "> Historical walk-forward research only. This is not a current slate projection, DraftKings comparison, recommendation, or evidence of profitability. The input artifact's source claims were checked structurally from local files; this session did not fetch NCAA or sportsbook pages.",
        "",
        "## Executive summary",
        "",
        "- A pre-registration was frozen and hash-verified **before** the first replay. The exact rules are in [`ncaab_game_lines_v1.json`](../ncaab_lab/specs/ncaab_game_lines_v1.json).",
        "- Men's and women's games are kept separate. Two separately implemented spread estimators report their disagreement as the primary confidence signal; their errors are not assumed independent because they share official result inputs.",
        "- Historical results do not include executable DraftKings prices. Profitability and reward eligibility are therefore **not evaluable** and the bet surface remains blocked.",
        "- Totals are blocked unless official possessions and PPP are sourced. No points-per-game fallback is used.",
        "- No live trades, demo orders, external connector calls, or credentials were used.",
        "",
        "## Evidence and coverage",
        "",
        "| League | Accepted official final rows | Historical OOS spread estimates | Source artifact | Official source |",
        "|---|---:|---:|---|---|",
    ]
    for league, item in report["leagues"].items():
        official = item["official_sources"][0]
        lines.append(
            f"| {item['label']} | {item['accepted_final_games']} | {item['oos_predictions']} | `data/results/ncaa_results_web.json` (SHA-256 `{report['input_artifact']['sha256']}`) | [NCAA scoreboard]({official}) |"
        )
    lines += [
        "",
        "The source artifact marks each accepted final as three-source verified (scoreboard, gamecenter and boxscore), includes payload hashes and retrieval times, and requires period scores to sum to the final. These are local artifact claims checked against the schema, **not a fresh independent re-fetch**. Any rejected rows remain listed in the JSON output with reasons.",
        "",
        "## Home-rate input: descriptive, not an identified venue effect",
        "",
        "| League | Verified finals | Full-archive home-designated win rate | Full-archive mean margin | First OOS mapped offset | Prior-only mapped offset range (OOS) | Venue/neutral fields | Interpretation | Official source |",
        "|---|---:|---:|---:|---:|---:|---|---|---|",
    ]
    for league, item in report["home_court_audit"].items():
        fields = ", ".join(item["venue_or_neutral_fields_seen"]) or "none in input schema"
        lines.append(
            f"| {report['leagues'][league]['label']} | {item['official_final_games']} | {_fmt(item['raw_home_designated_win_rate_all_archive'])} | {_fmt(item['raw_home_designated_mean_margin_all_archive_points'])} | {_fmt(item['prior_mapped_offset_first_oos_points'])} | {_fmt(item['prior_mapped_offset_min_points'])} to {_fmt(item['prior_mapped_offset_max_points'])} | {fields} | UNIDENTIFIED venue effect; full-archive summary is descriptive only | [NCAA scoreboard]({item['source_url']}) |"
        )
    lines += [
        "",
        "The frozen prior-only home-rate mapping is retained without post-hoc tuning. However, the result archive has no neutral-site indicator, and home/away designation is confounded by opponent and schedule selection. These numbers are not evidence of causal home-court advantage; the full-archive descriptive rate is not used in any prediction. See `home_court_audit` in the JSON for the audit details.",
        "",
        "## Research leaderboard — predictive accuracy, not betting profit",
        "",
        "MAE improvement is the preregistered home-rate-only baseline MAE minus model MAE; positive is better. The prior home-designated win-rate mapping is not a causal venue estimate (see the audit above). The confidence interval resamples ISO calendar-week blocks and applies the preregistered familywise correction. A short season window is not treated as proof of skill.",
        "",
        "| League | Estimator | OOS games | MAE | Baseline MAE | Improvement | Familywise LCB | Week blocks | Team luck outliers | Skill gate | Bet/reward gate | Official source |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|",
    ]
    for league, item in report["leagues"].items():
        for key in MODEL_KEYS:
            stats = item["models"][key]
            boot = stats.get("bootstrap_week_block", {})
            luck = stats.get("team_luck", {})
            lines.append(
                f"| {item['label']} | {MODEL_LABELS[key]} | {stats.get('oos_games', 0)} | {_fmt(stats.get('mae_points'))} | {_fmt(stats.get('baseline_mae_points'))} | {_fmt(stats.get('mae_improvement_points'))} | {_fmt(boot.get('familywise_lower_bound'))} | {boot.get('week_blocks', 0)} | {luck.get('outlier_team_count', 0)} | {stats.get('skill_gates', {}).get('overall', 'not_evaluable')} | NOT EVALUABLE — no authorized timestamped DraftKings quotes | [NCAA scoreboard]({item['official_sources'][0]}) |"
            )
    lines += [
        "",
        "**Interpretation:** a strategy cannot win a reward or be called profitable from prediction MAE alone. Each leaderboard row is `research-only` until its pre-registered skill gates pass and a separate fee-aware, market-quoted, settlement-correct profitability test is available.",
        "",
        "## Disagreement and estimator independence",
        "",
        "| League | OOS error correlation (A vs B) | Mean spread disagreement | Median spread disagreement | Interpretation | Official source |",
        "|---|---:|---:|---:|---|---|",
    ]
    for league, item in report["leagues"].items():
        vals = [item["models"][key] for key in MODEL_KEYS]
        mean_disagreement = vals[0].get("mean_absolute_estimator_disagreement_points")
        median_disagreement = vals[0].get("median_absolute_estimator_disagreement_points")
        lines.append(
            f"| {item['label']} | {_fmt(item.get('oos_residual_correlation_between_estimators'))} | {_fmt(mean_disagreement)} | {_fmt(median_disagreement)} | Raw disagreement is shown; shared data means it is not a calibrated probability | [NCAA scoreboard]({item['official_sources'][0]}) |"
        )
    lines += [
        "",
        "The table does not blend the estimators. Residual correlation is evidence about whether their errors co-move; it is not treated as proof of independence or as a parlay rho.",
        "",
        "## Per-team luck diagnostics",
        "",
        "Each team z-score is a model residual mean divided by its standard error, with a two-sided normal-reference p-value Bonferroni-adjusted over measurable teams in that league/model. Team rows with fewer than five OOS observations are explicitly `UNMEASURED`; any adjusted p below 0.05 blocks skill promotion. The machine-readable report contains every team row and that team's official scoreboard-date source links.",
        "",
        "| League | Estimator | Teams assessed | Measurable teams | Out-of-noise-band teams | Gate | Official source |",
        "|---|---|---:|---:|---:|---|---|",
    ]
    for league, item in report["leagues"].items():
        for key in MODEL_KEYS:
            luck = item["models"][key].get("team_luck", {})
            lines.append(
                f"| {item['label']} | {MODEL_LABELS[key]} | {luck.get('team_count', 0)} | {luck.get('measurable_team_count', 0)} | {luck.get('outlier_team_count', 0)} | {luck.get('gate', 'not_evaluable')} | [NCAA scoreboard]({item['official_sources'][0]}) |"
            )
    lines += [
        "",
        "Full per-team rows (including z, adjusted p-value, status, and official source URLs): [`ncaab_lab/report.json`](../ncaab_lab/report.json). A team residual is a model diagnostic, not proof that an individual team's performance is luck or skill.",
        "",
        "## Data and publication gates",
        "",
        "| Item | Status | Evidence/needed input | Official manual-review source |",
        "|---|---|---|---|",
        f"| Current NCAAB game projections | BLOCKED | Upcoming-row provenance audit: accepted={report['future_schedule_audit']['accepted']}, rejected={report['future_schedule_audit']['rejected']}; no prediction is emitted from rows missing row-level retrieval time and SHA-256 | [NCAA men's scoreboard]({LEAGUE_SOURCES['ncaab_m']['scoreboard']}) / [NCAA women's scoreboard]({LEAGUE_SOURCES['ncaab_w']['scoreboard']}) |",
        f"| Game total model | {report['method']['total_status']} | Formula: shared possessions × (home PPP + away PPP); no scoring-average substitute | [NCAA men's stats]({LEAGUE_SOURCES['ncaab_m']['stats']}) / [NCAA women's stats]({LEAGUE_SOURCES['ncaab_w']['stats']}) |",
        f"| DraftKings price comparison | BLOCKED | No authorized quote artifact was supplied to this replay; no edge, ROI, or bet is calculated | [DraftKings Sportsbook]({DRAFTKINGS_SOURCE}) |",
        "| Parlays | BLOCKED | Require synchronized OOS event probabilities, measured correlation, rho-priced quote, and the naive product side-by-side | [DraftKings Sportsbook]({DRAFTKINGS_SOURCE}) |",
        "| Live demo order | NOT RUN | This task is offline research only; no credential was loaded or used | [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |",
        "",
        "## Risks, unresolved questions, and suggestions",
        "",
        "1. **Authorized odds feed:** Can a licensed DraftKings quote source provide market/selection identifiers, line, price, retrieval timestamp, and settlement rules for both NCAAB leagues? Until yes, the profit leaderboard remains empty.",
        "2. **Official possessions and PPP:** Can the NCAA official boxscore or team-stat source provide the exact possession inputs needed for a reproducible PPP total model? The currently scanned player-log schema contains no explicit possessions, pace, PPP, or offensive-rebound field; the total formula is implemented but unavailable on this dataset.",
        "3. **Future schedule provenance:** Can the collector persist a per-fixture payload hash and retrieval time, then refresh shortly before games? Current upcoming rows lack row-level freshness markers in this input artifact.",
        "4. **Injuries/availability:** Is there a canonical, public, official NCAA injury/availability feed for these player props? No verified injury input is included here; do not infer availability from missing rows.",
        "5. **Robustness window:** The season-to-date archive spans only a limited set of game dates. The skill gates require at least 20 week blocks, and current results report fewer when applicable; wait for more seasons or archived history rather than relax the gate after seeing results.",
        "6. **Rewards and risk:** What competition payout and eligibility rules apply, and are entries permitted to be paper-only? No reward or payout assumption is made.",
        "",
        "## Sources and verification limits",
        "",
        f"- Results artifact: `data/results/ncaa_results_web.json`; SHA-256 `{report['input_artifact']['sha256']}`; generated `{report['input_artifact']['generated_at']}`.",
        f"- Pre-registration SHA-256: `{report['preregistration']['sha256']}`; frozen `{report['preregistration']['frozen_at']}` (before this replay).",
        f"- Player-log field audit: {report['pace_input_audit']['files_scanned']} files and {report['pace_input_audit']['rows_scanned']} rows scanned; explicit possession fields `{report['pace_input_audit']['explicit_possession_fields_found']}`, PPP fields `{report['pace_input_audit']['explicit_ppp_fields_found']}`, offensive-rebound fields `{report['pace_input_audit']['offensive_rebound_fields_found']}`.",
        "- Official links in the tables are manual-review pointers. This session had no outbound access to NCAA or DraftKings pages and did not freshly fetch them.",
        "- The user-provided Kalshi private key is treated as compromised: it was not copied, used, or tested. Rotate/revoke it outside this repository before any future demo-account execution.",
        "",
    ]
    return "\n".join(lines)


def write_report(report: dict[str, Any], output_path: str | Path = OUTPUT_PATH,
                 markdown_path: str | Path = REPORT_PATH) -> None:
    output_path = Path(output_path)
    markdown_path = Path(markdown_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    # All internal Game references are removed before aggregation; default=str is a defensive fallback.
    public = json.loads(json.dumps(report, default=str))
    output_path.write_text(json.dumps(public, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
