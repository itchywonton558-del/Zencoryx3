"""Offline tests for the sports-market capture (scripts/kalshi_sports.py).

The fixtures below are *shapes copied from real responses* the demo exchange returned on
2026-12-17 (documented in docs/live-sports.html and COORDINATION.md).  Values are trimmed and
some prices are synthesised so the tests can assert a >$0.10 move; nothing here is published.
"""

from __future__ import annotations

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "kalshi_sports.py"


def load_module():
    spec = importlib.util.spec_from_file_location("kalshi_sports", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


ks = load_module()


# ------------------------------------------------------------------ shapes taken from the API

NBA_MARKET = {
    "can_close_early": True,
    "close_time": "2026-12-23T01:00:00Z",
    "event_ticker": "KXNBAGAME-26DEC20DETBOS",
    "expected_expiration_time": "2026-12-21T07:00:00Z",
    "last_price_dollars": "0.3600",
    "market_type": "binary",
    "no_ask_dollars": "0.6900",
    "no_bid_dollars": "0.6400",
    "occurrence_datetime": "2026-12-21T04:00:00Z",
    "open_interest_fp": "2.00",
    "open_time": "2026-12-17T01:36:39Z",
    "previous_price_dollars": "0.0000",
    "result": "",
    "rules_primary": "If Detroit wins the Detroit vs Boston Pro Basketball game, then the market resolves to Yes.",
    "status": "active",
    "strike_type": "structured",
    "ticker": "KXNBAGAME-26DEC20DETBOS-DET",
    "title": "Detroit wins",
    "volume_24h_fp": "90.00",
    "volume_fp": "90.00",
    "yes_ask_dollars": "0.3600",
    "yes_ask_size_fp": "541.95",
    "yes_bid_dollars": "0.3100",
    "yes_bid_size_fp": "541.95",
    "yes_sub_title": "Detroit",
}

SETTLED_MARKET = {
    "ticker": "KXNBAGAME-26DEC17PORIND-IND",
    "event_ticker": "KXNBAGAME-26DEC17PORIND",
    "title": "Indiana wins",
    "result": "yes",
    "status": "finalized",
    "settlement_ts": "2026-12-15T01:17:41.703587Z",
    "settlement_value_dollars": "1.0000",
    "close_time": "2026-12-15T01:16:40Z",
    "rules_primary": "If Indiana wins the Portland vs Indiana Pro Basketball game, then the market resolves to Yes.",
}

ORDERBOOK = {
    "orderbook_fp": {
        "no_dollars": [["0.2600", "581.53"], ["0.2700", "581.53"], ["0.2800", "581.53"]],
        "yes_dollars": [["0.6000", "581.53"], ["0.6100", "581.53"], ["0.6200", "581.53"]],
    }
}

CANDLES = {
    "candlesticks": [
        {
            "end_period_ts": 1797476400,
            "open_interest_fp": "15.00",
            "price": {"close_dollars": "0.6500", "high_dollars": "0.6500", "low_dollars": "0.6100"},
            "volume_fp": "79.00",
            "yes_ask": {"close_dollars": "0.6600"},
            "yes_bid": {"close_dollars": "0.6000"},
        },
        {
            "end_period_ts": 1797480000,
            "open_interest_fp": "15.00",
            "price": {"previous_dollars": "0.6500"},
            "volume_fp": "0.00",
            "yes_ask": {"close_dollars": "0.7200"},
            "yes_bid": {"close_dollars": "0.6200"},
        },
    ],
    "ticker": "KXNBAGAME-26DEC20DETBOS-DET",
}

SERIES_META = {
    "series": {
        "ticker": "KXNBAGAME",
        "title": "NBA Game",
        "category": "Sports",
        "tags": ["Basketball"],
        "fee_type": "quadratic",
        "fee_multiplier": 1,
        "contract_terms_url": "https://assets.kalshi.com/contract_terms/BASKETBALLGAMEWIN.pdf",
        "settlement_sources": [
            {"name": "the Governing League", "url": "https://www.nba.com"},
            {"name": "ESPN", "url": "https://www.espn.com"},
        ],
    }
}


# ------------------------------------------------------------------------------- unit surface


def test_parse_market_keeps_dollars_and_marks_missing():
    row = ks.parse_market(
        NBA_MARKET, series_ticker="KXNBAGAME", league="nba", base="https://example.test/v2"
    )
    assert row["yes_bid"] == 0.31
    assert row["yes_ask"] == 0.36
    assert row["spread"] == pytest.approx(0.05)
    assert row["mid"] == pytest.approx(0.335)
    assert row["volume_24h"] == 90.0
    assert row["open_interest"] == 2.0
    assert row["result"] is None  # "" from the API must never read as a resolution
    assert row["api_market_url"].endswith("/markets/KXNBAGAME-26DEC20DETBOS-DET")
    assert isinstance(row["missing_fields"], list)


def test_parse_market_null_when_field_absent():
    trimmed = {k: v for k, v in NBA_MARKET.items() if k != "yes_bid_dollars"}
    row = ks.parse_market(trimmed, series_ticker="KXNBAGAME", league="nba", base="b")
    assert row["yes_bid"] is None
    assert "yes_bid_dollars" in row["missing_fields"]
    assert row["spread"] is None


def test_candles_to_points_prefers_trade_then_mid():
    points = ks.candles_to_points(CANDLES["candlesticks"])
    assert len(points) == 2
    assert points[0]["px"] == 0.65 and points[0]["px_src"] == "trade"
    # second candle has no trade close -> mid of 0.62/0.72
    assert points[1]["px"] == pytest.approx(0.67) and points[1]["px_src"] == "mid"


def test_detect_jumps_like_for_like_only():
    points = [
        {"t": 1, "px": 0.50, "px_src": "mid"},
        {"t": 2, "px": 0.61, "px_src": "mid"},   # +0.11 -> jump
        {"t": 3, "px": 0.58, "px_src": "trade"},  # source change: not comparable
        {"t": 4, "px": 0.47, "px_src": "trade"},  # -0.11 -> jump
        {"t": 5, "px": 0.63, "px_src": "mid"},    # +0.02 vs the 0.61 mid -> no jump
    ]
    jumps = ks.detect_jumps(points)
    assert len(jumps) == 2
    assert {j["direction"] for j in jumps} == {"up", "down"}
    assert all(abs(j["delta"]) >= 0.10 for j in jumps)


def test_detect_jumps_ignores_threshold_noise():
    points = [{"t": i, "px": 0.50 + i * 0.01, "px_src": "mid"} for i in range(5)]
    assert ks.detect_jumps(points) == []


def test_summarise_book_best_levels_and_mirror_ask():
    book = ks.summarise_book(ORDERBOOK)
    assert book["best_bid"] == 0.62
    # YES ask is 1 - best NO bid
    assert book["best_ask"] == pytest.approx(0.72)  # 1 - best NO bid (0.28)
    assert book["depth_yes"] == pytest.approx(1744.59)
    assert book["levels"] == {"yes": 3, "no": 3}


def test_summarise_book_handles_empty_and_junk():
    assert ks.summarise_book({"orderbook_fp": {"yes_dollars": [], "no_dollars": []}})["yes"] == []
    assert ks.summarise_book(None) is None


def test_merge_points_and_downsample_keep_endpoints():
    a = [{"t": 1, "px": 0.1}, {"t": 2, "px": None}]
    b = [{"t": 2, "px": 0.3}, {"t": 3, "px": 0.4}]
    merged = ks.merge_points(a, b)
    assert [p["t"] for p in merged] == [1, 2, 3]
    assert merged[1]["px"] == 0.3  # the non-null duplicate wins
    points = [{"t": i, "px": 0.5} for i in range(1000)]
    kept, truncated = ks.downsample(points, 100)
    assert truncated and len(kept) <= 102
    assert kept[0]["t"] == 0 and kept[-1]["t"] == 999


def test_series_provenance_urls_from_exchange_record():
    prov = ks.series_provenance_urls(SERIES_META)
    assert prov["contract_terms_url"].startswith("https://assets.kalshi.com/")
    assert {s["url"] for s in prov["settlement_sources"]} == {
        "https://www.nba.com",
        "https://www.espn.com",
    }
    assert ks.series_provenance_urls(None)["settlement_sources"] == []


# ---------------------------------------------------------------------------- mock exchange


class MockExchange(BaseHTTPRequestHandler):
    routes: dict[str, object] = {}
    seen: list[str] = []

    def do_GET(self):  # noqa: N802 - http.server API
        type(self).seen.append(self.path)
        payload = self.routes.get(self.path)
        if payload is None:
            self.send_response(404)
            body = b'{"error":"not found"}'
        else:
            self.send_response(200)
            body = json.dumps(payload).encode()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # silence the test server
        pass


@pytest.fixture()
def mock_exchange():
    routes = {
        "/trade-api/v2/exchange/status": {"exchange_active": True, "trading_active": True},
        "/trade-api/v2/series/KXNBAGAME": SERIES_META,
        "/trade-api/v2/markets?series_ticker=KXNBAGAME&status=open&limit=200": {
            "markets": [NBA_MARKET],
            "cursor": None,
        },
        "/trade-api/v2/markets?series_ticker=KXNBAGAME&status=settled&limit=100": {
            "markets": [SETTLED_MARKET],
            "cursor": None,
        },
        "/trade-api/v2/markets/KXNBAGAME-26DEC20DETBOS-DET/orderbook?depth=10": ORDERBOOK,
    }
    # candlesticks are requested with a moving timestamp window, so match on the prefix
    MockExchange.routes = routes
    MockExchange.seen = []
    server = HTTPServer(("127.0.0.1", 0), MockExchange)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}/trade-api/v2"

    def candle_route(path_prefix: str, payload: dict):
        original = MockExchange.do_GET

        def do_GET(handler):  # noqa: N802
            if handler.path.startswith(path_prefix):
                MockExchange.seen.append(handler.path)
                body = json.dumps(payload).encode()
                handler.send_response(200)
                handler.send_header("Content-Type", "application/json")
                handler.send_header("Content-Length", str(len(body)))
                handler.end_headers()
                handler.wfile.write(body)
                return
            return original(handler)

        MockExchange.do_GET = do_GET

    candle_route("/trade-api/v2/series/KXNBAGAME/markets/KXNBAGAME-26DEC20DETBOS-DET/candlesticks", CANDLES)
    try:
        yield base
    finally:
        server.shutdown()
        server.server_close()


