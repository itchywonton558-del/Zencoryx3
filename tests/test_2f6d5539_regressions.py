"""Regressions for the narrow 2f6d5539 stale-handoff repairs.

Offline only: no credentials, network calls, orders, or shared-output writes.
"""
from __future__ import annotations

import json
from pathlib import Path

from scripts.build_live_console import build_console, main as build_live_console_main

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "kalshi_sports.yml"


def test_capture_workflow_rebuilds_console_before_one_atomic_commit() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    rebuild = workflow.index("python scripts/build_live_console.py")
    verify = workflow.index("python -m pytest tests/test_live_console.py -q")
    commit = workflow.index("git add docs/data/kalshi_sports.json")
    assert rebuild < verify < commit
    add_line = next(
        line.strip() for line in workflow.splitlines()
        if line.strip().startswith("git add docs/data/kalshi_sports.json")
    )
    assert "docs/data/live_console.json" in add_line


def test_console_builder_reads_the_current_capture_without_shared_writes() -> None:
    capture_path = ROOT / "docs" / "data" / "kalshi_sports.json"
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    if not capture.get("markets"):
        return  # placeholder capture: there is no live schema to compare
    before = capture_path.read_bytes()
    console = build_console(
        capture, None, [], None,
        generated_at="2026-12-18T00:00:00Z", source_meta=[],
    )
    assert console["capture_generated_at"] == capture["generated_at"]
    assert console["capture_data_class"] == capture["data_class"]
    assert capture_path.read_bytes() == before


def test_console_cli_accepts_an_output_outside_the_repository(tmp_path: Path) -> None:
    capture_path = ROOT / "docs" / "data" / "kalshi_sports.json"
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    if not capture.get("markets"):
        return
    before = capture_path.read_bytes()
    out = tmp_path / "live_console.json"
    rc = build_live_console_main([
        "--capture", str(capture_path), "--out", str(out),
    ])
    assert rc == 0
    console = json.loads(out.read_text(encoding="utf-8"))
    assert console["capture_generated_at"] == capture["generated_at"]
    assert console["capture_data_class"] == capture["data_class"]
    assert capture_path.read_bytes() == before
