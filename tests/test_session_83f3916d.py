"""Tests for session arena-83f3916d verification sweep.

Covers the independent auditor's invariants:
- the tamper-evident ledger chain re-verifies (and agrees with pipeline.core.ledger);
- frozen pre-registration hashes re-verify against the published canonical scheme;
- the generic redacted secret scan detects synthetic PEM fixtures without storing credential material;
- every published row either carries an official source link or an explicit
  UNVERIFIED/SIMULATED flag (never silently inferred);
- generated artifacts are valid.
"""
from __future__ import annotations

import base64
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify_session_83f3916d.py"


def _load():
    spec = importlib.util.spec_from_file_location("verify_session_83f3916d", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


V = _load()


def test_ledger_chain_independent_recompute():
    res = V.verify_ledger()
    assert res["ok"], res.get("problems")
    assert res["entries"] >= 1
    assert res["pipeline_cross_check"].get("ok") is True, res["pipeline_cross_check"]


def test_prereg_freeze_hashes_verify():
    res = V.verify_prereg()
    assert res["count"] >= 1
    bad = [f for f in res["files"] if f.get("ok") is False]
    assert not bad, bad
    lock_bad = [f for f in res["files"] if f.get("matches_lockfile") is False]
    assert not lock_bad, lock_bad


def test_secret_scanner_has_no_key_specific_value_or_fingerprint():
    res = V.secret_scan()
    assert res["key_specific_check"] == "disabled_no_secret_material_embedded"
    assert "COMPROMISED_KEY_BODY" not in SCRIPT.read_text()
    assert res["critical_count"] == 0, [f for f in res["findings"] if f["severity"] == "critical"]


def test_generic_pem_scan_detects_ephemeral_fixture_and_redacts_match(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "ROOT", tmp_path)
    monkeypatch.setattr(V, "SECRET_SCAN_SKIP_FILES", set())
    synthetic_body = base64.b64encode(bytes(range(48))).decode("ascii")
    (tmp_path / "synthetic.txt").write_text(
        "-----BEGIN PRIVATE KEY-----" + chr(10) + synthetic_body + chr(10) + "-----END PRIVATE KEY-----" + chr(10)
    )

    result = V.secret_scan()
    hits = [f for f in result["findings"] if f["pattern"] == "pem_embedded_key"]
    assert len(hits) == 1
    assert hits[0]["severity"] == "critical"
    assert hits[0]["match"] == "[REDACTED]"
    assert synthetic_body not in json.dumps(result)


def test_source_field_url_is_recognized_as_provenance():
    assert V.classify_row({"source": "https://ak-static.cms.nba.com/referee/injury/sample.pdf"}, "$.status_changes[0]", False) == "sourced"
    assert V.classify_row({"source": "UNVERIFIED"}, "$.rows[0]", False) == "flagged"


def test_draftkings_hosts_are_allowlisted_without_accepting_lookalikes():
    official_urls = (
        "https://sportsbook.draftkings.com/leagues/basketball/nba",
        "https://sportsbook-nash.draftkings.com/api/sportscontent/dkusva/v1/leagues/42648",
    )
    for url in official_urls:
        assert V.is_official_source_url(url)
        assert V.classify_row({"source_url": url}, "$.sources[0]", False) == "sourced"

    assert not V.is_official_source_url("https://sportsbook.draftkings.com.attacker.example/path")
    assert not V.is_official_source_url("https://sportsbook-nash.draftkings.com.attacker.example/path")
    assert not V.is_official_source_url("http://sportsbook.draftkings.com/leagues/basketball/nba")


def test_every_row_sourced_or_flagged():
    res = V.audit_rows()
    totals = res["totals"]
    assert totals["missing"] == 0, res["missing_samples"][:10]
    assert totals["sourced"] > 0
    # rows exist at all — the auditor is actually seeing the published data
    assert totals["sourced"] + totals["flagged"] + totals["flagged_inherited"] + totals["derived"] > 100


def test_canonical_contract_matches_pipeline():
    # the reimplementation of the canonical hash contract must byte-match the pipeline's
    sys.path.insert(0, str(ROOT))
    from pipeline.core.canonical import canonical_json as p_canon, sha256_obj as p_sha
    obj = {"b": 2.0, "a": [1, 2.5, {"z": 3.0}], "s": "ü"}
    assert V.canonical_json(obj) == p_canon(obj)
    assert V.sha256_obj(obj) == p_sha(obj)


def test_generated_artifacts_valid():
    data = ROOT / "data" / "session_83f3916d" / "verification.json"
    page = ROOT / "docs" / "session-83f3916d.html"
    if data.exists():
        doc = json.loads(data.read_text())
        assert doc["session"].startswith("arena/83f3916d")
        assert doc["ledger"]["ok"] is True
        assert isinstance(doc["secrets"]["critical_count"], int)
        # The generated artifact predates the generic-only scanner and is historical.
    if page.exists():
        html = page.read_text()
        assert "audit-data" in html
        assert "session-83f3916d.js" in html
        # no PEM material may ever render on the page
        assert "BEGIN PRIVATE KEY" not in html
