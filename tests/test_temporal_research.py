from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_module(path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


kalshi = load_module("scripts/kalshi_sports.py", "kalshi_sports_temporal_test")
research = load_module("scripts/temporal_research.py", "temporal_research_test")


def resolved_doc(result="yes"):
    close = 1_800_000_000
    return {
        "data_class": "LIVE",
        "environment": "demo",
        "generated_at": "2026-12-18T22:00:00Z",
        "history": {
            "T": [
                {"t": close - 7200, "bid": 0.39, "ask": 0.41, "px": 0.40, "px_src": "mid"},
                {"t": close - 3600, "bid": 0.49, "ask": 0.51, "px": 0.50, "px_src": "mid"},
                # A tempting post-close point must never leak into the signal.
                {"t": close + 60, "bid": 0.99, "ask": 1.00, "px": 0.995, "px_src": "mid"},
            ]
        },
        "resolutions": [{
            "ticker": "T", "event_ticker": "E", "league": "nba", "title": "Test",
            "result": result, "status": "finalized",
            "close_time": "2027-01-15T08:00:00Z",
            "settlement_ts": "2027-01-15T08:01:00Z",
            "api_market_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/T",
        }],
    }


def test_preregistration_matches_frozen_sha256():
    prereg = ROOT / "PRE_REGISTRATIONS/S4-kalshi-preclose-momentum.md"
    expected = (ROOT / "PRE_REGISTRATIONS/S4-kalshi-preclose-momentum.sha256").read_text().strip()
    assert hashlib.sha256(prereg.read_bytes()).hexdigest() == expected


def test_resolved_history_is_retained_only_for_current_resolution_feed():
    prev = {
        "data_class": "LIVE",
        "history": {
            "T": [{"t": 100, "bid": 0.4, "ask": 0.5}],
            "STALE": [{"t": 110, "bid": 0.2, "ask": 0.3}],
        },
    }
    doc = {"history": {}, "resolutions": [{"ticker": "T"}]}
    kalshi.merge_previous_ticks(doc, prev, cap=10)
    assert doc["history"] == {"T": [{"t": 100, "bid": 0.4, "ask": 0.5}]}


def test_temporal_signal_uses_preclose_points_and_executable_ask():
    report = research.evaluate(resolved_doc("yes"), "a" * 64)
    assert report["counts"]["candidate_trades"] == 1
    trade = report["trades"][0]
    assert trade["side"] == "YES"
    assert trade["entry_price"] == 0.51
    assert trade["won"] is True
    assert trade["gross_pnl_per_contract"] == 0.49
    assert trade["source_url"].endswith("/markets/T")
    assert report["status"] == "BLOCKED"
    assert report["publishable_as_bet"] is False
    assert report["orders_authorized"] is False


def test_no_signal_below_frozen_threshold_and_no_imputed_trades():
    doc = resolved_doc("no")
    doc["history"]["T"][1].update({"bid": 0.42, "ask": 0.44})
    report = research.evaluate(doc, "b" * 64)
    assert report["counts"]["candidate_trades"] == 0
    assert report["heldout_metrics"]["gross_roi"] is None
    assert report["gates"][-1]["pass"] is False


def test_stale_or_incomplete_quotes_are_ineligible():
    doc = resolved_doc()
    close = 1_800_000_000
    doc["history"]["T"] = [
        {"t": close - 7200, "bid": 0.39, "ask": 0.41},
        {"t": close - 3600 - 301, "bid": 0.49, "ask": 0.51},
    ]
    assert research.evaluate(doc, "c" * 64)["counts"]["candidate_trades"] == 0
    doc["history"]["T"][1]["ask"] = None
    assert research.evaluate(doc, "d" * 64)["counts"]["candidate_trades"] == 0


def test_non_live_and_nonfinal_rows_are_never_evaluated():
    doc = resolved_doc()
    doc["data_class"] = "SIMULATED"
    assert research.evaluate(doc, "e" * 64)["counts"]["candidate_trades"] == 0
    doc = resolved_doc()
    doc["resolutions"][0]["status"] = "active"
    assert research.evaluate(doc, "f" * 64)["counts"]["candidate_trades"] == 0
