"""Adversarial tests for the offline arena-daa00cc7 integrity auditor."""
from __future__ import annotations

from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit_daa00cc7.py"
SPEC = importlib.util.spec_from_file_location("audit_daa00cc7", SCRIPT)
assert SPEC and SPEC.loader
m = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = m
SPEC.loader.exec_module(m)
COMMIT = "d3099771a402ecb62cc7933e1d075ea8c29fa01e"
STAMP = "2026-12-18T23:52:43Z"


@pytest.fixture(scope="module")
def frozen_snapshot():
    preliminary = m.build_report(ROOT, COMMIT, STAMP)
    snapshot, metadata = m.make_input_snapshot(ROOT, preliminary)
    expected = m.build_report(ROOT, COMMIT, STAMP, metadata)
    return snapshot, metadata, expected


def audit_at(root: Path) -> m.Audit:
    return m.Audit(root, COMMIT, STAMP)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def by_id(audit: m.Audit) -> dict[str, dict]:
    return {row["id"]: row for row in audit.checks}


def test_http_call_inventory_distinguishes_redirect_refusal() -> None:
    safe = """
import requests
requests.get('https://demo.invalid', headers={}, timeout=20, allow_redirects=False)
"""
    legacy = """
import requests
requests.get('https://demo.invalid', headers={}, timeout=20)
"""
    safe_calls, safe_error = m.http_calls(safe)
    legacy_calls, legacy_error = m.http_calls(legacy)
    assert safe_error is legacy_error is None
    assert safe_calls[0]["allow_redirects"] is False
    assert safe_calls[0]["timeout_present"] is True
    assert legacy_calls[0]["allow_redirects"] is None
    calls, error = m.http_calls("not valid python !")
    assert calls == [] and error.startswith("SyntaxError:")


def test_workflow_patterns_fail_closed_and_safe_main_guard_is_quiet(tmp_path) -> None:
    a = audit_at(tmp_path)
    risky = """
on:
  pull_request_target:
  schedule:
  workflow_dispatch:
permissions:
  contents: write
jobs:
  run:
    env:
      KALSHI_PRIVATE_KEY: ${{ secrets.KALSHI_PRIVATE_KEY }}
    steps:
      - uses: actions/checkout@v4
        with:
          ref: ${{ github.ref_name }}
      - run: python scripts/demo_trade_run.py --mode cycle
"""
    findings = m.workflow_findings(a, ".github/workflows/risky.yml", risky)
    categories = {row["category"] for row in findings}
    assert categories == {
        "UNTRUSTED-TRIGGER", "DISPATCH-REF", "MUTABLE-CHECKOUT",
        "JOB-SCOPE", "AUTOMATED-ORDERS",
    }
    assert next(row for row in findings if row["category"] == "UNTRUSTED-TRIGGER")["severity"] == "critical"
    assert next(row for row in findings if row["category"] == "MUTABLE-CHECKOUT")["status"] == "fail"
    assert all(row["source_url"].startswith("https://github.com/") for row in findings)
    assert len({row["id"] for row in findings}) == len(findings)

    safe = """
on:
  workflow_dispatch:
permissions:
  contents: read
jobs:
  auth:
    if: github.ref == 'refs/heads/main'
    steps:
      - uses: actions/checkout@v4
        with:
          ref: main
      - env:
          KALSHI_PRIVATE_KEY: ${{ secrets.KALSHI_PRIVATE_KEY }}
        run: python scripts/kalshi_readonly_auth_check.py
"""
    assert m.workflow_findings(a, ".github/workflows/safe.yml", safe) == []


def test_repo_url_rejects_traversal_and_preserves_fixed_branch_slash() -> None:
    assert m.repo_url("../secret", COMMIT) == m.REPO
    assert m.repo_url("/absolute", COMMIT) == m.REPO
    url = m.repo_url("docs/data/a b.json", COMMIT)
    assert url == f"{m.REPO}/blob/{COMMIT}/docs/data/a%20b.json"
    assert m.repo_url("docs/", COMMIT).startswith(f"{m.REPO}/tree/{COMMIT}/")
    fallback = m.repo_url("scripts/audit_daa00cc7.py", None)
    assert "/blob/arena/daa00cc7-zencoryx3/" in fallback


