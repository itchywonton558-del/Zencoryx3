"""Regression tests for the live Kalshi v2 execution path.

These lock in three things that were wrong or missing:

1. ``src/kalshi/client.py`` must speak the real v2 unified-book schema
   (``POST /portfolio/events/orders``, ``side`` = bid/ask, ``price`` in
   dollars) and the real orderbook route (``GET /markets/{ticker}/orderbook``).
   The old emulator-only routes (``/orders``, ``/orderbooks/{ticker}``) would
   fail against the live demo host.
2. The local emulator must accept those same v2 routes so the signed HTTP path
   stays testable without internet egress.
3. ``src/paper/trader.py`` must refuse ``LIVE_DEMO`` orders on synthetic
   fixture signals unless the caller explicitly allows it, and must stamp the
   signal source on every row.
"""
from __future__ import annotations

import threading
from unittest.mock import patch

import pytest
from werkzeug.serving import make_server

from src.kalshi.client import KalshiAPIError, KalshiClient
from src.kalshi.emulator import create_app, default_slate
from src.kalshi.sim_engine import SimEngine
from tests.conftest import load_key_id, load_pem


def _demo_client() -> KalshiClient:
    return KalshiClient(
        key_id="kid", private_key_pem=None,
        base_url="https://external-api.demo.kalshi.co/trade-api/v2")


def _capture(c: KalshiClient):
    captured: dict = {}

    def fake_request(method, path, params=None, json_body=None):
        captured.update(method=method, path=path, body=json_body)
        return {"order": {"order_id": "o1", "status": "filled"}}

    return captured, fake_request


@pytest.fixture(scope="module")
def server():
    engine = SimEngine(state_path=None, speed=1.0, seed=42)
    default_slate(engine)
    app = create_app(engine, load_key_id(), load_pem())
    srv = make_server("127.0.0.1", 0, app)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    port = srv.socket.getsockname()[1]
    yield f"http://127.0.0.1:{port}/trade-api/v2", engine
    srv.shutdown()


# ---------------------------------------------------------------- wire schema
def test_place_order_posts_to_v2_events_endpoint():
    c = _demo_client()
    captured, fake = _capture(c)
    with patch.object(c, "request", side_effect=fake):
        c.place_order("TICK", action="buy", side="yes", price=58, count=10,
                      client_order_id="cid-1")
    assert captured["method"] == "POST"
    assert captured["path"] == "/portfolio/events/orders"
    body = captured["body"]
    assert body["ticker"] == "TICK"
    assert body["side"] == "bid"                     # buy YES rests on the bid
    assert body["price"] == "0.5800"                 # dollars, 4 dp
    assert body["count"] == "10.00"                  # string, 2 dp
    assert body["time_in_force"] == "good_till_canceled"
    assert body["self_trade_prevention_type"] == "taker_at_cross"
    assert body["client_order_id"] == "cid-1"


def test_buy_no_maps_to_ask_at_the_yes_complement():
    c = _demo_client()
    captured, fake = _capture(c)
    with patch.object(c, "request", side_effect=fake):
        c.place_order("TICK", action="buy", side="no", price=42, count=5)
    body = captured["body"]
    assert body["side"] == "ask"                     # buy NO == sell YES
    assert body["price"] == "0.5800"                 # 100 - 42 cents


def test_sell_yes_maps_to_ask_and_sell_no_maps_to_bid():
    c = _demo_client()
    captured, fake = _capture(c)
    with patch.object(c, "request", side_effect=fake):
        c.place_order("TICK", action="sell", side="yes", price=60, count=1)
    assert captured["body"]["side"] == "ask"
    assert captured["body"]["price"] == "0.6000"
    with patch.object(c, "request", side_effect=fake):
        c.place_order("TICK", action="sell", side="no", price=40, count=1)
    assert captured["body"]["side"] == "bid"
    assert captured["body"]["price"] == "0.6000"


def test_market_order_uses_immediate_or_cancel():
    c = _demo_client()
    captured, fake = _capture(c)
    with patch.object(c, "request", side_effect=fake):
        c.place_order("TICK", action="buy", side="yes", price=58, count=1,
                      order_type="market")
    assert captured["body"]["time_in_force"] == "immediate_or_cancel"


def test_order_book_uses_the_real_v2_route():
    c = _demo_client()
    captured, fake = _capture(c)
    with patch.object(c, "request", side_effect=fake):
        c.order_book("TICK")
    assert captured["method"] == "GET"
    assert captured["path"] == "/markets/TICK/orderbook"


def test_cancel_uses_the_v2_events_route():
    c = _demo_client()
    captured, fake = _capture(c)
    with patch.object(c, "request", side_effect=fake):
        c.cancel_order("o1")
    assert captured["method"] == "DELETE"
    assert captured["path"] == "/portfolio/events/orders/o1"


