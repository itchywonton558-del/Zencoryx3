"""FA-1/FA-3 — live console builder + page (session fa067b5e).

Offline only: fixtures are hand-built dicts; the committed-JSON test mirrors
the capture schema test convention (skip on a placeholder capture). Nothing
here asserts a cause for any price move, and blank preservation is asserted
explicitly — a missing source value must stay null.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.build_live_console import (
    build_console,
    build_demo,
    build_jumps,
    crosscheck_jump,
)

ROOT = Path(__file__).resolve().parents[1]
CONSOLE_JSON = ROOT / "docs" / "data" / "live_console.json"
PAGE = ROOT / "docs" / "live-console.html"
JS = ROOT / "docs" / "assets" / "js" / "live_console.js"
CAPTURE = ROOT / "docs" / "data" / "kalshi_sports.json"


def _capture() -> dict:
    return {
        "generated_at": "2026-12-18T01:29:57Z",
        "data_class": "LIVE",
        "environment": "demo",
        "base_url": "https://external-api.demo.kalshi.co/trade-api/v2",
        "counts": {"markets_published": 2, "history_points": 3},
        "leagues": [
            {
                "key": "nfl",
                "series": [
                    {
                        "ticker": "KXNFLGAME",
                        "settlement_sources": [{"name": "NFL", "url": "https://www.nfl.com"}],
                    }
                ],
            }
        ],
        "markets": [
            {
                "ticker": "KXNFLGAME-26DEC20JACHOU-JAC",
                "event_ticker": "KXNFLGAME-26DEC20JACHOU",
                "series_ticker": "KXNFLGAME",
                "league": "nfl",
                "title": "Jacksonville wins",
                "status": "active",
                "result": None,
                "yes_bid": 0.39,
                "api_market_url": "https://example.invalid/markets/JAC",
            }
        ],
        "history": {
            "KXNFLGAME-26DEC20JACHOU-JAC": [
                {"t": 1000, "px": 0.58, "bid": 0.57, "ask": 0.59, "px_src": "mid"},
                {"t": 2000, "px": 0.39, "bid": 0.38, "ask": 0.40, "px_src": "mid"},
            ]
        },
        "liquidity": {
            "KXNFLGAME-26DEC20JACHOU-JAC": {
                "yes": [[0.39, 589.36]],
                "no": [[0.60, 566.69]],
                "best_bid": 0.39,
                "best_ask": 0.40,
                "spread": 0.01,
                "depth_yes": 589.36,
                "depth_no": 566.69,
                "source": "orderbook",
            }
        },
        "jumps": [
            {
                "t": 2000,
                "from": 0.58,
                "to": 0.39,
                "delta": -0.19,
                "direction": "down",
                "px_src": "mid",
                "ticker": "KXNFLGAME-26DEC20JACHOU-JAC",
                "league": "nfl",
                "api_market_url": "https://example.invalid/markets/JAC",
            }
        ],
        "resolutions": [
            {
                "ticker": "KXNFLRECYDS-X-1",
                "event_ticker": "KXNFLRECYDS-X",
                "series_ticker": "KXNFLRECYDS",
                "league": "nfl",
                "title": "Someone: 25+ yards",
                "result": "no",
                "status": "finalized",
                "settlement_ts": "2026-12-18T01:03:19Z",
                "api_market_url": "https://example.invalid/markets/X1",
            }
        ],
    }


def test_jump_enriched_but_cause_never_asserted() -> None:
    jumps = build_jumps(_capture())
    assert len(jumps) == 1
    j = jumps[0]
    assert j["delta"] == -0.19 and j["direction"] == "down"
    assert j["title"] == "Jacksonville wins"
    assert j["settlement_sources"] == [{"name": "NFL", "url": "https://www.nfl.com"}]
    assert j["news_search_url"] and "google.com/search" in j["news_search_url"]
    assert "not a verified cause" in j["news_search_note"]
    assert j["cause"] is None
    assert j["below_threshold_in_source"] is False
    assert j["history_crosscheck"] == "match"


def test_crosscheck_to_only_and_mismatch_and_unavailable() -> None:
    history = {"T": [{"t": 1, "px": 0.50}, {"t": 2, "px": 0.30}]}
    # landing price present, departure price absent from earlier points
    assert crosscheck_jump({"ticker": "T", "t": 2, "from": 0.55, "to": 0.30}, history) == "to_only"
    # landing price absent at jump time
    assert crosscheck_jump({"ticker": "T", "t": 2, "from": 0.50, "to": 0.31}, history) == "mismatch"
    # no point at jump time / no history
    assert crosscheck_jump({"ticker": "T", "t": 99, "from": 0.50, "to": 0.30}, history) == "unavailable"
    assert crosscheck_jump({"ticker": "ZZZ", "t": 2, "from": 0.5, "to": 0.3}, history) == "unavailable"


def test_below_threshold_jump_is_flagged_not_dropped() -> None:
    cap = _capture()
    cap["jumps"] = [
        {"t": 2000, "from": 0.40, "to": 0.44, "delta": 0.04, "direction": "up",
         "ticker": "KXNFLGAME-26DEC20JACHOU-JAC", "league": "nfl"}
    ]
    (j,) = build_jumps(cap)
    assert j["below_threshold_in_source"] is True


def test_missing_title_keeps_search_blank() -> None:
    cap = _capture()
    cap["markets"] = []
    cap["resolutions"] = []
    (j,) = build_jumps(cap)
    assert j["title"] is None
    assert j["news_search_url"] is None
    assert j["news_search_note"] is None


def test_demo_pnl_sums_only_nonnull_rows() -> None:
    rows = [
        {"strategy_id": "s1", "status": "settled", "topic": "KXA", "pnl_usd": 0.54},
        {"strategy_id": "s1", "status": "settled", "topic": "KXA", "pnl_usd": -0.44},
        {"strategy_id": "s1", "status": "resting", "topic": "KXB", "pnl_usd": None},
        {"strategy_id": "s2", "status": "rejected", "topic": "KXA"},
    ]
    demo = build_demo({"data_class": "OBSERVED", "net_pnl_usd_settled": 0.10}, rows)
    by_id = {s["strategy_id"]: s for s in demo["strategies"]}
    assert by_id["s1"]["trade_rows"] == 3
    assert by_id["s1"]["settled_rows_with_pnl"] == 2
    assert by_id["s1"]["pnl_usd_sum_nonnull"] == pytest.approx(0.10)
    assert by_id["s2"]["settled_rows_with_pnl"] == 0
    assert demo["trade_rows_total"] == 4


def test_build_console_groups_and_blanks() -> None:
    console = build_console(
        _capture(), None, [],
        {"generated_at": "t", "publishable_as_bet": False,
         "counts": {"rows": 8, "candidates_9of10": 0}, "prereg": {"strategy_id": "S1"}},
        generated_at="2026-12-18T03:00:00Z", source_meta=[],
    )
    assert console["schema"] == "live_console/1"
    assert console["counts"]["jump_history_crosscheck"] == {"match": 1}
    topic = console["topics"][0]
    assert topic["league"] == "nfl"
    market = topic["events"][0]["markets"][0]
    assert market["result"] is None  # unresolved in source -> stays blank
    assert market["yes_ask"] is None  # absent in fixture -> stays blank
    assert market["history_points"] == 2
    res = console["resolutions"][0]["events"][0]["markets"][0]
    assert res["result"] == "no"  # passthrough, not inverted/inferred
    assert console["props_gate"]["publishable_as_bet"] is False


def test_committed_console_matches_capture_schema() -> None:
    capture = json.loads(CAPTURE.read_text(encoding="utf-8"))
    if not capture.get("markets"):
        pytest.skip("capture holds no markets (placeholder/fixture state)")
    console = json.loads(CONSOLE_JSON.read_text(encoding="utf-8"))
    assert console["schema"] == "live_console/1"
    assert console["capture_data_class"] == capture.get("data_class")
    assert console["capture_generated_at"] == capture.get("generated_at")
    # every capture jump is carried over with cause unverified
    for src_jump in capture.get("jumps") or []:
        match = [j for j in console["jumps"] if j["ticker"] == src_jump["ticker"]
                 and j["ts_epoch"] == src_jump["t"]]
        assert match, f"jump missing from console: {src_jump['ticker']}"
        assert match[0]["cause"] is None
    # no invented history: per-market point counts equal the capture's
    points_by_ticker = {
        m["ticker"]: len(m["history"])
        for topic in console["topics"] for ev in topic["events"] for m in ev["markets"]
    }
    for ticker, pts in (capture.get("history") or {}).items():
        if ticker in points_by_ticker:
            assert points_by_ticker[ticker] == len(pts)


def test_page_and_js_exist_and_reference_console_data() -> None:
    html = PAGE.read_text(encoding="utf-8")
    js = JS.read_text(encoding="utf-8")
    assert "live_console" in js
    assert "assets/css/site.css" in html
    assert "assets/js/live_console.js" in html
    assert "cause" in html.lower()  # the unverified-cause labelling is on the page
    for anchor in ("lc-chart", "lc-book", "lc-jumps", "lc-resolutions", "lc-demo"):
        assert f'id="{anchor}"' in html
        assert anchor in js