def test_documentation_counts_include_all_outputs_and_track_file_creation(tmp_path) -> None:
    (tmp_path / "docs/data").mkdir(parents=True)
    (tmp_path / "docs/shared.html").write_text("shared", encoding="utf-8")
    own_page = tmp_path / "docs/review-daa00cc7.html"
    own_page.write_text("own", encoding="utf-8")
    (tmp_path / "docs/review-other-session.html").write_text("other", encoding="utf-8")
    (tmp_path / "docs/data/shared.json").write_text("{}", encoding="utf-8")
    own_payload = tmp_path / "docs/data/review_daa00cc7.json"
    own_payload.write_text("{}", encoding="utf-8")
    counts = m.documentation_counts(tmp_path)
    assert counts["pages"] == 3  # shared + DAA + the other session: same universe as site check
    assert counts["data_files"] == 2
    assert counts["scope"].startswith("all top-level")

    # Rewriting existing report bytes is deterministic; creating a page is not ignored.
    own_page.write_text("rewritten with a different length", encoding="utf-8")
    own_payload.write_text('{"rewritten": true}', encoding="utf-8")
    assert m.documentation_counts(tmp_path) == counts
    (tmp_path / "docs/new-session.html").write_text("new", encoding="utf-8")
    assert m.documentation_counts(tmp_path)["pages"] == 4


def test_time_price_hash_mismatch_fails_then_exact_pin_passes(tmp_path) -> None:
    tick = tmp_path / "data/ticks.jsonl"
    tick.parent.mkdir(parents=True)
    tick.write_bytes(b"one\ntwo\n")
    actual = hashlib.sha256(tick.read_bytes()).hexdigest()
    doc_path = tmp_path / "docs/data/time_price_robustness.json"
    write_json(doc_path, {
        "generated_at": STAMP, "data_class": "RECORDED-OBSERVATION",
        "inputs": {"ticks": {"path": "data/ticks.jsonl", "sha256": "0" * 64}},
    })
    a = audit_at(tmp_path)
    rows = m.audit_time_price(a, set())
    check = by_id(a)["DAA-TIME-PRICE-HASHES"]
    assert check["status"] == "fail"
    assert rows[0]["actual_sha256"] == actual
    assert rows[0]["match"] is False

    write_json(doc_path, {
        "generated_at": STAMP, "data_class": "RECORDED-OBSERVATION",
        "inputs": {"ticks": {"path": "data/ticks.jsonl", "sha256": actual}},
    })
    b = audit_at(tmp_path)
    m.audit_time_price(b, set())
    assert by_id(b)["DAA-TIME-PRICE-HASHES"]["status"] == "pass"


def test_malformed_json_and_wrong_container_types_never_become_values(tmp_path) -> None:
    doc = tmp_path / "docs/data/time_price_robustness.json"
    doc.parent.mkdir(parents=True)
    doc.write_text("{not-json", encoding="utf-8")
    a = audit_at(tmp_path)
    assert m.audit_time_price(a, set()) == []
    assert by_id(a)["DAA-TIME-PRICE-HASHES"]["status"] == "unverified"
    assert by_id(a)["DAA-TIME-PRICE-HASHES"]["observed"]["generated_at"] is None
    assert any(row["error"] == "InvalidJSON" for row in a.errors)

    write_json(tmp_path / "artifacts/site_check.json", {"checks": [], "pages": 0})
    (tmp_path / "docs/data").mkdir(parents=True, exist_ok=True)
    b = audit_at(tmp_path)
    m.audit_site_check(b, set())  # must not call .get on the list container
    assert by_id(b)["DAA-SITE-CHECK-DRIFT"]["status"] in {"fail", "unverified"}


