"""K-TRACK-1 — the Kalshi tracker must chart the real capture, not the simulator.

Static assertions (file contents + capture schema): they run offline in CI and
never invent a value. The behavioural half lives in tools/assert_kalshi_tracker.mjs,
which renders the page headlessly against the same capture.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
LIVE_JS = DOCS / "assets" / "js" / "live.js"
KALSHI_HTML = DOCS / "kalshi.html"
INDEX_HTML = DOCS / "index.html"
CAPTURE = DOCS / "data" / "kalshi_sports.json"


def _capture() -> dict:
    return json.loads(CAPTURE.read_text(encoding="utf-8"))


def _require_markets(cap: dict) -> None:
    """Skip only when the document is a placeholder/fixture without markets.

    The behavioural refusal of a SYNTHETIC fixture is asserted in
    tools/assert_kalshi_tracker.mjs; here we never upgrade a fixture to REAL.
    """
    if not cap.get("markets"):
        pytest.skip("capture holds no markets (placeholder/fixture state)")


def test_live_js_feed_tier_priority_real_then_live_then_simulated() -> None:
    src = LIVE_JS.read_text(encoding="utf-8")
    # Tier order: capture first, workflow snapshot second, simulator last.
    i_capture = src.index('const REAL_URL = "data/kalshi_sports.json"')
    i_workflow = src.index('const LIVE_URL = "data/live/markets.json"')
    i_sim = src.index('Z.data("markets.json")')
    assert i_capture < i_workflow < i_sim
    # The capture tier accepts only data_class LIVE: a SYNTHETIC fixture is refused.
    assert 'cap.data_class === "LIVE"' in src
    # Every mode label the badge can show exists.
    for label in ('"REAL"', '"LIVE"', '"SIMULATED"'):
        assert label in src
    # The ladder mirrors resting NO bids at 1 - p (binary identity) — documented in source.
    assert "1 - row[0]" in src
    assert "1 − p" in src
    # REAL/LIVE never synthesise points; only the SIM tier runs the random walk.
    assert "gauss(rng)" in src


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_live_js_parses_as_a_classic_script() -> None:
    proc = subprocess.run(
        ["node", "--check", str(LIVE_JS)], capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stderr


def test_kalshi_page_declares_chart_note_and_named_sources() -> None:
    html = KALSHI_HTML.read_text(encoding="utf-8")
    assert 'id="feed-badge"' in html
    assert 'id="chart-note"' in html
    # The honesty section must name the real source and its acceptance gate.
    assert "data/kalshi_sports.json" in html
    assert "data_class" in html
    assert "scripts/kalshi_sports.py" in html
    # The three tiers are documented for a human reader.
    for word in ("REAL", "LIVE", "SIMULATED"):
        assert word in html


def test_index_tracker_card_is_not_labelled_simulated() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    m = re.search(r"<h3>Live tracker.*?</h3>", html, re.S)
    assert m, "index page must keep the tracker card"
    assert "badge simulated" not in m.group(0)
    assert "Kalshi demo capture" in m.group(0)


def test_capture_is_live_class_real_exchange_data() -> None:
    cap = _capture()
    _require_markets(cap)
    assert cap["data_class"] == "LIVE", "the tracker only accepts a LIVE capture"
    tickers = [m["ticker"] for m in cap["markets"]]
    assert not any(t.startswith("SIM-") for t in tickers), "synthetic tickers must never reach the capture"
    for m in cap["markets"]:
        assert m["api_market_url"].startswith("https://"), m["ticker"]


def test_capture_history_is_real_timestamped_price_points() -> None:
    cap = _capture()
    _require_markets(cap)
    history = cap.get("history") or {}
    assert history, "capture must publish per-ticker price history"
    points = [p for series in history.values() for p in series]
    assert points, "history must contain points"
    for p in points[:100]:
        # Unix seconds (real capture), never the synthetic "T+Ns" labels.
        assert p["t"] > 1_700_000_000, p
        assert 0.0 <= p["px"] <= 1.0, p
    assert {p.get("px_src") for p in points} & {"mid", "trade", "snapshot_ask"}


def test_capture_liquidity_is_a_real_order_book() -> None:
    cap = _capture()
    _require_markets(cap)
    liquidity = cap.get("liquidity") or {}
    assert liquidity, "capture must publish order books"
    checked = 0
    for book in liquidity.values():
        if book.get("yes") and book.get("best_bid") is not None:
            assert book.get("source") == "orderbook"
            assert abs(max(row[0] for row in book["yes"]) - book["best_bid"]) < 1e-6
            checked += 1
        if book.get("no") and book.get("best_ask") is not None:
            # The exact identity the page's ladder uses: YES ask = 1 - best NO bid.
            assert abs((1 - max(row[0] for row in book["no"])) - book["best_ask"]) < 1e-6
    assert checked > 0, "at least one book must carry both sides"


def test_capture_jumps_are_real_moves_with_exchange_links() -> None:
    cap = _capture()
    _require_markets(cap)
    jumps = cap.get("jumps") or []
    assert jumps, "capture must publish detected jumps"
    for j in jumps:
        assert abs(j["delta"]) >= 0.10, j
        assert j["direction"] in ("up", "down"), j
        assert j["api_market_url"].startswith("https://"), j
        assert j["ticker"], j


def test_capture_resolutions_state_yes_or_no_with_settlement_time() -> None:
    cap = _capture()
    _require_markets(cap)
    resolutions = cap.get("resolutions") or []
    assert resolutions, "capture must publish resolutions"
    for r in resolutions:
        assert r["result"] in ("yes", "no"), r
        assert r["settlement_ts"], r
        assert r["api_market_url"].startswith("https://"), r


def test_capture_provenance_is_official_demo_api_with_hashes() -> None:
    cap = _capture()
    provenance = cap.get("provenance") or []
    assert provenance, "capture must record one provenance row per request"
    for p in provenance:
        assert p["url"].startswith("https://external-api.demo.kalshi.co/"), p
        assert p["status"] in (200, 404), p  # 404s are recorded, not hidden
        assert len(p["sha256"]) == 64, p
        assert p["retrieved_at"], p