def test_client_refuses_a_non_demo_host():
    c = KalshiClient(key_id="kid", private_key_pem=None,
                     base_url="https://api.elections.kalshi.com/trade-api/v2")
    with pytest.raises(KalshiAPIError) as ei:
        c.place_order("TICK", action="buy", side="yes", price=50, count=1)
    assert ei.value.status == 400
    assert "not a demo endpoint" in str(ei.value)


@pytest.mark.parametrize("kwargs", [
    dict(action="buy", side="maybe", price=50, count=1),
    dict(action="hold", side="yes", price=50, count=1),
    dict(action="buy", side="yes", price=0, count=1),
    dict(action="buy", side="yes", price=150, count=1),
    dict(action="buy", side="yes", price=50, count=0),
])
def test_client_rejects_invalid_orders_locally(kwargs):
    c = _demo_client()
    with pytest.raises(KalshiAPIError) as ei:
        c.place_order("TICK", **kwargs)
    assert ei.value.status == 400


# ------------------------------------------------------- emulator accepts v2
def test_emulator_v2_endpoint_fills_and_cancels(server):
    base, _engine = server
    c = KalshiClient(key_id=load_key_id(), private_key_pem=load_pem(),
                     base_url=base)
    tk = c.markets(status="open")["markets"][0]["ticker"]
    m = c.market(tk)
    o = c.place_order(tk, action="buy", side="yes", price=m["yes_ask"],
                      count=10, client_order_id="v2-1")
    assert o["order"]["status"] == "filled"
    cancelled = c.cancel_order(o["order"]["order_id"])
    # a filled order cannot be cancelled, but the v2 route must resolve it
    assert cancelled["order"]["order_id"] == o["order"]["order_id"]


def test_emulator_v2_orderbook_route(server):
    base, _engine = server
    c = KalshiClient(key_id=load_key_id(), private_key_pem=load_pem(),
                     base_url=base)
    tk = c.markets(status="open")["markets"][0]["ticker"]
    ob = c.order_book(tk)["orderbook"]
    assert ob["yes"] and ob["no"]
    assert all(1 <= p <= 99 for p, _ in ob["yes"])


def test_emulator_v2_rejects_bad_side(server):
    base, _engine = server
    c = KalshiClient(key_id=load_key_id(), private_key_pem=load_pem(),
                     base_url=base)
    tk = c.markets(status="open")["markets"][0]["ticker"]
    with pytest.raises(KalshiAPIError) as ei:
        # bypass place_order's own validation to exercise the server route
        c.request("POST", "/portfolio/events/orders",
                  json_body={"ticker": tk, "side": "buy",
                             "price": "0.50", "count": "1.00"})
    assert ei.value.status == 400


# ------------------------------------------------- live-demo provenance gate
def test_live_demo_refuses_synthetic_signals_by_default(monkeypatch, tmp_path):
    from src.paper import trader
    monkeypatch.setenv("LEDGER_PATH", str(tmp_path / "ledger.jsonl"))
    out = trader.run_pass("http://127.0.0.1:1/trade-api/v2", "kid", "",
                          data_mode="LIVE_DEMO")
    assert out.get("blocked") is True
    assert "SIMULATED_FIXTURE" in out["error"]


def test_live_demo_allow_flag_is_explicit_and_labelled(monkeypatch, tmp_path):
    from src.paper import trader
    monkeypatch.setenv("LEDGER_PATH", str(tmp_path / "ledger.jsonl"))
    monkeypatch.setattr(trader, "load_passing_strategies", lambda: [])
    out = trader.run_pass("http://127.0.0.1:1/trade-api/v2", "kid", "",
                          data_mode="LIVE_DEMO", allow_synthetic_signals=True)
    assert "blocked" not in out
    assert out["signal_source"] == "SIMULATED_FIXTURE"
    assert "SIMULATED_FIXTURE" in out["warning"]


# ------------------------------------------- live-demo real-market gate
def test_live_demo_blocks_without_intents(monkeypatch, tmp_path):
    """Synthetic SIG- tickers do not exist on the exchange: refuse rather than
    run a pass that places nothing while reporting success."""
    from src.paper import trader
    monkeypatch.setenv("INTENTS_PATH", str(tmp_path / "absent.jsonl"))
    monkeypatch.setenv("LEDGER_PATH", str(tmp_path / "ledger.jsonl"))
    monkeypatch.setenv("TRADES_PATH", str(tmp_path / "trades.jsonl"))
    monkeypatch.setattr(trader, "load_passing_strategies",
                        lambda: [{"strategy_id": "streak_9of10"}])
    out = trader.run_pass("http://127.0.0.1:1/trade-api/v2", "kid", "",
                          data_mode="LIVE_DEMO", allow_synthetic_signals=True)
    assert out.get("blocked") is True
    assert "intents" in out["error"]


