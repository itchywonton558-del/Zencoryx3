"""Tests for pipeline/kalshi/paper_live.py (mocked, no network)."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pipeline.kalshi.paper_live import detect_jump, fade_entry


def test_detect_jump():
    prev = {"last": 0.46, "ts": "2026-12-17T00:00:00Z"}
    cur = {"last": 0.58, "ts": "2026-12-17T00:10:00Z"}
    j = detect_jump(prev, cur)
    assert j is not None and j["delta"] == 0.12


def test_fade_entry_up_buys_no():
    cur = {"no_ask": 0.45, "no_ask_size": 50, "yes_ask": 0.55, "yes_ask_size": 50}
    e = fade_entry(cur, +0.12)
    assert e["side"] == "NO" and e["price"] == 0.45


def test_fade_entry_down_buys_yes():
    cur = {"no_ask": 0.45, "no_ask_size": 50, "yes_ask": 0.55, "yes_ask_size": 50}
    e = fade_entry(cur, -0.12)
    assert e["side"] == "YES" and e["price"] == 0.55


def test_fade_entry_no_liquidity():
    cur = {"no_ask": None, "no_ask_size": None, "yes_ask": 0.55, "yes_ask_size": 50}
    assert fade_entry(cur, +0.12) is None


def test_paper_live_run_empty(tmp_path, monkeypatch):
    import pipeline.kalshi.paper_live as mod
    monkeypatch.setattr(mod, "STATE_PATH", str(tmp_path / "kalshi_state.json"))
    monkeypatch.setattr(mod, "LIVE_PATH", str(tmp_path / "live.json"))
    monkeypatch.setattr(mod, "TICKS_PATH", str(tmp_path / "ticks.jsonl"))
    monkeypatch.setattr(mod, "PAPER_LIVE_PATH", str(tmp_path / "paper_live.json"))
    monkeypatch.setattr(mod, "PAPER_LIVE_STATE", str(tmp_path / "paper_live_state.json"))
    monkeypatch.setattr(mod, "LEDGER_PATH", str(tmp_path / "ledger.jsonl"))
    out = mod.run()
    assert out["new_entries"] == 0
    assert out["entries_total"] == 0
    assert out["data_class"] == "LIVE"
    # Ledger seal entry written and verifies
    assert out["ledger"]["ok"] is True
