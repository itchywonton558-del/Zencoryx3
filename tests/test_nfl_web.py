"""Tests for pipeline/collectors/nfl_web.py (24596-3).

Structure-sensitive tests run against verbatim captures under
data/verification/nfl_raw/ (produced by --shapes on a runner). Nothing here
invents markup or values; tests skip until the capture exists.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline.collectors import nfl_web

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "verification" / "nfl_raw"
SHAPES = ROOT / "data" / "verification" / "nfl_shapes.json"

SCORES_FIXTURE = RAW / "nfl_scores.html"


def test_scores_url_is_official():
    assert nfl_web.SCORES_URL == "https://www.nfl.com/scores/"


def test_extract_game_hrefs_observed_shape():
    # Observed anchor on /scores/: href="/games/49ers-at-chargers-2026-reg-15"
    html = '<a href="/games/49ers-at-chargers-2026-reg-15?tab=live">g</a>' \
           '<a href="/games/bears-at-bills-2026-reg-15">g</a>' \
           '<a href="/games/49ers-at-chargers-2026-reg-15">dup</a>'
    hrefs = nfl_web.extract_game_hrefs(html)
    assert hrefs == ["/games/49ers-at-chargers-2026-reg-15",
                     "/games/bears-at-bills-2026-reg-15"]


def test_extract_game_hrefs_ignores_other_links():
    html = '<a href="/standings">s</a><a href="/teams/san-francisco-49ers">t</a>'
    assert nfl_web.extract_game_hrefs(html) == []


def test_find_json_scripts_reports_parseability():
    html = ('<script type="application/json" id="a">{"x":1}</script>'
            '<script type="application/json" id="b">{broken</script>')
    found = nfl_web.find_json_scripts(html)
    assert len(found) == 2
    assert found[0]["parseable"] is True and found[0]["keys"] == ["x"]
    assert found[1]["parseable"] is False


def test_find_next_flight_markers():
    html = 'self.__next_f.push([1,"abc"]) __NEXT_DATA__'
    fl = nfl_web.find_next_flight(html)
    assert fl["next_f_push_calls"] == 1 and fl["has_next_data"] is True


def test_fetch_fail_closed_returns_error_not_raise():
    result = nfl_web._fetch("http://127.0.0.1:1/", timeout=0.5)
    assert result["ok"] is False
    assert result["body"] == b""
    assert result["error"]


def test_date_range_and_default_window():
    assert nfl_web._date_range("2026-12-17", "2026-12-18") == [
        "2026-12-17", "2026-12-18"]
    yday, today = nfl_web._default_window()
    assert yday <= today


@pytest.mark.skipif(not SCORES_FIXTURE.exists(),
                    reason="no verbatim scores capture yet (run --shapes)")
def test_scores_fixture_yields_game_hrefs():
    html = SCORES_FIXTURE.read_text(encoding="utf-8", errors="ignore")
    hrefs = nfl_web.extract_game_hrefs(html)
    assert hrefs, "observed /scores/ page carries /games/ anchors"
    for h in hrefs[:5]:
        assert h.startswith("/games/")
        assert "-2026-" in h or "-2025-" in h  # observed slug carries season


@pytest.mark.skipif(not SHAPES.exists(), reason="shapes capture not committed yet")
def test_shapes_capture_records_provenance():
    doc = json.loads(SHAPES.read_text())
    assert doc["schema"] in ("nfl_shapes/v1", "nfl_shapes/v2")
    assert doc["captured_at"]
    scores = doc["pages"][0]
    assert scores["url"] == nfl_web.SCORES_URL
    if scores.get("ok"):
        assert scores["status"] == 200 and scores["sha256"]
        assert "json_scripts" in scores and "flight" in scores


def test_extract_flight_text_decodes_json_escapes():
    html = ('self.__next_f.push([1,"hello \\"world\\""])'
            'x'
            'self.__next_f.push([1,"{\'a\':1}"])'.replace("'", "\\'"))
    text = nfl_web.extract_flight_text(html)
    assert 'hello "world"' in text


def test_flight_markers_report_positions():
    m = nfl_web.flight_markers("abc gameId xyz")
    assert m["gameId"] == 4 and m["scoreboard"] == -1


# ------------------------------------------------------ observed fixtures
SCHEDULE_W14 = RAW / "nfl_schedule_week_14.html"
GAMEBOOK_LAYOUT = RAW / "nfl_gamebook_final_layout.txt"
GAME_FLIGHT_FINAL = RAW / "nfl_game_final_flight.txt"


@pytest.mark.skipif(not SCHEDULE_W14.exists(),
                    reason="no verbatim week page capture yet")
def test_schedule_titles_fixture_finals_and_dates():
    entries = nfl_web.parse_schedule_titles(
        SCHEDULE_W14.read_text(encoding="utf-8", errors="ignore"))
    finals = [e for e in entries if e.get("is_final")]
    assert len(finals) >= 10, "observed week-14 page carries 15 finals"
    first = finals[0]
    # observed title: "Vikings 10, Patriots 9, FINAL, Thursday, December 10th"
    assert first["slug"] == "vikings-at-patriots-2026-reg-14"
    assert first["away"] == "Vikings" and first["away_score"] == 10
    assert first["home"] == "Patriots" and first["home_score"] == 9
    assert first["date"] == "2026-12-10"
    assert first["season"] == 2026 and first["week"] == "14"


def test_schedule_title_regex_upcoming_observed_shape():
    # observed upcoming sr-only title (rendered read, week 15):
    # "Seahawks at Eagles, Saturday, December 19th, 5:00 PM, FOX"
    entries = nfl_web.parse_schedule_titles(
        '<a href="/games/seahawks-at-eagles-2026-reg-15">'
        '<span class="sr-only">Seahawks at Eagles, Saturday, '
        'December 19th, 5:00 PM, FOX</span></a>')
    assert len(entries) == 1
    e = entries[0]
    assert e["is_final"] is False
    assert e["away"] == "Seahawks" and e["home"] == "Eagles"
    assert e["date"] == "2026-12-19"


@pytest.mark.skipif(not GAMEBOOK_LAYOUT.exists(),
                    reason="no verbatim game book capture yet")
def test_gamebook_layout_summary_and_players():
    text = GAMEBOOK_LAYOUT.read_text(encoding="utf-8", errors="ignore")
    book = nfl_web.parse_gamebook_layout(text)
    assert book["date"] == "2026-12-17"
    assert book["visitor"] == "San Francisco 49ers"
    assert book["home"] == "Los Angeles Chargers"
    assert book["visitor_quarters"] == [14, 7, 7, 3]
    assert book["home_quarters"] == [7, 0, 0, 14]
    assert book["visitor_total"] == 31 and book["home_total"] == 21
    rows = book["player_rows"]
    assert len(rows) >= 30, "observed book carries 49 player rows"
    purdy = next(r for r in rows
                 if r["player"] == "B.Purdy" and r["stat_category"] == "passing")
    assert purdy["pass_att"] == 33 and purdy["pass_cmp"] == 24
    assert purdy["pass_yds"] == 327 and purdy["pass_td"] == 3
    assert purdy["pass_int"] == 1 and purdy["pass_sk_yd"] == "2/14"
    assert purdy["team"] == "San Francisco 49ers"
    mc = next(r for r in rows
              if r["player"] == "C.McCaffrey" and r["stat_category"] == "rushing")
    assert mc["rush_att"] == 15 and mc["rush_yds"] == 39
    assert mc["team"] == "San Francisco 49ers"
    oh = next(r for r in rows
              if r["player"] == "O.Hampton" and r["stat_category"] == "rushing")
    assert oh["team"] == "Los Angeles Chargers"
    recv = [r for r in rows if r["stat_category"] == "pass receiving"]
    assert len(recv) >= 10 and all(r["team"] for r in recv)


@pytest.mark.skipif(not GAME_FLIGHT_FINAL.exists(),
                    reason="no verbatim final-game flight capture yet")
def test_game_flight_final_markers():
    text = GAME_FLIGHT_FINAL.read_text(encoding="utf-8", errors="ignore")
    info = nfl_web.parse_game_flight(text)
    assert info["phase"] == "FINAL"
    assert info["game_book_url"] and info["game_book_url"].endswith(".pdf")
    assert info["game_book_url"].startswith("https://static.www.nfl.com/")
    assert info["start_time"].startswith("2026-12-1")
    # game_id is best-effort (nearest preceding gameId); rows key off the
    # schedule slug, never off this field


def test_name_matches_observed_short_vs_full():
    # observed: schedule title "49ers" vs game book "San Francisco 49ers"
    assert nfl_web._name_matches("49ers", "San Francisco 49ers")
    assert nfl_web._name_matches("Chargers", "Los Angeles Chargers")
    assert nfl_web._name_matches("Vikings", "Minnesota Vikings")
    assert not nfl_web._name_matches("Patriots", "Minnesota Vikings")


@pytest.mark.skipif(not GAME_FLIGHT_FINAL.exists(),
                    reason="no verbatim final-game flight capture yet")
def test_game_flight_selects_hero_gamebook_link():
    # Observed failure mode: other modules on a page embed OTHER games'
    # gameBookUrl strings (a strip/recent module's TNF book came back for
    # every week-14 game with a naive first-match). The hero "Download
    # Game Book (PDF)" link is page-specific and must win.
    text = GAME_FLIGHT_FINAL.read_text(encoding="utf-8", errors="ignore")
    info = nfl_web.parse_game_flight(text, teams=["Vikings", "Patriots"],
                                     date="2026-12-10")
    assert info["selection"] == "hero_gamebook_link"
    assert info["game_book_url"].endswith("ac413e34-4feb-11f1-abca-2c54536568a9.pdf")
    assert info["phase_final"] is True
    assert info["start_time"].startswith("2026-12-18")
    # schedule/PDF score agreement in _verify_nfl_final remains the hard
    # guard: a wrong PDF can never pass A==B.
    assert '"phase":"FINAL"' in text and '"quarter":"END_OF_GAME"' in text


@pytest.mark.skipif(not GAMEBOOK_LAYOUT.exists(),
                    reason="no verbatim game book capture yet")
def test_gamebook_excludes_halftime_section():
    # The observed book repeats the player tables under "First Half
    # Summary" / "PERIOD SCORES" with half-game values (Purdy 18/15/212
    # vs full-game 33/24/327) and context labels "PERIOD SCORES" /
    # "TIME OF POSSESSION". Those pages must never be parsed, and no row
    # may carry a non-team label.
    text = GAMEBOOK_LAYOUT.read_text(encoding="utf-8", errors="ignore")
    rows = nfl_web.parse_gamebook_layout(text)["player_rows"]
    keys = [(r["player"], r["stat_category"]) for r in rows]
    assert len(rows) == len(set(keys)), "no halftime duplicates"
    assert all(r["team"] in ("San Francisco 49ers", "Los Angeles Chargers")
               for r in rows)
    purdy = next(r for r in rows
                 if r["player"] == "B.Purdy" and r["stat_category"] == "passing")
    assert purdy["pass_att"] == 33 and purdy["pass_yds"] == 327, purdy
    assert "First Half Summary" in text and "PERIOD SCORES" in text