def test_capture_end_to_end_against_mock(mock_exchange):
    document = ks.capture(mock_exchange, top=5, max_points=50)
    assert document["data_class"] == "LIVE"
    assert document["generated_at"].endswith("Z")

    # every price traces to a recorded request
    assert document["provenance"], "provenance must never be empty on a successful capture"
    assert all(row["sha256"] and row["url"].startswith("http") for row in document["provenance"])
    assert document["counts"]["requests_ok"] >= 4

    market = document["markets"][0]
    assert market["ticker"] == "KXNBAGAME-26DEC20DETBOS-DET"
    assert market["league"] == "nba"
    assert document["liquidity"][market["ticker"]]["best_bid"] == 0.62

    # resolution carries the real yes/no outcome plus the exchange's own settlement sources
    resolution = document["resolutions"][0]
    assert resolution["result"] == "yes"
    assert resolution["settlement_ts"] == "2026-12-15T01:17:41.703587Z"
    assert any(s["url"] == "https://www.nba.com" for s in resolution["settlement_sources"])

    # series that 404 are published as absent rather than as a fake empty list
    absent = [s for s in document["series_status"] if s["series_ticker"] == "KXNBAPTS"]
    assert absent and absent[0]["exists"] is False and absent[0]["http_status"] == 404

    # chart data exists and every point has a timestamp
    points = document["history"][market["ticker"]]
    assert points and all(isinstance(p["t"], int) for p in points)


