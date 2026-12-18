"""Regression tests for the session-ea948123 offline evidence audit."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from tools.session_ea948123 import evidence_drift_audit as audit


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _raw_fixture(root: Path, rows: list[dict]) -> bytes:
    path = root / audit.RAW_TICKS
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = "".join(json.dumps(row) + "\n" for row in rows).encode()
    path.write_bytes(raw)
    return raw


def test_legacy_comparison_ignores_timestamp_but_not_statistics() -> None:
    committed = {
        "generated_at": "2026-12-18T00:00:00Z",
        "counts": {"tick_rows": 2, "delta_obs": 1},
        "family_summary": {"nba": {"obs": 1}},
    }
    fresh = {
        "generated_at": "2026-12-18T01:00:00Z",
        "counts": {"tick_rows": 3, "delta_obs": 2},
        "family_summary": {"nba": {"obs": 1}},
    }
    result = audit.compare_legacy_documents(committed, fresh)
    assert result["matches_excluding_generated_at"] is False
    assert result["changed_top_level_keys"] == ["counts"]
    assert result["fresh_counts"]["tick_rows"] == 3


@pytest.mark.parametrize("document_path", [audit.TIME_PRICE_DOC, audit.ROBUSTNESS_DOC])
def test_current_study_fingerprint_detects_hash_and_row_drift(
    tmp_path: Path, document_path: Path
) -> None:
    rows = [{"ticker": "A"}, {"ticker": "B"}]
    raw = _raw_fixture(tmp_path, rows)
    digest = hashlib.sha256(raw).hexdigest()
    if document_path == audit.TIME_PRICE_DOC:
        inputs = {"ticks_sha256": digest, "ticks_lines": len(rows)}
    else:
        inputs = {"ticks": {"sha256": digest, "rows": len(rows)}}
    _write_json(tmp_path / document_path, {"inputs": inputs})

    matching = audit.check_tick_fingerprint(tmp_path, document_path, rows, raw)
    assert matching["status"] == "pass"

    _write_json(tmp_path / document_path, {"inputs": {}})
    stale = audit.check_tick_fingerprint(tmp_path, document_path, rows, raw)
    assert stale["status"] == "needs_review"
    assert stale["evidence"]["actual_rows"] == 2
    assert stale["evidence"]["actual_sha256"] == digest


def test_raw_provenance_is_not_inferred_from_an_endpoint_link() -> None:
    missing = audit.check_raw_provenance([{"ticker": "A"}, {"ticker": "B"}])
    assert missing["status"] == "needs_review"
    assert missing["evidence"]["rows_missing_source_url"] == 2
    assert missing["evidence"]["rows_missing_data_class"] == 2

    present = audit.check_raw_provenance([
        {"ticker": "A", "source_url": "https://example.test/A", "data_class": "OBSERVED"}
    ])
    assert present["status"] == "pass"


def test_legacy_report_and_machine_output_must_both_match(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    committed = {"generated_at": "old", "counts": {"tick_rows": 1}, "family_summary": {}}
    fresh = {"generated_at": "new", "counts": {"tick_rows": 2}, "family_summary": {}}
    _write_json(tmp_path / audit.LEGACY_STATS, committed)
    report_path = tmp_path / audit.LEGACY_REPORT
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("tick rows | 1 |", encoding="utf-8")
    monkeypatch.setattr(audit, "recompute_legacy_stats", lambda root: (fresh, None))

    stale = audit.check_legacy_artifact(tmp_path, [{"ticker": "A"}, {"ticker": "B"}])[0]
    assert stale["status"] == "needs_review"
    assert stale["evidence"]["raw_tick_rows"] == 2
    assert stale["evidence"]["report_contains_current_row_count"] is False
    assert stale["evidence"]["changed_top_level_keys"] == ["counts"]

    _write_json(tmp_path / audit.LEGACY_STATS, fresh)
    report_path.write_text("tick rows | 2 |", encoding="utf-8")
    current = audit.check_legacy_artifact(tmp_path, [{"ticker": "A"}, {"ticker": "B"}])[0]
    assert current["status"] == "pass"


def test_auxiliary_fingerprints_catch_resolution_and_candle_drift(tmp_path: Path) -> None:
    resolution_path = tmp_path / audit.RESOLUTIONS
    resolution_path.parent.mkdir(parents=True, exist_ok=True)
    resolution_path.write_text(json.dumps({"markets": [{}, {}]}), encoding="utf-8")
    resolution_hash = hashlib.sha256(resolution_path.read_bytes()).hexdigest()
    _write_json(tmp_path / audit.ROBUSTNESS_DOC, {
        "inputs": {"resolutions": {"sha256": "old", "markets": 2}}
    })
    stale = audit.check_auxiliary_fingerprints(tmp_path, audit.ROBUSTNESS_DOC)[0]
    assert stale["status"] == "needs_review"
    assert stale["evidence"]["actual_sha256"] == resolution_hash
    _write_json(tmp_path / audit.ROBUSTNESS_DOC, {
        "inputs": {"resolutions": {"sha256": resolution_hash, "markets": 2}}
    })
    assert audit.check_auxiliary_fingerprints(tmp_path, audit.ROBUSTNESS_DOC)[0]["status"] == "pass"

    candle_dir = tmp_path / audit.CANDLES
    candle_dir.mkdir(parents=True)
    for name in ("b.jsonl", "a.jsonl"):
        (candle_dir / name).write_text(name + "\n", encoding="utf-8")
    candle_hash = hashlib.sha256()
    for name in ("a.jsonl", "b.jsonl"):
        candle_hash.update(name.encode())
        candle_hash.update((candle_dir / name).read_bytes())
    _write_json(tmp_path / audit.TIME_PRICE_DOC, {"inputs": {
        "resolutions_sha256": resolution_hash,
        "candles_sha256": candle_hash.hexdigest(),
        "candle_files": 2,
    }})
    checks = audit.check_auxiliary_fingerprints(tmp_path, audit.TIME_PRICE_DOC)
    assert [check["status"] for check in checks] == ["pass", "pass"]
    (candle_dir / "a.jsonl").write_text("changed\n", encoding="utf-8")
    assert audit.check_auxiliary_fingerprints(tmp_path, audit.TIME_PRICE_DOC)[1]["status"] == "needs_review"


def test_legacy_narrative_flags_exact_unqualified_causal_wording(tmp_path: Path) -> None:
    report_path = tmp_path / audit.LEGACY_REPORT
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        "Time-to-close is the dominant volatility covariate in this dataset.",
        encoding="utf-8",
    )
    _write_json(tmp_path / audit.ROBUSTNESS_DOC, {
        "confounds_and_robustness": {"why": "topic composition is not randomized"},
        "note": "descriptive only",
    })
    flagged = audit.check_legacy_narrative(tmp_path)
    assert flagged["status"] == "needs_review"
    assert flagged["evidence"]["exact_phrase_present"] is True
    assert flagged["evidence"]["robustness_why"] == "topic composition is not randomized"

    report_path.write_text("Time-to-close is associated with price in this sample.", encoding="utf-8")
    assert audit.check_legacy_narrative(tmp_path)["status"] == "pass"


def test_repository_audit_is_offline_and_explicitly_not_trade_evidence() -> None:
    report = audit.build_audit(
        audit.ROOT, now=datetime(2026, 12, 18, 23, 30, tzinfo=timezone.utc)
    )
    assert report["network_calls"] == 0
    assert report["credential_values_read"] is False
    assert report["orders_placed"] is False
    assert report["external_sources_fetched"] is False
    assert "not fresh official-source verification" in report["scope_limit"]
    assert report["checks"]
