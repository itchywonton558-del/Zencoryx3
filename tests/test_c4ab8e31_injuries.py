"""Provenance contract for consecutive official NBA injury-report diffs.

Session arena-c4ab8e31. These tests use synthetic shapes only; they do not
assert that any fictional player/status is a real sports fact.
"""
from __future__ import annotations

import glob
import importlib.util
import json
from pathlib import Path
import sys

from pipeline.build import build_site

ROOT = Path(__file__).resolve().parents[1]
AUDITOR_PATH = ROOT / "scripts" / "verify_session_83f3916d.py"
SPEC = importlib.util.spec_from_file_location("c4_independent_row_auditor", AUDITOR_PATH)
AUDITOR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = AUDITOR
SPEC.loader.exec_module(AUDITOR)

CURRENT_PDF = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-17_12_45PM.pdf"
PREVIOUS_PDF = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-17_09_45AM.pdf"


def _latest(pdf_url=CURRENT_PDF):
    return {
        "revision_label": "2026-12-17 12:45 PM ET",
        "previous_revision_label": "2026-12-17 09:45 AM ET",
        "retrieved_at": "2026-12-17T20:40:15Z",
        "pdf_url": pdf_url,
        "rows": [],
        "changes_vs_previous": [{
            "player": "Example, Player",
            "team": "Example Team",
            "matchup": "AAA@BBB",
            "prev_status": "Questionable",
            "new_status": "Probable",
            "change": "status_change",
        }],
    }


def _manifest():
    return [{
        "filename": "Injury-Report_2026-12-17_09_45AM.pdf",
        "revision_label": "2026-12-17 09:45 AM ET",
        "retrieved_at": "2026-12-17T16:01:55Z",
        "url": PREVIOUS_PDF,
        "sha256": "a" * 64,
        "rows_parsed": 1,
        "text_path": "synthetic.txt",
    }]


def _build(monkeypatch, latest, manifest):
    monkeypatch.setattr(build_site, "_now", lambda: "2026-12-18T00:00:00Z")
    monkeypatch.setattr(
        build_site,
        "_load_data",
        lambda path: latest if path == "data/injuries/nba/latest.json" else {},
    )
    monkeypatch.setattr(
        build_site,
        "_load_jsonl",
        lambda path: manifest if path == "data/injuries/nba/reports.jsonl" else [],
    )
    monkeypatch.setattr(glob, "glob", lambda *args, **kwargs: [])
    written = {}
    monkeypatch.setattr(build_site, "_write", lambda name, doc: written.setdefault(name, doc))
    result = build_site.build_injuries()
    assert written["injuries.json"] == result
    return result


def test_diff_row_has_both_official_sources_and_timestamps(monkeypatch) -> None:
    doc = _build(monkeypatch, _latest(), _manifest())
    row = doc["status_changes"][0]
    assert row["source_url"] == CURRENT_PDF
    assert row["previous_source_url"] == PREVIOUS_PDF
    assert row["changed_at"] == "2026-12-17 12:45 PM ET"
    assert row["previous_revision_time"] == "2026-12-17 09:45 AM ET"
    assert row["retrieved_at"] == "2026-12-17T20:40:15Z"
    assert row["previous_retrieval_time"] == "2026-12-17T16:01:55Z"
    assert row["verified"] is True
    assert row["verification_status"] == "VERIFIED"
    # Pin the actual independent auditor, rather than a self-declared check.
    assert AUDITOR.classify_row(row, "$.status_changes[0]", False) == "sourced"


def test_missing_current_pdf_is_blank_and_flagged(monkeypatch) -> None:
    doc = _build(monkeypatch, _latest(pdf_url=None), _manifest())
    row = doc["status_changes"][0]
    assert row["source_url"] is None
    assert row["verified"] is False
    assert row["verification_status"] == "UNVERIFIED"
    assert AUDITOR.classify_row(row, "$.status_changes[0]", False) == "flagged"


def test_missing_previous_report_makes_the_diff_unverified(monkeypatch) -> None:
    doc = _build(monkeypatch, _latest(), [])
    row = doc["status_changes"][0]
    assert row["source_url"] == CURRENT_PDF
    assert row["previous_source_url"] is None
    assert row["previous_retrieval_time"] is None
    assert row["verified"] is False
    assert row["verification_status"] == "UNVERIFIED"


def test_real_published_injury_rows_pass_the_independent_auditor() -> None:
    path = ROOT / "docs" / "data" / "injuries.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    for index, row in enumerate(doc.get("status_changes") or []):
        classification = AUDITOR.classify_row(row, f"$.status_changes[{index}]", False)
        assert classification in {"sourced", "flagged"}, (index, classification, row)
        if row.get("verified") is True:
            assert row.get("source_url", "").startswith("https://")
            assert row.get("previous_source_url", "").startswith("https://")
