"""Offline regression coverage for the session-43516614 live-board repair.

The Node guard executes the actual pure JavaScript helpers without a browser and
renders the real page with jsdom when that development dependency is available.
It never writes the capture or places an order.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "docs" / "assets" / "js" / "live_sports.js"
HTML = ROOT / "docs" / "live-sports.html"
GUARD = ROOT / "tools" / "assert_live_sports_board_43516614.mjs"


def test_offline_live_board_regression_guard() -> None:
    if shutil.which("node") is None:
        pytest.skip("node is not available")
    proc = subprocess.run(
        ["node", str(GUARD)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
    assert "checks passed" in proc.stdout


def test_stale_snapshot_claims_are_not_presented_as_current() -> None:
    js = JS.read_text(encoding="utf-8")
    html = HTML.read_text(encoding="utf-8")
    assert "game logs that are not ingested" not in js + html
    assert "Five candidate series answered 404" not in js + html
    assert "Historical spot checks" in html
    assert "not current verification" in html


def test_missing_depth_is_not_silently_coerced_to_zero() -> None:
    js = JS.read_text(encoding="utf-8")
    assert "function depthSummary" in js
    assert "missing/invalid levels are not summed" in js
    assert "Number(r[1]) || 0" not in js
    assert "sourcedCauses" in js
    assert 'c.verified === true' in js
    assert "Capture history count does not reconcile" in js


def test_time_windows_and_surface_separation_remain_explicit() -> None:
    js = JS.read_text(encoding="utf-8")
    html = HTML.read_text(encoding="utf-8")
    for label in ("30s", "1m", "1h"):
        assert f'label: "{label}"' in js
    assert "quote view, not a pick surface" in js
    assert "gated bet surface" in html
