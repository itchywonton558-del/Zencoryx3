"""Tests for pipeline/collectors/nba_cdn.py (mocked, no network)."""
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pipeline.collectors.base import Fetch
from pipeline.collectors.nba_cdn import parse_final_games, verify_box, run as nba_run


def _schedule_body():
    return json.dumps({
        "meta": {"time": "2026-12-17T00:00:00Z"},
        "leagueSchedule": {
            "seasonYear": "2026-27",
            "gameDates": [
                {"games": [
                    {"gameId": "0022600001", "gameStatus": 3, "gameDateEst": "2026-12-16",
                     "gameLabel": "NBA", "awayTeam": {"teamTricode": "LAL", "score": 100},
                     "homeTeam": {"teamTricode": "BOS", "score": 105}},
                    {"gameId": "0022600002", "gameStatus": 1, "gameDateEst": "2026-12-17",
                     "gameLabel": "NBA", "awayTeam": {"teamTricode": "GSW", "score": 0},
                     "homeTeam": {"teamTricode": "DEN", "score": 0}},
                ]}
            ],
        },
    }).encode()


def _box_body():
    return json.dumps({
        "game": {
            "gameStatus": 3,
            "homeTeam": {"teamTricode": "BOS", "score": 105,
                         "periods": [{"score": 25, "periodType": "REGULAR"},
                                     {"score": 30, "periodType": "REGULAR"},
                                     {"score": 25, "periodType": "REGULAR"},
                                     {"score": 25, "periodType": "REGULAR"}]},
            "awayTeam": {"teamTricode": "LAL", "score": 100,
                         "periods": [{"score": 20, "periodType": "REGULAR"},
                                     {"score": 28, "periodType": "REGULAR"},
                                     {"score": 24, "periodType": "REGULAR"},
                                     {"score": 28, "periodType": "REGULAR"}]},
        }
    }).encode()


def test_parse_final_games_only_final():
    sched = json.loads(_schedule_body())
    finals = parse_final_games(sched)
    assert len(finals) == 1
    assert finals[0]["game_id"] == "0022600001"
    assert finals[0]["away_score"] == 100


def test_verify_box_ok():
    game = {"home_team": "BOS", "away_team": "LAL", "home_score": 105, "away_score": 100}
    box = json.loads(_box_body())
    ok, extra, reason = verify_box(game, box)
    assert ok, reason
    assert extra["home_periods"] == "25-30-25-25"


def test_verify_box_score_mismatch():
    game = {"home_team": "BOS", "away_team": "LAL", "home_score": 999, "away_score": 100}
    box = json.loads(_box_body())
    ok, _, reason = verify_box(game, box)
    assert not ok
    assert "mismatch" in reason


def test_verify_box_period_sum():
    game = {"home_team": "BOS", "away_team": "LAL", "home_score": 105, "away_score": 100}
    box = json.loads(_box_body())
    box["game"]["homeTeam"]["periods"][0]["score"] = 1  # breaks sum
    ok, _, reason = verify_box(game, box)
    assert not ok
    assert "sum" in reason


def test_run_fail_closed_on_network_error(tmp_path, monkeypatch):
    import pipeline.collectors.nba_cdn as mod
    monkeypatch.setattr(mod, "RESULTS_PATH", str(tmp_path / "nba_results.json"))
    monkeypatch.setattr(mod, "FLAGS_PATH", str(tmp_path / "nba_flags.jsonl"))
    monkeypatch.setattr(mod, "FETCH_LOG", str(tmp_path / "nba_fetch_log.jsonl"))

    def fake_fetch(url):
        return Fetch(url=url, ok=False, error="network down", error_kind="network")

    summary = nba_run(fetch_fn=fake_fetch, sleep_fn=lambda s: None)
    assert summary["new_verified"] == 0
    assert "network down" in summary["error"]
    # Cache file still written (empty rows), never a fake row
    data = json.load(open(tmp_path / "nba_results.json"))
    assert data["rows"] == []


def test_run_writes_verified_row(tmp_path, monkeypatch):
    import pipeline.collectors.nba_cdn as mod
    monkeypatch.setattr(mod, "RESULTS_PATH", str(tmp_path / "nba_results.json"))
    monkeypatch.setattr(mod, "FLAGS_PATH", str(tmp_path / "nba_flags.jsonl"))
    monkeypatch.setattr(mod, "FETCH_LOG", str(tmp_path / "nba_fetch_log.jsonl"))

    def fake_fetch(url):
        if "scheduleLeagueV2" in url:
            return Fetch(url=url, ok=True, status=200,
                         retrieved_at="2026-12-17T00:00:00Z", sha256="abc123",
                         body=_schedule_body())
        return Fetch(url=url, ok=True, status=200,
                     retrieved_at="2026-12-17T00:00:00Z", sha256="def456",
                     body=_box_body())

    summary = nba_run(
        fetch_fn=fake_fetch,
        sleep_fn=lambda s: None,
        now_fn=lambda: datetime(2026, 12, 17, tzinfo=timezone.utc),
    )
    assert summary["new_verified"] == 1
    assert summary["schedule_fresh"] is True
    data = json.load(open(tmp_path / "nba_results.json"))
    assert len(data["rows"]) == 1
    assert data["rows"][0]["verification"] == "two-source verified"
    assert data["rows"][0]["schedule_sha256"] == "abc123"


def test_run_still_rejects_a_stale_schedule_with_injected_clock(tmp_path, monkeypatch):
    import pipeline.collectors.nba_cdn as mod
    monkeypatch.setattr(mod, "RESULTS_PATH", str(tmp_path / "nba_results.json"))
    monkeypatch.setattr(mod, "FLAGS_PATH", str(tmp_path / "nba_flags.jsonl"))
    monkeypatch.setattr(mod, "FETCH_LOG", str(tmp_path / "nba_fetch_log.jsonl"))
    calls = []

    def fake_fetch(url):
        calls.append(url)
        if "scheduleLeagueV2" in url:
            return Fetch(url=url, ok=True, status=200,
                         retrieved_at="2026-12-17T00:00:00Z", sha256="abc123",
                         body=_schedule_body())
        return Fetch(url=url, ok=True, status=200,
                     retrieved_at="2026-12-17T00:00:00Z", sha256="def456",
                     body=_box_body())

    summary = nba_run(
        fetch_fn=fake_fetch,
        sleep_fn=lambda s: None,
        now_fn=lambda: datetime(2026, 12, 18, 13, tzinfo=timezone.utc),
    )
    assert summary["new_verified"] == 0
    assert summary["schedule_fresh"] is False
    assert "stale" in summary["error"]
    assert calls == [mod.SCHEDULE_URL]  # no boxscore request after the gate fails
    assert json.load(open(tmp_path / "nba_results.json"))["rows"] == []
