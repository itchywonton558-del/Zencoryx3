"""Dashboard API tests (against the emulator)."""
import json
import os
import threading

import pytest
from werkzeug.serving import make_server

from src.dashboard.app import create_app
from src.kalshi.client import KalshiClient
from src.kalshi.emulator import create_app as create_emu, default_slate
from src.kalshi.sim_engine import SimEngine
from tests.conftest import load_key_id, load_pem


@pytest.fixture(scope="module")
def dash():
    engine = SimEngine(state_path=None, speed=1.0, seed=3)
    default_slate(engine)
    emu = create_emu(engine, load_key_id(), load_pem())
    esrv = make_server("127.0.0.1", 0, emu)
    threading.Thread(target=esrv.serve_forever, daemon=True).start()
    eport = esrv.socket.getsockname()[1]

    client = KalshiClient(key_id=load_key_id(), private_key_pem=load_pem(),
                          base_url=f"http://127.0.0.1:{eport}/trade-api/v2")
    app = create_app(client)
    # let the poller grab at least one round
    import time
    time.sleep(4.5)
    yield app.test_client(), engine
    esrv.shutdown()


def test_summary_endpoint(dash):
    c, _ = dash
    r = c.get("/api/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert d["balance"] > 0
    assert d["mode"] == "demo-emulator"
    assert d["simulated"] is True


def test_events_grouped_by_topic(dash):
    c, _ = dash
    d = c.get("/api/events?status=all").get_json()
    topics = set(d["topics"].keys())
    assert {"NBA", "NFL", "NCAAB", "NCAAF"} <= topics


def test_history_window_and_granularity(dash):
    c, _ = dash
    m = c.get("/api/markets").get_json()["markets"][0]
    r = c.get(f"/api/history/{m['ticker']}?window=60s")
    assert r.status_code == 200
    d = r.get_json()
    assert d["window_seconds"] == 60
    assert d["window"] == "60s"
    assert isinstance(d["series"], list)
    # y values are contract prices in cents
    for pt in d["series"]:
        assert 0 <= pt[1] <= 100


def test_orderbook_liquidity_levels(dash):
    c, _ = dash
    m = c.get("/api/markets").get_json()["markets"][0]
    d = c.get(f"/api/orderbook/{m['ticker']}").get_json()
    assert d["orderbook"]["yes"] and d["orderbook"]["no"]
    for price, size in d["orderbook"]["yes"]:
        assert 1 <= price <= 99 and size > 0


def test_jumps_endpoint_shape(dash):
    c, _ = dash
    d = c.get("/api/jumps").get_json()
    assert d["threshold"] == 0.10
    assert isinstance(d["jumps"], list)
    for j in d["jumps"]:
        assert abs(j["delta"]) >= 0.10
        assert "news" in j


def test_pages_render(dash):
    c, _ = dash
    for path in ("/", "/events", "/portfolio", "/performance", "/suggestions"):
        r = c.get(path)
        assert r.status_code == 200, path
        assert b"Kalshi Live Desk" in r.data


def test_market_page_renders(dash):
    c, _ = dash
    m = c.get("/api/markets").get_json()["markets"][0]
    r = c.get(f"/market/{m['ticker']}")
    assert r.status_code == 200
    assert b"chart" in r.data


def test_performance_endpoint_has_ledger(dash):
    c, _ = dash
    d = c.get("/api/performance").get_json()
    assert "ledger" in d
    assert "verified" in d["ledger"]
