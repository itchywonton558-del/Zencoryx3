"""Adversarial offline tests for the public Kalshi collector (no network)."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pipeline.collectors.base import Fetch
from pipeline.collectors.kalshi_live import (
    SCHEMA_VERSION,
    build_live_payload,
    detect_jump,
    dollars_to_dollars,
    fetch_open_markets,
    reference_price,
    tick_row,
    run as kalshi_run,
)

TICKER = "KXNCAAMBGAME-26DEC18LALBOS-LAL"
TS0 = "2026-12-17T00:00:00Z"
TS1 = "2026-12-17T00:10:00Z"


def _market(**over):
    market = {
        "ticker": TICKER,
        "event_ticker": "KXNCAAMBGAME-26DEC18LALBOS",
        "title": "Lakers vs Celtics",
        "status": "open",
        "yes_bid_dollars": "0.4500",
        "yes_ask_dollars": "0.4700",
        "no_bid_dollars": "0.5300",
        "no_ask_dollars": "0.5500",
        "yes_bid_size_fp": "90",
        "yes_ask_size_fp": "120",
        "no_bid_size_fp": "110",
        "no_ask_size_fp": "130",
        "last_price_dollars": "0.4600",
        "volume_fp": "1500",
        "open_interest_fp": "800",
        "close_time": "2026-12-18T00:00:00Z",
        "result": None,
    }
    market.update(over)
    return market


def _response(url: str, markets: list[dict], cursor=None) -> Fetch:
    body = json.dumps({"markets": markets, "cursor": cursor}).encode()
    return Fetch(url=url, ok=True, status=200, retrieved_at=TS0,
                 sha256="abc123", body=body)


@pytest.fixture
def isolated_paths(tmp_path, monkeypatch):
    import pipeline.collectors.kalshi_live as module

    paths = {
        "LIVE_PATH": tmp_path / "live" / "markets.json",
        "SUMMARY_PATH": tmp_path / "kalshi_live.json",
        "TICKS_PATH": tmp_path / "kalshi_ticks.jsonl",
        "STATE_PATH": tmp_path / "kalshi_state.json",
        "FLAGS_PATH": tmp_path / "kalshi_flags.jsonl",
    }
    for name, path in paths.items():
        monkeypatch.setattr(module, name, str(path))
    return tmp_path


def test_dollars_to_dollars_rejects_missing_zero_and_invalid():
    assert dollars_to_dollars("0.5600") == 0.56
    assert dollars_to_dollars("0.0000") is None
    assert dollars_to_dollars(None) is None
    assert dollars_to_dollars("") is None
    assert dollars_to_dollars("nan") is None
    assert dollars_to_dollars("1.01") is None
    assert dollars_to_dollars(True) is None


def test_tick_row_reads_official_dollars_and_independent_sizes():
    row = tick_row(_market(), TS0)
    assert row["schema_version"] == SCHEMA_VERSION
    assert row["yes_bid"] == 0.45
    assert row["last"] == 0.46
    assert row["yes_bid_size"] == 90
    assert row["yes_ask_size"] == 120
    assert row["no_bid_size"] == 110
    assert row["no_ask_size"] == 130
    assert row["topic"] == "KXNCAAMBGAME"
    assert row["price_basis"] == "last_trade"
    assert row["unverified_fields"] == []
    assert row["market_url"].startswith("https://demo-api.kalshi.co/trade-api/v2/markets/")


def test_zero_depth_is_observed_zero_not_missing():
    row = tick_row(_market(yes_bid_size_fp=0, yes_ask_size_fp="0"), TS0)
    assert row["yes_bid_size"] == 0
    assert row["yes_ask_size"] == 0
    assert row["field_status"]["yes_bid_size"] == "observed"
    assert row["field_status"]["yes_ask_size"] == "observed"
    assert "yes_bid_size" not in row["unverified_fields"]
    payload = build_live_payload([row], {}, TS0)
    market = payload["markets"][0]
    assert market["book"]["best_bid_size"] == 0
    assert market["book"]["best_ask_size"] == 0
    assert market["book"]["levels"][0]["bid_contracts"] == 0
    assert market["last"]["contracts_available"] == 0


def test_api_zero_price_is_no_quote_not_unverified():
    row = tick_row(_market(yes_bid_dollars="0.0000"), TS0)
    assert row["yes_bid"] is None
    assert row["field_status"]["yes_bid"] == "no_quote"
    assert "yes_bid" in row["no_quote_fields"]
    assert "yes_bid" in row["missing_fields"]
    assert "yes_bid" not in row["unverified_fields"]


def test_invalid_numbers_are_null_and_flagged():
    row = tick_row(_market(yes_bid_dollars="nan", yes_ask_size_fp="-1",
                           volume_fp="inf"), TS0)
    assert row["yes_bid"] is None
    assert row["yes_ask_size"] is None
    assert row["volume"] is None
    for field in ("yes_bid", "yes_ask_size", "volume"):
        assert row["field_status"][field] == "invalid"
        assert field in row["unverified_fields"]
    json.dumps(row, allow_nan=False)


def test_detect_jump_threshold_and_gap_limit():
    prev = {"last": 0.46, "ts": TS0}
    cur = {"last": 0.57, "ts": TS1}
    jump = detect_jump(prev, cur)
    assert jump is not None and jump["delta"] == 0.11
    assert detect_jump(prev, {"last": 0.50, "ts": TS1}) is None
    assert detect_jump(prev, {"last": 0.60, "ts": "2026-12-17T02:00:00Z"}) is None
    assert detect_jump(prev, {"last": 0.60, "ts": None}) is None


def test_build_live_payload_shape_and_real_sizes():
    current = tick_row(_market(), TS1)
    previous = tick_row(_market(last_price_dollars="0.35"), TS0)
    payload = build_live_payload([current], {TICKER: previous}, TS1)
    assert payload["data_class"] == "LIVE"
    assert payload["schema_version"] == SCHEMA_VERSION
    assert len(payload["markets"]) == 1
    market = payload["markets"][0]
    assert market["market_ticker"] == TICKER
    assert market["last"]["yes_price"] == 0.46
    assert market["last"]["last_trade"] == 0.46
    assert market["last"]["price_basis"] == "last_trade"
    assert len(market["prices"]) == 2
    assert len(market["jumps"]) == 1
    assert market["jumps"][0]["cause_status"] == "unverified"
    assert market["book"]["best_bid_size"] == 90
    assert market["book"]["best_ask_size"] == 120


def test_missing_depth_stays_null_and_never_becomes_100():
    row = tick_row(_market(yes_bid_size_fp=None, yes_ask_size_fp=None), TS0)
    payload = build_live_payload([row], {}, TS0)
    market = payload["markets"][0]
    book = market["book"]
    assert market["last"]["contracts_available"] is None
    assert book["levels"] == []
    assert book["best_bid"] is None and book["best_ask"] is None
    assert book["best_bid_size"] is None and book["best_ask_size"] is None
    assert book["quotes"] == {
        "yes_bid": 0.45, "yes_ask": 0.47,
        "yes_bid_size": None, "yes_ask_size": None,
    }
    assert book["spread"] == 0.02
    assert book["complete"] is False
    assert "yes_bid_size" in market["unverified_fields"]
    assert "yes_ask_size" in market["unverified_fields"]
    assert "100" not in json.dumps(book)


def test_missing_bid_is_not_fabricated_from_last_or_ask():
    row = tick_row(_market(yes_bid_dollars=None), TS0)
    market = build_live_payload([row], {}, TS0)["markets"][0]
    assert market["last"]["yes_bid"] is None
    assert market["last"]["yes_ask"] == 0.47
    assert market["last"]["yes_price"] == 0.46
    assert market["book"]["best_bid"] is None
    assert market["book"]["best_ask"] == 0.47
    assert market["book"]["levels"] == [{
        "bid_price": None, "bid_contracts": None,
        "ask_price": 0.47, "ask_contracts": 120,
    }]
    assert market["book"]["spread"] is None


def test_one_sided_quote_without_last_is_not_charted():
    row = tick_row(_market(yes_ask_dollars=None, last_price_dollars=None), TS0)
    assert reference_price(row) is None
    assert row["price_basis"] is None
    assert build_live_payload([row], {}, TS0)["markets"] == []


def test_two_sided_midpoint_is_explicitly_derived_not_a_trade():
    row = tick_row(_market(last_price_dollars=None), TS0)
    payload = build_live_payload([row], {}, TS0)
    market = payload["markets"][0]
    point = market["last"]
    assert point["yes_price"] == 0.46
    assert point["last_trade"] is None
    assert point["price_basis"] == "derived_mid"
    assert point["is_derived"] is True
    assert point["derivation"] == "(yes_bid + yes_ask) / 2"
    assert market["last_trade"] is None
    assert payload["quality"]["derived_midpoints"] == 1


def test_legacy_state_is_not_reused_for_history_or_jumps():
    previous = tick_row(_market(last_price_dollars="0.35"), TS0)
    previous["schema_version"] = 1
    current = tick_row(_market(last_price_dollars="0.60"), TS1)
    payload = build_live_payload([current], {TICKER: previous}, TS1)
    market = payload["markets"][0]
    assert len(market["prices"]) == 1
    assert market["jumps"] == []
    assert payload["quality"]["legacy_history_rows_rejected"] == 1


def test_price_basis_change_is_not_reported_as_a_jump():
    previous = tick_row(_market(last_price_dollars="0.35"), TS0)
    current = tick_row(_market(last_price_dollars=None,
                               yes_bid_dollars="0.45", yes_ask_dollars="0.55"), TS1)
    payload = build_live_payload([current], {TICKER: previous}, TS1)
    market = payload["markets"][0]
    assert market["jumps"] == []
    assert [point["price_basis"] for point in market["prices"]] == [
        "last_trade", "derived_mid"]
    assert payload["quality"]["price_basis_changes_not_jumped"] == 1


def test_derived_mid_jump_is_labelled_derived():
    previous = tick_row(_market(last_price_dollars=None,
                                yes_bid_dollars="0.40", yes_ask_dollars="0.42"), TS0)
    current = tick_row(_market(last_price_dollars=None,
                               yes_bid_dollars="0.51", yes_ask_dollars="0.53"), TS1)
    payload = build_live_payload([current], {TICKER: previous}, TS1)
    jump = payload["markets"][0]["jumps"][0]
    assert jump["delta"] == 0.11
    assert jump["price_basis"] == "derived_mid"
    assert jump["is_derived"] is True


def test_pagination_limit_is_an_incomplete_failure():
    def fake_fetch(url):
        return _response(url, [_market()], cursor="next")

    markets, provenance = fetch_open_markets(
        fetch_fn=fake_fetch, max_pages=2, sleep_fn=lambda _: None)
    assert len(markets) == 2
    assert provenance["ok"] is False
    assert provenance["complete"] is False
    assert provenance["error_kind"] == "incomplete_pagination"
    assert provenance["pages_fetched"] == 2
    assert len(provenance["requests"]) == 2


def test_run_fail_closed_on_fetch(isolated_paths):
    def fake_fetch(url):
        return Fetch(url=url, ok=False, error="network down", error_kind="network")

    summary = kalshi_run(fetch_fn=fake_fetch, sleep_fn=lambda _: None)
    assert summary["markets_seen"] == 0
    assert "network down" in summary["error"]
    assert not os.path.exists(isolated_paths / "live" / "markets.json")


def test_run_writes_live_file_with_source_provenance(isolated_paths):
    def fake_fetch(url):
        return _response(url, [_market()])

    summary = kalshi_run(fetch_fn=fake_fetch, sleep_fn=lambda _: None,
                         now=datetime(2026, 12, 17, tzinfo=timezone.utc))
    assert summary["markets_seen"] == 1
    assert summary["markets_quoted"] == 1
    assert summary["markets_priced"] == 1
    assert summary["error"] == ""
    live = json.loads((isolated_paths / "live" / "markets.json").read_text())
    assert live["data_class"] == "LIVE"
    assert len(live["markets"]) == 1
    market = live["markets"][0]
    assert live["source"].startswith("https://demo-api.kalshi.co/")
    assert market["source"] == live["source"]
    assert market["market_url"].startswith("https://demo-api.kalshi.co/")
    assert market["last"]["source"] == live["source"]
    assert summary["fetch"]["complete"] is True
    assert summary["fetch"]["requests"][0]["sha256"] == "abc123"
    assert summary["fetch"]["requests"][0]["retrieved_at"] == TS0


def test_incomplete_pagination_preserves_previous_live_file(isolated_paths):
    live_path = isolated_paths / "live" / "markets.json"
    live_path.parent.mkdir(parents=True)
    live_path.write_text("previous-good-payload")

    def fake_fetch(url):
        return _response(url, [_market()], cursor="next")

    summary = kalshi_run(fetch_fn=fake_fetch, sleep_fn=lambda _: None)
    assert summary["error"].startswith("pagination limit")
    assert live_path.read_text() == "previous-good-payload"
    assert not (isolated_paths / "kalshi_state.json").exists()


def test_malformed_history_preserves_previous_outputs(isolated_paths):
    live_path = isolated_paths / "live" / "markets.json"
    live_path.parent.mkdir(parents=True)
    live_path.write_text("previous-good-payload")
    (isolated_paths / "kalshi_ticks.jsonl").write_text("{not-json}\n")
    (isolated_paths / "kalshi_state.json").write_text("{}")

    def fake_fetch(url):
        return _response(url, [_market()])

    summary = kalshi_run(fetch_fn=fake_fetch, sleep_fn=lambda _: None)
    assert "local history/state invalid" in summary["error"]
    assert "invalid JSON" in summary["error"]
    assert live_path.read_text() == "previous-good-payload"
    assert (isolated_paths / "kalshi_state.json").read_text() == "{}"


def test_empty_capture_preserves_previous_live_file(isolated_paths):
    live_path = isolated_paths / "live" / "markets.json"
    live_path.parent.mkdir(parents=True)
    live_path.write_text("previous-good-payload")

    def fake_fetch(url):
        return _response(url, [])

    summary = kalshi_run(fetch_fn=fake_fetch, sleep_fn=lambda _: None)
    assert "empty market capture" in summary["error"]
    assert live_path.read_text() == "previous-good-payload"


def test_duplicate_tickers_fail_closed(isolated_paths):
    live_path = isolated_paths / "live" / "markets.json"
    live_path.parent.mkdir(parents=True)
    live_path.write_text("previous-good-payload")

    def fake_fetch(url):
        return _response(url, [_market(), _market()])

    summary = kalshi_run(fetch_fn=fake_fetch, sleep_fn=lambda _: None)
    assert "duplicate tickers" in summary["error"]
    assert live_path.read_text() == "previous-good-payload"


def test_depth_only_change_is_recorded_as_a_new_tick(isolated_paths):
    current = _market()

    def fake_fetch(url):
        return _response(url, [current])

    first = kalshi_run(fetch_fn=fake_fetch, sleep_fn=lambda _: None,
                       now=datetime(2026, 12, 17, 0, 0, tzinfo=timezone.utc))
    current = _market(yes_ask_size_fp="121")
    second = kalshi_run(fetch_fn=fake_fetch, sleep_fn=lambda _: None,
                        now=datetime(2026, 12, 17, 0, 1, tzinfo=timezone.utc))
    assert first["new_ticks"] == 1
    assert second["new_ticks"] == 1
    lines = (isolated_paths / "kalshi_ticks.jsonl").read_text().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[-1])["yes_ask_size"] == 121
