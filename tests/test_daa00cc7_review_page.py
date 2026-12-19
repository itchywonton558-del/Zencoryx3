"""Browser-payload and lineage checks for the standalone daa00cc7 review."""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs/review-daa00cc7.html"
SCRIPT = ROOT / "docs/assets/js/review_daa00cc7.js"
PAYLOAD = ROOT / "docs/data/review_daa00cc7.json"
AUDITOR = ROOT / "scripts/audit_daa00cc7.py"
EXPECTED_COMMIT = "a229cbe66f154ad67de1c601833789959caec73b"
EXPECTED_STAMP = "2026-12-19T00:16:42Z"

SPEC = importlib.util.spec_from_file_location("audit_daa00cc7_page", AUDITOR)
assert SPEC and SPEC.loader
m = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = m
SPEC.loader.exec_module(m)


def doc() -> dict:
    return json.loads(PAYLOAD.read_text(encoding="utf-8"))


def test_claim_scope_and_shared_navigation_remain_untouched() -> None:
    coordination = (ROOT / "COORDINATION.md").read_text(encoding="utf-8")
    claim = next(line for line in coordination.splitlines() if line.startswith("| DAA-3 |"))
    for path in ("docs/review-daa00cc7.html", "docs/assets/js/review_daa00cc7.js",
                 "docs/data/review_daa00cc7.json", "tests/test_daa00cc7_*.py"):
        assert f"`{path}`" in claim
    navigation = (ROOT / "docs/assets/js/site.js").read_text(encoding="utf-8")
    assert "review-daa00cc7" not in navigation
    assert "review_daa00cc7" not in navigation


def test_page_is_standalone_and_separates_projection_from_bet() -> None:
    html = PAGE.read_text(encoding="utf-8")
    assert html.index('id="projection-surface"') < html.index('id="bet-surface"')
    assert 'id="findings"' in html and 'id="workflow-review"' in html
    assert 'id="questions"' in html and 'id="limitations"' in html
    assert 'id="review-queue"' in html and 'id="evidence"' in html
    assert 'href="data/review_daa00cc7.json"' in html
    assert 'src="assets/js/review_daa00cc7.js"' in html
    assert 'id="site-nav"' in html and 'id="page-footer"' in html
    assert "https://" not in html and "http://" not in html
    assert "NO BET" in html and "no new order" in html


def test_payload_lineage_counts_and_sources() -> None:
    payload = doc()
    assert payload["schema"] == "zencoryx.daa00cc7.audit/v1"
    assert payload["source_commit"] == EXPECTED_COMMIT
    assert payload["generated_at"] == EXPECTED_STAMP
    assert payload["data_class"] == "OBSERVED" and payload["mode"] == "GATED"
    assert payload["publishable"] is False and payload["ok"] is False
    assert payload["decision"] == "NO_BET_NO_NEW_ORDER"
    assert payload["network_requests_made_by_auditor"] == 0
    assert payload["orders_placed_by_auditor"] == 0
    snapshot = payload["input_snapshot"]
    assert set(snapshot) == {"format", "path", "sha256", "bytes", "files"}
    assert snapshot["format"] == "zencoryx.daa00cc7.input-snapshot/v1"
    assert snapshot["path"] == "data/review/daa00cc7/input_snapshot.zip"
    assert len(snapshot["sha256"]) == 64 and snapshot["bytes"] > 0 and snapshot["files"] > 0
    assert payload["authentication"]["authentication_succeeded"] is True
    assert payload["authentication"]["run_id"] == 50412827304
    assert payload["surfaces"]["bet"]["publishable"] is False
    assert payload["demo_artifact"]["account_verified"] is False
    counts = {key: 0 for key in ("pass", "fail", "review", "unverified")}
    for row in payload["checks"]:
        counts[row["status"]] += 1
    assert payload["summary"]["checks"] == len(payload["checks"])
    for key, value in counts.items():
        assert payload["summary"][key] == value
    assert payload["summary"]["workflow_findings"] == len(payload["workflow_findings"])
    for row in (payload["checks"] + payload["workflow_findings"] + payload["inputs"] + payload["questions"]):
        assert row["source_url"].startswith("https://"), row
    for row in payload["inputs"]:
        assert row["available"] is True
        assert len(row["sha256"]) == 64
        assert row["bytes"] > 0


def test_committed_payload_rebuilds_exactly_from_pinned_inputs() -> None:
    payload = doc()
    metadata = payload["input_snapshot"]
    snapshot = (ROOT / metadata["path"]).read_bytes()
    rebuilt = m.rebuild_from_input_snapshot(
        snapshot, metadata, payload["source_commit"], payload["generated_at"],
    )
    assert rebuilt == payload