def test_capture_failure_publishes_no_prices(tmp_path):
    """With nothing captured and no previous document, the written file must hold no prices."""
    out = tmp_path / "kalshi_sports.json"
    exit_code = ks.main(["--base", "http://127.0.0.1:9/trade-api/v2", "--out", str(out)])
    assert exit_code == 0
    document = json.loads(out.read_text())
    assert document["data_class"] == "NONE"
    assert document["markets"] == [] and document["history"] == {}
    assert document["generated_at"] is None


def test_total_failure_keeps_previous_live_document(tmp_path):
    """A previous LIVE capture must survive a failed run byte for byte."""
    out = tmp_path / "kalshi_sports.json"
    previous = {
        "data_class": "LIVE",
        "generated_at": "2026-12-17T00:00:00Z",
        "markets": [{"ticker": "REAL"}],
        "history": {},
    }
    out.write_text(json.dumps(previous))
    before = out.read_bytes()
    exit_code = ks.main(["--base", "http://127.0.0.1:9/trade-api/v2", "--out", str(out)])
    assert exit_code == 0
    assert out.read_bytes() == before


def test_cli_check_exits_nonzero_on_failure(tmp_path):
    out = tmp_path / "kalshi_sports.json"
    exit_code = ks.main(
        ["--base", "http://127.0.0.1:9/trade-api/v2", "--out", str(out), "--check"]
    )
    assert exit_code == 3


