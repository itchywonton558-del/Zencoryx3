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
