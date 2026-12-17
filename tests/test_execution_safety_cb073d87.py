"""Offline regression reproducer: a resting order's fill must be reconciled.

Expected failure documents an unresolved defect, not evidence of a working fix.
No network or credentials are used.
"""
import json

import pytest

import scripts.demo_trade_run as runner


@pytest.mark.xfail(strict=True, reason="settlement trusts the initial zero fill without refreshing it")
def test_resting_order_is_not_declared_unfilled_from_stale_ack(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "TRADES_PATH", str(tmp_path / "trades.jsonl"))
    monkeypatch.setattr(runner, "LEDGER_PATH", str(tmp_path / "ledger.jsonl"))
    trade = {"ticker": "TEST", "side": "yes", "status": "resting",
             "settled": False, "price_cents": 40, "fee_usd": 0.02,
             "pick_hash": "test", "order": {"order_id": "o1", "fill_count": "0"}}
    (tmp_path / "trades.jsonl").write_text(json.dumps(trade) + "\n")

    class Response:
        ok = True
        status = 200
        error = ""
        data = {"market": {"result": "yes"}}

    class Client:
        def request(self, method, path, **kwargs):
            assert path == "/markets/TEST"
            return Response()

    runner.settle_open(Client())
    result = json.loads((tmp_path / "trades.jsonl").read_text())
    # An initial zero fill does not prove that a resting order never filled.
    assert not result["settled"], "unreconciled resting order was finalized as no_fill"