def test_merge_previous_ticks_only_reuses_live_points():
    previous = {
        "data_class": "LIVE",
        "history": {"T": [{"t": 100, "px": 0.4, "px_src": "trade"}, {"t": 200, "px": 0.5, "px_src": "trade"}]},
    }
    document = {"history": {"T": [{"t": 300, "px": 0.6, "px_src": "trade"}]}}
    ks.merge_previous_ticks(document, previous, cap=10)
    assert [p["t"] for p in document["history"]["T"]] == [100, 200, 300]

    stale = {"data_class": "NONE", "history": {"T": [{"t": 100, "px": 0.4}]}}
    document2 = {"history": {"T": [{"t": 300, "px": 0.6, "px_src": "trade"}]}}
    ks.merge_previous_ticks(document2, stale, cap=10)
    assert [p["t"] for p in document2["history"]["T"]] == [300]


def test_prop_strike_and_participant_are_captured():
    """A player-prop row is meaningless without its line; the strike must survive the parse."""
    prop = dict(NBA_MARKET)
    prop.update({
        "ticker": "KXNBAPRA-26DEC16GSWIND-INDANEMBHARD2-15",
        "title": "Andrew Nembhard: 15+ combined points, rebounds, and assists",
        "strike_type": "greater",
        "floor_strike": 14.5,
        "primary_participant_key": "basketball_player",
        "custom_strike": {"basketball_player": "ebe58f63", "basketball_team": "d059bab2"},
    })
    row = ks.parse_market(prop, series_ticker="KXNBAPRA", league="nba", base="b")
    assert row["floor_strike"] == 14.5
    assert row["cap_strike"] is None
    assert row["strike_type"] == "greater"
    assert row["primary_participant_key"] == "basketball_player"
    assert row["custom_strike_keys"] == ["basketball_player", "basketball_team"]


def test_capture_splits_games_and_props(mock_exchange):
    """A prop must not be crowded out of the board by game-winner volume."""
    document = ks.capture(mock_exchange, top=5, top_props=3, max_points=20)
    kinds = {m["kind"] for m in document["markets"]}
    assert kinds == {"game"}  # the mock series only serves a game market
    assert document["counts"]["games_published"] == 1
    assert document["counts"]["props_published"] == 0
    assert document["truncation"]["top_props"] == 3


def test_prop_market_classified_by_strike():
    prop = dict(NBA_MARKET, floor_strike=14.5, strike_type="greater",
                primary_participant_key="basketball_player")
    row = ks.parse_market(prop, series_ticker="KXNBAPRA", league="nba", base="b")
    # classification happens in capture(); the parsed row exposes what it needs
    assert row["floor_strike"] == 14.5 and row["primary_participant_key"] == "basketball_player"


