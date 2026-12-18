"""Static regression checks for the demo-trading automation boundary.

These tests inspect committed workflow and runner source only. They do not read
GitHub secrets, invoke an API, or dispatch a trade.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/demo_trades.yml"
RUNNER = ROOT / "scripts/demo_trade_run.py"


def test_automatic_push_and_schedule_default_to_settlement_not_entry():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert "  push:" in workflow
    assert "  schedule:" in workflow
    assert 'MODE="${{ inputs.mode || \'settle\' }}"' in workflow
    assert 'if [ "$MODE" = "cycle" ]; then' in workflow


def test_order_entry_is_secret_gated_and_not_accepting_dispatch_credentials():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert "KALSHI_KEY_ID: ${{ secrets.KALSHI_KEY_ID || secrets.KALSHI_ACCESS_KEY_ID }}" in workflow
    assert "KALSHI_PRIVATE_KEY: ${{ secrets.KALSHI_PRIVATE_KEY }}" in workflow
    assert "inputs.private_key" not in workflow
    assert "inputs.key_id" not in workflow
    assert 'if [ -z "${KALSHI_PRIVATE_KEY:-}" ]; then' in workflow
    assert "export KALSHI_ENABLE_DEMO_ORDERS=1" in workflow
    assert workflow.index('if [ "$MODE" = "cycle" ]; then') < workflow.index(
        'if [ -z "${KALSHI_PRIVATE_KEY:-}" ]; then'
    ) < workflow.index("export KALSHI_ENABLE_DEMO_ORDERS=1")


def test_runner_requires_both_credentials_and_only_enables_mutations_for_cycle():
    runner = RUNNER.read_text(encoding="utf-8")
    assert 'have_key = bool(kid and pem)' in runner
    assert 'need_key = args.mode in ("cycle",) and not args.dry_run' in runner
    assert 'client_for(args.base, require_key=need_key,' in runner
    assert 'allow_mutations=need_key)' in runner
    assert 'if need_key and client is None:' in runner
    assert 'if client is not None and client._signer is None and not args.dry_run:' in runner


def test_live_run_summary_is_marked_insufficient_without_minimum_sample():
    import json

    summary = json.loads((ROOT / "data/demo/summary.json").read_text(encoding="utf-8"))
    assert summary["gate_min_settled"] == 200
    assert summary["settled_total"] < summary["gate_min_settled"]
    assert summary["gate_status"].startswith("insufficient sample")
    # d32410b4 note: independently identified the same transient-auth_ok pin
    # during integration (signed main pass 22:36Z flipped it); union keeps
    # this stronger authenticated-reconcile assertion from 1d4dc88b.

    # The probe's auth_ok is a transient per-call observation (it can read
    # HTTP 429 under rate limit) and is independent of whether this run had a
    # signer. The invariant that matters is on the run's own reconcile:
    #   * a run without a signer must be explicitly skipped ("no signer"),
    #     never a silent no-op;
    #   * a run that reconciled must show successful order/fill fetches.
    reconcile = summary["run"]["reconcile"]
    if reconcile.get("skipped") is not None:
        assert reconcile["skipped"] == "no signer"
        assert summary["probe"]["auth_ok"] is False
    else:
        assert reconcile["fills_fetch"]["ok"] is True
        assert reconcile["orders_fetch"]["ok"] is True
