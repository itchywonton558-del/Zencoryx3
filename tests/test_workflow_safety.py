"""Fail closed if scheduled research checks regain credential-bearing order execution."""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "daily.yml"


def test_daily_workflow_is_read_only_and_has_no_trading_credentials_or_order_runner():
    text = WORKFLOW.read_text(encoding="utf-8")
    lowered = text.lower()

    assert "contents: read" in text
    assert "contents: write" not in text
    assert "secrets." not in text
    assert "kalshi_private_key" not in lowered
    assert "kalshi_access_key_id" not in lowered
    assert "kalshi_demo_trading" not in lowered
    assert "src.paper.trader" not in lowered
    assert "place_demo_order" not in lowered
    assert "paper trading pass" not in lowered
    assert "run_backtest.py" not in lowered
    assert "does NOT" in text


def test_daily_workflow_runs_provenance_checks_and_keeps_scheduled_probe():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert 'cron: "0 5,17 * * *"' in text
    assert "python -m pipeline.cli probe" in text
    assert "python -m pipeline.cli prereg" in text
    assert "python -m pipeline.cli build" in text
    assert "python -m pipeline.cli check-site" in text
