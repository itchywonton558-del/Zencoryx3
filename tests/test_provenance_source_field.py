"""Regression tests for the published-row provenance auditor's source schema."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify_session_83f3916d.py"
SPEC = importlib.util.spec_from_file_location("verify_session_83f3916d_source_test", SCRIPT)
AUDITOR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = AUDITOR
SPEC.loader.exec_module(AUDITOR)


def test_http_url_in_source_field_counts_as_sourced():
    row = {
        "player": "Example Player",
        "source": "https://www.nba.com/",
    }
    assert AUDITOR.classify_row(row, "$.status_changes[0]", False) == "sourced"


def test_source_label_is_a_flag_not_a_url():
    row = {"player": "Example Player", "source": "UNVERIFIED"}
    assert AUDITOR.classify_row(row, "$.status_changes[0]", False) == "flagged"


def test_existing_url_fields_keep_precedence():
    row = {
        "source_url": "https://www.nba.com/",
        "source": "https://example.invalid/not-the-selected-source",
    }
    assert AUDITOR.classify_row(row, "$.rows[0]", False) == "sourced"