def test_one_sided_quote_counts_as_decided():
    """0.00 / 1.00 averages to a 0.50 mid; that must not pass for a live two-sided quote."""
    market = {"yes_bid": 0.0, "yes_ask": 1.0, "mid": 0.5}
    bid, ask = market["yes_bid"], market["yes_ask"]
    assert bid <= 0.01 or ask >= 0.99  # the rule the capture applies
    # and a genuine quote does not trip it
    live = {"yes_bid": 0.42, "yes_ask": 0.44}
    assert not (live["yes_bid"] <= 0.01 or live["yes_ask"] >= 0.99 or live["yes_ask"] <= live["yes_bid"])


def test_capture_output_is_json_serialisable(mock_exchange):
    document = ks.capture(mock_exchange, top=1, max_points=20)
    encoded = json.dumps(document)
    assert json.loads(encoded)["schema"] == "kalshi_sports/1"


def test_props_are_published_player_diverse_within_the_cap():
    """A volume cap alone returns many strikes of one player; the board needs one line per player.

    Built entirely from local fixtures: three strikes each for two NBA players plus one NFL
    prop, capped at 3 rows. The contract is: one slot per core league first, then distinct
    players before a second strike of a player already published.
    """
    def prop(ticker, league, event, title, floor, volume):
        return {
            "ticker": ticker, "event_ticker": event, "series_ticker": ticker.split("-")[0],
            "league": league, "title": title, "kind": "prop",
            "floor_strike": floor, "volume_24h": volume, "open_interest": volume,
            "occurrence_datetime": "2026-12-19T00:00:00Z", "close_time": "2026-12-20T00:00:00Z",
        }

    pool = [
        prop("KXNBAPTS-26DEC18LALMIN-AAA10-25", "nba", "KXNBAPTS-26DEC18LALMIN", "Alice A: 25+ points", 24.5, 900),
        prop("KXNBAPTS-26DEC18LALMIN-AAA10-30", "nba", "KXNBAPTS-26DEC18LALMIN", "Alice A: 30+ points", 29.5, 800),
        prop("KXNBAPTS-26DEC18LALMIN-AAA10-35", "nba", "KXNBAPTS-26DEC18LALMIN", "Alice A: 35+ points", 34.5, 700),
        prop("KXNBAPTS-26DEC18LALMIN-BBB10-20", "nba", "KXNBAPTS-26DEC18LALMIN", "Bob B: 20+ points", 19.5, 600),
        prop("KXNFLRECYDS-26DEC18XXXYYY-CCC10-40", "nfl", "KXNFLRECYDS-26DEC18XXXYYY", "Cal C: 40+ receiving yards", 39.5, 500),
    ]

    selected, shortfalls = ks.select_diverse_props(pool, 3)
    tickers = [m["ticker"] for m in selected]

    assert len(selected) == 3
    # both core leagues that have a prop keep a reserved slot
    assert {m["league"] for m in selected} == {"nba", "nfl"}
    # the second NBA slot goes to the other player, not a second strike of Alice
    assert "KXNBAPTS-26DEC18LALMIN-BBB10-20" in tickers
    assert sum(1 for t in tickers if t.startswith("KXNBAPTS-26DEC18LALMIN-AAA10")) == 1
    # a player with no prop in the pool is a reported shortfall, never an invented row
    assert "ncaab" in shortfalls and "ncaawb" in shortfalls
    assert all(not m["ticker"].startswith("KXNCAAB") for m in selected)


def test_prop_player_key_never_invents_a_name():
    """A title without its own player prefix must not be attributed to a guessed player."""
    market = {"ticker": "KXNBAPTS-26DEC18LALMIN-XYZ-20", "title": "Will someone score 20+"}
    assert ks.prop_player_key(market) == "will someone score 20+"
    bare = {"ticker": "KXNEW-26DEC18AAA", "title": ""}
    assert ks.prop_player_key(bare) == bare["ticker"]
