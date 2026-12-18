"""Tests for the E8-01 research-only NCAAB line-origin harness."""
from __future__ import annotations

import json
import math
import tempfile
import unittest
from datetime import date
from pathlib import Path

from ncaab_lab.models import ModelUnavailable, measured_home_advantage, project_total_from_possessions
from ncaab_lab.player_estimator import project_team_points, redistribute_minutes
from ncaab_lab.player_logs import LoadedPlayerLogs, PlayerGame, load_verified_player_logs
from ncaab_lab.prereg import verify
from ncaab_lab.provenance import Game, LoadedResults, inspect_upcoming_rows, load_verified_results
from ncaab_lab.replay import PREREG_PATH, audit_home_court_measurement, walk_forward
from ncaab_lab.replay_v2 import PREREG_PATH_V2


HASH = "a" * 64
SCOREBOARD = "https://www.ncaa.com/scoreboard/basketball-men/d1/2026/10/01/all-conf"
GAMECENTER = "https://sdataprod.ncaa.com?meta=GetGamecenterGameById_web&id=test"
BOXSCORE = "https://sdataprod.ncaa.com?meta=NCAA_GetGamecenterBoxscoreBasketballById_web&id=test"


def source_row(game_id: str = "test-1", *, league: str = "ncaab_m", date_value: str = "2026-10-01",
               home: str = "Home", away: str = "Away", home_score: int = 70, away_score: int = 65) -> dict:
    return {
        "game_id": game_id,
        "date": date_value,
        "league": league,
        "status": "FINAL",
        "home_team": home,
        "away_team": away,
        "home_final": home_score,
        "away_final": away_score,
        "home_periods": [home_score // 2, home_score - home_score // 2],
        "away_periods": [away_score // 2, away_score - away_score // 2],
        "schedule_source": SCOREBOARD,
        "verified_source": GAMECENTER,
        "box_source_url": BOXSCORE,
        "retrieved_at": "2026-12-18T10:00:00Z",
        "scoreboard_retrieved_at": "2026-12-18T10:00:00Z",
        "box_retrieved_at": "2026-12-18T10:00:01Z",
        "scoreboard_sha256": HASH,
        "game_gql_sha256": "b" * 64,
        "box_sha256": "c" * 64,
        "verification": "three-source verified (scoreboard, gamecenter, linescores and boxscore agree)",
    }


def game(game_id: str, day: str, home: str, away: str, home_score: int, away_score: int,
         *, league: str = "ncaab_m") -> Game:
    return Game(
        league=league,
        date=date.fromisoformat(day),
        game_id=game_id,
        home_team=home,
        away_team=away,
        home_score=home_score,
        away_score=away_score,
        schedule_source=SCOREBOARD,
        verified_source=GAMECENTER + "&game=" + game_id,
        box_source_url=BOXSCORE + "&game=" + game_id,
        retrieved_at="2026-12-18T10:00:00Z",
        scoreboard_sha256=HASH,
        game_gql_sha256="b" * 64,
        box_sha256="c" * 64,
    )


def loaded(games: list[Game]) -> LoadedResults:
    return LoadedResults(
        games=games,
        artifact_sha256=HASH,
        generated_at="2026-12-18T10:00:00Z",
        accepted_counts={"ncaab_m": sum(g.league == "ncaab_m" for g in games),
                         "ncaab_w": sum(g.league == "ncaab_w" for g in games)},
        rejected_rows=[],
        nonbasketball_rows=0,
        source_urls={"ncaab_m": [SCOREBOARD], "ncaab_w": [SCOREBOARD]},
    )


class ProvenanceTests(unittest.TestCase):
    def test_loader_accepts_only_complete_official_final_rows(self):
        good = source_row()
        bad = source_row("bad", date_value="2026-10-02")
        bad["schedule_source"] = "https://unofficial.example/scoreboard"
        document = {"schema": "ncaa_results_web/v1", "generated_at": "2026-12-18T10:00:00Z",
                    "rows": [good, bad]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.json"
            path.write_text(json.dumps(document))
            result = load_verified_results(path)
        self.assertEqual(len(result.games), 1)
        self.assertEqual(result.rejected_rows, [{"row": "bad", "reason": "nonofficial_or_missing_schedule_source"}])
        self.assertEqual(result.accepted_counts["ncaab_m"], 1)
        self.assertEqual(len(result.artifact_sha256), 64)

    def test_period_scores_must_sum_to_final(self):
        bad = source_row()
        bad["home_periods"] = [1, 2]
        document = {"schema": "ncaa_results_web/v1", "generated_at": "2026-12-18T10:00:00Z",
                    "rows": [bad]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.json"
            path.write_text(json.dumps(document))
            with self.assertRaisesRegex(ValueError, "no provenance-valid"):
                load_verified_results(path)

    def test_upcoming_schedule_requires_row_timestamp_and_hash(self):
        doc = {"upcoming": [{"league": "ncaab_m", "game_id": "123", "date": "2026-12-18",
                              "source_url": SCOREBOARD, "status_text": "pre"}]}
        result = inspect_upcoming_rows(doc)
        self.assertFalse(result["publishable"])
        self.assertEqual(result["accepted"], 0)
        self.assertEqual(result["rejected"], 1)

    def test_frozen_preregistration_hash_verifies(self):
        record = verify(PREREG_PATH)
        self.assertTrue(record["ok"])
        self.assertEqual(record["strategy_id"], "ncaab_game_lines_v1")
        self.assertEqual(len(record["sha256"]), 64)
        record_v2 = verify(PREREG_PATH_V2)
        self.assertTrue(record_v2["ok"])
        self.assertEqual(record_v2["strategy_id"], "ncaab_game_lines_v2")


class ModelTests(unittest.TestCase):
    def test_home_rate_audit_flags_unidentified_venue_effect(self):
        games = [
            game("g1", "2026-10-01", "A", "B", 70, 60),
            game("g2", "2026-10-02", "C", "D", 55, 60),
        ]
        document = {"rows": [source_row(), source_row("g2", date_value="2026-10-02", home_score=55,
                                                         away_score=60)]}
        predictions = [
            {"league": "ncaab_m", "game_date": "2026-10-03", "measured_home_advantage_points": 10.0},
            {"league": "ncaab_m", "game_date": "2026-10-04", "measured_home_advantage_points": 20.0},
        ]
        item = audit_home_court_measurement(document, loaded(games), predictions)["ncaab_m"]
        self.assertEqual(item["raw_home_designated_win_rate_all_archive"], 0.5)
        self.assertEqual(item["venue_or_neutral_fields_seen"], [])
        self.assertEqual(item["prior_mapped_offset_first_oos_points"], 10.0)
        self.assertEqual(item["prior_mapped_offset_min_points"], 10.0)
        self.assertEqual(item["prior_mapped_offset_max_points"], 20.0)
        self.assertFalse(item["full_archive_summary_used_as_model_input"])
        self.assertEqual(item["status"], "UNIDENTIFIED_VENUE_EFFECT_NO_NEUTRAL_SITE_FIELD")

    def test_home_advantage_is_derived_from_measured_home_rate(self):
        history = [
            game("1", "2026-10-01", "A", "B", 70, 60),
            game("2", "2026-10-02", "C", "D", 55, 60),
            game("3", "2026-10-03", "B", "C", 62, 65),
            game("4", "2026-10-04", "D", "A", 70, 65),
            game("5", "2026-10-05", "A", "C", 80, 74),
        ]
        hca = measured_home_advantage(history, min_games=5)
        self.assertAlmostEqual(hca.measured_home_win_rate, 0.6)
        expected = hca.logistic_scale_points * math.log(0.6 / 0.4)
        self.assertAlmostEqual(hca.home_advantage_points, expected)

    def test_home_advantage_refuses_boundary_rate(self):
        history = [game(str(i), f"2026-10-{i+1:02d}", f"H{i}", f"A{i}", 70 + i, 60)
                   for i in range(5)]
        with self.assertRaisesRegex(ModelUnavailable, "boundary"):
            measured_home_advantage(history, min_games=5)

    def test_total_requires_possessions_and_both_ppp_values(self):
        value = project_total_from_possessions(shared_possessions=70, home_points_per_possession=1.05,
                                               away_points_per_possession=0.95)
        self.assertAlmostEqual(value, 140.0)
        with self.assertRaisesRegex(ModelUnavailable, "required"):
            project_total_from_possessions(shared_possessions=None, home_points_per_possession=1.0,
                                           away_points_per_possession=1.0)

    def test_same_date_results_never_leak_into_a_prediction(self):
        historical = [
            game("g1", "2026-10-01", "A", "B", 70, 60),
            game("g2", "2026-10-02", "C", "D", 55, 60),
            game("g3", "2026-10-03", "B", "C", 62, 65),
            game("g4", "2026-10-04", "D", "A", 70, 65),
        ]
        same_day_1 = game("g5", "2026-10-05", "A", "B", 80, 74)
        same_day_2 = game("g6", "2026-10-05", "C", "D", 63, 69)
        first = walk_forward(loaded(historical + [same_day_1, same_day_2]), min_prior_games=4,
                             min_team_games=1, prior_games=5, iterations=8)
        changed_same_day_2 = game("g6", "2026-10-05", "C", "D", 100, 40)
        second = walk_forward(loaded(historical + [same_day_1, changed_same_day_2]), min_prior_games=4,
                              min_team_games=1, prior_games=5, iterations=8)
        def record(result):
            return next(row for row in result["walk_forward_predictions"] if row["game_id"] == "g5")
        a, b = record(first), record(second)
        self.assertEqual(a["history_max_date"], "2026-10-04")
        self.assertEqual(a["spread_estimate_home_minus_away_model_a"],
                         b["spread_estimate_home_minus_away_model_a"])
        self.assertEqual(a["spread_estimate_home_minus_away_model_b"],
                         b["spread_estimate_home_minus_away_model_b"])
        self.assertFalse(a["bet_eligible"])
        self.assertIsNone(a["total_projection"])
        self.assertTrue(all(a["source_urls"].values()))

    def test_replay_never_claims_profit_or_reward_eligibility_without_quotes(self):
        games = [
            game("g1", "2026-10-01", "A", "B", 70, 60),
            game("g2", "2026-10-02", "C", "D", 55, 60),
            game("g3", "2026-10-03", "B", "C", 62, 65),
            game("g4", "2026-10-04", "D", "A", 70, 65),
            game("g5", "2026-10-05", "A", "B", 80, 74),
        ]
        result = walk_forward(loaded(games), min_prior_games=4, min_team_games=1, iterations=8)
        self.assertEqual(result["decision"], "NO_BET")
        self.assertTrue(all(not row["bet_eligible"] and not row["reward_eligible"]
                            for row in result["leaderboard"]))


class PlayerRotationTests(unittest.TestCase):
    def _boxscore_logs(self, games):
        rows_by_team_game = {}
        clean_games = set()
        home_points = [12, 10, 9, 8, 7, 6, 6, 6, 6]
        home_minutes = [32, 30, 28, 24, 20, 18, 16, 16, 16]
        away_points = [12, 12, 12, 12, 12]
        away_minutes = [40, 40, 40, 40, 40]
        for g in games:
            clean_games.add((g.league, g.game_id))
            home_rows = [PlayerGame(g.league, g.date, g.game_id, g.home_team, g.away_team,
                                    f"H{i}", home_minutes[i], home_points[i], g.box_source_url, g.box_sha256)
                         for i in range(9)]
            away_rows = [PlayerGame(g.league, g.date, g.game_id, g.away_team, g.home_team,
                                    f"A{i}", away_minutes[i], away_points[i], g.box_source_url, g.box_sha256)
                         for i in range(5)]
            rows_by_team_game[(g.league, g.game_id, g.home_team)] = home_rows
            rows_by_team_game[(g.league, g.game_id, g.away_team)] = away_rows
        return LoadedPlayerLogs(
            rows_by_team_game=rows_by_team_game,
            clean_games=clean_games,
            artifact_sha256=HASH,
            files_scanned=1,
            rows_scanned=sum(len(v) for v in rows_by_team_game.values()),
            rows_source_matched=sum(len(v) for v in rows_by_team_game.values()),
            clean_team_games=len(clean_games) * 2,
            rejected_rows={},
            rejected_game_samples=[],
            official_source_urls={"ncaab_m": [BOXSCORE], "ncaab_w": []},
        )

    def test_player_logs_must_match_boxscore_hash_and_final_points(self):
        result_row = source_row(home_score=70, away_score=65)
        result_row["home_team"] = "Home "
        result_row["away_team"] = "Away "
        document = {"schema": "ncaa_results_web/v1", "generated_at": "2026-12-18T10:00:00Z",
                    "rows": [result_row]}
        with tempfile.TemporaryDirectory() as tmp:
            result_path = Path(tmp) / "results.json"
            result_path.write_text(json.dumps(document))
            results = load_verified_results(result_path)
            log_root = Path(tmp) / "logs"
            league_dir = log_root / "ncaab_m"
            league_dir.mkdir(parents=True)
            player_rows = []
            for side, points, team, opponent in (
                ("home", [14] * 5, "Home", "Away"),
                ("away", [13] * 5, "Away", "Home"),
            ):
                for index, value in enumerate(points):
                    player_rows.append({
                        "league": "ncaab_m", "date": "2026-10-01", "game_id": "test-1",
                        "team": team + " ", "opponent": opponent + " ", "player": f"{side}{index}",
                        "minutes": 40, "points": value, "source_url": BOXSCORE,
                        "source_sha256": "c" * 64, "retrieved_at": "2026-12-18T10:00:01Z",
                    })
            (league_dir / "2026-10-01.jsonl").write_text("".join(json.dumps(row) + "\n" for row in player_rows))
            loaded_logs = load_verified_player_logs(log_root, results.games)
            self.assertIn(("ncaab_m", "test-1"), loaded_logs.clean_games)
            self.assertEqual(loaded_logs.clean_team_games, 2)

            player_rows[0]["points"] = 13
            (league_dir / "2026-10-01.jsonl").write_text("".join(json.dumps(row) + "\n" for row in player_rows))
            rejected = load_verified_player_logs(log_root, results.games)
            self.assertNotIn(("ncaab_m", "test-1"), rejected.clean_games)
            self.assertGreater(rejected.rejected_rows.get("player_points_do_not_sum_to_official_finals", 0), 0)

    def test_rotation_minutes_are_redistributed_only_across_remaining_players(self):
        base = {f"P{i}": float(40 - i) for i in range(9)}
        allocations = redistribute_minutes(base, out_players={"P0"}, team_minutes=200)
        self.assertNotIn("P0", allocations)
        self.assertAlmostEqual(sum(allocations.values()), 200)
        self.assertTrue(all(value > 0 for value in allocations.values()))
        with self.assertRaisesRegex(ModelUnavailable, "fewer than five"):
            redistribute_minutes({f"P{i}": 1.0 for i in range(5)}, out_players={"P0"}, team_minutes=200)

    def test_rotation_projection_uses_observed_minutes_and_exposes_top8_replacement(self):
        games = [
            game("h1", "2026-10-01", "Home", "Away1", 70, 60),
            game("h2", "2026-10-02", "Home", "Away2", 70, 60),
            game("h3", "2026-10-03", "Home", "Away3", 70, 60),
        ]
        logs = self._boxscore_logs(games)
        projection = project_team_points("Home", games, logs, before_date=date(2026, 10, 4))
        self.assertAlmostEqual(projection.observed_team_minutes_target, 200)
        self.assertAlmostEqual(sum(projection.projected_minutes.values()), 200)
        self.assertGreater(projection.top8_minute_share, 0.8)
        self.assertGreater(projection.replacement_minute_share, 0)
        self.assertEqual(projection.availability_status, "NOT_VERIFIED_NO_INJURY_FEED")
        with self.assertRaisesRegex(ModelUnavailable, "OUT players require"):
            project_team_points("Home", games, logs, before_date=date(2026, 10, 4),
                                out_players={"H0"})
        with_out = project_team_points("Home", games, logs, before_date=date(2026, 10, 4),
                                       out_players={"H0"}, availability_verified=True)
        self.assertNotIn("H0", with_out.projected_minutes)
        self.assertAlmostEqual(sum(with_out.projected_minutes.values()), 200)
        self.assertGreater(with_out.redistributed_minutes, 0)


if __name__ == "__main__":
    unittest.main()
