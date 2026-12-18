"""Publication checks for the standalone 775dff50 flagged audit page."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

from scripts import build_cluster_audit_page_775dff50 as page

ROOT = Path(__file__).resolve().parents[1]


def test_published_copies_and_source_links_are_complete():
    before = json.loads((ROOT / "data/review/cluster_audit_775dff50_before.json").read_text())
    after = json.loads((ROOT / "data/review/cluster_audit_775dff50_after.json").read_text())
    published_before = json.loads((ROOT / "docs/data/cluster_audit_775dff50_before.json").read_text())
    published_after = json.loads((ROOT / "docs/data/cluster_audit_775dff50_after.json").read_text())
    summary = json.loads((ROOT / "docs/data/cluster_audit_775dff50_summary.json").read_text())
    assert published_before == before
    assert published_after == after
    assert summary["inputs_fingerprint"] == before["source"]["inputs_fingerprint"] == after["source"]["inputs_fingerprint"]
    report_path = ROOT / "data/marketlab/report.json"
    report = json.loads(report_path.read_text())
    assert after["source"]["report_sha256"] == hashlib.sha256(report_path.read_bytes()).hexdigest()
    assert after["source"]["replay_code_sha256"] == hashlib.sha256((ROOT / "marketlab/replay.py").read_bytes()).hexdigest()
    replay = json.loads((ROOT / "data/review/marketlab_replay_after_775dff50.json").read_text())
    assert replay["replayed_at"] == report["replayed_at"]
    assert after["source"]["replay_doc_sha256"] == hashlib.sha256((ROOT / "data/review/marketlab_replay_after_775dff50.json").read_bytes()).hexdigest()
    assert summary["trading_authorized"] is False
    assert summary["publishable_as_bet"] is False
    rows = (summary["comparison"] + summary["strategies"] + summary["irregularities"]
            + summary["questions"])
    assert rows
    for row in rows:
        assert row.get("official_source") or row.get("source_url"), row.get("id", row.get("metric"))
        evidence = row.get("evidence") or row.get("after_evidence")
        assert evidence, row.get("id", row.get("metric"))
        assert (ROOT / "docs" / evidence).exists(), evidence
    for item in summary["evidence"]:
        assert (ROOT / "docs" / item["url"]).exists()
        assert len(item["sha256"]) == 64


def test_summary_rejects_uncontrolled_before_after_pair():
    before = json.loads((ROOT / "data/review/cluster_audit_775dff50_before.json").read_text())
    after = copy.deepcopy(before)
    after["source"]["inputs_fingerprint"] = "different-inputs"
    report = json.loads((ROOT / "data/marketlab/report.json").read_text())
    with pytest.raises(ValueError, match="same inputs fingerprint|do not share"):
        page.build_summary(before, after, report)


def test_summary_rejects_null_or_mismatched_provenance():
    before = json.loads((ROOT / "data/review/cluster_audit_775dff50_before.json").read_text())
    after = json.loads((ROOT / "data/review/cluster_audit_775dff50_after.json").read_text())
    report = json.loads((ROOT / "data/marketlab/report.json").read_text())

    null_before = copy.deepcopy(before)
    null_after = copy.deepcopy(after)
    null_before["source"]["inputs_fingerprint"] = None
    null_after["source"]["inputs_fingerprint"] = None
    with pytest.raises(ValueError, match="64 lowercase hexadecimal"):
        page.build_summary(null_before, null_after, report)

    bad_code = copy.deepcopy(after)
    bad_code["source"]["replay_code_sha256"] = "marketlab/replay.py"
    with pytest.raises(ValueError, match="replay code SHA-256"):
        page.build_summary(before, bad_code, report)

    other_report = copy.deepcopy(report)
    other_report["inputs_fingerprint"] = "0" * 64
    with pytest.raises(ValueError, match="current report"):
        page.build_summary(before, after, other_report)


def test_close_question_uses_current_audit_count():
    before = json.loads((ROOT / "data/review/cluster_audit_775dff50_before.json").read_text())
    after = json.loads((ROOT / "data/review/cluster_audit_775dff50_after.json").read_text())
    report = json.loads((ROOT / "data/marketlab/report.json").read_text())
    summary = page.build_summary(before, after, report)
    question = next(row for row in summary["questions"] if row["id"] == "Q-CLOSE")
    expected = f"{after['close_time_audit']['missing_close_rows']:,}"
    assert expected in question["question"]
    assert "1,772" not in question["question"]


def test_check_mode_is_nonwriting(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(page, "OUT", tmp_path)
    documents = page.render_documents(
        page.load(page.BEFORE), page.load(page.AFTER), page.load(page.REPORT))
    for name, text in documents.items():
        (tmp_path / name).write_text(text)
    before = {name: hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
              for name in documents}
    assert page.main(["--check"]) == 0
    assert before == {name: hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
                      for name in documents}
    (tmp_path / page.NAMES[2]).write_text("{}\n")
    stale_hash = hashlib.sha256((tmp_path / page.NAMES[2]).read_bytes()).hexdigest()
    assert page.main(["--check"]) == 1
    assert hashlib.sha256((tmp_path / page.NAMES[2]).read_bytes()).hexdigest() == stale_hash
    assert "stale" in capsys.readouterr().err


def test_page_is_explicitly_flagged_and_has_shared_mounts():
    html = (ROOT / "docs/cluster-audit-775dff50.html").read_text()
    assert "Flagged for Review" in html
    assert "No strategy is authorized or publishable as a bet" in html
    assert 'id="site-nav"' in html and 'id="page-footer"' in html
    assert "cluster_audit_775dff50_summary.json" in html
