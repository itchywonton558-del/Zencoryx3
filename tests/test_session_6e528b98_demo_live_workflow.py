"""Regression guard for the read-only demo execution workflow."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/demo_live.yml"


def test_workflow_is_dispatch_only_and_read_only():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "workflow_dispatch:" in text
    assert "schedule:" not in text
    assert "contents: read" in text
    assert "contents: write" not in text


def test_workflow_cannot_invoke_credentials_orders_or_pushes():
    text = WORKFLOW.read_text(encoding="utf-8")
    for marker in (
        "secrets.",
        "KALSHI_PRIVATE_KEY",
        "KALSHI_KEY_ID",
        "--data-mode LIVE_DEMO",
        "--allow-synthetic-signals",
        "src.paper.trader",
        "git push",
        "create_order",
        "place_order",
    ):
        assert marker not in text, marker


def test_workflow_runs_the_guard_and_uploads_only_a_blocked_status():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "tests/test_session_6e528b98_demo_live_workflow.py" in text
    assert "reports/live_demo/blocked.json" in text
    assert '"status":"blocked"' in text
    assert "actions/upload-artifact@v4" in text
