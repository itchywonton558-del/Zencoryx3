"""Regression tests for arena-39c0422e's fail-closed audit repairs.

All network transports and clocks are synthetic. No credential or order is used.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import textwrap
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pytest

from pipeline.collectors import nba_cdn
from tools.audit_39c0422e import run_audit, secret_markers_in_text
from tools.demo_relay_evidence import (
    EXPECTED_PREREG_SHA256,
    accepted_order,
    derive_gross_pnl,
    evaluate_preflight,
    run_cycle,
)


def _isolate_nba_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(nba_cdn, "RESULTS_PATH", str(tmp_path / "results.json"))
    monkeypatch.setattr(nba_cdn, "FLAGS_PATH", str(tmp_path / "flags.jsonl"))
    monkeypatch.setattr(nba_cdn, "FETCH_LOG", str(tmp_path / "fetch.jsonl"))


def _schedule_with_meta(meta_time):
    return json.dumps({
        "meta": {"time": meta_time},
        "leagueSchedule": {"seasonYear": "2026-27", "gameDates": []},
    }).encode()


def test_nba_future_schedule_timestamp_is_not_fresh(tmp_path, monkeypatch):
    _isolate_nba_paths(tmp_path, monkeypatch)

    def fake_fetch(url):
        return nba_cdn.Fetch(
            url=url,
            ok=True,
            status=200,
            retrieved_at="2026-12-17T00:00:00Z",
            sha256="abc123",
            body=_schedule_with_meta("2026-12-17T01:00:00Z"),
        )

    summary = nba_cdn.run(
        fetch_fn=fake_fetch,
        sleep_fn=lambda _: None,
        now_fn=lambda: datetime(2026, 12, 17, tzinfo=timezone.utc),
    )
    assert summary["schedule_fresh"] is False
    assert summary["schedule_age_hours"] < 0
    assert summary["new_verified"] == 0
    assert "future" in summary["error"]


def test_nba_naive_schedule_timestamp_is_rejected(tmp_path, monkeypatch):
    _isolate_nba_paths(tmp_path, monkeypatch)

    def fake_fetch(url):
        return nba_cdn.Fetch(
            url=url,
            ok=True,
            status=200,
            retrieved_at="2026-12-17T00:00:00Z",
            sha256="abc123",
            body=_schedule_with_meta("2026-12-17T00:00:00"),
        )

    summary = nba_cdn.run(
        fetch_fn=fake_fetch,
        sleep_fn=lambda _: None,
        now_fn=lambda: datetime(2026, 12, 17, tzinfo=timezone.utc),
    )
    assert summary["schedule_fresh"] is False
    assert summary["schedule_age_hours"] is None
    assert summary["new_verified"] == 0


def _valid_preflight():
    return {
        "ok": True,
        "mode": "dry-run",
        "dry_run": True,
        "auth_mode": "token",
        "strategy": {
            "id": "XVENUE_ML_v1",
            "preregistration": f"strategies/demo_lab/xvenue_ml_v1.json @ sha256:{EXPECTED_PREREG_SHA256}",
        },
        "gates": {
            "trades_enabled": True,
            "credentials_configured": True,
            "balance_http": 200,
            "balance_ok": True,
            "positions_http": 200,
            "positions_cap_ok": True,
            "orders_http": 200,
            "universe_KXNBAGAME": 200,
            "universe_KXNFLGAME": 200,
            "universe_KXNCAAFGAME": 200,
            "signal_present": True,
        },
        # A dry-run candidate is allowed in the preflight, but is not an order.
        "ordered": {"ticker": "TEST-EVENT-TEST", "client_order_id": "xv1:test"},
        "candidates": [],
        "refusals": [],
    }


def test_preflight_accepts_only_complete_deployed_proof():
    assert evaluate_preflight(200, _valid_preflight()) == {"allowed": True, "reasons": []}


@pytest.mark.parametrize(
    "mutate,expected_reason",
    [
        (lambda p: p.update(auth_mode="unauthenticated_token_unset"), "deployed_token_auth_not_proven"),
        (lambda p: p.update(dry_run=False), "preflight_not_dry_run"),
        (lambda p: p.update(order_response={"status": 201}), "dry_run_contains_order_response"),
        (lambda p: p["gates"].update(universe_KXNBAGAME=404), "universe_not_verified:KXNBAGAME"),
        (lambda p: p["strategy"].update(preregistration="sha256:" + "0" * 64), "preregistration_hash_mismatch"),
        (lambda p: p["gates"].update(positions_cap_ok=False), "gate_not_passed:positions_cap_ok"),
    ],
)
def test_preflight_fail_closed(mutate, expected_reason):
    payload = _valid_preflight()
    mutate(payload)
    gate = evaluate_preflight(200, payload)
    assert gate["allowed"] is False
    assert expected_reason in gate["reasons"]


def test_preflight_rejects_non_200_and_non_object():
    assert evaluate_preflight(401, _valid_preflight())["allowed"] is False
    assert evaluate_preflight(200, [])["allowed"] is False


def _live_document(response_status=201, echoed_client_id="xv1:test"):
    order = {
        "ticker": "TEST-EVENT-TEST",
        "client_order_id": "xv1:test",
        "kind": "YES",
        "price": 0.6,
        "size": 2,
        "request": {
            "ticker": "TEST-EVENT-TEST",
            "client_order_id": "xv1:test",
            "count": "2.00",
            "price": "0.6000",
        },
    }
    return {
        "mode": "live",
        "relay_result": {
            "dry_run": False,
            "ordered": order,
            "order_response": {
                "status": response_status,
                "body": {"order": {"order_id": "order-1", "client_order_id": echoed_client_id, "ticker": "TEST-EVENT-TEST"}},
            },
        },
    }


def test_dry_candidate_and_rejected_order_are_not_accepted():
    dry = _live_document()
    dry["mode"] = "dry"
    dry["relay_result"]["dry_run"] = True
    assert accepted_order(dry) is None
    assert accepted_order(_live_document(response_status=400)) is None
    assert accepted_order(_live_document(echoed_client_id="different")) is None


def test_accepted_order_requires_matching_echoed_ticker():
    for echoed_ticker in (None, "DIFFERENT-TICKER"):
        document = _live_document()
        echoed = document["relay_result"]["order_response"]["body"]["order"]
        if echoed_ticker is None:
            echoed.pop("ticker")
        else:
            echoed["ticker"] = echoed_ticker
        assert accepted_order(document) is None


def test_accepted_order_is_not_fill_evidence():
    entry = accepted_order(_live_document())
    assert entry is not None
    assert entry["order_accepted"] is True
    assert entry["fill_verified"] is False
    assert entry["official_final_verified"] is False
    assert entry["price_basis"] == "requested_not_verified_fill"
    assert derive_gross_pnl(entry, "yes") == {"pnl_usd_gross": None, "reason": "fill_unverified"}


def test_pnl_requires_provenanced_fill_and_official_final():
    entry = accepted_order(_live_document())
    entry["fill_verified"] = True
    assert derive_gross_pnl(entry, "yes")["reason"] == "official_final_unverified"
    entry["official_final_verified"] = True
    assert derive_gross_pnl(entry, "yes")["reason"] == "fill_source_unverified"
    entry.update({
        "fill_source": "https://example.invalid/fill",
        "fill_payload_sha256": "1" * 64,
        "official_final_source": "https://example.invalid/final",
        "official_final_sha256": "2" * 64,
        "filled_count": 2,
        "verified_average_fill_price": 0.6,
    })
    assert derive_gross_pnl(entry, "yes") == {
        "pnl_usd_gross": 0.8,
        "basis": "verified fill + verified official final; gross of fees",
    }
    assert derive_gross_pnl(entry, "no")["pnl_usd_gross"] == -1.2


class _Transport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, body, token, timeout):
        self.calls.append({"url": url, "body": body, "token": token, "timeout": timeout})
        return self.responses.pop(0)


def test_missing_token_makes_no_request(tmp_path):
    def unexpected(*args):
        raise AssertionError("transport must not be called")

    summary = run_cycle("live", token="", transport=unexpected, output_dir=tmp_path)
    assert summary["live_attempted"] is False
    assert summary["calls"] == []
    assert summary["preflight_reasons"] == ["relay_token_not_configured"]
    result = json.loads((tmp_path / "relay_result.json").read_text())
    assert result["mode"] == "local-refusal"
    assert result["ordered"] is None


def test_old_deployment_without_auth_proof_cannot_reach_live(tmp_path):
    old = _valid_preflight()
    del old["auth_mode"]
    transport = _Transport((200, old))
    summary = run_cycle("live", token="unit-test-token", transport=transport, output_dir=tmp_path)
    assert summary["live_attempted"] is False
    assert len(transport.calls) == 1
    assert "dry_run=1" in transport.calls[0]["url"]
    assert transport.calls[0]["body"]["dry_run"] is True
    assert summary["result_role"] == "local_refusal"
    assert "deployed_token_auth_not_proven" in summary["preflight_reasons"]


def test_verified_preflight_allows_one_explicit_live_post_without_leaking_token(tmp_path):
    preflight = _valid_preflight()
    live = _live_document()["relay_result"]
    transport = _Transport((200, preflight), (200, live))
    summary = run_cycle("live", token="unit-test-token", transport=transport, output_dir=tmp_path)
    assert summary["live_attempted"] is True
    assert len(transport.calls) == 2
    assert "dry_run=1" in transport.calls[0]["url"]
    assert transport.calls[0]["body"] == {"dry_run": True, "max": 1}
    assert "dry_run=1" not in transport.calls[1]["url"]
    assert transport.calls[1]["body"] == {"dry_run": False, "max": 1}
    assert summary["result_role"] == "live_response"
    document = {"mode": "live", "relay_result": json.loads((tmp_path / "relay_result.json").read_text())}
    assert accepted_order(document)["order_id"] == "order-1"
    for path in tmp_path.iterdir():
        if path.is_file():
            assert "unit-test-token" not in path.read_text()


def test_nested_token_echo_is_redacted_from_all_evidence(tmp_path):
    payload = _valid_preflight()
    payload["echo"] = {
        "message": "prefix unit-test-token suffix",
        "items": ["unit-test-token"],
        "unit-test-token": "value",
    }
    transport = _Transport((200, payload))
    summary = run_cycle("dry", token="unit-test-token", transport=transport, output_dir=tmp_path)
    assert summary["result_role"] == "dry_run_response"
    result = json.loads((tmp_path / "relay_result.json").read_text())
    assert result["echo"]["message"] == "prefix [REDACTED] suffix"
    assert result["echo"]["items"] == ["[REDACTED]"]
    assert result["echo"]["[REDACTED]"] == "value"
    for path in tmp_path.iterdir():
        if path.is_file():
            assert "unit-test-token" not in path.read_text()


def test_invalid_json_response_redacts_token_before_evidence(tmp_path, monkeypatch):
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"not-json unit-test-token"

    class Opener:
        def open(self, request, timeout):
            return Response()

    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: Opener())
    summary = run_cycle("dry", token="unit-test-token", output_dir=tmp_path)
    assert summary["result_role"] == "dry_run_response"
    result = json.loads((tmp_path / "relay_result.json").read_text())
    assert result["error"] == "invalid_json"
    assert result["raw"] == "not-json [REDACTED]"
    for path in tmp_path.iterdir():
        if path.is_file():
            assert "unit-test-token" not in path.read_text()


def test_dry_mode_never_makes_a_second_live_call(tmp_path):
    transport = _Transport((200, _valid_preflight()))
    summary = run_cycle("dry", token="unit-test-token", transport=transport, output_dir=tmp_path)
    assert summary["live_attempted"] is False
    assert len(transport.calls) == 1
    assert summary["result_role"] == "dry_run_response"


def _workflow_text():
    return (Path(__file__).parents[1] / ".github/workflows/e6a93597-relay.yml").read_text()


def test_workflow_uses_guarded_post_cycle_not_legacy_get_execute():
    text = _workflow_text()
    assert "python3 tools/demo_relay_evidence.py cycle" in text
    assert "RELAY_TOKEN: ${{ secrets.RELAY_TOKEN || secrets.DEMO_RELAY_TOKEN || secrets.XV3_RELAY_TOKEN }}" in text
    assert 'echo "GET $URL"' not in text
    assert 'URL="${BASE}?action=execute' not in text
    assert "accepted_order(doc)" in text
    assert 'rec["settled"] = False' in text
    assert 'rec["settlement_status"] = "withheld_official_final_not_verified"' in text


def test_workflow_embedded_python_compiles():
    text = _workflow_text()
    scripts = re.findall(r"python3[^\n]*<< 'PY'\n(.*?)\n\s*PY", text, re.S)
    assert len(scripts) >= 2
    for script in scripts:
        compile(textwrap.dedent(script), "<embedded-workflow-python>", "exec")


def test_workflow_does_not_mask_rebase_conflicts():
    text = _workflow_text()
    commit_step = text.split("- name: Commit evidence [skip ci]", 1)[1]
    assert 'git pull --rebase origin "${GITHUB_REF_NAME}" || true' not in commit_step
    assert 'git pull --rebase origin "${GITHUB_REF_NAME}"\n          git push origin "HEAD:${GITHUB_REF_NAME}"' in commit_step


def test_redacted_secret_scanner_detects_complete_material_not_header_reference():
    header = "-----BEGIN " + "PRIVATE KEY-----"
    footer = "-----END " + "PRIVATE KEY-----"
    prefix = "MC4CAQAwBQYDK2Vw" + "BCIEI"
    assert secret_markers_in_text(header) == {
        "literal_pem_blocks": 0,
        "ed25519_pkcs8_prefix_markers": 0,
    }
    counts = secret_markers_in_text(header + "\n" + prefix + "\n" + footer)
    assert counts == {"literal_pem_blocks": 1, "ed25519_pkcs8_prefix_markers": 1}
    assert prefix not in json.dumps(counts)


def test_offline_audit_passes_current_changed_surfaces_without_network():
    report = run_audit(Path(__file__).parents[1])
    assert report["network_calls"] == 0
    assert report["credential_values_output"] is False
    assert report["workflow"]["ok"] is True
    assert report["nba"]["ok"] is True
    assert report["secret_marker_hits_redacted"] == []
    assert report["ok"] is True


def test_audit_cli_invokes_directly_outside_repository_cwd(tmp_path):
    root = Path(__file__).parents[1]
    output = tmp_path / "audit.json"
    result = subprocess.run(
        [sys.executable, str(root / "tools/audit_39c0422e.py"), "--output", str(output)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(output.read_text())["ok"] is True
    help_result = subprocess.run(
        [sys.executable, str(root / "tools/demo_relay_evidence.py"), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert help_result.returncode == 0, help_result.stderr
