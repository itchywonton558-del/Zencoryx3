"""Regression guards for the demo-cycle workflow's credential and failure boundaries.

These tests inspect workflow text only. They never read a secret, generate a key,
or contact the exchange. The executable engine tests live in
``tests/test_demo_trade_run.py`` and ``relay/tests/engine.test.js``.
"""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "demo_cycle.yml"


def _text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def test_dispatch_inputs_cannot_carry_credentials():
    text = _text()
    # Dispatch payloads are event data, not a secret vault. Keep both the
    # input declarations and their references out of this workflow.
    assert "      key_id:" not in text
    assert "      private_key:" not in text
    assert "inputs.key_id" not in text
    assert "inputs.private_key" not in text


def test_credentials_come_only_from_actions_secrets():
    text = _text()
    assert (
        "KALSHI_KEY_ID: ${{ secrets.KALSHI_KEY_ID || "
        "secrets.KALSHI_ACCESS_KEY_ID }}"
    ) in text
    assert "KALSHI_PRIVATE_KEY: ${{ secrets.KALSHI_PRIVATE_KEY }}" in text
    assert "inputs.key_id" not in text
    assert "inputs.private_key" not in text


def test_live_mode_requires_credentials_and_explicit_mutation_switch():
    text = _text()
    assert 'if [ "$MODE" = "live" ]; then' in text
    assert (
        'if [ -z "${KALSHI_KEY_ID:-}" ] || '
        '[ -z "${KALSHI_PRIVATE_KEY:-}" ]; then'
    ) in text
    assert "export KALSHI_ENABLE_DEMO_ORDERS=1" in text
    assert "unset KALSHI_ENABLE_DEMO_ORDERS" in text
    assert "exit 3" in text
    assert "credentials_missing" in text


def test_engine_failure_is_not_hidden_by_a_pipeline():
    text = _text()
    assert "set -euo pipefail" in text
    # A rejected/refused engine result must produce a failing step, not a
    # successful exit that lets the commit step publish a misleading pass.
    assert "process.exit(r && r.ok ? 0 : 1)" in text
    assert "--dry-run" in text


def test_failure_report_cannot_bypass_the_secret_scan():
    text = _text()
    assert "id: secret_scan" in text
    assert "steps.secret_scan.outcome == 'success'" in text
    assert "BEGIN PRIVATE KEY" in text
    assert "git rebase --abort" in text
