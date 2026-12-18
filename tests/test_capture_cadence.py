"""Offline tests for scripts/capture_cadence.py (no network, no GitHub calls)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import capture_cadence as cc  # noqa: E402


def _run(i, ts, conclusion="success", event="schedule"):
    return {"databaseId": i, "createdAt": ts, "conclusion": conclusion, "event": event}


def test_on_cadence_when_every_gap_is_within_two_crons():
    runs = [_run(i, f"2026-12-18T{h:02d}:{m:02d}:00Z") for i, (h, m) in enumerate(
        [(0, 0), (0, 30), (1, 0), (1, 30)], 1)]
    out = cc.analyse(runs)
    assert out["status"] == "on_cadence"
    assert out["max_gap_min"] == 30.0
    assert out["observed_over_expected"] == 1.0


def test_gaps_over_two_crons_but_mean_under_two_hours_are_degraded():
    runs = [_run(1, "2026-12-18T00:00:00Z"), _run(2, "2026-12-18T01:30:00Z"),
            _run(3, "2026-12-18T03:00:00Z")]
    out = cc.analyse(runs)
    assert out["status"] == "degraded"
    assert out["gaps_min"] == [90.0, 90.0]
    assert out["mean_gap_min"] == 90.0


def test_observed_runs_at_hour_gaps_are_stalled():
    runs = [_run(1, "2026-12-18T00:00:00Z"), _run(2, "2026-12-18T04:00:00Z"),
            _run(3, "2026-12-18T09:00:00Z")]
    out = cc.analyse(runs)
    assert out["status"] == "stalled"
    assert out["gaps_min"] == [240.0, 300.0]
    assert out["mean_gap_min"] == 270.0


def test_stalled_when_mean_gap_exceeds_two_hours():
    runs = [_run(1, "2026-12-17T00:00:00Z"), _run(2, "2026-12-18T00:00:00Z")]
    assert cc.analyse(runs)["status"] == "stalled"


def test_non_scheduled_runs_are_ignored():
    runs = [_run(1, "2026-12-18T00:00:00Z"), _run(2, "2026-12-18T00:30:00Z"),
            _run(3, "2026-12-18T00:10:00Z", event="workflow_dispatch")]
    out = cc.analyse(runs)
    assert out["scheduled_runs"] == 2
    assert all(r["run_id"] != 3 for r in out["runs"])


def test_failures_are_counted_and_listed_with_links():
    runs = [_run(1, "2026-12-18T00:00:00Z", conclusion="failure"),
            _run(2, "2026-12-18T00:30:00Z")]
    out = cc.analyse(runs)
    assert out["failed_runs"] == 1
    assert out["runs"][0]["url"] == \
        "https://github.com/itchywonton558-del/Zencoryx3/actions/runs/1"


def test_fewer_than_two_runs_is_stalled_with_no_invented_numbers():
    out = cc.analyse([_run(1, "2026-12-18T00:00:00Z")])
    assert out["status"] == "stalled"
    assert out["mean_gap_min"] is None and out["expected_runs"] is None