def demo_fixture(tmp_path: Path, *, trades_total=2, open_total=0) -> None:
    rows = [
        {"status": "settled", "pnl_usd": 0.14, "order": {"order_id": "order-1"}},
        {"status": "resting", "pnl_usd": None, "order": {"order_id": "order-2"}},
    ]
    path = tmp_path / "data/demo/trades.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    write_json(tmp_path / "data/demo/summary.json", {
        "generated_at": STAMP, "data_class": "OBSERVED", "trades_total": trades_total,
        "settled_total": 1, "net_pnl_usd_settled": 0.14, "won": 1,
        "open_total": open_total, "filled_or_open": 1,
        "gate_min_settled": 200, "gate_status": "insufficient sample (1/200)",
        "strategy_id": "fixture",
    })


def test_demo_reconciliation_checks_counts_pnl_and_open_semantics(tmp_path) -> None:
    demo_fixture(tmp_path)
    a = audit_at(tmp_path)
    m.audit_demo(a, set())
    checks = by_id(a)
    assert checks["DAA-DEMO-ARITHMETIC"]["status"] == "pass"
    assert checks["DAA-DEMO-ARITHMETIC"]["observed"]["computed_settled_pnl_usd"] == "0.14"
    assert checks["DAA-DEMO-ARITHMETIC"]["observed"]["account_verified"] is False
    assert checks["DAA-DEMO-OPEN-DEFINITION"]["status"] == "review"
    assert checks["DAA-DEMO-OPEN-DEFINITION"]["observed"]["filled_plus_resting"] == 1
    assert checks["DAA-DEMO-PROMOTION-GATE"]["status"] == "pass"

    demo_fixture(tmp_path, trades_total=99)
    b = audit_at(tmp_path)
    m.audit_demo(b, set())
    assert by_id(b)["DAA-DEMO-ARITHMETIC"]["status"] == "fail"

    demo_fixture(tmp_path, open_total=None)
    c = audit_at(tmp_path)
    m.audit_demo(c, set())
    assert by_id(c)["DAA-DEMO-OPEN-DEFINITION"]["status"] == "unverified"
    assert by_id(c)["DAA-DEMO-OPEN-DEFINITION"]["observed"]["summary_open_total"] is None


def test_auth_result_excludes_account_and_free_text_fields(tmp_path) -> None:
    run_id = 50412827304
    write_json(tmp_path / "data/review/daa00cc7/auth_result.json", {
        "schema": "daa00cc7/auth-result/v1", "authentication_succeeded": True,
        "run_id": run_id, "workflow": "kalshi_readonly_auth.yml", "ref": "main",
        "observed_at": STAMP, "source_url": f"{m.REPO}/actions/runs/{run_id}",
        "secret_values_included": False, "account_fields_included": False,
        "balance_cents": 999999, "evidence": "free text must not be copied",
    })
    a = audit_at(tmp_path)
    result = m.audit_auth_result(a, set())
    assert result["authentication_succeeded"] is True
    assert "balance_cents" not in result and "evidence" not in result
    serialized = json.dumps(a.checks[0])
    assert "999999" not in serialized and "free text" not in serialized


def test_full_report_is_deterministic_and_every_table_row_has_a_source() -> None:
    first = m.build_report(ROOT, COMMIT, STAMP)
    second = m.build_report(ROOT, COMMIT, STAMP)
    assert first == second
    assert first["schema"] == m.SCHEMA
    assert first["data_class"] == "OBSERVED" and first["mode"] == "GATED"
    assert first["publishable"] is False and first["decision"] == "NO_BET_NO_NEW_ORDER"
    assert first["network_requests_made_by_auditor"] == 0
    assert first["orders_placed_by_auditor"] == 0
    assert first["authentication"]["authentication_succeeded"] is True
    assert first["authentication"]["run_id"] == 50412827304
    assert set(first["surfaces"]) == {"projection", "morning_research", "bet"}
    counts = Counter(row["status"] for row in first["checks"])
    assert first["summary"]["checks"] == len(first["checks"])
    for status in ("pass", "fail", "review", "unverified"):
        assert first["summary"][status] == counts.get(status, 0)
    for row in first["checks"] + first["workflow_findings"] + first["inputs"] + first["questions"]:
        assert row["source_url"].startswith("https://"), row
    for row in first["inputs"]:
        assert row["sha256"] is None or len(row["sha256"]) == 64
    assert "BEGIN PRIVATE KEY" not in json.dumps(first)


