"""Tests for pipeline/collectors/ncaa_web.py (24596-2).

Structure-sensitive parser tests run against the verbatim captures committed
under data/verification/ncaa_raw/ (produced by the collector's --shapes mode
on a runner, capture 2026-12-18T03:27Z). Values asserted from fixtures were
read from those captures — nothing here invents markup or numbers.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline.collectors import ncaa_web

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "verification" / "ncaa_raw"
SHAPES = ROOT / "data" / "verification" / "ncaa_shapes.json"

SCOREBOARD_FIXTURES = sorted(RAW.glob("*_scoreboard*.html"))
BOXSCORE_FIXTURES = sorted(RAW.glob("*_boxscore_*.html"))
GAME_FIXTURES = [p for p in sorted(RAW.glob("*.html"))
                 if "_scoreboard" not in p.name and "_boxscore" not in p.name]


# ------------------------------------------------------------------ url builders
def test_scoreboard_url_matches_observed_pattern():
    url = ncaa_web.scoreboard_url("ncaab_m", "2026-12-17")
    assert url == "https://www.ncaa.com/scoreboard/basketball-men/d1/2026/12/17/all-conf"
    assert ncaa_web.scoreboard_url("ncaaf", "2026-12-18") == (
        "https://www.ncaa.com/scoreboard/football/fbs/2026/12/18/all-conf"
    )


def test_game_url():
    assert ncaa_web.game_url("6654947") == "https://www.ncaa.com/game/6654947"
    assert ncaa_web.game_url("6654947", "boxscore") == (
        "https://www.ncaa.com/game/6654947/boxscore"
    )


def test_leagues_cover_brief():
    assert set(ncaa_web.LEAGUES) == {"ncaab_m", "ncaab_w", "ncaaf"}


# --------------------------------------------------------------- json island parse
def test_extract_drupal_settings_requires_observed_island():
    assert ncaa_web.extract_drupal_settings("<html>no island</html>") == {}
    html = ('<script type="application/json" data-drupal-selector="drupal-settings-json">'
            '{"scoreboard": {"initialGames": []}}</script>')
    assert ncaa_web.extract_drupal_settings(html)["scoreboard"]["initialGames"] == []


@pytest.mark.skipif(not SCOREBOARD_FIXTURES,
                    reason="no verbatim scoreboard capture yet (run --shapes on a runner)")
def test_scoreboard_fixture_island_parses_games():
    # Values below are read from the committed capture (2026-12-18T03:27Z):
    # ncaab_m bare page embeds 18 initialGames (9 I / 8 P / 1 F).
    parsed = 0
    finals_seen = 0
    for fx in SCOREBOARD_FIXTURES:
        html = fx.read_text(encoding="utf-8", errors="ignore")
        entries = ncaa_web.parse_scoreboard(html)
        assert entries, f"{fx.name}: island must yield games (observed on all 3 leagues)"
        parsed += len(entries)
        for e in entries:
            assert e["game_id"].isdigit()
            assert e["url_path"] == f"/game/{e['game_id']}"  # observed key shape
            assert e["state"] in ("F", "P", "I")             # observed states
            if e["is_final"]:
                # observed: finished games carry both teams + integer scores
                assert e["home_team"] and e["away_team"]
                assert isinstance(e["home_score"], int)
                assert isinstance(e["away_score"], int)
                assert e["status_text"]
                finals_seen += 1
            else:
                # observed: pregame playoff bowls list only the seeded team
                # (opponent TBA) and carry score null — never coerced
                assert e["home_team"] or e["away_team"]
                assert e["home_score"] is None or isinstance(e["home_score"], int)
                assert e["away_score"] is None or isinstance(e["away_score"], int)
    assert parsed >= 18, "observed captures hold dozens of games in total"
    assert finals_seen >= 1, "observed captures include finished games"


@pytest.mark.skipif(not SCOREBOARD_FIXTURES,
                    reason="no verbatim scoreboard capture yet")
def test_scoreboard_fixture_final_entry_values_match_capture():
    # Read directly from the ncaab_m bare capture: IU Indy (home) 122,
    # Judson (IL) (away) 61, contestId 6652630, gameState F, startDate
    # 12/17/2026 — asserted here so a parser regression cannot drift.
    fx = next((p for p in SCOREBOARD_FIXTURES if p.name == "ncaab_m_scoreboard.html"), None)
    if fx is None:
        pytest.skip("ncaab_m_scoreboard.html not present")
    entries = ncaa_web.parse_scoreboard(fx.read_text(encoding="utf-8", errors="ignore"))
    row = next((e for e in entries if e["game_id"] == "6652630"), None)
    assert row is not None, "observed contest 6652630 must parse"
    assert row["is_final"] is True
    assert row["home_team"] == "IU Indy" and row["home_score"] == 122
    assert row["away_team"] == "Judson (IL)" and row["away_score"] == 61
    assert row["start_date"] == "12/17/2026"
    assert ncaa_web._date_from_entry(row, "fallback") == "2026-12-17"


def test_date_from_entry_falls_back_never_guesses():
    assert ncaa_web._date_from_entry({"start_date": "garbage"}, "2026-12-01") == "2026-12-01"
    assert ncaa_web._date_from_entry({}, "") == ""


# ------------------------------------------------------------------ table parsing
def _tables(rows: list[list[str]]) -> list[dict]:
    return [{"raw": "", "rows": rows}]


def test_parse_period_table_two_halves():
    rows = [
        ["", "1", "2"],
        ["Grambling", "32", "32", "64"],
        ["Duke", "49", "50", "99"],
    ]
    away, home, ot = ncaa_web.parse_period_table(_tables(rows))
    assert away == [32, 32]
    assert home == [49, 50]
    assert sum(away) == 64 and sum(home) == 99


def test_parse_player_box_requires_name_min_pts_header():
    rows = [
        ["NO", "Name", "POS", "MIN", "FGM-A", "3PM-A", "FTM-A", "OREB", "REB",
         "AST", "ST", "BLK", "TO", "PF", "PTS"],
        ["43", "Isaiah Howard", "G", "33.8", "6-16", "2-6", "2-3", "0", "4",
         "7", "1", "1", "4", "0", "16"],
        ["Total", "24-58", "5-17", "11-13", "9", "25", "10", "4", "3", "13", "28", "64"],
    ]
    out = ncaa_web.parse_player_box(_tables(rows))
    assert len(out) == 1
    assert out[0]["player"] == "Isaiah Howard"
    assert out[0]["points"] == 16.0
    assert out[0]["assists"] == 7.0
    assert out[0]["rebounds"] == 4.0


def test_parse_player_box_ignores_tables_without_header():
    rows = [["Team", "1", "2"], ["Grambling", "32", "32"]]
    assert ncaa_web.parse_player_box(_tables(rows)) == []


# ------------------------------------------------------- fixture-driven (observed)
@pytest.mark.skipif(not GAME_FIXTURES,
                    reason="no verbatim game-page capture yet (run --shapes on a runner)")
def test_game_page_fixture_period_table_parses():
    for fx in GAME_FIXTURES:
        html = fx.read_text(encoding="utf-8", errors="ignore")
        tables = ncaa_web.extract_tables(html)
        if not tables:
            continue
        away, home, ot = ncaa_web.parse_period_table(tables)
        if away is None:
            continue  # not every page carries the period table
        assert sum(away) > 0 and sum(home) > 0
        # observed capture: each team's periods sum to its final (e.g. game
        # 6654947: Grambling 32+32=64, Duke 49+50=99)
        assert all(p >= 0 for p in away + home)
        return
    pytest.skip("no period table found in captured game pages")


@pytest.mark.skipif(not BOXSCORE_FIXTURES and not GAME_FIXTURES,
                    reason="no verbatim boxscore capture yet")
def test_boxscore_fixture_parses_player_table():
    # Basketball boxes carry Name/MIN/PTS (observed); football headers are
    # accepted for recognition but player-row extraction for football lands
    # with the NFL/NCAAF log task after its own verbatim capture.
    files = BOXSCORE_FIXTURES + GAME_FIXTURES
    recognized = 0
    for fx in files:
        html = fx.read_text(encoding="utf-8", errors="ignore")
        tables = ncaa_web.extract_tables(html)
        if not tables:
            continue
        headers = [t["rows"][0] for t in tables if t.get("rows")]
        joined = " ".join(" ".join(h).upper() for h in headers)
        if "NAME" in joined and "PTS" in joined:
            recognized += 1
            rows = ncaa_web.parse_player_box(tables)
            assert rows, f"{fx.name}: Name/PTS header observed but no rows parsed"
            assert all(r.get("player") for r in rows)
    assert recognized >= 1, (
        "at least one captured page must expose the observed Name/MIN/PTS box header"
    )


@pytest.mark.skipif(not SHAPES.exists(), reason="shapes capture not committed yet")
def test_shapes_capture_records_provenance():
    doc = json.loads(SHAPES.read_text())
    assert doc["schema"] in ("ncaa_shapes/v1", "ncaa_shapes/v2")
    assert doc["captured_at"]
    assert len(doc["pages"]) == 3
    for p in doc["pages"]:
        assert p["league"] in ncaa_web.LEAGUES
        assert p["url"].startswith("https://www.ncaa.com/scoreboard/")
        if p.get("ok"):
            assert p["sha256"] and p["status"] == 200
            if doc["schema"] == "ncaa_shapes/v2":
                # observed: the island is present on every league page
                assert p.get("island", {}).get("initial_games", 0) >= 1
            else:
                assert "final_count" in p


# ------------------------------------------------------------------- fetch contract
def test_fetch_fail_closed_returns_error_not_raise():
    # _fetch must never raise: an unreachable endpoint yields an error record
    # with an empty body (fail-closed), never an empty-but-successful value.
    result = ncaa_web._fetch("http://127.0.0.1:1/", timeout=0.5)
    assert result["ok"] is False
    assert result["body"] == b""
    assert result["error"]


def test_date_range():
    assert ncaa_web._date_range("2026-12-17", "2026-12-19") == [
        "2026-12-17", "2026-12-18", "2026-12-19"]
    assert ncaa_web._date_range("2026-12-19", "2026-12-17") == [
        "2026-12-17", "2026-12-18", "2026-12-19"]
