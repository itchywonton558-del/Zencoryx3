"""Regression tests for evidence-gated paper-live settlement; no network access."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pipeline.collectors.base import Fetch
from pipeline.kalshi.paper_live import fetch_market_resolution, resolution_evidence


def _market_fetch(ticker, retrieved_at="2026-12-17T00:10:00Z", *, result="yes", status=200):
    url = f"https://demo-api.kalshi.co/trade-api/v2/markets/{ticker}"
    body = json.dumps({"market": {"ticker": ticker, "result": result}}).encode()
    return Fetch(url=url, ok=(status == 200), status=status, retrieved_at=retrieved_at,
                 sha256="b" * 64, body=body)


def _account_with_open_trade(tmp_path):
    from pipeline.kalshi.paper import PaperAccount

    acct = PaperAccount(starting_cash=1000.0)
    acct.buy(ticker="KXTEST-1", event_ticker="KXTEST", league="KALSHI-DEMO",
             market_type="binary", side="YES", price=0.50, contracts=1,
             strategy_id="kalshi_jump_reversion_v2", category="KXTEST",
             quote_size=100, ts="2026-12-17T00:00:00Z")
    state = tmp_path / "paper_live_state.json"
    acct.save(str(state))
    return state


def _run_settlement(tmp_path, monkeypatch, retrieved_at):
    import pipeline.kalshi.paper_live as mod

    acct_path = _account_with_open_trade(tmp_path)
    state_path = tmp_path / "kalshi_state.json"
    state_path.write_text(json.dumps({"KXTEST-1": {
        "ticker": "KXTEST-1", "event_ticker": "KXTEST", "topic": "KXTEST",
        "title": "Test market", "last": 0.55, "yes_bid": 0.54, "yes_ask": 0.56,
        "yes_ask_size": 100, "no_ask": 0.46, "no_ask_size": 100,
        "result": None, "ts": retrieved_at,
    }}))
    (tmp_path / "ticks.jsonl").write_text("")

    monkeypatch.setattr(mod, "STATE_PATH", str(state_path))
    monkeypatch.setattr(mod, "LIVE_PATH", str(tmp_path / "live.json"))
    monkeypatch.setattr(mod, "TICKS_PATH", str(tmp_path / "ticks.jsonl"))
    monkeypatch.setattr(mod, "PAPER_LIVE_PATH", str(tmp_path / "paper_live.json"))
    monkeypatch.setattr(mod, "PAPER_LIVE_STATE", str(acct_path))
    monkeypatch.setattr(mod, "LEDGER_PATH", str(tmp_path / "ledger.jsonl"))
    monkeypatch.setattr(mod, "fetch", lambda url: _market_fetch("KXTEST-1", retrieved_at))
    return mod.run()


def test_resolution_requires_verbatim_http_receipt():
    row = {"ticker": "KXTEST-1", "result": "yes"}
    assert resolution_evidence(row) is None
    assert resolution_evidence(row, {"http_status": 503}) is None
    assert resolution_evidence(row, {
        "url": "https://example.com/fake", "retrieved_at": "2026-12-17T00:00:00Z",
        "http_status": 200, "sha256": "f" * 64,
    }) is None


def test_resolution_evidence_uses_market_response_hash():
    ticker = "KXTEST-1"
    captured = _market_fetch(ticker)
    fetched = fetch_market_resolution(ticker, lambda _url: captured)
    assert fetched is not None
    row, receipt = fetched
    cells, sources = resolution_evidence(row, receipt)
    cell = cells["market_resolution"]
    assert cell.value == "YES" and cell.status == "VERIFIED"
    src = sources[cell.source_id]
    assert src.is_live and src.dataset == "kalshi_resolution"
    assert src.url == captured.url and src.sha256 == captured.sha256


def test_resolution_fetch_refuses_bad_status_payload_and_ticker():
    assert fetch_market_resolution("KXTEST-1", lambda _url: _market_fetch("KXTEST-1", status=503)) is None
    assert fetch_market_resolution("KXTEST-1", lambda _url: _market_fetch("OTHER")) is None
    assert fetch_market_resolution("KXTEST-1", lambda _url: _market_fetch("KXTEST-1", result="pending")) is None


def test_settlement_records_provenance_and_updates_balance(tmp_path, monkeypatch):
    out = _run_settlement(tmp_path, monkeypatch, "2026-12-17T00:10:00Z")
    assert out["settled_this_run"] == 1
    trade = out["trades"][0]
    assert trade["state"] == "won"
    assert trade["settlement_data_class"] == "VERIFIED"
    assert trade["settlement_evidence"]["resolution"] == "YES"
    source = next(iter(trade["settlement_evidence"]["sources"].values()))
    assert source["sha256"] == "b" * 64
    assert out["ledger"]["ok"] is True


def test_stale_receipt_refuses_settlement_fail_closed(tmp_path, monkeypatch):
    out = _run_settlement(tmp_path, monkeypatch, "2026-11-17T00:10:00Z")
    assert out["settled_this_run"] == 0
    trade = out["trades"][0]
    assert trade["state"] == "open"
    assert trade["settlement_data_class"] is None
