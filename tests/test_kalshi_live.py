"""Tests for pipeline/collectors/kalshi_live.py (mocked, no network)."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pipeline.collectors.base import Fetch
from pipeline.collectors.kalshi_live import (
    dollars_to_dollars, tick_row, detect_jump, build_live_payload, run as kalshi_run,
)


def _market(**over):
    m = {
        "ticker": "KXNCAAMBGAME-26DEC18LALBOS-LAL",
        "event_ticker": "KXNCAAMBGAME-26DEC18LALBOS",
        "title": "Lakers vs Celtics",
        "status": "open",
        "yes_bid_dollars": "0.4500", "yes_ask_dollars": "0.4700",
        "no_bid_dollars": "0.5300", "no_ask_dollars": "0.5500",
        "yes_ask_size_fp": "120", "no_ask_size_fp": "110",
        "last_price_dollars": "0.4600",
        "volume_fp": "1500", "open_interest_fp": "800",
        "close_time": "2026-12-18T00:00:00Z", "result": None,
    }
    m.update(over)
    return m


def test_dollars_to_dollars():
    assert dollars_to_dollars("0.5600") == 0.56
    assert dollars_to_dollars("0.0000") is None
    assert dollars_to_dollars(None) is None
    assert dollars_to_dollars("") is None


def test_tick_row_reads_dollars_fields():
    row = tick_row(_market(), "2026-12-17T00:00:00Z")
    assert row["yes_bid"] == 0.45
    assert row["last"] == 0.46
    assert row["topic"] == "KXNCAAMBGAME"


def test_detect_jump_threshold():
    prev = {"last": 0.46, "ts": "2026-12-17T00:00:00Z"}
    cur = {"last": 0.57, "ts": "2026-12-17T00:10:00Z"}
    j = detect_jump(prev, cur)
    assert j is not None and j["delta"] == 0.11
    cur2 = {"last": 0.50, "ts": "2026-12-17T00:10:00Z"}
    assert detect_jump(prev, cur2) is None


def test_detect_jump_gap_limit():
    prev = {"last": 0.46, "ts": "2026-12-17T00:00:00Z"}
    cur = {"last": 0.60, "ts": "2026-12-17T02:00:00Z"}  # 120 min gap
    assert detect_jump(prev, cur) is None


def test_build_live_payload_shape():
    cur = [tick_row(_market(), "2026-12-17T00:10:00Z")]
    prev_state = {"KXNCAAMBGAME-26DEC18LALBOS-LAL": tick_row(_market(last_price_dollars="0.35"), "2026-12-17T00:00:00Z")}
    payload = build_live_payload(cur, prev_state, "2026-12-17T00:10:00Z")
    assert payload["data_class"] == "LIVE"
    assert len(payload["markets"]) == 1
    m = payload["markets"][0]
    assert m["market_ticker"] == "KXNCAAMBGAME-26DEC18LALBOS-LAL"
    assert m["last"]["yes_price"] == 0.46
    assert len(m["prices"]) == 2  # prev + cur
    assert len(m["jumps"]) == 1  # 0.35 -> 0.46 is +0.11
    assert m["jumps"][0]["cause_status"] == "unverified"


def test_run_fail_closed(tmp_path, monkeypatch):
    import pipeline.collectors.kalshi_live as mod
    monkeypatch.setattr(mod, "LIVE_PATH", str(tmp_path / "live" / "markets.json"))
    monkeypatch.setattr(mod, "SUMMARY_PATH", str(tmp_path / "kalshi_live.json"))
    monkeypatch.setattr(mod, "TICKS_PATH", str(tmp_path / "kalshi_ticks.jsonl"))
    monkeypatch.setattr(mod, "STATE_PATH", str(tmp_path / "kalshi_state.json"))
    monkeypatch.setattr(mod, "FLAGS_PATH", str(tmp_path / "kalshi_flags.jsonl"))

    def fake_fetch(url):
        return Fetch(url=url, ok=False, error="network down", error_kind="network")

    summary = kalshi_run(fetch_fn=fake_fetch, sleep_fn=lambda s: None)
    assert summary["markets_seen"] == 0
    assert "network down" in summary["error"]
    assert not os.path.exists(tmp_path / "live" / "markets.json")


def test_run_writes_live_file(tmp_path, monkeypatch):
    import pipeline.collectors.kalshi_live as mod
    monkeypatch.setattr(mod, "LIVE_PATH", str(tmp_path / "live" / "markets.json"))
    monkeypatch.setattr(mod, "SUMMARY_PATH", str(tmp_path / "kalshi_live.json"))
    monkeypatch.setattr(mod, "TICKS_PATH", str(tmp_path / "kalshi_ticks.jsonl"))
    monkeypatch.setattr(mod, "STATE_PATH", str(tmp_path / "kalshi_state.json"))
    monkeypatch.setattr(mod, "FLAGS_PATH", str(tmp_path / "kalshi_flags.jsonl"))

    body = json.dumps({"markets": [_market()], "cursor": None}).encode()

    def fake_fetch(url):
        return Fetch(url=url, ok=True, status=200,
                     retrieved_at="2026-12-17T00:00:00Z", sha256="abc123", body=body)

    summary = kalshi_run(fetch_fn=fake_fetch, sleep_fn=lambda s: None)
    assert summary["markets_seen"] == 1
    assert summary["markets_quoted"] == 1
    live = json.load(open(tmp_path / "live" / "markets.json"))
    assert live["data_class"] == "LIVE"
    assert len(live["markets"]) == 1
