"""Tests for pipeline/collectors/ncaa_web.py (24596-2).

Structure-sensitive tests run against verbatim captures under
data/verification/ncaa_raw/ (produced by --shapes on a runner). Small inline
payload dicts mirror key sets observed live on 2026-12-18 (game 6653164
Queens (NC) 89 @ Sacred Heart 85; football game 6679716 Tulsa 29 –
Kennesaw St. 23); the fixture tests pin the same shapes from the committed
captures. Nothing here invents markup or values.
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
GAME_GQL_FIXTURES = sorted(RAW.glob("*_gamegql_*.json"))
BOX_GQL_FIXTURES = sorted(RAW.glob("*_boxgql_*.json"))


# ------------------------------------------------------------------ url builders
def test_scoreboard_url_matches_observed_basketball_pattern():
    assert ncaa_web.scoreboard_url("ncaab_m", "2026-12-17") == (
        "https://www.ncaa.com/scoreboard/basketball-men/d1/2026/12/17/all-conf")
    assert ncaa_web.scoreboard_url("ncaab_w", "2026-12-18") == (
        "https://www.ncaa.com/scoreboard/basketball-women/d1/2026/12/18/all-conf")


def test_football_uses_bare_page_not_dated_url():
    # observed: football dated URLs answer 404; navigation is week-based
    # (/scoreboard/football/fbs/2026/P/all-conf), so coverage comes from the
    # bare current-week page filtered by each contest's startDate.
    urls = ncaa_web.league_scoreboard_urls("ncaaf", ["2026-12-17", "2026-12-18"])
    assert urls == [(ncaa_web.SCOREBOARD_BARE["ncaaf"], "")]
    mbb = ncaa_web.league_scoreboard_urls("ncaab_m", ["2026-12-17"])
    assert mbb == [(ncaa_web.scoreboard_url("ncaab_m", "2026-12-17"), "2026-12-17")]


def test_game_url():
    assert ncaa_web.game_url("6653164") == "https://www.ncaa.com/game/6653164"
    assert ncaa_web.game_url("6653164", "boxscore") == (
        "https://www.ncaa.com/game/6653164/boxscore")


def test_leagues_cover_brief():
    assert set(ncaa_web.LEAGUES) == {"ncaab_m", "ncaab_w", "ncaaf"}


# --------------------------------------------------------------- json island parse
def test_extract_drupal_settings_requires_observed_island():
    assert ncaa_web.extract_drupal_settings("<html>no island</html>") == {}
    html = ('<script type="application/json" data-drupal-selector="drupal-settings-json">'
            '{"scoreboard": {"initialGames": []}}</script>')
    assert ncaa_web.extract_drupal_settings(html)["scoreboard"]["initialGames"] == []


@pytest.mark.skipif(not SCOREBOARD_FIXTURES,
                    reason="no verbatim scoreboard capture yet (run --shapes)")
def test_scoreboard_fixture_island_parses_games():
    parsed = 0
    finals_seen = 0
    for fx in SCOREBOARD_FIXTURES:
        html = fx.read_text(encoding="utf-8", errors="ignore")
        entries = ncaa_web.parse_scoreboard(html)
        assert entries, f"{fx.name}: island must yield games (observed on all 3 leagues)"
        parsed += len(entries)
        for e in entries:
            assert e["game_id"].isdigit()
            assert e["url_path"] == f"/game/{e['game_id']}"   # observed key shape
            assert e["state"] in ("F", "P", "I")              # observed states
            assert e["home_team"] or e["away_team"]
            if e["is_final"]:
                assert isinstance(e["home_score"], int)
                assert isinstance(e["away_score"], int)
                assert e["status_text"]
                finals_seen += 1
            else:
                # observed: pregame playoff bowls list only the seeded team
                # (opponent TBA) and carry score null — never coerced
                assert e["home_score"] is None or isinstance(e["home_score"], int)
                assert e["away_score"] is None or isinstance(e["away_score"], int)
    assert parsed >= 18, "observed captures hold dozens of games in total"
    assert finals_seen >= 1, "observed captures include finished games"


@pytest.mark.skipif(not SCOREBOARD_FIXTURES,
                    reason="no verbatim scoreboard capture yet")
def test_scoreboard_fixture_final_entry_values_match_capture():
    # Read from the ncaab_m bare capture (2026-12-18T03:27Z): IU Indy (home)
    # 122, Judson (IL) (away) 61, contestId 6652630, state F, 12/17/2026.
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
    assert ncaa_web.date_from_entry(row) == "2026-12-17"


def test_date_from_entry_falls_back_never_guesses():
    assert ncaa_web.date_from_entry({"start_date": "garbage"}, "2026-12-01") == "2026-12-01"
    assert ncaa_web.date_from_entry({}, "") == ""


# ------------------------------------------------------------------- graphql (observed)
def test_gql_url_matches_site_builder_format():
    # gc-game.min.js builds:
    #   host + "?meta=" + meta + '&extensions={"persistedQuery":{"version":1,
    #   "sha256Hash":"<hash>"}}&variables=' + JSON.stringify(variables)
    url = ncaa_web.gql_url(
        "https://sdataprod.ncaa.com", "GetGamecenterGameById_web",
        "2c2e7edcfaa2d5b13f0f52b5bb0cd33e4d5c851f43f16042a521c09ce49f04b6",
        {"id": "6653164"})
    assert url.startswith("https://sdataprod.ncaa.com?meta=GetGamecenterGameById_web")
    assert "persistedQuery" in url and "version" in url
    assert "2c2e7edcfaa2d5b13f0f52b5bb0cd33e4d5c851f43f16042a521c09ce49f04b6" in url
    # variables round-trip after percent-decoding (observed call shape)
    decoded = urllib_parse_unquote(url.split("variables=")[1])
    assert json.loads(decoded) == {"id": "6653164"}


def urllib_parse_unquote(s: str) -> str:
    import urllib.parse
    return urllib.parse.unquote(s)


def test_gql_fetch_fail_closed_on_bad_json():
    def fake_fetch(url, **kw):
        return {"url": url, "final_url": url, "ok": True, "status": 200,
                "retrieved_at": "2026-12-18T00:00:00Z", "sha256": "ab",
                "content_length": 3, "body": b"not json", "error": "",
                "error_kind": "", "elapsed_ms": 1}
    out = ncaa_web.gql_fetch("https://host", "Meta_web", "hash", {"id": "1"},
                             fetch_fn=fake_fetch)
    assert out["ok"] is False and out["error"] == "invalid JSON"
    assert out["payload"] is None


def test_gql_fetch_fail_closed_on_graphql_errors():
    def fake_fetch(url, **kw):
        body = json.dumps({"errors": [{"message": "PersistedQueryNotFound"}]}).encode()
        return {"url": url, "final_url": url, "ok": True, "status": 200,
                "retrieved_at": "2026-12-18T00:00:00Z", "sha256": "ab",
                "content_length": len(body), "body": body, "error": "",
                "error_kind": "", "elapsed_ms": 1}
    out = ncaa_web.gql_fetch("https://host", "Meta_web", "hash", {"id": "1"},
                             fetch_fn=fake_fetch)
    assert out["ok"] is False and "PersistedQueryNotFound" in out["error"]


# ------------------------------------------------- gamecenter + box payload parsing
def _observed_gamecenter_shape() -> dict:
    # Mirrors the observed data.contests[0] for game 6653164 (2026-12-18 read).
    return {"data": {"contests": [{
        "id": "6653164", "gameState": "F", "finalMessage": "FINAL",
        "currentPeriod": "FINAL", "sportCode": "MBB", "startTimeEpoch": 1797264000,
        "linescores": [{"period": "1", "home": "34", "visit": "37"},
                       {"period": "2", "home": "51", "visit": "52"}],
        "teams": [
            {"isHome": True, "nameShort": "Sacred Heart", "score": 85},
            {"isHome": False, "nameShort": "Queens (NC)", "score": 89},
        ],
    }]}}


def test_parse_gamecenter_observed_shape():
    gc = ncaa_web.parse_gamecenter(_observed_gamecenter_shape())
    assert gc["contest_id"] == "6653164"
    assert gc["is_final"] is True
    assert gc["home_team"] == "Sacred Heart" and gc["home_score"] == 85
    assert gc["away_team"] == "Queens (NC)" and gc["away_score"] == 89
    assert sum(ls["home"] for ls in gc["linescores"]) == 85   # 34+51
    assert sum(ls["visit"] for ls in gc["linescores"]) == 89  # 37+52


def test_parse_gamecenter_empty_is_none():
    assert ncaa_web.parse_gamecenter({"data": {"contests": []}}) is None
    assert ncaa_web.parse_gamecenter(None) is None


def _observed_box_basketball_shape() -> dict:
    # Mirrors observed data.boxscore for game 6653164 (field set only).
    return {"data": {"boxscore": {
        "contestId": 6653164, "status": "F", "sportCode": "MBB",
        "teams": [{"teamId": 2632, "nameShort": "Sacred Heart", "isHome": True},
                  {"teamId": 1757, "nameShort": "Queens (NC)", "isHome": False}],
        "teamBoxscore": [
            {"teamId": 2632,
             "playerStats": [{"firstName": "Abdou", "lastName": "Yadd",
                              "number": 13, "position": "F",
                              "minutesPlayed": "32.5", "points": "27",
                              "totalRebounds": "5", "assists": "0",
                              "turnovers": "1", "steals": "1",
                              "blockedShots": "0", "fieldGoalsMade": "10",
                              "fieldGoalsAttempted": "16",
                              "threePointsMade": "5", "threePointsAttempted": "9",
                              "freeThrowsMade": "2", "freeThrowsAttempted": "3",
                              "starter": True}],
             "teamStats": {"points": "85"}},
            {"teamId": 1757, "playerStats": [], "teamStats": {"points": "89"}},
        ],
    }}}


def test_parse_boxscore_and_basketball_players_observed_shape():
    box = ncaa_web.parse_boxscore(_observed_box_basketball_shape())
    assert box["contest_id"] == "6653164"
    assert box["status"] == "F"
    teams = {b["team"]: b for b in box["team_boxes"]}
    assert teams["Sacred Heart"]["team_points"] == 85
    assert teams["Queens (NC)"]["team_points"] == 89
    rows = ncaa_web.basketball_player_rows(box)
    assert len(rows) == 1
    r = rows[0]
    assert r["player"] == "Abdou Yadd"
    assert r["team"] == "Sacred Heart" and r["opponent"] == "Queens (NC)"
    assert r["minutes"] == 32.5 and r["points"] == 27.0
    assert r["rebounds"] == 5.0 and r["assists"] == 0.0


def _observed_box_football_shape() -> dict:
    # Mirrors observed data.boxscore for game 6679716 (category-tagged rows).
    return {"data": {"boxscore": {
        "contestId": 6679716, "status": "F", "sportCode": "MFB",
        "teams": [{"teamId": 1353, "nameShort": "Tulsa", "isHome": True},
                  {"teamId": 51305, "nameShort": "Kennesaw St.", "isHome": False}],
        "teamBoxscore": [
            {"teamId": 1353, "playerStats": [
                {"firstName": "DEXTER", "lastName": "WILLIAMS II", "number": 5,
                 "category": "passing", "passingYards": "249",
                 "passingCompletions": "17", "passingAttempts": "31",
                 "passingTDs": "2", "passingInterceptions": "0"},
                {"firstName": "DAMARI", "lastName": "ALSTON", "number": 6,
                 "category": "rushing", "rushingYards": "78",
                 "rushingAttempts": "14", "rushingTDs": "2"},
                {"firstName": "JIMMY", "lastName": "CALLOWAY", "number": 7,
                 "category": "receiving", "receivingYards": "100",
                 "receivingReceptions": "4", "receivingTDs": "1"},
                {"firstName": "MAX", "lastName": "TULEN", "number": 29,
                 "category": "punting", "puntingPunts": "4",
                 "puntingYards": "169"},
            ], "teamStats": None},
            {"teamId": 51305, "playerStats": [], "teamStats": None},
        ],
    }}}


def test_football_player_rows_observed_categories():
    box = ncaa_web.parse_boxscore(_observed_box_football_shape())
    rows = ncaa_web.football_player_rows(box)
    # punting row is not a prop input and must be skipped (observed rule)
    assert len(rows) == 3
    by_cat = {r["stat_category"]: r for r in rows}
    p = by_cat["passing"]
    assert p["player"] == "DEXTER WILLIAMS II"
    assert p["passing_yards"] == 249.0 and p["team"] == "Tulsa"
    assert p["opponent"] == "Kennesaw St."
    assert by_cat["rushing"]["rushing_yards"] == 78.0
    assert by_cat["receiving"]["receiving_yards"] == 100.0
    assert by_cat["receiving"]["receptions"] == 4.0


def test_player_rows_for_dispatch_by_sport():
    bb = ncaa_web.parse_boxscore(_observed_box_basketball_shape())
    fb = ncaa_web.parse_boxscore(_observed_box_football_shape())
    assert ncaa_web.player_rows_for(bb)[0]["points"] == 27.0
    assert ncaa_web.player_rows_for(fb)[0]["stat_category"] in (
        "passing", "rushing", "receiving")
    unknown = {"sport_code": "XYZ", "team_boxes": []}
    assert ncaa_web.player_rows_for(unknown) == []


# ------------------------------------------------------- fixture-driven (observed)
@pytest.mark.skipif(not GAME_GQL_FIXTURES,
                    reason="no verbatim gamecenter payload yet (run --shapes)")
def test_gamecenter_fixture_parses_and_sums():
    for fx in GAME_GQL_FIXTURES:
        payload = json.loads(fx.read_text(encoding="utf-8", errors="ignore"))
        gc = ncaa_web.parse_gamecenter(payload)
        assert gc is not None, f"{fx.name}: must parse"
        assert gc["is_final"], f"{fx.name}: captured finals are state F"
        assert sum(ls["home"] or 0 for ls in gc["linescores"]) == gc["home_score"]
        assert sum(ls["visit"] or 0 for ls in gc["linescores"]) == gc["away_score"]


@pytest.mark.skipif(not BOX_GQL_FIXTURES,
                    reason="no verbatim boxscore payload yet (run --shapes)")
def test_boxscore_fixture_yields_player_rows():
    total = 0
    for fx in BOX_GQL_FIXTURES:
        payload = json.loads(fx.read_text(encoding="utf-8", errors="ignore"))
        box = ncaa_web.parse_boxscore(payload)
        assert box is not None, f"{fx.name}: must parse"
        assert box["contest_id"].isdigit()
        rows = ncaa_web.player_rows_for(box)
        assert rows, f"{fx.name}: observed boxes carry player rows"
        assert all(r.get("player") for r in rows)
        total += len(rows)
    assert total >= 5


@pytest.mark.skipif(not SHAPES.exists(), reason="shapes capture not committed yet")
def test_shapes_capture_records_provenance():
    doc = json.loads(SHAPES.read_text())
    assert doc["schema"] in ("ncaa_shapes/v1", "ncaa_shapes/v2", "ncaa_shapes/v3")
    assert doc["captured_at"]
    assert len(doc["pages"]) == 3
    for p in doc["pages"]:
        assert p["league"] in ncaa_web.LEAGUES
        assert p["url"].startswith("https://www.ncaa.com/scoreboard/")
        if p.get("ok"):
            assert p["sha256"] and p["status"] == 200
            if doc["schema"] in ("ncaa_shapes/v2", "ncaa_shapes/v3"):
                assert p.get("island", {}).get("initial_games", 0) >= 1
            else:
                assert "final_count" in p


# ------------------------------------------------------------------- fetch contract
def test_fetch_fail_closed_returns_error_not_raise():
    result = ncaa_web._fetch("http://127.0.0.1:1/", timeout=0.5)
    assert result["ok"] is False
    assert result["body"] == b""
    assert result["error"]


def _retry_result(ok: bool, *, kind: str = "network", status=None):
    return {"url": "u", "final_url": "u", "ok": ok, "status": status,
            "retrieved_at": "", "sha256": None, "content_length": None,
            "body": b"", "error": "" if ok else "URLError: TLS EOF",
            "error_kind": "" if ok else kind, "elapsed_ms": 0}


def test_fetch_retry_recovers_after_transient_network_errors():
    calls = {"n": 0}

    def flaky(url, **kw):
        calls["n"] += 1
        return _retry_result(calls["n"] >= 3)

    out = ncaa_web._fetch_retry("https://example.test/", attempts=3,
                                delay=0.01, fetch_fn=flaky)
    assert out["ok"] is True
    assert calls["n"] == 3


def test_fetch_retry_respects_budget_and_skips_permanent_http_errors():
    net_calls = {"n": 0}

    def always_net_fail(url, **kw):
        net_calls["n"] += 1
        return _retry_result(False)

    out = ncaa_web._fetch_retry("https://example.test/", attempts=3,
                                delay=0.01, fetch_fn=always_net_fail)
    assert out["ok"] is False
    assert net_calls["n"] == 3  # bounded: no retry storm

    http_calls = {"n": 0}

    def not_found(url, **kw):
        http_calls["n"] += 1
        return _retry_result(False, kind="http", status=404)

    out = ncaa_web._fetch_retry("https://example.test/", attempts=3,
                                delay=0.01, fetch_fn=not_found)
    assert out["ok"] is False
    assert http_calls["n"] == 1  # 404 is permanent: fail closed immediately


def test_date_range():
    assert ncaa_web._date_range("2026-12-17", "2026-12-19") == [
        "2026-12-17", "2026-12-18", "2026-12-19"]
    assert ncaa_web._date_range("2026-12-19", "2026-12-17") == [
        "2026-12-17", "2026-12-18", "2026-12-19"]