def test_attach_intent_tickers_remaps_only_matching_rows():
    from src.paper import trader
    bets = [
        {"row": {"game_id": "g1", "stat": "points", "line": 24.5,
                 "player": "Kevin Durant", "league": "NBA"},
         "side": "over", "strategy_id": "streak_9of10", "model_p": 0.6,
         "price": 0.5, "edge": 0.1},
        {"row": {"game_id": "g2", "stat": "points", "line": 14.5,
                 "player": "Someone Else", "league": "NBA"},
         "side": "over", "strategy_id": "streak_9of10", "model_p": 0.6,
         "price": 0.5, "edge": 0.1},
    ]
    intents = [{"ticker": "KXNBAPTS-26DEC16MILHOU-HOUKDURANT7-15",
                "player": "Kevin Durant", "stat": "points",
                "side": "over", "line": 14.5}]
    out = trader.attach_intent_tickers(bets, intents)
    # the fixture line (24.5) differs from the exchange line (14.5): the
    # identity must match exactly, so nothing is silently remapped
    assert out == []


def test_attach_intent_tickers_sets_order_ticker():
    from src.paper import trader
    bets = [{"row": {"game_id": "g1", "stat": "points", "line": 14.5,
                     "player": "Kevin Durant"},
             "side": "over", "strategy_id": "streak_9of10"}]
    intents = [{"market_ticker": "KXNBAPTS-26DEC16MILHOU-HOUKDURANT7-15",
                "player": "Kevin Durant", "stat": "points",
                "side": "over", "line": 14.5}]
    out = trader.attach_intent_tickers(bets, intents)
    assert len(out) == 1
    assert out[0]["order_ticker"] == "KXNBAPTS-26DEC16MILHOU-HOUKDURANT7-15"
    assert out[0]["intent_market"] == out[0]["order_ticker"]


def test_intent_signals_require_a_gated_strategy_and_prices():
    from src.paper import trader
    intents = [
        # gated strategy + complete signal -> accepted
        {"ticker": "KXNFLGAME-26DEC20JACHOU-JAC",
         "signal": {"strategy_id": "value_edge_v1", "side": "over",
                    "stat": "winner", "player": None, "line": None,
                    "model_p": 0.62, "price": 0.55, "edge": 0.07}},
        # strategy that did not pass the gates -> refused
        {"ticker": "KXNFLGAME-26DEC20JACHOU-HOU",
         "signal": {"strategy_id": "unvalidated_v9", "side": "over",
                    "model_p": 0.62, "price": 0.55, "edge": 0.07}},
        # missing model_p -> data gap, refused
        {"ticker": "KXNFLGAME-26DEC20JACHOU-JAC",
         "signal": {"strategy_id": "value_edge_v1", "side": "over",
                    "price": 0.55}},
    ]
    out = trader.intent_signals(intents, {"value_edge_v1"})
    assert len(out) == 1
    b = out[0]
    assert b["order_ticker"] == "KXNFLGAME-26DEC20JACHOU-JAC"
    assert b["intent_signal"] is True
    assert b["model_p"] == 0.62


def test_live_demo_blocks_when_no_signal_matches_intents(monkeypatch, tmp_path):
    from src.paper import trader
    monkeypatch.setenv("INTENTS_PATH", str(tmp_path / "intents.jsonl"))
    monkeypatch.setenv("LEDGER_PATH", str(tmp_path / "ledger.jsonl"))
    monkeypatch.setenv("TRADES_PATH", str(tmp_path / "trades.jsonl"))
    (tmp_path / "intents.jsonl").write_text(
        '{"ticker": "KXNFLGAME-26DEC20JACHOU-JAC", "player": "Nobody", '
        '"stat": "points", "side": "over", "line": 99.5}\n')
    monkeypatch.setattr(trader, "load_passing_strategies",
                        lambda: [{"strategy_id": "streak_9of10"}])
    monkeypatch.setattr(trader, "build_signals", lambda past, today, allowed: [
        {"row": {"game_id": "g1", "stat": "points", "line": 14.5,
                 "player": "Kevin Durant"},
         "side": "over", "strategy_id": "streak_9of10", "model_p": 0.6,
         "price": 0.5, "edge": 0.1}])
    out = trader.run_pass("http://127.0.0.1:1/trade-api/v2", "kid", "",
                          data_mode="LIVE_DEMO", allow_synthetic_signals=True)
    assert out.get("blocked") is True
    assert "match" in out["error"]
    assert out["signals"] == 1
