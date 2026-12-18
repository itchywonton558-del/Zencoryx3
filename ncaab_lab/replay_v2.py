"""V2 walk-forward replay with a player-rotation estimator as the second path."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from .models import ModelUnavailable, fit_margin_ratings, measured_home_advantage
from .player_estimator import project_team_points
from .player_logs import LoadedPlayerLogs, load_verified_player_logs
from .prereg import verify as verify_prereg
from .provenance import Game, LoadedResults, inspect_upcoming_rows, load_verified_results
from .replay import (
    GAME_LOG_ROOT,
    LEAGUE_SOURCES,
    MODEL_LABELS,
    DRAFTKINGS_SOURCE,
    RESULTS_PATH,
    audit_home_court_measurement,
    _metrics,
    _pearson,
    _week_key,
    audit_game_log_pace_fields,
)

ROOT = Path(__file__).resolve().parents[1]
PREREG_PATH_V2 = Path(__file__).resolve().parent / "specs/ncaab_game_lines_v2.json"
OUTPUT_PATH_V2 = Path(__file__).resolve().parent / "report_v2.json"
REPORT_PATH_V2 = ROOT / "reports/ncaab-line-research-2026-12-18-e8a8c909-v2.md"
MODEL_KEYS_V2 = ("margin_rating", "player_rotation")
MODEL_LABELS_V2 = {
    "margin_rating": MODEL_LABELS["margin_rating"],
    "player_rotation": "Player rotation production (minutes × points/minute)",
}


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _public_row(row: dict[str, Any]) -> dict[str, Any]:
    game: Game = row["_game"]
    return {
        "league": row["league"],
        "game_date": row["date"],
        "game_id": row["game_id"],
        "home_team": row["home_team"],
        "away_team": row["away_team"],
        "data_class": "OBSERVED_HISTORICAL",
        "prediction_cutoff": row["date"],
        "history_max_date": row["history_max_date"],
        "history_games": row["history_games"],
        "player_rotation_history_games_home": row["player_history_home"],
        "player_rotation_history_games_away": row["player_history_away"],
        "measured_home_win_rate_from_prior_games": round(row["home_win_rate"], 6),
        "measured_home_advantage_points": round(row["home_advantage_points"], 5),
        "spread_estimate_home_minus_away_model_a": round(row["margin_rating"], 5),
        "spread_estimate_home_minus_away_model_b": round(row["player_rotation"], 5),
        "primary_confidence_disagreement_points": round(row["disagreement_points"], 5),
        "baseline_spread_home_minus_away": round(row["baseline_margin"], 5),
        "actual_final_margin_home_minus_away": row["actual_margin"],
        "home_top8_minute_share": round(row["home_top8_share"], 5),
        "home_replacement_minute_share": round(row["home_replacement_share"], 5),
        "home_observed_team_minutes_target": round(row["home_team_minutes_target"], 5),
        "away_top8_minute_share": round(row["away_top8_share"], 5),
        "away_replacement_minute_share": round(row["away_replacement_share"], 5),
        "away_observed_team_minutes_target": round(row["away_team_minutes_target"], 5),
        "rotation_availability": "UNVERIFIED_NO_OFFICIAL_NCAA_INJURY_FEED_USED",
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
    }


def _walk_forward_v2(loaded: LoadedResults, player_logs: LoadedPlayerLogs,
                     *, min_prior_games: int = 100, min_team_games: int = 3,
                     prior_games: float = 5.0, iterations: int = 40,
                     rotation_window: int = 5, min_player_rows: int = 3,
                     player_minute_prior: float = 50.0, top_rotation_players: int = 8) -> dict[str, Any]:
    league_results: dict[str, Any] = {}
    public_predictions: list[dict[str, Any]] = []
    for league in sorted(LEAGUE_SOURCES):
        games = [game for game in loaded.games if game.league == league]
        dates = sorted({game.date for game in games})
        predictions: dict[str, list[dict[str, Any]]] = {key: [] for key in MODEL_KEYS_V2}
        records: list[dict[str, Any]] = []
        skipped = {
            "insufficient_prior_league_games": 0,
            "insufficient_home_rate": 0,
            "team_prior_shortfall": 0,
            "player_rotation_history_shortfall": 0,
            "player_rotation_model_unavailable": 0,
        }
        for target_date in dates:
            history = [game for game in games if game.date < target_date]
            test_games = [game for game in games if game.date == target_date]
            if len(history) < min_prior_games:
                skipped["insufficient_prior_league_games"] += len(test_games)
                continue
            try:
                hca = measured_home_advantage(history, min_games=min_prior_games)
                ratings = fit_margin_ratings(history, hca.home_advantage_points,
                                             prior_games=prior_games, iterations=iterations)
            except ModelUnavailable:
                skipped["insufficient_home_rate"] += len(test_games)
                continue
            for game in test_games:
                if not all(any(g.date < target_date and game.league == g.league and team in (g.home_team, g.away_team)
                               for g in history) for team in (game.home_team, game.away_team)):
                    skipped["team_prior_shortfall"] += 1
                    continue
                spread_a = ratings.get(game.home_team, 0.0) - ratings.get(game.away_team, 0.0) + hca.home_advantage_points
                try:
                    home_rotation = project_team_points(
                        game.home_team, history, player_logs,
                        window_games=rotation_window, min_team_games=min_team_games,
                        min_player_rows=min_player_rows, top_rotation_players=top_rotation_players,
                        player_minute_prior=player_minute_prior,
                        before_date=target_date,
                    )
                    away_rotation = project_team_points(
                        game.away_team, history, player_logs,
                        window_games=rotation_window, min_team_games=min_team_games,
                        min_player_rows=min_player_rows, top_rotation_players=top_rotation_players,
                        player_minute_prior=player_minute_prior,
                        before_date=target_date,
                    )
                except ModelUnavailable as exc:
                    reason = str(exc)
                    if "clean recent team games" in reason:
                        skipped["player_rotation_history_shortfall"] += 1
                    else:
                        skipped["player_rotation_model_unavailable"] += 1
                    continue
                half_hca = hca.home_advantage_points / 2.0
                home_points_b = home_rotation.projected_points + half_hca
                away_points_b = away_rotation.projected_points - half_hca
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
                    "player_rotation": spread_b,
                    # shared metric helper expects this alias for per-team residual diagnostics
                    "offense_defense": spread_b,
                    "baseline_margin": hca.home_advantage_points,
                    "home_points_b": home_points_b,
                    "away_points_b": away_points_b,
                    "home_win_rate": hca.measured_home_win_rate,
                    "home_advantage_points": hca.home_advantage_points,
                    "history_games": len(history),
                    "history_max_date": max(prior.date for prior in history).isoformat(),
                    "player_history_home": len(home_rotation.recent_games),
                    "player_history_away": len(away_rotation.recent_games),
                    "home_top8_share": home_rotation.top8_minute_share,
                    "home_replacement_share": home_rotation.replacement_minute_share,
                    "home_team_minutes_target": home_rotation.observed_team_minutes_target,
                    "away_top8_share": away_rotation.top8_minute_share,
                    "away_replacement_share": away_rotation.replacement_minute_share,
                    "away_team_minutes_target": away_rotation.observed_team_minutes_target,
                    "disagreement_points": abs(spread_a - spread_b),
                    "source_urls": game.source_urls(),
                    "retrieved_at": game.retrieved_at,
                    "_game": game,
                }
                row["margin_residual_a"] = game.margin - spread_a
                row["margin_residual_b"] = game.margin - spread_b
                records.append(row)
                predictions["margin_rating"].append(row)
                predictions["player_rotation"].append(row)
        records.sort(key=lambda row: (row["date"], row["game_id"]))
        public_predictions.extend(_public_row(row) for row in records)
        metrics = {
            "margin_rating": _metrics(predictions["margin_rating"], "margin_rating", seed=20261219 + (0 if league == "ncaab_m" else 100)),
            "player_rotation": _metrics(predictions["player_rotation"], "offense_defense", seed=20261220 + (0 if league == "ncaab_m" else 100)),
        }
        err_a = [row["margin_residual_a"] for row in records]
        err_b = [row["margin_residual_b"] for row in records]
        corr = _pearson(err_a, err_b)
        league_results[league] = {
            "label": LEAGUE_SOURCES[league]["label"],
            "official_sources": [LEAGUE_SOURCES[league]["scoreboard"], LEAGUE_SOURCES[league]["stats"]],
            "accepted_final_games": loaded.accepted_counts[league],
            "clean_player_boxscore_games": sum(1 for key in player_logs.clean_games if key[0] == league),
            "oos_predictions": len(records),
            "first_oos_date": records[0]["date"] if records else None,
            "last_oos_date": records[-1]["date"] if records else None,
            "skipped": skipped,
            "oos_residual_correlation_between_estimators": None if corr is None else round(corr, 5),
            "estimator_independence": "separate score-only and player-rotation feature paths; same official game archive; statistical independence is not assumed",
            "models": metrics,
            "market_quotes_observed": 0,
            "profitability_status": "NOT_EVALUABLE_NO_AUTHORIZED_DRAFTKINGS_QUOTES_OR_EXECUTABLE_PRICE_HISTORY",
            "bet_eligible": False,
        }

    leaderboard: list[dict[str, Any]] = []
    for league in sorted(league_results):
        for model_key in MODEL_KEYS_V2:
            model = league_results[league]["models"][model_key]
            leaderboard.append({
                "league": league,
                "estimator": model_key,
                "oos_games": model.get("oos_games", 0),
                "mae_points": model.get("mae_points"),
                "baseline_mae_points": model.get("baseline_mae_points"),
                "mae_improvement_points": model.get("mae_improvement_points"),
                "familywise_lower_bound": model.get("bootstrap_week_block", {}).get("familywise_lower_bound"),
                "skill_gate": model.get("skill_gates", {}).get("overall", "not_evaluable"),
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
        "strategy_id": "ncaab_game_lines_v2",
        "data_class": "OBSERVED_HISTORICAL_REPLAY_EXPLORATORY",
        "decision": "NO_BET",
        "prediction_kind": "historical out-of-sample spread estimates only; not current picks; v2 is discovery-stage because v1 was already inspected",
        "leaderboard": leaderboard,
        "leagues": league_results,
        "walk_forward_predictions": public_predictions,
        "input_artifacts": {
            "official_results": {
                "path": "data/results/ncaa_results_web.json",
                "sha256": loaded.artifact_sha256,
                "generated_at": loaded.generated_at,
                "accepted_final_games": loaded.accepted_counts,
                "rejected_rows": loaded.rejected_rows,
            },
            "player_game_logs": {
                "path": "data/game_logs/ncaab_m/ + data/game_logs/ncaab_w/",
                "sha256": player_logs.artifact_sha256,
                "files_scanned": player_logs.files_scanned,
                "rows_scanned": player_logs.rows_scanned,
                "rows_source_matched": player_logs.rows_source_matched,
                "clean_full_game_boxscores": {league: sum(1 for key in player_logs.clean_games if key[0] == league) for league in sorted(LEAGUE_SOURCES)},
                "clean_team_game_rows": player_logs.clean_team_games,
                "rejected_rows_by_reason": player_logs.rejected_rows,
                "rejected_game_samples": player_logs.rejected_game_samples,
            },
        },
        "preregistration": verify_prereg(PREREG_PATH_V2),
        "method": {
            "walk_forward": "expanding window by date; strict date < target date; all same-day games are held out together",
            "primary_confidence": "absolute spread disagreement between score margin model and player rotation model; not a probability and not blended",
            "home_court": "prior-only home-designated win rate mapped through the preregistered robust logistic scale; this is not an identified venue effect and has no neutral-site adjustment",
            "total_formula": "shared possessions × (home PPP + away PPP)",
            "total_status": "BLOCKED unless possession and PPP values have explicit official provenance; no score-average fallback",
            "future_schedule_status": "BLOCKED unless upcoming rows pass row-level provenance and freshness checks",
            "availability": "No official NCAA injury feed was used; player rotation estimates are historical baselines, not current active-roster projections",
            "market_or_roi": "not measured; no authorized DraftKings price input was supplied",
            "parlays": "blocked; no licensed quotes or validated joint event covariance",
        },
    }


def build_report_v2(results_path: str | Path = RESULTS_PATH,
                    game_log_root: str | Path = GAME_LOG_ROOT) -> dict[str, Any]:
    loaded = load_verified_results(results_path)
    player_logs = load_verified_player_logs(game_log_root, loaded.games)
    report = _walk_forward_v2(loaded, player_logs)
    document = json.loads(Path(results_path).read_text(encoding="utf-8"))
    report["home_court_audit"] = audit_home_court_measurement(
        document, loaded, report.get("walk_forward_predictions", [])
    )
    report["method"]["home_court_status"] = (
        "prior-only home-designated win-rate mapping is preregistered but is not an identified venue effect; "
        "the input schema has no neutral-site field and does not control opponent selection"
    )
    upcoming = inspect_upcoming_rows(document)
    pace = audit_game_log_pace_fields(game_log_root)
    report["future_schedule_audit"] = upcoming
    report["pace_input_audit"] = pace
    if upcoming["publishable"]:
        report["method"]["future_schedule_status"] = "ROW_PROVENANCE_PRESENT_REQUIRES_FRESHNESS_AND_AVAILABILITY_GATE"
    else:
        report["method"]["future_schedule_status"] = "BLOCKED: " + upcoming["reason"]
    if not pace["pace_inputs_complete"]:
        report["method"]["total_status"] = (
            "BLOCKED: scanned committed NCAA player-log schemas contain no explicit possessions/PPP fields; "
            "points-per-game and points-per-minute fallbacks are prohibited for totals"
        )
    return report


def render_markdown_v2(report: dict[str, Any]) -> str:
    lines = [
        "# NCAA line-origin research — v2 player-rotation estimator",
        "",
        f"**As of:** {report['generated_at']} · **Decision:** {report['decision']} · **Class:** {report['data_class']}",
        "",
        "> This is an exploratory historical replay after v1 was inspected. It does not constitute an untouched confirmation holdout, a current slate, a DraftKings edge, a profitable strategy, or a recommendation.",
        "",
        f"- Frozen registration: [`ncaab_game_lines_v2.json`](../ncaab_lab/specs/ncaab_game_lines_v2.json), SHA-256 `{report['preregistration']['sha256']}`, frozen `{report['preregistration']['frozen_at']}` before v2 replay.",
        f"- Official result artifact SHA-256: `{report['input_artifacts']['official_results']['sha256']}`. Player-log artifact SHA-256: `{report['input_artifacts']['player_game_logs']['sha256']}`.",
        "- Men and women are scored separately. Every published historical prediction row contains official NCAA scoreboard, gamecenter and boxscore links plus source hashes.",
        "- Bet and reward gates remain blocked: no authorized timestamped DraftKings quotes, fees, or exact executable market price history are present.",
        "",
        "## Coverage and row integrity",
        "",
        "| League | Verified final games | Clean full player boxscores | OOS predictions | Source |",
        "|---|---:|---:|---:|---|",
    ]
    logs = report["input_artifacts"]["player_game_logs"]
    for league, item in report["leagues"].items():
        lines.append(
            f"| {item['label']} | {item['accepted_final_games']} | {item['clean_player_boxscore_games']} | {item['oos_predictions']} | [Official NCAA scoreboard]({item['official_sources'][0]}) |"
        )
    lines += [
        "",
        f"Player logs scanned: {logs['files_scanned']} files and {logs['rows_scanned']} rows; {logs['rows_source_matched']} rows matched their verified game boxscore URL/hash. Rejection reasons by row/game are in [`report_v2.json`](../ncaab_lab/report_v2.json). A team-game enters the rotation model only when player points sum exactly to both official final scores.",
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
        "The frozen prior-only home-rate mapping is retained without post-hoc tuning. However, the result archive has no neutral-site indicator, and home/away designation is confounded by opponent and schedule selection. The table reports the first OOS cutoff's mapped prior offset and the full OOS range; these model outputs are not causal home-court advantage. The full-archive descriptive rate is not used in predictions. See `home_court_audit` in the JSON.",
        "",
        "## Research leaderboard — predictive skill, not profit",
        "",
        "MAE improvement is the preregistered home-rate-only baseline MAE minus model MAE; positive is better. The prior home-designated win-rate mapping is not a causal venue estimate (see the audit above). Weekly-block bootstrap confidence intervals are exploratory because the archive spans fewer than the preregistered 20 week blocks. No reward rank is assigned unless all skill gates pass.",
        "",
        "| League | Estimator | OOS games | MAE | Baseline MAE | Improvement | Familywise LCB | Weeks | Luck outliers | Skill gate | Profit/reward status | Source |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|",
    ]
    for league, item in report["leagues"].items():
        for key in MODEL_KEYS_V2:
            model = item["models"][key]
            luck = model["team_luck"]
            boot = model["bootstrap_week_block"]
            lines.append(
                f"| {item['label']} | {MODEL_LABELS_V2[key]} | {model['oos_games']} | {_fmt(model['mae_points'])} | {_fmt(model['baseline_mae_points'])} | {_fmt(model['mae_improvement_points'])} | {_fmt(boot['familywise_lower_bound'])} | {boot['week_blocks']} | {luck['outlier_team_count']} | {model['skill_gates']['overall']} | NOT EVALUABLE — no DraftKings prices | [NCAA scoreboard]({item['official_sources'][0]}) |"
            )
    lines += [
        "",
        "## Estimator disagreement and correlation",
        "",
        "| League | OOS residual correlation | Mean disagreement (points) | Median disagreement (points) | Independence statement | Official source |",
        "|---|---:|---:|---:|---|---|",
    ]
    for league, item in report["leagues"].items():
        metrics = item["models"]
        model_a = metrics["margin_rating"]
        model_b = metrics["player_rotation"]
        lines.append(
            f"| {item['label']} | {_fmt(item['oos_residual_correlation_between_estimators'])} | {_fmt(model_a.get('mean_absolute_estimator_disagreement_points'))} | {_fmt(model_a.get('median_absolute_estimator_disagreement_points'))} | separate feature paths; shared outcomes, not assumed independent | [NCAA scoreboard]({item['official_sources'][0]}) |"
        )
    lines += [
        "",
        "## Rotation and total-model gates",
        "",
        "| Item | Status | Reason | Official source |",
        "|---|---|---|---|",
        f"| Future projections | BLOCKED | upcoming provenance audit accepted={report['future_schedule_audit']['accepted']}; rejected={report['future_schedule_audit']['rejected']}; current availability not sourced | [NCAA men's scoreboard]({LEAGUE_SOURCES['ncaab_m']['scoreboard']}) / [NCAA women's scoreboard]({LEAGUE_SOURCES['ncaab_w']['scoreboard']}) |",
        f"| Rotation availability | UNVERIFIED | historical minutes do not identify injury status; no official NCAA injury report was supplied | [NCAA men's stats]({LEAGUE_SOURCES['ncaab_m']['stats']}) / [NCAA women's stats]({LEAGUE_SOURCES['ncaab_w']['stats']}) |",
        f"| Game totals | BLOCKED | formula is possessions × (home PPP + away PPP); explicit verified fields: possessions={report['pace_input_audit']['explicit_possession_fields_found']}, PPP={report['pace_input_audit']['explicit_ppp_fields_found']} | [NCAA men's stats]({LEAGUE_SOURCES['ncaab_m']['stats']}) / [NCAA women's stats]({LEAGUE_SOURCES['ncaab_w']['stats']}) |",
        f"| DraftKings edge / ROI | NOT EVALUABLE | no quote input; no prices, fees, or settled market bets | [DraftKings Sportsbook]({DRAFTKINGS_SOURCE}) |",
        "| Parlay rho | BLOCKED | no joint market quote history; don't multiply marginals as a parlay price | [DraftKings Sportsbook](https://sportsbook.draftkings.com/) |",
        "",
        "## Review notes",
        "",
        "- v1's score-only estimators had OOS residual correlation of 1.000 in each league, so their disagreement was not a useful independent confidence signal. v2 changes estimator B to a player-level rotation/minutes feature path; correlation still must be measured, and shared result outcomes remain.",
        "- The preregistered prior-only home-rate-to-offset mapping is not an identified venue effect. The archive has no neutral-site indicator; early mapped offsets exceed 20 points and the raw rate also reflects opponent/schedule selection. This limitation was not tuned away after scoring; see the dedicated audit above.",
        "- Men's player logs include rows whose player points do not sum to the official team final. Those team-game rows are rejected from model B; no gaps are imputed. Women's row coverage is not assumed to be equivalent merely because a few checked rows match.",
        "- Player minutes are only historical rotation evidence. Missing player rows do not establish injury or availability. The availability field is explicitly unverified.",
        "- No current pick, bet, parlay or future line is emitted. Strategy rank and rewards remain false until every preregistered validation gate and the market-price profitability gates pass.",
        "- Manual review links point to official NCAA and DraftKings pages but were not fetched in this sandbox.",
        "",
    ]
    return "\n".join(lines)


def _fmt(value: Any, digits: int = 3) -> str:
    return "—" if value is None else f"{float(value):.{digits}f}"


def write_report_v2(report: dict[str, Any], output_path: str | Path = OUTPUT_PATH_V2,
                     markdown_path: str | Path = REPORT_PATH_V2) -> None:
    output_path = Path(output_path)
    markdown_path = Path(markdown_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown_v2(report), encoding="utf-8")
