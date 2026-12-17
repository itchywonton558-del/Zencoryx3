"""Keep Kalshi credential material out of workflow dispatch payloads."""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "demo_trades.yml"


def test_demo_workflow_accepts_credentials_only_from_actions_secrets():
    text = WORKFLOW.read_text(encoding="utf-8")
    lowered = text.lower()

    # Human dispatch inputs are event payload data, not a credential vault.
    assert "      private_key:" not in text
    assert "      key_id:" not in text
    assert "inputs.private_key" not in text
    assert "inputs.key_id" not in text

    # Secret values enter the job environment through the GitHub secrets context.
    assert "KALSHI_KEY_ID: ${{ secrets.KALSHI_KEY_ID || secrets.KALSHI_ACCESS_KEY_ID }}" in text
    assert "KALSHI_PRIVATE_KEY: ${{ secrets.KALSHI_PRIVATE_KEY }}" in text
    assert "echo \"${KALSHI_PRIVATE_KEY}" not in text
    assert "printf \"${KALSHI_PRIVATE_KEY}" not in text

    # Still fail safely into keyless mode when no secret is configured.
    assert 'if [ -z "${KALSHI_PRIVATE_KEY:-}" ]; then' in text
    assert 'MODE="settle"' in text

    # The workflow must remain scoped to the demo environment.
    assert "demo-alt" in text and "demo" in text
    assert "KALSHI_ENABLE_DEMO_ORDERS=1" in text
    assert "private key" in lowered
