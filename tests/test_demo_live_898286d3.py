"""Fail-closed demo-live gates (session arena-898286d3).

No network, no real key: signed calls use ephemeral keys, transport is a
urlopen recorder, and the emulator round-trip uses flask's test client.
"""

from __future__ import annotations

import io
import json
import os
import urllib.error
import urllib.request

import pytest

from pipeline.kalshi.client import KalshiClient
from pipeline.kalshi.demo_live import (
    DemoPolicy,
    OrderIntent,
    place_gated_order,
    preflight,
    reconcile_by_client_id,
    validate_order_intent,
)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

class _FakeHTTPResponse(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class Recorder:
    """Stand-in for urlopen: scripted responses + recorded requests."""

    def __init__(self):
        self.calls: list[dict] = []
        self.scripts: list[tuple[int, dict] | Exception] = []
        self.default = (200, {"ok": True})

    def __call__(self, req, timeout=None):
        body = req.data.decode("utf-8") if req.data else None
        self.calls.append({
            "method": req.get_method(),
            "url": req.full_url,
            "headers": dict(req.header_items()),
            "body": json.loads(body) if body else None,
        })
        script = self.scripts.pop(0) if self.scripts else self.default
        if isinstance(script, Exception):
            raise script
        status, payload = script
        resp = _FakeHTTPResponse(json.dumps(payload).encode("utf-8"))
        resp.status = status
        return resp


@pytest.fixture()
def recorder(monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(urllib.request, "urlopen", rec)
    return rec


@pytest.fixture()
def signer():
    pytest.importorskip("cryptography", reason="optional extra: cryptography")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import (
        Encoding, NoEncryption, PrivateFormat)
    pem = Ed25519PrivateKey.generate().private_bytes(
        encoding=Encoding.PEM, format=PrivateFormat.PKCS8,
        encryption_algorithm=NoEncryption())
    from pipeline.kalshi.signing import Signer
    return Signer(key_id="test-key-8982", private_key_pem=pem)


@pytest.fixture()
def client(signer):
    return KalshiClient(env="demo", signer=signer, min_interval=0)


def good_intent(**kw) -> OrderIntent:
    base = dict(ticker="NBA-GAME", side="yes", action="buy", count=10,
                yes_price=60, model_prob=0.70, market_price=0.60,
                data_class="OBSERVED", strategy_id="s-9of10",
                prereg_hash="ab" * 32, market_status="open",
                orderbook_depth=50)
    base.update(kw)
    return GoodIntent(base)


def GoodIntent(base):
    return OrderIntent(**base)


# --------------------------------------------------------------------------
# validate_order_intent (pure, no network)
# --------------------------------------------------------------------------

def test_good_intent_allowed():
    g = validate_order_intent(good_intent())
    assert g["allowed"] is True
    assert g["reasons"] == []
    assert g["notional_usd"] == pytest.approx(6.0)


@pytest.mark.parametrize("kw,match", [
    (dict(data_class="SIMULATED"), "not OBSERVED/LIVE"),
    (dict(data_class="UNKNOWN"), "not OBSERVED/LIVE"),
    (dict(prereg_hash=""), "pre-registered"),
    (dict(strategy_id=""), "strategy_id"),
    (dict(side="maybe"), "side must be"),
    (dict(action="hold"), "action must be"),
    (dict(yes_price=0), "1..99"),
    (dict(yes_price=100), "1..99"),
    (dict(yes_price=None), "missing yes_price"),
    (dict(count=0), "positive integer"),
    (dict(market_status="closed"), "not 'open'"),
    (dict(orderbook_depth=0), "depth 0 < minimum"),
    (dict(model_prob=0.61, market_price=0.60), "edge"),
    (dict(count=100, yes_price=60), "per-order cap"),   # $60 > $25
    (dict(spent_today_usd=99.0), "daily notional"),     # 99 + 6 > 100
])
def test_bad_intents_refused(kw, match):
    g = validate_order_intent(good_intent(**kw))
    assert g["allowed"] is False
    assert any(match in r for r in g["reasons"]), g["reasons"]


def test_live_data_class_accepted():
    g = validate_order_intent(good_intent(data_class="LIVE"))
    assert g["allowed"] is True


# --------------------------------------------------------------------------
# place_gated_order
# --------------------------------------------------------------------------

def test_place_refused_without_enable_flag(recorder, client, tmp_path, monkeypatch):
    monkeypatch.delenv("ALLOW_DEMO_ORDERS", raising=False)
    out = place_gated_order(client, good_intent(), allow_demo_orders=False,
                            ledger_path=str(tmp_path / "d.jsonl"))
    assert out["placed"] is False and out["outcome"] == "refused"
    assert recorder.calls == []  # no network before the enable check


def test_place_refused_when_env_var_missing(recorder, client, tmp_path, monkeypatch):
    monkeypatch.delenv("ALLOW_DEMO_ORDERS", raising=False)
    out = place_gated_order(client, good_intent(), allow_demo_orders=True,
                            ledger_path=str(tmp_path / "d.jsonl"))
    assert out["outcome"] == "refused"
    assert recorder.calls == []


def test_place_refused_on_prod_env(recorder, signer, tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOW_DEMO_ORDERS", "1")
    prod = KalshiClient(env="prod", signer=signer, min_interval=0)
    out = place_gated_order(prod, good_intent(), allow_demo_orders=True,
                            ledger_path=str(tmp_path / "d.jsonl"))
    assert out["outcome"] == "refused"
    assert recorder.calls == []


def test_place_refused_for_simulated_input(recorder, client, tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOW_DEMO_ORDERS", "1")
    out = place_gated_order(client, good_intent(data_class="SIMULATED"),
                            allow_demo_orders=True,
                            ledger_path=str(tmp_path / "d.jsonl"))
    assert out["outcome"] == "refused"
    assert recorder.calls == []  # gates run before any market lookup


def test_place_posts_v2_schema_when_allowed(recorder, client, tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOW_DEMO_ORDERS", "1")
    _enable_transport_guard(client, monkeypatch)
    recorder.default = (201, {"order_id": "o-1"})
    out = place_gated_order(client, good_intent(), allow_demo_orders=True,
                            ledger_path=str(tmp_path / "d.jsonl"))
    assert out["placed"] is True and out["outcome"] == "acknowledged"
    assert len(recorder.calls) == 1
    call = recorder.calls[0]
    assert call["method"] == "POST"
    assert call["url"].endswith("/trade-api/v2/portfolio/events/orders")
    assert call["body"]["side"] == "bid"
    assert call["body"]["price"] == "0.6000"
    assert call["body"]["count"] == "10.00"
    assert out["client_order_id"] == call["body"]["client_order_id"]
    # decision ledger written
    lines = open(tmp_path / "d.jsonl").read().strip().split("\n")
    assert len(lines) == 1 and json.loads(lines[0])["outcome"] == "acknowledged"


def test_place_live_market_check_blocks_closed_market(recorder, client, tmp_path,
                                                      monkeypatch):
    monkeypatch.setenv("ALLOW_DEMO_ORDERS", "1")
    recorder.scripts = [
        (200, {"market": {"ticker": "NBA-GAME", "status": "closed"}}),
        (200, {"orderbook": {}}),
    ]
    out = place_gated_order(
        client, good_intent(market_status=None, orderbook_depth=None),
        allow_demo_orders=True, ledger_path=str(tmp_path / "d.jsonl"))
    assert out["placed"] is False and out["outcome"] == "refused"
    assert any("closed" in r for r in out["reasons"])
    assert all(c["method"] == "GET" for c in recorder.calls)  # no POST


def test_place_http_400_is_rejected_not_unknown(recorder, client, tmp_path,
                                                monkeypatch):
    monkeypatch.setenv("ALLOW_DEMO_ORDERS", "1")
    _enable_transport_guard(client, monkeypatch)

    def _raise(req, timeout=None):
        recorder.calls.append({"method": req.get_method(), "url": req.full_url,
                               "headers": {}, "body": None})
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", _raise)
    out = place_gated_order(client, good_intent(), allow_demo_orders=True,
                            ledger_path=str(tmp_path / "d.jsonl"))
    assert out["placed"] is False and out["outcome"] == "rejected"


def test_place_network_error_is_unknown_with_reconcile_id(recorder, client, tmp_path,
                                                          monkeypatch):
    monkeypatch.setenv("ALLOW_DEMO_ORDERS", "1")
    _enable_transport_guard(client, monkeypatch)

    def _raise(req, timeout=None):
        recorder.calls.append({"method": req.get_method(), "url": req.full_url,
                               "headers": {}, "body": None})
        raise urllib.error.URLError("TLS/SSL connection has been closed")

    monkeypatch.setattr(urllib.request, "urlopen", _raise)
    out = place_gated_order(client, good_intent(), allow_demo_orders=True,
                            ledger_path=str(tmp_path / "d.jsonl"))
    assert out["placed"] is False and out["outcome"] == "unknown"
    assert out["client_order_id"].startswith("zen898-")
    assert any("reconcile" in r for r in out["reasons"])
    assert len(recorder.calls) == 1  # exactly one POST attempt, no retry


def test_reconcile_finds_order_by_client_id(recorder, client):
    recorder.default = (200, {"orders": [
        {"order_id": "o-9", "client_order_id": "zen898-1", "status": "resting"},
        {"order_id": "o-8", "client_order_id": "other", "status": "resting"},
    ]})
    out = reconcile_by_client_id(client, "zen898-1")
    assert out["found"] is True
    assert out["order"]["order_id"] == "o-9"
    assert recorder.calls[0]["method"] == "GET"  # safe to retry


def test_reconcile_miss(recorder, client):
    recorder.default = (200, {"orders": []})
    assert reconcile_by_client_id(client, "nope")["found"] is False


# --------------------------------------------------------------------------
# preflight (read-only)
# --------------------------------------------------------------------------

def test_preflight_ok(recorder, client):
    recorder.scripts = [(200, {"trading_active": True}), (200, {"balance": 1000})]
    out = preflight(client)
    assert out["ok"] is True
    assert all(c["method"] == "GET" for c in recorder.calls)
    assert out["balance_shape"] == {"keys": ["balance"]}


def test_preflight_fail_closed_when_unreachable(client, monkeypatch):
    def _raise(req, timeout=None):
        raise urllib.error.URLError("TLS/SSL connection has been closed")

    monkeypatch.setattr(urllib.request, "urlopen", _raise)
    out = preflight(client)
    assert out["ok"] is False
    assert any(c["name"] == "exchange_status_reachable" and not c["ok"]
               for c in out["checks"])


def test_preflight_refuses_prod(signer, recorder):
    prod = KalshiClient(env="prod", signer=signer, min_interval=0)
    assert preflight(prod)["ok"] is False


# --------------------------------------------------------------------------
# client pacing + order lookup
# --------------------------------------------------------------------------

def test_pacing_disabled_with_zero_interval(signer, monkeypatch):
    slept = []
    monkeypatch.setattr("pipeline.kalshi.client.time.sleep",
                        lambda s: slept.append(s))
    c = KalshiClient(env="demo", signer=signer, min_interval=0)
    c._pace()
    c._pace()
    assert slept == []


def test_find_order_by_client_id_parses_shapes(recorder, client):
    recorder.default = (200, {"portfolio_orders": [
        {"client_order_id": "a", "order_id": "o-1"}]})
    assert client.find_order_by_client_id("a")["order_id"] == "o-1"


def test_get_order_path(recorder, client):
    recorder.default = (200, {"order": {"order_id": "o-3"}})
    r = client.get_order("o-3")
    assert r.ok is True
    assert recorder.calls[0]["url"].endswith("/trade-api/v2/portfolio/orders/o-3")


# --------------------------------------------------------------------------
# emulator v2 translation (pure) + signed round-trip (flask test client)
# --------------------------------------------------------------------------

def test_v2_translation_bid_ask():
    pytest.importorskip("flask")
    from src.kalshi.emulator import v2_to_legacy_order
    bid = v2_to_legacy_order({"ticker": "T", "side": "bid", "price": "0.6000",
                              "count": "10.00", "time_in_force": "good_till_canceled",
                              "client_order_id": "c-1"})
    assert bid == {"ticker": "T", "action": "buy", "side": "yes", "price": 60,
                   "count": 10, "order_type": "limit", "client_order_id": "c-1"}
    ask = v2_to_legacy_order({"ticker": "T", "side": "ask", "price": "0.0500",
                              "count": "3.00"})
    assert (ask["action"], ask["side"], ask["price"], ask["count"]) == \
        ("sell", "yes", 5, 3)


@pytest.mark.parametrize("body", [
    {"ticker": "T", "side": "yes", "price": "0.5", "count": "1.00"},
    {"ticker": "T", "side": "bid", "price": "1.0000", "count": "1.00"},
    {"ticker": "T", "side": "bid", "price": "0.5", "count": "0.00"},
    {"ticker": "T", "side": "bid", "price": "abc", "count": "1.00"},
])
def test_v2_translation_rejects_bad_input(body):
    pytest.importorskip("flask")
    from src.kalshi.emulator import v2_to_legacy_order
    with pytest.raises((ValueError, KeyError)):
        v2_to_legacy_order(body)


def test_emulator_v2_round_trip_signed():
    flask = pytest.importorskip("flask")
    pytest.importorskip("nacl")
    from src.kalshi.emulator import create_app, default_slate
    from src.kalshi.sim_engine import SimEngine
    from src.kalshi.signing import headers_for, load_signing_key
    from tests.conftest import load_key_id, load_pem

    engine = SimEngine(state_path=None, speed=1.0, seed=7)
    default_slate(engine)
    app = create_app(engine, load_key_id(), load_pem())
    tc = app.test_client()
    sk = load_signing_key(load_pem())

    def signed(method, path):
        import time as _t
        return headers_for(sk, load_key_id(), method, path,
                           now_ms=int(_t.time() * 1000))

    # exchange status alias (production preflight path)
    r = tc.get("/trade-api/v2/exchange/status",
               headers=signed("GET", "/trade-api/v2/exchange/status"))
    assert r.status_code == 200 and r.json["simulated"] is True

    # place via the exact v2 payload the production client sends
    ticker = next(iter(engine.markets))
    payload = {"ticker": ticker, "side": "bid", "count": "5.00",
               "price": "0.5500", "time_in_force": "good_till_canceled",
               "self_trade_prevention_type": "taker_at_cross",
               "client_order_id": "zen898-e2e-1"}
    r = tc.post("/trade-api/v2/portfolio/events/orders", json=payload,
                headers=signed("POST", "/trade-api/v2/portfolio/events/orders"))
    assert r.status_code == 201, r.json
    assert r.json["order"]["client_order_id"] == "zen898-e2e-1"
    oid = r.json["order"]["order_id"]

    # single-order lookup + cancel on the real paths
    r = tc.get(f"/trade-api/v2/portfolio/orders/{oid}",
               headers=signed("GET", f"/trade-api/v2/portfolio/orders/{oid}"))
    assert r.status_code == 200 and r.json["order"]["order_id"] == oid
    r = tc.delete(f"/trade-api/v2/portfolio/events/orders/{oid}",
                  headers=signed("DELETE",
                                 f"/trade-api/v2/portfolio/events/orders/{oid}"))
    assert r.status_code == 200

    # unsigned request is still rejected
    r = tc.post("/trade-api/v2/portfolio/events/orders", json=payload)
    assert r.status_code == 401


# --------------------------------------------------------------------------
# paper-sim harness
# --------------------------------------------------------------------------

def test_paper_sim_runs_offline_and_gates_edges(tmp_path):
    from pipeline.kalshi.demo_live import run_paper_sim
    out = run_paper_sim(seed=898286, out_dir=str(tmp_path), per_category=1)
    assert out["data_class"] == "SIMULATED"
    assert out["markets"] == 6  # 6 categories x 1
    assert out["decisions"] == out["trades"] == out["graded_trades"]
    # only the +7 scenario clears the 0.05 edge gate: 1 trade per market
    assert out["trades"] == 6
    assert (tmp_path / "paper_report.json").exists()
    assert (tmp_path / "trades.jsonl").exists()
    assert (tmp_path / "decisions.jsonl").exists()
    sids = {t["strategy_id"] for t in
            (json.loads(line) for line in open(tmp_path / "trades.jsonl"))}
    assert sids == {"edge-sim-edge-plus7"}


# --------------------------------------------------------------------------
# cross-session compatibility (PR #38 transport guard, when merged)
# --------------------------------------------------------------------------

def _enable_transport_guard(client, monkeypatch):
    """Opt into the demo-mutation transport guard if this client has it."""
    if hasattr(client, "allow_demo_mutations"):
        client.allow_demo_mutations = True
        monkeypatch.setenv("KALSHI_ENABLE_DEMO_ORDERS", "1")


def test_place_composes_with_transport_guard_when_present(recorder, client,
                                                           tmp_path, monkeypatch):
    guard = getattr(client, "_mutations_enabled", None)
    if not callable(guard):  # guard not merged yet: nothing to compose with
        pytest.skip("transport guard absent on this client version")
    monkeypatch.setenv("ALLOW_DEMO_ORDERS", "1")
    # Guard on but its env var missing -> refused before any request.
    client.allow_demo_mutations = True
    monkeypatch.delenv("KALSHI_ENABLE_DEMO_ORDERS", raising=False)
    out = place_gated_order(client, good_intent(), allow_demo_orders=True,
                            ledger_path=str(tmp_path / "d.jsonl"))
    assert out["outcome"] == "refused"
    assert recorder.calls == []
    # Both layers enabled -> POST goes through.
    _enable_transport_guard(client, monkeypatch)
    recorder.default = (201, {"order_id": "o-1"})
    out = place_gated_order(client, good_intent(), allow_demo_orders=True,
                            ledger_path=str(tmp_path / "d.jsonl"))
    assert out["placed"] is True


def test_safety_refusal_maps_to_refused_not_unknown(recorder, client, tmp_path,
                                                    monkeypatch):
    from pipeline.kalshi.client import Response
    monkeypatch.setenv("ALLOW_DEMO_ORDERS", "1")

    def _safety(*a, **k):
        return Response(False, None, "u", "POST", error="mutations disabled",
                        error_kind="safety")

    monkeypatch.setattr(client, "create_order", _safety)
    out = place_gated_order(client, good_intent(), allow_demo_orders=True,
                            ledger_path=str(tmp_path / "d.jsonl"))
    assert out["placed"] is False and out["outcome"] == "refused"