def test_frozen_snapshot_is_deterministic_and_rebuilds_exactly(frozen_snapshot) -> None:
    snapshot, metadata, expected = frozen_snapshot
    preliminary = m.build_report(ROOT, COMMIT, STAMP)
    repeated, repeated_metadata = m.make_input_snapshot(ROOT, preliminary)
    assert repeated == snapshot
    assert repeated_metadata == metadata
    assert m.rebuild_from_input_snapshot(snapshot, metadata, COMMIT, STAMP) == expected
    assert metadata["format"] == m.SNAPSHOT_FORMAT
    assert metadata["path"] == m.SNAPSHOT_PATH
    assert metadata["files"] > 0 and metadata["bytes"] == len(snapshot)


def test_frozen_snapshot_rejects_corruption_and_traversal(frozen_snapshot) -> None:
    snapshot, metadata, _ = frozen_snapshot
    bad_hash = dict(metadata, sha256="0" * 64)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        m.rebuild_from_input_snapshot(snapshot, bad_hash, COMMIT, STAMP)

    changed = bytearray(snapshot)
    changed[len(changed) // 2] ^= 1
    changed_bytes = bytes(changed)
    changed_metadata = dict(metadata, sha256=hashlib.sha256(changed_bytes).hexdigest(),
                            bytes=len(changed_bytes))
    with pytest.raises((ValueError, zipfile.BadZipFile, json.JSONDecodeError)):
        m.rebuild_from_input_snapshot(changed_bytes, changed_metadata, COMMIT, STAMP)

    for unsafe in ("../escape", "/absolute", "a/../../escape", "a\\escape"):
        with pytest.raises(ValueError, match="unsafe snapshot path"):
            m.snapshot_relative(unsafe)


def test_frozen_rebuild_uses_no_network_or_git_subprocess(monkeypatch, frozen_snapshot) -> None:
    snapshot, metadata, expected = frozen_snapshot
    def forbidden(*args, **kwargs):
        raise AssertionError("network/subprocess access is forbidden in this test")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    assert m.rebuild_from_input_snapshot(snapshot, metadata, COMMIT, STAMP) == expected


def test_report_generation_uses_no_network_or_git_subprocess(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("network/subprocess access is forbidden in this test")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    report = m.build_report(ROOT, COMMIT, STAMP)
    assert report["inputs"]
    assert report["network_requests_made_by_auditor"] == 0


def test_cli_honors_root_defaults_and_strict_exit(monkeypatch, tmp_path) -> None:
    fake = {
        "schema": m.SCHEMA, "ok": False,
        "summary": {"fail": 1, "unverified": 0, "decision": "NO_BET_NO_NEW_ORDER"},
    }
    monkeypatch.setattr(m, "generate_report", lambda root, commit, stamp: fake)
    rc = m.main(["--root", str(tmp_path), "--commit", COMMIT, "--generated-at", STAMP])
    assert rc == 0
    out = tmp_path / "data/review/daa00cc7/audit.json"
    page = tmp_path / "docs/data/review_daa00cc7.json"
    assert json.loads(out.read_text()) == fake
    assert json.loads(page.read_text()) == fake
    assert m.main([
        "--root", str(tmp_path), "--commit", COMMIT, "--generated-at", STAMP, "--strict",
    ]) == 2
