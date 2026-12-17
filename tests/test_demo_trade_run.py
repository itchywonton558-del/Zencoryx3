"""Offline tests for scripts/demo_trade_run.py — no network, no key material.

Every test runs against a tmp directory (monkeypatched module paths) and a fake
client, proving the fail-closed guards: no order without a signed client, pick
hash published before the order, settlement only from an exchange result.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import scripts.demo_trade_run as dtr  # noqa: E402


class FakeResp:
    def __init__(self, ok=True, status=200, data=None, error=""):
        self.ok, self.status, self.data, self.error = ok, status, data, error
        self.error_kind = "" if ok else "http"


class FakeClient:
    """Records create_order calls; serves canned market/portfolio payloads."""

    def __init__(self, market=None, order_ok=True, fill="1.00", fills=None):
        self.calls = []
        self._market = market or {}
        self._order_ok = order_ok
        self._fill = fill
        self._fills = fills or []
        self._signer = object()  # pretend signed

    def create_order(self, **kw):
        self.calls.append(kw)
        if not self._order_ok:
            return FakeResp(ok=False, status=400, error="bad request")
        return FakeResp(data={"order_id": "o-1", "client_order_id":
                              kw.get("client_order_id"), "fill_count":
                              self._fill, "remaining_count": "0.00",
                              "ts_ms": 1})

    def request(self, method, path, **kw):
        if path.startswith("/markets/"):
            return FakeResp(data={"market": self._market})
        if path == "/portfolio/balance":
            return FakeResp(data={"balance": 10000, "balance_dollars": "100.00",
                                  "portfolio_value": 12000})
        if path == "/portfolio/positions":
            return FakeResp(data={"market_positions": []})
        if path == "/portfolio/fills":
            return FakeResp(data={"trades": self._fills})
        if path == "/portfolio/orders":
            return FakeResp(data={"orders": []})
        return FakeResp(ok=False, status=404, error="nf")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    d = tmp_path / "demo"
    monkeypatch.setattr(dtr, "DEMO_DIR", str(d))
    monkeypatch.setattr(dtr, "STATE_PATH", str(d / "state.json"))
    monkeypatch.setattr(dtr, "TICKS_PATH", str(d / "ticks.jsonl"))
    monkeypatch.setattr(dtr, "TRADES_PATH", str(d / "trades.jsonl"))
    monkeypatch.setattr(dtr, "LEDGER_PATH", str(d / "ledger.jsonl"))
    monkeypatch.setattr(dtr, "PORTFOLIO_PATH", str(d / "portfolio.json"))
    monkeypatch.setattr(dtr, "SUMMARY_PATH", str(d / "summary.json"))
    monkeypatch.setattr(dtr, "PROBE_PATH", str(d / "probe.json"))
    monkeypatch.setattr(dtr, "REPORT_PATH", str(tmp_path / "reports" / "README.md"))
    for var in ("KALSHI_KEY_ID", "KALSHI_PRIVATE_KEY", "KALSHI_ACCESS_KEY_ID",
                "KALSHI_PRIVATE_KEY_PATH"):
        monkeypatch.delenv(var, raising=False)
    return d


def _row(ticker="KXTEST-1", ts="2026-12-17T01:00:00Z", last=50.0,
         yes_ask=55.0, no_ask=45.0, yes_ask_size=10.0, no_ask_size=10.0):
    return {"ts": ts, "ticker": ticker, "event_ticker": "KXTEST",
            "topic": "KXTEST", "title": "t", "status": "open",
            "yes_bid": yes_ask - 2, "yes_ask": yes_ask, "no_bid": 43.0,
            "no_ask": no_ask, "yes_ask_size": yes_ask_size,
            "no_ask_size": no_ask_size, "last": last, "volume": 1.0,
            "open_interest": 1.0, "close_time": None, "result": None}


def _strategy():
    return {"strategy_id": "kalshi_jump_reversion_v2",
            "thresholds": {"jump_cents": 10, "max_gap_min": 35,
                           "min_ask_size": 1},
            "gates": {"min_settled_bets": 200}}


# ---------------------------------------------------------------- jump rules

def test_detect_jump_requires_threshold_and_freshness():
    prev = _row(ts="2026-12-17T01:00:00Z", last=50.0)
    cur = _row(ts="2026-12-17T01:03:00Z", last=61.0)
    assert dtr.detect_jump(prev, cur, 10, 35) == {"delta_c": 11.0,
                                                  "gap_min": 3.0}
    # below threshold
    cur_small = _row(ts="2026-12-17T01:03:00Z", last=59.0)
    assert dtr.detect_jump(prev, cur_small, 10, 35) is None
    # gap too wide (spec: at most 35 minutes)
    cur_late = _row(ts="2026-12-17T01:40:00Z", last=65.0)
    assert dtr.detect_jump(prev, cur_late, 10, 35) is None
    # missing last price on either side
    no_last = _row(ts="2026-12-17T01:03:00Z", last=None)
    assert dtr.detect_jump(prev, no_last, 10, 35) is None
    assert dtr.detect_jump(None, cur, 10, 35) is None


def test_fade_entry_side_and_guards():
    up = _row(last=61.0, no_ask=40.0, no_ask_size=5)
    ent = dtr.fade_entry(up, +11.0)
    assert ent == {"side": "no", "price_cents": 40.0, "size_at_ask": 5.0}
    down = _row(last=39.0, yes_ask=35.0, yes_ask_size=7)
    ent2 = dtr.fade_entry(down, -11.0)
    assert ent2 == {"side": "yes", "price_cents": 35.0, "size_at_ask": 7.0}
    # no size at the ask -> no entry
    assert dtr.fade_entry(_row(no_ask_size=0), +11.0) is None
    # crossed/absurd ask -> no entry
    assert dtr.fade_entry(_row(no_ask=None), +11.0) is None
    assert dtr.fade_entry(_row(no_ask=100.0), +11.0) is None


# -------------------------------------------------------------------- ledger

def test_ledger_chain_verifies_and_detects_tampering():
    dtr.ledger_append("pick", {"ticker": "A"})
    dtr.ledger_append("order", {"ticker": "A", "order_id": "o-1"})
    ok, n, head = dtr.ledger_verify()
    assert ok and n == 2 and len(head) == 64
    # tamper with the first entry
    rows = dtr.load_jsonl(dtr.LEDGER_PATH)
    rows[0]["payload"]["ticker"] = "FORGED"
    dtr.write_jsonl(dtr.LEDGER_PATH, rows)
    ok, n, head = dtr.ledger_verify()
    assert not ok and "break at seq 1" in head


def test_ledger_mixed_v1_v2_formats_verify_and_detect_tampering():
    """Pre-body (v1) entries coexist with body-bearing (v2) entries, append-only."""
    import hashlib as _hashlib
    import json as _json
    # forge a genuine v1 entry: hash over canonical core, no body field
    core = {"seq": 1, "ts": "2026-12-17T00:00:00Z", "type": "pick",
            "payload": {"ticker": "V1"}, "prev": "0" * 64}
    body = _json.dumps(core, sort_keys=True, separators=(",", ":"))
    v1 = dict(core, hash=_hashlib.sha256(body.encode()).hexdigest())
    dtr.write_jsonl(dtr.LEDGER_PATH, [v1])
    dtr.ledger_append("order", {"ticker": "V1", "order_id": "o-2"})  # v2
    ok, n, head = dtr.ledger_verify()
    assert ok and n == 2
    # tamper the v1 payload -> v1 hash recomputation catches it
    rows = dtr.load_jsonl(dtr.LEDGER_PATH)
    rows[0]["payload"]["ticker"] = "FORGED"
    dtr.write_jsonl(dtr.LEDGER_PATH, rows)
    ok, _, head = dtr.ledger_verify()
    assert not ok and "(v1 hash)" in head


# ------------------------------------------------------------------ trading

def test_pick_published_before_order_and_body_mapped():
    client = FakeClient()
    cur, jump = _row(last=61.0), {"delta_c": 11.0, "gap_min": 3.0}
    ent = {"side": "no", "price_cents": 40.0, "size_at_ask": 5.0}
    trade = dtr.place_trade(client, cur, jump, ent, _strategy(), dry_run=False)
    assert trade["status"] == "filled"
    assert client.calls and client.calls[0]["side"] == "no"
    assert client.calls[0]["no_price"] == 40 and client.calls[0]["action"] == "buy"
    rows = dtr.load_jsonl(dtr.LEDGER_PATH)
    kinds = [r["type"] for r in rows]
    assert kinds == ["pick", "order"]          # pick precedes the order
    assert rows[0]["hash"] == trade["pick_hash"]
    # buy YES maps to yes_price on a bid
    client2 = FakeClient()
    ent_yes = {"side": "yes", "price_cents": 55.0, "size_at_ask": 9.0}
    dtr.place_trade(client2, cur, jump, ent_yes, _strategy(), dry_run=False)
    assert client2.calls[0]["yes_price"] == 55
    assert client2.calls[0]["no_price"] is None


def test_dry_run_never_calls_create_order():
    client = FakeClient()
    cur, jump = _row(last=61.0), {"delta_c": 11.0, "gap_min": 3.0}
    ent = {"side": "no", "price_cents": 40.0, "size_at_ask": 5.0}
    trade = dtr.place_trade(client, cur, jump, ent, _strategy(), dry_run=True)
    assert client.calls == []
    assert trade["status"] == "dry_run"
    kinds = [r["type"] for r in dtr.load_jsonl(dtr.LEDGER_PATH)]
    assert kinds == ["pick", "order_skipped"]


def test_rejected_order_is_recorded_not_raised():
    client = FakeClient(order_ok=False)
    cur, jump = _row(last=61.0), {"delta_c": 11.0, "gap_min": 3.0}
    ent = {"side": "no", "price_cents": 40.0, "size_at_ask": 5.0}
    trade = dtr.place_trade(client, cur, jump, ent, _strategy(), dry_run=False)
    assert trade["status"] == "rejected" and "400" in trade["error"]
    kinds = [r["type"] for r in dtr.load_jsonl(dtr.LEDGER_PATH)]
    assert "order_error" in kinds


# ---------------------------------------------------------------- settlement

def test_settlement_only_from_exchange_result_and_pnl_math():
    client = FakeClient(market={"status": "resolved", "result": "no"})
    cur, jump = _row(last=61.0), {"delta_c": 11.0, "gap_min": 3.0}
    ent = {"side": "no", "price_cents": 40.0, "size_at_ask": 5.0}
    trade = dtr.place_trade(client, cur, jump, ent, _strategy(), dry_run=False)
    dtr.append_jsonl(dtr.TRADES_PATH, [trade])
    n, changed = dtr.settle_open(client)
    assert n == 1
    row = dtr.load_jsonl(dtr.TRADES_PATH)[0]
    # won (result == side): pnl = 1 - price - fee; fee = ceil(0.07*0.4*0.6) = 2c
    fee = dtr.trade_fee_usd(1, 0.40)
    assert fee == 0.02
    assert row["won"] == 1 and row["pnl_usd"] == round(1 - 0.40 - fee, 4)
    kinds = [r["type"] for r in dtr.load_jsonl(dtr.LEDGER_PATH)]
    assert "settlement" in kinds
    ok, _, _ = dtr.ledger_verify()
    assert ok


def test_settlement_waits_while_market_unresolved():
    client = FakeClient(market={"status": "open", "result": None})
    cur, jump = _row(last=61.0), {"delta_c": 11.0, "gap_min": 3.0}
    ent = {"side": "no", "price_cents": 40.0, "size_at_ask": 5.0}
    trade = dtr.place_trade(client, cur, jump, ent, _strategy(), dry_run=False)
    dtr.append_jsonl(dtr.TRADES_PATH, [trade])
    n, _ = dtr.settle_open(client)
    assert n == 0
    assert not dtr.load_jsonl(dtr.TRADES_PATH)[0].get("settled")


# --------------------------------------------------------------- fail closed

def test_cycle_mode_refuses_without_credentials(capsys):
    rc = dtr.main(["--mode", "cycle"])
    assert rc == 3
    out = json.loads(capsys.readouterr().out)
    assert out["error"] == "trade mode refused"


def test_probe_runs_keyless():
    client, note = dtr.client_for("demo-alt", require_key=False)
    probe = dtr.do_probe(client, note)
    assert probe["reachable"] in (True, False)  # recorded, never asserted
    assert os.path.exists(dtr.PROBE_PATH)


def test_reconcile_adopts_exchange_fills_missing_locally():
    fills = [{"trade_id": "t-9", "order_id": "o-lost-1",
              "ticker": "KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5",
              "side": "yes", "action": "buy", "count_fp": "1.00",
              "yes_price_fixed": "0.8900", "created_time": "2026-12-17T04:20:00Z",
              "is_taker": True}]
    client = FakeClient(fills=fills)
    n = dtr.reconcile_account(client)
    assert n == 1
    rows = dtr.load_jsonl(dtr.TRADES_PATH)
    assert rows[0]["adopted"] is True and rows[0]["status"] == "filled"
    assert rows[0]["price_cents"] == 89.0 and rows[0]["side"] == "yes"
    # idempotent: a second pass adopts nothing new
    assert dtr.reconcile_account(client) == 0
    # and settlement can proceed from the adopted row
    client._market = {"status": "resolved", "result": "yes"}
    changed, _ = dtr.settle_open(client)
    assert changed == 1
    row = dtr.load_jsonl(dtr.TRADES_PATH)[0]
    fee = dtr.trade_fee_usd(1, 0.89)
    assert row["won"] == 1 and row["pnl_usd"] == round(1 - 0.89 - fee, 4)


def test_client_for_mutation_flag_passthrough():
    # read path: constructor opt-in stays off
    c, _ = dtr.client_for("demo-alt", require_key=False)
    assert c.allow_demo_mutations is False
    # trading path: constructor opt-in on (the env KALSHI_ENABLE_DEMO_ORDERS=1
    # second key is supplied by the workflow only for explicit trade dispatches)
    c2, _ = dtr.client_for("demo-alt", require_key=False, allow_mutations=True)
    assert c2.allow_demo_mutations is True


# ------------------------------------------------------------------- pem

def test_normalize_pem_accepts_single_line_pem():
    # a throwaway key generated in-test: no real credential ever enters the repo
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    pem = ed25519.Ed25519PrivateKey.generate().private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    single_line = " ".join(pem.split())
    out = dtr.normalize_pem(single_line)
    assert out.startswith("-----BEGIN PRIVATE KEY-----\n")
    assert out.rstrip().endswith("-----END PRIVATE KEY-----")
    key = load_pem_private_key(out.encode(), password=None)
    assert isinstance(key, Ed25519PrivateKey)
    # multi-line input passes through unchanged in structure
    assert dtr.normalize_pem(pem).strip() == pem.strip()


# --------------------------------------------------------- tick history size
# Regression: persist_snapshot used to APPEND kept+changed, re-appending the
# whole retained history on every snapshot and doubling the file (792MB /
# GH001 push failure in run 49986143830). The history must be REWRITTEN.

def test_persist_snapshot_rewrites_without_doubling():
    ts = dtr.now_iso()
    row = {"ticker": "TKAA", "ts": ts, "last": 55,
           "yes_bid": 54, "yes_ask": 56, "last_source": "test"}

    changed1 = dtr.persist_snapshot({"TKAA": dict(row)}, {})
    assert len(changed1) == 1
    n1 = len(open(dtr.TICKS_PATH).readlines())
    assert n1 == 1

    # nothing changed -> file must stay at one line (old bug: +1 line here)
    changed2 = dtr.persist_snapshot({"TKAA": dict(row)}, {"TKAA": dict(row)})
    assert changed2 == []
    n2 = len(open(dtr.TICKS_PATH).readlines())
    assert n2 == 1

    # state lost (prev empty) -> kept(1) + changed(1) = 2, not kept+kept+changed
    changed3 = dtr.persist_snapshot({"TKAA": dict(row)}, {})
    n3 = len(open(dtr.TICKS_PATH).readlines())
    assert n3 == 2

    # repeated no-change snapshots never grow the file
    for _ in range(5):
        dtr.persist_snapshot({"TKAA": dict(row)}, {"TKAA": dict(row)})
    assert len(open(dtr.TICKS_PATH).readlines()) == 2


def test_persist_snapshot_enforces_byte_cap(monkeypatch):
    monkeypatch.setattr(dtr, "TICK_MAX_BYTES", 500)
    ts = dtr.now_iso()
    rows = {f"T{i:03d}": {"ticker": f"T{i:03d}", "ts": ts, "last": i}
            for i in range(60)}
    dtr.persist_snapshot(rows, {})
    assert os.path.getsize(dtr.TICKS_PATH) <= 500
