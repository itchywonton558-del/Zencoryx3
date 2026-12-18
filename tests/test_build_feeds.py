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
        "game_id": "g1", "date": "2026-12-14", "league": "ncaab_m",
        "away_team": "A", "away_final": 10, "away_periods": [10],
        "home_team": "B", "home_final": 8, "home_periods": [8],
        "schedule_source": "https://www.ncaa.com/scoreboard/...",
        "verified_source": "https://sdataprod.ncaa.com?...",
        "retrieved_at": "2026-12-18T04:16:22Z",
        "box_source_url": "https://sdataprod.ncaa.com?box=1",
        "box_sha256": "abc123",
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
    pdf_row.update({"pdf_source_url": "https://www.nfl.com/x.pdf",
                    "pdf_sha256": "def456",
                    "pdf_retrieved_at": "2026-12-18T07:22:00Z"})
    assert build_feeds._compact(pdf_row) is not None


def test_build_output_is_provenance_complete(tmp_path, monkeypatch):
    out = tmp_path / "collected_feeds.json"
    monkeypatch.setattr(build_feeds, "OUT", str(out))
    res = build_feeds.build()
    assert res["rows_total"] >= 1
    assert res["dropped_incomplete"] == 0
    parsed = json.loads(out.read_text(encoding="utf-8"))
    assert parsed["rows_total"] == len(parsed["rows"])
    for row in parsed["rows"]:
        assert row.get("schedule_source"), row.get("game_id")
        assert row.get("verified_source"), row.get("game_id")
        assert row.get("retrieved_at"), row.get("game_id")
        sha = row.get("box_sha256") or row.get("pdf_sha256")
        assert sha, row.get("game_id")
        assert row.get("league") in ("ncaab_m", "ncaab_w", "ncaaf", "nfl")
    # feeds report honest counts
    assert set(parsed["feeds"]) == {"ncaa", "nfl"}
    assert parsed["flag_count"] == len(parsed["flags"])