def test_auth_and_payload_exclude_sensitive_values() -> None:
    payload = doc()
    allowed_auth = {
        "authentication_succeeded", "run_id", "workflow", "ref", "observed_at",
        "source_url", "evidence_type", "secret_values_included", "account_fields_included",
    }
    assert set(payload["authentication"]) == allowed_auth
    forbidden = {
        "balance_cents", "balance_dollars", "portfolio", "positions", "private_key",
        "kalshi_private_key", "kalshi_key_id", "signature", "kalshi-access-signature",
    }
    def walk(value) -> None:
        if isinstance(value, dict):
            assert not (set(value) & forbidden), set(value) & forbidden
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)
    walk(payload)
    assert ("BEGIN " + "PRIVATE KEY") not in json.dumps(payload)


def run_js(payload: dict) -> dict:
    runner = r"""
const fs = require('fs');
const vm = require('vm');
const context = { window: {}, console, URL, Number, String, Object, Array, Set, Promise, Error, JSON };
vm.createContext(context);
let source = fs.readFileSync('docs/assets/js/review_daa00cc7.js', 'utf8');
source = source.replace('  load();\n', '\n');
vm.runInContext(source, context);
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const api = context.window.ReviewDAA;
const result = {
  problems: api.payloadProblems(input),
  nullValue: api.fmt(null),
  zeroValue: api.fmt(0),
  falseValue: api.fmt(false),
  badUrl: api.validHttp('http://example.com'),
  credentialUrl: api.validHttp('https://user:pass@example.com'),
  goodUrl: api.validHttp('https://github.com/itchywonton558-del/Zencoryx3'),
  failRows: api.selectByStatus(input.checks, 'fail').length,
  allRows: api.selectByStatus(input.checks, 'all').length,
};
process.stdout.write(JSON.stringify(result));
"""
    completed = subprocess.run(
        ["node", "-e", runner], cwd=ROOT, input=json.dumps(payload),
        text=True, capture_output=True, check=True,
    )
    return json.loads(completed.stdout)


def test_actual_javascript_accepts_valid_payload_and_preserves_null_zero() -> None:
    payload = doc()
    result = run_js(payload)
    assert result["problems"] == []
    assert result["nullValue"] == "—"
    assert result["zeroValue"] == "0"
    assert result["falseValue"] == "false"
    assert result["badUrl"] is False and result["credentialUrl"] is False
    assert result["goodUrl"] is True
    assert result["failRows"] == payload["summary"]["fail"]
    assert result["allRows"] == len(payload["checks"])


@pytest.mark.parametrize("mutation", [
    "data_class", "mode", "publishable", "decision", "summary_count", "commit",
    "check_source", "input_hash", "bet_open", "account_verified", "auth_balance",
    "auth_run", "checks_array", "baseline", "network", "private_marker",
    "snapshot_missing", "snapshot_hash", "snapshot_path",
])
def test_actual_javascript_rejects_corrupt_payload(mutation: str) -> None:
    payload = copy.deepcopy(doc())
    if mutation == "data_class":
        payload["data_class"] = "LIVE"
    elif mutation == "mode":
        payload["mode"] = "LIVE"
    elif mutation == "publishable":
        payload["publishable"] = True
    elif mutation == "decision":
        payload["decision"] = "BET"
    elif mutation == "summary_count":
        payload["summary"]["fail"] += 1
    elif mutation == "commit":
        payload["source_commit"] = "abc"
    elif mutation == "check_source":
        payload["checks"][0]["source_url"] = "http://insecure.invalid"
    elif mutation == "input_hash":
        payload["inputs"][0]["sha256"] = "bad"
    elif mutation == "bet_open":
        payload["surfaces"]["bet"]["publishable"] = True
    elif mutation == "account_verified":
        payload["demo_artifact"]["account_verified"] = True
    elif mutation == "auth_balance":
        payload["authentication"]["balance_cents"] = 1
    elif mutation == "auth_run":
        payload["authentication"]["run_id"] += 1
    elif mutation == "checks_array":
        payload["checks"] = {}
    elif mutation == "baseline":
        payload["test_evidence"] = None
    elif mutation == "network":
        payload["network_requests_made_by_auditor"] = 1
    elif mutation == "private_marker":
        payload["limitations"].append("BEGIN " + "PRIVATE KEY")
    elif mutation == "snapshot_missing":
        payload["input_snapshot"] = None
    elif mutation == "snapshot_hash":
        payload["input_snapshot"]["sha256"] = "bad"
    elif mutation == "snapshot_path":
        payload["input_snapshot"]["path"] = "../escape.zip"
    else:  # pragma: no cover - protects parametrization typos
        raise AssertionError(mutation)
    result = run_js(payload)
    assert result["problems"], f"corrupt payload was accepted: {mutation}"
