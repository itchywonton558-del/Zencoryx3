"""Tests for pipeline/build/build_feeds.py (24596-5).

The builder must never publish a row that is missing official provenance:
source URL, payload SHA-256 and retrieval time are hard requirements, and a
shortfall drops the row (counted) instead of filling anything in.
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from pipeline.build import build_feeds  # noqa: E402


def test_compact_drops_rows_missing_provenance():
    good = {
        "game_id": "g1", "date": "2026-12-14", "league": "ncaab_m", "status": "FINAL",
        "away_team": "A", "away_final": 10, "away_periods": [10],
        "home_team": "B", "home_final": 8, "home_periods": [8],
        "schedule_source": "https://www.ncaa.com/scoreboard/basketball-men/d1/2026/12/14/all-conf",
        "verified_source": "https://sdataprod.ncaa.com/gamecenter?id=g1",
        "retrieved_at": "2026-12-18T04:16:22Z",
        "box_source_url": "https://sdataprod.ncaa.com/boxscore?id=g1",
        "box_sha256": "a" * 64,
        "box_retrieved_at": "2026-12-18T04:16:23Z",
    }
    assert build_feeds._compact(good) is not None

    for missing in ("schedule_source", "verified_source", "retrieved_at",
                    "box_sha256", "game_id", "date"):
        broken = dict(good)
        broken.pop(missing)
        assert build_feeds._compact(broken) is None, missing

    # sha may come from the NFL pdf side instead of the NCAA box side
    pdf_row = {k: v for k, v in good.items()
               if k not in ("box_sha256", "box_source_url", "box_retrieved_at")}
    pdf_row.update({"pdf_source_url": "https://static.www.nfl.com/x.pdf",
                    "pdf_sha256": "b" * 64,
                    "pdf_retrieved_at": "2026-12-18T07:22:00Z"})
    assert build_feeds._compact(pdf_row) is not None


def test_compact_normalizes_nfl_visitor_fields_and_rejects_unreconciled_ot():
    nfl = {
        "game_id": "visitor-at-home-2026-reg-14", "date": "2026-12-13",
        "league": "nfl", "status": "FINAL",
        "visitor": "Visitor", "visitor_final": 19, "visitor_periods": [7, 6, 3, 3],
        "home": "Home", "home_final": 22, "home_periods": [3, 3, 7, 6], "ot": True,
        "schedule_source": "https://www.nfl.com/schedules/2026/by-week/week-14",
        "verified_source": "https://www.nfl.com/games/visitor-at-home-2026-reg-14",
        "retrieved_at": "2026-12-18T07:22:16Z",
        "pdf_source_url": "https://static.www.nfl.com/game.pdf",
        "pdf_sha256": "c" * 64,
        "pdf_retrieved_at": "2026-12-18T07:22:17Z",
    }
    # Missing overtime points means the quarter totals cannot support the final score.
    assert build_feeds._compact(nfl) is None

    # The same source row is publishable only after the payload includes an explicit
    # overtime score; the transformer maps visitor to the canonical away columns.
    reconciled = {**nfl, "home_ot": 3}
    compact = build_feeds._compact(reconciled)
    assert compact is not None
    assert compact["away_team"] == "Visitor"
    assert compact["away_final"] == 19
    assert compact["home_team"] == "Home"
    assert compact["home_ot"] == 3


def test_compact_rejects_partial_or_nonofficial_payload_provenance():
    good = {
        "game_id": "g1", "date": "2026-12-14", "league": "ncaab_m",
        "schedule_source": "https://www.ncaa.com/scoreboard/",
        "verified_source": "https://sdataprod.ncaa.com/gamecenter?id=g1",
        "retrieved_at": "2026-12-18T04:16:22Z",
        "box_source_url": "https://sdataprod.ncaa.com/boxscore?id=g1",
        "box_sha256": "a" * 64,
        "box_retrieved_at": "2026-12-18T04:16:23Z",
    }
    for broken in (
        {**good, "box_source_url": ""},
        {**good, "box_retrieved_at": None},
        {**good, "box_sha256": "not-a-sha256"},
        {**good, "box_source_url": "https://sdataprod.ncaa.com.evil.invalid/box"},
        {**good, "verified_source": "http://sdataprod.ncaa.com/gamecenter?id=g1"},
        {k: v for k, v in good.items() if k not in
         ("box_source_url", "box_sha256", "box_retrieved_at")},
    ):
        assert build_feeds._compact(broken) is None, broken


def test_build_output_is_provenance_complete(tmp_path, monkeypatch):
    out = tmp_path / "collected_feeds.json"
    monkeypatch.setattr(build_feeds, "OUT", str(out))
    res = build_feeds.build()
    assert res["rows_total"] >= 1
    # One collected NFL OT result has a final score not supported by the published
    # quarter array and has no sourced OT score; fail closed instead of deriving it.
    assert res["dropped_incomplete"] == 1
    parsed = json.loads(out.read_text(encoding="utf-8"))
    assert parsed["rows_total"] == len(parsed["rows"])
    for row in parsed["rows"]:
        assert row.get("schedule_source"), row.get("game_id")
        assert row.get("verified_source"), row.get("game_id")
        assert row.get("retrieved_at"), row.get("game_id")
        sha = row.get("box_sha256") or row.get("pdf_sha256")
        assert sha, row.get("game_id")
        assert row.get("league") in ("ncaab_m", "ncaab_w", "ncaaf", "nfl")
        assert row.get("status") == "FINAL"
        assert row.get("away_team") and row.get("home_team"), row.get("game_id")
        for side in ("away", "home"):
            assert sum(row[f"{side}_periods"]) + (row.get(f"{side}_ot") or 0) == row[f"{side}_final"]
    # feeds report honest counts
    assert set(parsed["feeds"]) == {"ncaa", "nfl"}
    assert parsed["flag_count"] == len(parsed["flags"])
