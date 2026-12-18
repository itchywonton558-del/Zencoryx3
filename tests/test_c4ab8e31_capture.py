"""Regression tests for non-destructive capture fixtures and honest feed tiers.

Session arena-c4ab8e31. No network and no credentials are used. Behavioral tests
run the real browser code against temporary JSON files and verify that the
committed capture/feed bytes do not change.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / "docs" / "data" / "kalshi_sports.json"
LIVE_FEED = ROOT / "docs" / "data" / "live" / "markets.json"
LIVE_JS = ROOT / "docs" / "assets" / "js" / "live.js"
WORKFLOW = ROOT / ".github" / "workflows" / "kalshi_sports.yml"
SPEC = importlib.util.spec_from_file_location(
    "c4_kalshi_sports", ROOT / "scripts" / "kalshi_sports.py"
)
ks = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ks)


def _run(command: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _jsdom_available() -> bool:
    if shutil.which("node") is None:
        return False
    proc = _run(["node", "-e", "import('jsdom').then(() => process.exit(0)).catch(() => process.exit(1))"])
    return proc.returncode == 0


def _fixture(tmp_path: Path) -> Path:
    out = tmp_path / "sports-fixture.json"
    proc = _run(["python3", "tools/fixture_kalshi_sports.py", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert json.loads(out.read_text())["data_class"] == "SYNTHETIC"
    return out


def _ranked_markets(leagues: list[str]) -> list[dict[str, str]]:
    # Already in the capture's descending upcoming/volume rank order.
    return [
        {"ticker": f"{league}-{index}", "league": league}
        for index in range(3)
        for league in leagues
    ]


def test_bounded_selection_reserves_each_available_core_league() -> None:
    leagues = ["wnba", "nfl", "ncaaf", "nba", "ncaawb", "ncaab"]
    selected, shortfalls = ks.select_bounded_markets(_ranked_markets(leagues), limit=7)
    assert len(selected) == 7
    assert len({row["ticker"] for row in selected}) == 7
    assert {row["league"] for row in selected[:5]} == set(ks.CORE_LEAGUES)
    assert shortfalls == []
    # WNBA is optional and cannot displace a requested core league.
    assert "wnba" not in {row["league"] for row in selected[:5]}


def test_bounded_selection_reports_absence_and_never_invents_rows() -> None:
    selected, shortfalls = ks.select_bounded_markets(
        _ranked_markets(["nfl", "ncaaf", "nba"]), limit=12
    )
    assert len(selected) == 9
    assert set(shortfalls) == {"ncaab", "ncaawb"}
    assert all(row["league"] in {"nfl", "ncaaf", "nba"} for row in selected)


def test_bounded_selection_enforces_small_caps_and_zero() -> None:
    selected, shortfalls = ks.select_bounded_markets(
        _ranked_markets(list(ks.CORE_LEAGUES)), limit=2
    )
    assert len(selected) == 2
    assert len(shortfalls) == 3
    empty, empty_shortfalls = ks.select_bounded_markets(
        _ranked_markets(list(ks.CORE_LEAGUES)), limit=0
    )
    assert empty == []
    assert empty_shortfalls == list(ks.CORE_LEAGUES)


def test_both_remote_feed_tiers_require_live_data_class() -> None:
    src = LIVE_JS.read_text(encoding="utf-8")
    assert 'cap.data_class === "LIVE"' in src
    assert 'live.data_class === "LIVE"' in src
    # Polling must enforce the same boundary as initial feed selection.
    assert 'live.data_class !== "LIVE"' in src
    assert 'cap.data_class !== "LIVE"' in src


def test_scheduled_fixture_step_never_overwrites_committed_capture() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert 'KALSHI_SPORTS_FIXTURE: ${{ runner.temp }}/kalshi_sports_fixture.json' in workflow
    assert 'python tools/fixture_kalshi_sports.py --out "$KALSHI_SPORTS_FIXTURE"' in workflow
    assert "fixture_kalshi_sports.py --restore" not in workflow
    for line in workflow.splitlines():
        if "python tools/fixture_kalshi_sports.py" in line:
            assert "--out" in line, line


@pytest.mark.skipif(not _jsdom_available(), reason="node/jsdom behavioral harness unavailable")
def test_synthetic_fixture_render_is_non_destructive(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    capture_before = CAPTURE.read_bytes()
    live_before = LIVE_FEED.read_bytes() if LIVE_FEED.exists() else None
    env = os.environ.copy()
    env["KALSHI_SPORTS_FIXTURE"] = str(fixture)

    commands = [
        ["node", "tools/smoke_pages.mjs", "live-sports.html", "kalshi.html"],
        ["node", "tools/assert_live_sports.mjs"],
        ["node", "tools/assert_kalshi_tracker.mjs"],
    ]
    for command in commands:
        proc = _run(command, env=env)
        assert proc.returncode == 0, f"{command}\n{proc.stdout}\n{proc.stderr}"
        assert "FAIL" not in proc.stdout, proc.stdout

    assert CAPTURE.read_bytes() == capture_before
    assert (LIVE_FEED.read_bytes() if LIVE_FEED.exists() else None) == live_before


@pytest.mark.skipif(not _jsdom_available(), reason="node/jsdom behavioral harness unavailable")
def test_non_live_workflow_feed_falls_back_to_watermarked_simulator(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    live_fixture = tmp_path / "live-fixture.json"
    live_fixture.write_text(json.dumps({
        "data_class": "SYNTHETIC",
        "generated_at": "2026-12-18T00:00:00Z",
        "markets": [{
            "market_ticker": "SYNTHETIC-WORKFLOW-FEED",
            "title": "Synthetic workflow feed — must not be labelled LIVE",
            "category": "synthetic",
            "prices": [],
        }],
    }))
    capture_before = CAPTURE.read_bytes()
    live_before = LIVE_FEED.read_bytes() if LIVE_FEED.exists() else None
    env = os.environ.copy()
    env["KALSHI_SPORTS_FIXTURE"] = str(fixture)
    env["KALSHI_LIVE_FIXTURE"] = str(live_fixture)

    proc = _run(["node", "tools/assert_kalshi_tracker.mjs"], env=env)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "expected SIMULATED fallback" in proc.stdout
    assert "SIMULATED fallback is visibly watermarked" in proc.stdout
    assert "FAIL" not in proc.stdout
    assert CAPTURE.read_bytes() == capture_before
    assert (LIVE_FEED.read_bytes() if LIVE_FEED.exists() else None) == live_before
