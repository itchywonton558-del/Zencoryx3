"""Unit tests for scripts/build_command_center.py and docs/data/command_center.json."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from scripts import build_command_center as cc

ROOT = Path(__file__).resolve().parents[1]


def test_build_command_center_matches_live_sources() -> None:
    fixed = datetime(2026, 12, 18, 23, 55, 0, tzinfo=timezone.utc)
    doc = cc.build(root=ROOT, now=fixed)

    assert doc["schema"] == "zencoryx3.command_center.v1"
    assert doc["generated_at"] == "2026-12-18T23:55:00Z"
    assert doc["errors"] == []

    # Observed demo matches data/demo verbatim (no fabricated values)
    probe = json.loads((ROOT / "data/demo/probe.json").read_text(encoding="utf-8"))
    summary = json.loads((ROOT / "data/demo/summary.json").read_text(encoding="utf-8"))
    portfolio = json.loads((ROOT / "data/demo/portfolio.json").read_text(encoding="utf-8"))
    assert doc["demo"]["auth_ok"] is probe["auth_ok"]
    assert doc["demo"]["auth_status"] == probe["auth_status"]
    assert doc["demo"]["balance_dollars"] == portfolio["balance_dollars"]
    assert doc["demo"]["positions_count"] == len(portfolio["positions"])
    assert doc["demo"]["net_pnl_usd_settled"] == summary["net_pnl_usd_settled"]
    assert doc["demo"]["gate_status"] == summary["gate_status"]
    assert doc["demo"]["ledger"]["entries"] == summary["ledger"]["entries"]

    # Simulated paper is strictly separated from observed demo
    assert doc["paper"]["continuous"]["data_class"] == "SIMULATED"
    assert doc["demo"]["data_class"] == "OBSERVED"
    paper_sum = json.loads((ROOT / "data/site/paper_summary.json").read_text(encoding="utf-8"))
    assert doc["paper"]["continuous"]["entries_total"] == paper_sum["entries_total"]
    assert doc["paper"]["continuous"]["net_pnl_cents_settled"] == paper_sum["net_pnl_cents_settled"]

    # 5-league matrix matches game_logs.json
    gl = json.loads((ROOT / "docs/data/game_logs.json").read_text(encoding="utf-8"))
    expected_total = sum(gl["counts"]["log_rows_by_league"].values())
    assert doc["sports"]["total_game_log_rows"] == expected_total
    assert len(doc["sports"]["leagues"]) == 5

    # Every docs/*.html page is indexed cleanly
    disk_pages = sorted(p.name for p in (ROOT / "docs").glob("*.html"))
    indexed_pages = sorted(p["file"] for p in doc["directory"]["pages"])
    assert indexed_pages == disk_pages
    assert doc["directory"]["page_count"] == len(disk_pages)


def test_cadence_classification_and_missing_fail_closed(tmp_path: Path) -> None:
    (tmp_path / "docs" / "data").mkdir(parents=True)
    (tmp_path / "docs" / "data" / "sources.json").write_text(
        json.dumps({"generated_at": "2026-12-18T23:00:00Z", "count": 1, "validated": 1}),
        encoding="utf-8",
    )
    now = datetime(2026, 12, 18, 23, 30, 0, tzinfo=timezone.utc)
    doc = cc.build(root=tmp_path, now=now)

    by_id = {r["id"]: r for r in doc["cadence"]}
    assert by_id["sources"]["freshness"] == "fresh"
    assert by_id["sources"]["age_minutes"] == 30.0
    assert by_id["demo_probe"]["freshness"] == "missing"
    assert doc["demo"]["auth_ok"] is None
    assert doc["demo"]["balance_dollars"] is None
    assert doc["sports"]["total_game_log_rows"] is None
    assert len(doc["errors"]) > 0


def test_committed_command_center_json_and_index_clean() -> None:
    cc_path = ROOT / "docs" / "data" / "command_center.json"
    assert cc_path.is_file()
    raw = cc_path.read_text(encoding="utf-8")
    doc = json.loads(raw)
    assert doc["schema"] == "zencoryx3.command_center.v1"
    # No secrets or private keys anywhere in output
    assert not re.search(r"BEGIN [A-Z ]*PRIVATE KEY", raw)
    assert "KALSHI_PRIVATE_KEY" not in raw

    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert 'id="site-nav"' in html
    assert 'id="page-footer"' in html
    assert 'src="assets/js/command_center.js"' in html
    assert 'data/time_price_robustness.html' not in html
