"""Regression tests for the arena-c4ab8e31 daily edge-board repair."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from edgeboard.build import REQUIRED_LEAGUES, _league_coverage, build_document
from edgeboard.family import load_family
from edgeboard.signals import row_checks, signal_row
from tests.test_edgeboard import (
    NOW,
    _capture_doc,
    _fake_family,
    _fresh,
    _market,
    _summary,
)

ROOT = Path(__file__).resolve().parents[1]
AUDITOR_PATH = ROOT / "scripts" / "verify_session_83f3916d.py"
SPEC = importlib.util.spec_from_file_location("c4_edge_row_auditor", AUDITOR_PATH)
AUDITOR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = AUDITOR
SPEC.loader.exec_module(AUDITOR)


def test_workflow_references_existing_test_files() -> None:
    workflow = (ROOT / ".github" / "workflows" / "edgeboard.yml").read_text(encoding="utf-8")
    assert "tests/test_edgeboard.py" in workflow
    assert "tests/test_marketlab.py" in workflow
    assert "tests/test_c4ab8e31_edgeboard.py" in workflow
    assert "tests/test_marketlab_replay.py" not in workflow
    assert "node tools/assert_edge_board.mjs" in workflow


def test_prop_is_blocked_on_dk_even_when_every_exchange_gate_passes() -> None:
    specs = {spec["id"]: spec for spec, _path in load_family()}
    market = _market(
        ticker="KXNBAREB-26DEC20AAA BBB-PLAYER1-2".replace(" ", ""),
        league="nba",
        kind="prop",
        no_ask=0.12,
        yes_bid=0.87,
        yes_ask=0.89,
    )
    row = signal_row(
        specs["longshot_fade_v1"],
        _summary(promising=True, robust=True),
        market,
        _capture_doc(),
        _fresh(),
        now=NOW,
    )
    assert row is not None and row["fired"] is True
    assert row["ev"]["ev_cents"] >= 1.0
    assert [blocker["code"] for blocker in row["blockers"]] == [
        "draftkings_price_unverified"
    ]
    assert row["verdict"] == "blocked"


def test_close_time_uses_the_injected_build_timestamp(tmp_path) -> None:
    # 17:00 is future at the injected 16:10 build time but past at the real
    # wall clock when this test was written. Wall-clock leakage changes verdicts.
    market = _market(
        close_time="2026-12-17T17:00:00Z",
        no_ask=0.12,
        yes_bid=0.87,
        yes_ask=0.89,
    )
    assert "closed" not in [b["code"] for b in row_checks(market, _fresh(), now=NOW)]
    capture = tmp_path / "capture.json"
    capture.write_text(json.dumps(_capture_doc(markets=[market])))
    doc = build_document(capture_path=str(capture), family=_fake_family(), now=NOW)
    assert doc["generated_at"] == "2026-12-17T16:10:00Z"
    fired = [signal for row in doc["rows"] for signal in row["signals"] if signal["fired"]]
    assert fired
    assert all(
        "closed" not in [blocker["code"] for blocker in signal["blockers"]]
        for signal in fired
    )


def test_league_coverage_is_five_way_and_sourced_or_flagged(tmp_path) -> None:
    capture = tmp_path / "capture.json"
    capture.write_text(json.dumps(_capture_doc()))
    doc = build_document(capture_path=str(capture), family=_fake_family(), now=NOW)
    coverage = doc["league_coverage"]
    assert {row["league"] for row in coverage} == {key for key, _label in REQUIRED_LEAGUES}
    assert len(coverage) == 5
    for index, row in enumerate(coverage):
        classification = AUDITOR.classify_row(row, f"$.league_coverage[{index}]", False)
        assert classification in {"sourced", "flagged"}, (row, classification)
        if row["league"] == "ncaaf":
            # The synthetic capture has a sourced game but no selected prop.
            assert row["verified"] is False
            assert row["status"] == "PARTIAL"
            assert row["coverage_shortfalls"] == ["player_prop"]
            assert row["source_url"].startswith("https://")
            assert classification == "sourced"
        else:
            assert row["verified"] is False
            assert row["status"] == "UNVERIFIED"
            assert row["source_url"] is None
            assert classification == "flagged"


def test_league_coverage_distinguishes_observed_selected_and_partial() -> None:
    rows = [
        {
            "league": league,
            "kind": kind,
            "verdict": "blocked",
            "source_url": f"https://external-api.demo.kalshi.co/trade-api/v2/markets/{league}-{kind}",
        }
        for league, _label in REQUIRED_LEAGUES
        for kind in ("game", "prop")
    ]
    capture = {
        "leagues": [
            {"key": league, "markets": 7, "series": []}
            for league, _label in REQUIRED_LEAGUES
        ]
    }
    complete = _league_coverage(capture, rows)
    assert all(row["status"] == "OBSERVED" and row["verified"] is True for row in complete)
    assert all(row["capture_markets"] == 7 and row["selected_markets"] == 2 for row in complete)

    partial_rows = [
        row for row in rows
        if not (row["league"] == "ncaawb" and row["kind"] == "prop")
    ]
    partial = _league_coverage(capture, partial_rows)
    womens = next(row for row in partial if row["league"] == "ncaawb")
    assert womens["capture_markets"] == 7
    assert womens["selected_markets"] == 1
    assert womens["status"] == "PARTIAL"
    assert womens["verified"] is False
    assert womens["coverage_shortfalls"] == ["player_prop"]
    assert womens["source_url"].startswith("https://")


def test_regenerated_document_keeps_props_out_of_the_bet_surface() -> None:
    path = ROOT / "docs" / "data" / "edge_board.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert len(doc.get("league_coverage") or []) == 5
    assert doc["totals"]["player_props_published"] == 0
    for row in doc.get("rows") or []:
        if row.get("kind") != "prop":
            continue
        assert row.get("verdict") != "published"
        for signal in row.get("signals") or []:
            assert signal["verdict"] == "blocked"
            assert "draftkings_price_unverified" in {
                blocker["code"] for blocker in signal.get("blockers") or []
            }


def _jsdom_available() -> bool:
    if shutil.which("node") is None:
        return False
    proc = subprocess.run(
        ["node", "-e", "import('jsdom').then(() => process.exit(0)).catch(() => process.exit(1))"],
        cwd=ROOT,
        capture_output=True,
        timeout=30,
        check=False,
    )
    return proc.returncode == 0


@pytest.mark.skipif(not _jsdom_available(), reason="node/jsdom behavioral harness unavailable")
def test_headless_page_contract() -> None:
    env = os.environ.copy()
    proc = subprocess.run(
        ["node", "tools/assert_edge_board.mjs"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "FAIL" not in proc.stdout
