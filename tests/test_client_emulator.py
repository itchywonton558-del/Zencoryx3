"""End-to-end: KalshiClient (signed HTTP) against the local API-compatible emulator."""
import os
import threading
import time

import pytest
from werkzeug.serving import make_server

from src.kalshi.client import KalshiClient, KalshiAPIError
from src.kalshi.emulator import create_app, default_slate
from src.kalshi.sim_engine import SimEngine
from tests.conftest import load_key_id, load_pem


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


@pytest.fixture()
def client(server):
    base, _ = server
    return KalshiClient(key_id=load_key_id(), private_key_pem=load_pem(),
                        base_url=base)


def test_status_authenticated(client):
    s = client.status()
    assert s["env"] == "demo-emulator"


def test_markets_listed_across_four_sports(client):
    ms = client.markets(status="open", limit=200)["markets"]
    cats = {m["category"] for m in ms}
    assert cats == {"NBA", "NFL", "NCAAB", "NCAAF"}
    assert all(m["simulated"] for m in ms)


def test_order_book_has_liquidity_at_price(client):
    tk = client.markets(status="open")["markets"][0]["ticker"]
    ob = client.order_book(tk)["orderbook"]
    assert ob["yes"] and ob["no"]
    # yes bids descending, all 1..99
    prices = [lvl[0] for lvl in ob["yes"]]
    assert prices == sorted(prices, reverse=True)
    assert all(1 <= p <= 99 for p in prices)
    assert all(size > 0 for _, size in ob["yes"])


def test_buy_fill_updates_portfolio(client):
    bal0 = client.balance()["balance"]
    tk = client.markets(status="open")["markets"][0]["ticker"]
    m = client.market(tk)
    # cross the spread: buy yes at the ask
    o = client.place_order(tk, action="buy", side="yes", price=m["yes_ask"],
                           count=10, client_order_id="t-buy-1")
    assert o["order"]["status"] == "filled"
    bal1 = client.balance()["balance"]
    assert bal1 < bal0
    pos = client.positions()["positions"]
    assert any(p["ticker"] == tk and p["position"] == 10 for p in pos)
    trades = client.trades()["trades"]
    assert any(t["ticker"] == tk for t in trades)


def test_resting_order_can_be_canceled(client):
    tk = client.markets(status="open")["markets"][0]["ticker"]
    # 1 cent is far below any ask -> rests
    o = client.place_order(tk, action="buy", side="yes", price=1, count=5,
                           client_order_id="t-rest-1")
    assert o["order"]["status"] == "resting"
    c = client.cancel_order(o["order"]["order_id"])
    assert c["order"]["status"] == "canceled"


def test_rejects_bad_price(client):
    tk = client.markets(status="open")["markets"][0]["ticker"]
    with pytest.raises(KalshiAPIError) as ei:
        client.place_order(tk, action="buy", side="yes", price=150, count=1)
    assert ei.value.status == 400


def test_tampered_request_is_401(server):
    base, _ = server
    c = KalshiClient(key_id=load_key_id(), private_key_pem=load_pem(),
                     base_url=base)
    # forge a header set with a broken signature
    import requests
    r = requests.get(base + "/status", headers={
        "KALSHI-ACCESS-KEY": load_key_id(),
        "KALSHI-ACCESS-TIMESTAMP": str(int(time.time() * 1000)),
        "KALSHI-ACCESS-SIGNATURE": "AAAA" + "B" * 84,
    })
    assert r.status_code == 401


def test_settlement_pays_winners(server, client):
    base, engine = server
    # place a buy on an open market, then accelerate past close
    tk = client.markets(status="open")["markets"][0]["ticker"]
    m = client.market(tk)
    bal0 = client.balance()["balance"]
    client.place_order(tk, action="buy", side="yes", price=m["yes_ask"],
                       count=20, client_order_id="t-hold-1")
    close_ts = engine.markets[tk].close_ts
    jump = max(1.0, close_ts - engine.sim_epoch + 5)
    r = requests_accel(client, jump)
    assert r["advanced_by"] == jump
    m2 = client.market(tk)
    assert m2["status"] == "settled" and m2["result"] in ("yes", "no")
    st = client.settlements()["settlements"]
    assert any(s["ticker"] == tk for s in st)
    pos_after = [p for p in client.positions()["positions"]
                 if p["ticker"] == tk]
    # position consumed by settlement
    assert pos_after == []
    bal_after = client.balance()["balance"]
    won = m2["result"] == "yes"
    # winner: cash > spent-basis; loser: cash < pre-trade balance
    if won:
        assert bal_after > bal0 - 20 * m["yes_ask"] / 100 + 15
    else:
        assert bal_after < bal0


def requests_accel(client: KalshiClient, seconds: float) -> dict:
    return client.request("POST", "/sim/accelerate",
                          json_body={"seconds": seconds})
