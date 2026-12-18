"""Regression coverage for compact source-link fields in published rows."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify_session_83f3916d.py"


def _load_auditor():
    spec = importlib.util.spec_from_file_location("verify_session_83f3916d_injury_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


V = _load_auditor()


def test_compact_source_url_is_an_official_source():
    row = {
        "player": "Example, Player",
        "current_status": "Questionable",
        "source": "https://www.nba.com/players/injury-report",
    }
    assert V.classify_row(row, "$.status_changes[0]", False) == "sourced"


def test_compact_source_url_still_requires_an_allowlisted_host():
    row = {"source": "https://example.invalid/not-an-official-source"}
    assert V.classify_row(row, "$.status_changes[0]", False) == "sourced-nonallowlist"


def test_committed_injury_status_changes_have_classifiable_sources():
    document = json.loads((ROOT / "docs" / "data" / "injuries.json").read_text())
    rows = document.get("status_changes", [])
    assert rows, "the regression fixture must contain injury status changes"
    for index, row in enumerate(rows):
        assert isinstance(row.get("source"), str) and row["source"].startswith("https://")
        assert V.classify_row(row, f"$.status_changes[{index}]", False) == "sourced"


def test_official_subdomains_are_allowed_without_substring_loopholes():
    official = {"source": "https://ak-static.cms.nba.com/referee/injury/report.pdf"}
    assert V.classify_row(official, "$.status_changes[0]", False) == "sourced"
    lookalikes = (
        "https://nba.com.attacker.invalid/report.pdf",
        "https://attacker.invalid/report.pdf?next=https://www.nba.com/",
        "https://www.nba.com@attacker.invalid/report.pdf",
        "http://www.nba.com/players/injury-report",
    )
    for source in lookalikes:
        assert V.classify_row({"source": source}, "$.status_changes[0]", False) == "sourced-nonallowlist"
