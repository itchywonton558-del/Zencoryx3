#!/usr/bin/env python3
"""Fail closed unless the capture, props board, and live console are aligned.

This is a read-only provenance check. It does not fetch data, build a strategy, or publish a
pick. The three published documents must describe the exact same capture bytes, and the console
must also describe the exact props-board and other present committed inputs from which it was built.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CAPTURE = ROOT / "docs" / "data" / "kalshi_sports.json"
DEFAULT_PROPS = ROOT / "docs" / "data" / "props_board.json"
DEFAULT_CONSOLE = ROOT / "docs" / "data" / "live_console.json"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return value


def _source(console: dict[str, Any], label: str) -> dict[str, Any]:
    return next(
        (row for row in console.get("sources") or [] if row.get("label") == label),
        {},
    )


def verify(capture_path: Path, props_path: Path, console_path: Path) -> list[str]:
    """Return every provenance/freshness problem; an empty list means exact alignment."""
    problems: list[str] = []
    try:
        capture = _load_json(capture_path)
        props = _load_json(props_path)
        console = _load_json(console_path)
        capture_hash = sha256_file(capture_path)
        props_hash = sha256_file(props_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [f"unable to read dependent evidence: {exc}"]

    capture_time = capture.get("generated_at")
    if not capture_time:
        problems.append("capture has no generated_at")
    if capture.get("data_class") != "LIVE":
        problems.append(
            f"capture data_class must be LIVE, got {capture.get('data_class')!r}"
        )

    market_capture = props.get("market_capture") or {}
    if market_capture.get("generated_at") != capture_time:
        problems.append(
            "props board references a different capture timestamp: "
            f"{market_capture.get('generated_at')!r} != {capture_time!r}"
        )
    if market_capture.get("sha256") != capture_hash:
        problems.append("props board capture SHA-256 does not match the capture file")
    if market_capture.get("data_class") != capture.get("data_class"):
        problems.append("props board capture data_class does not match the capture file")
    if props.get("surface") != "projection" or props.get("publishable_as_bet") is not False:
        problems.append("props board must remain projection-only and non-publishable as a bet")

    if console.get("capture_generated_at") != capture_time:
        problems.append(
            "live console references a different capture timestamp: "
            f"{console.get('capture_generated_at')!r} != {capture_time!r}"
        )
    if console.get("capture_data_class") != capture.get("data_class"):
        problems.append("live console capture data_class does not match the capture file")

    capture_source = _source(console, "kalshi_sports_capture")
    if capture_source.get("present") is not True or capture_source.get("sha256") != capture_hash:
        problems.append("live console capture source SHA-256 does not match the capture file")
    props_source = _source(console, "props_board")
    if props_source.get("present") is not True or props_source.get("sha256") != props_hash:
        problems.append("live console props-board source SHA-256 does not match the board file")

    # The console also embeds demo-account evidence. Check every present source with a repository
    # path, so a concurrent demo commit cannot leave a silently stale console behind. Fixture
    # sources without a file path are covered by the explicit capture/props checks above.
    seen_labels: set[str] = set()
    for source in console.get("sources") or []:
        label = source.get("label") or "unknown"
        if label in seen_labels:
            problems.append(f"live console has duplicate source label {label!r}")
        seen_labels.add(label)
        relative = source.get("file")
        if label in {"kalshi_sports_capture", "props_board"}:
            continue
        if source.get("present") is not True:
            continue  # optional absent inputs are represented explicitly by the builder
        if not relative:
            problems.append(f"live console present source {label!r} has no file path")
            continue
        source_path = Path(relative)
        if not source_path.is_absolute():
            source_path = ROOT / source_path
        try:
            actual_hash = sha256_file(source_path)
        except OSError as exc:
            problems.append(f"live console source {label!r} is unreadable: {exc}")
            continue
        if actual_hash != source.get("sha256"):
            problems.append(
                f"live console source {label!r} SHA-256 does not match {relative}"
            )

    props_gate = console.get("props_gate") or {}
    for field in ("generated_at", "publishable_as_bet", "counts", "surface"):
        if props_gate.get(field) != props.get(field):
            problems.append(f"live console props gate field {field!r} does not match the board")

    expected_markets = (capture.get("counts") or {}).get("markets_published")
    if (console.get("counts") or {}).get("markets") != expected_markets:
        problems.append("live console market count does not match the capture")

    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, default=DEFAULT_CAPTURE)
    parser.add_argument("--props", type=Path, default=DEFAULT_PROPS)
    parser.add_argument("--console", type=Path, default=DEFAULT_CONSOLE)
    args = parser.parse_args(argv)

    problems = verify(args.capture, args.props, args.console)
    report = {
        "ok": not problems,
        "capture": str(args.capture),
        "props": str(args.props),
        "console": str(args.console),
        "problems": problems,
    }
    print(json.dumps(report, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
