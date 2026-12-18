"""Regression tests for read-only capture -> props board -> live console provenance drift."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.verify_capture_dependents import verify



def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")


def _aligned_files(tmp_path: Path) -> tuple[Path, Path, Path]:
    capture_path = tmp_path / "kalshi_sports.json"
    props_path = tmp_path / "props_board.json"
    console_path = tmp_path / "live_console.json"

    capture = {
        "generated_at": "2026-12-18T22:17:37Z",
        "data_class": "LIVE",
        "counts": {"markets_published": 2, "history_points": 3},
        "markets": [],
    }
    _write_json(capture_path, capture)
    capture_hash = _hash(capture_path)

    props = {
        "generated_at": "2026-12-18T22:18:00Z",
        "surface": "projection",
        "publishable_as_bet": False,
        "market_capture": {
            "generated_at": capture["generated_at"],
            "data_class": "LIVE",
            "sha256": capture_hash,
        },
        "counts": {"rows": 0, "prop_markets": 0},
    }
    _write_json(props_path, props)
    props_hash = _hash(props_path)

    console = {
        "capture_generated_at": capture["generated_at"],
        "capture_data_class": "LIVE",
        "counts": {"markets": 2},
        "sources": [
            {
                "label": "kalshi_sports_capture",
                "present": True,
                "sha256": capture_hash,
            },
            {"label": "props_board", "present": True, "sha256": props_hash},
        ],
        "props_gate": {
            field: props[field]
            for field in ("generated_at", "publishable_as_bet", "counts", "surface")
        },
    }
    _write_json(console_path, console)
    return capture_path, props_path, console_path


def test_aligned_capture_board_and_console_pass(tmp_path):
    paths = _aligned_files(tmp_path)
    assert verify(*paths) == []


def test_capture_change_invalidates_both_dependents(tmp_path):
    capture_path, props_path, console_path = _aligned_files(tmp_path)
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    capture["generated_at"] = "2026-12-18T22:30:00Z"
    capture["counts"]["markets_published"] = 3
    _write_json(capture_path, capture)

    problems = verify(capture_path, props_path, console_path)
    assert any("props board references a different capture timestamp" in p for p in problems)
    assert any("props board capture SHA-256" in p for p in problems)
    assert any("live console references a different capture timestamp" in p for p in problems)
    assert any("live console capture source SHA-256" in p for p in problems)
    assert any("live console market count" in p for p in problems)


def test_console_must_use_the_exact_current_props_board(tmp_path):
    capture_path, props_path, console_path = _aligned_files(tmp_path)
    props = json.loads(props_path.read_text(encoding="utf-8"))
    props["generated_at"] = "2026-12-18T22:31:00Z"
    props["counts"]["rows"] = 1
    _write_json(props_path, props)

    problems = verify(capture_path, props_path, console_path)
    assert any("live console props-board source SHA-256" in p for p in problems)
    assert any("props gate field 'generated_at'" in p for p in problems)
    assert any("props gate field 'counts'" in p for p in problems)


def test_non_live_capture_cannot_publish_dependents(tmp_path):
    capture_path, props_path, console_path = _aligned_files(tmp_path)
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    capture["data_class"] = "SYNTHETIC"
    _write_json(capture_path, capture)

    problems = verify(capture_path, props_path, console_path)
    assert any("capture data_class must be LIVE" in p for p in problems)


def test_every_present_console_source_hash_is_checked(tmp_path):
    capture_path, props_path, console_path = _aligned_files(tmp_path)
    demo_path = tmp_path / "demo_summary.json"
    _write_json(demo_path, {"data_class": "OBSERVED"})
    console = json.loads(console_path.read_text(encoding="utf-8"))
    console["sources"].append({
        "label": "demo_summary",
        "file": str(demo_path),
        "present": True,
        "sha256": "0" * 64,
    })
    _write_json(console_path, console)

    problems = verify(capture_path, props_path, console_path)
    assert any("demo_summary" in p and "SHA-256" in p for p in problems)

    console["sources"][-1]["sha256"] = _hash(demo_path)
    _write_json(console_path, console)
    assert verify(capture_path, props_path, console_path) == []


def test_present_console_source_requires_a_file_and_unique_label(tmp_path):
    capture_path, props_path, console_path = _aligned_files(tmp_path)
    console = json.loads(console_path.read_text(encoding="utf-8"))
    console["sources"].append({
        "label": "demo_summary",
        "present": True,
        "sha256": "0" * 64,
    })
    console["sources"].append({
        "label": "props_board",
        "file": "docs/data/props_board.json",
        "present": True,
        "sha256": _hash(props_path),
    })
    _write_json(console_path, console)

    problems = verify(capture_path, props_path, console_path)
    assert any("has no file path" in p for p in problems)
    assert any("duplicate source label 'props_board'" in p for p in problems)
