#!/usr/bin/env python3
"""Write a SYNTHETIC capture document so the live-sports page can be render-tested.

The real page is fed by ``docs/data/kalshi_sports.json``, which only
``scripts/kalshi_sports.py`` writes — and only from an HTTP response.  That leaves a gap in
testing: with the committed placeholder (``data_class: NONE``) the page has no rows, so a bug in
a populated table would never show up in CI.

This script closes that gap by writing a document whose ``data_class`` is ``SYNTHETIC`` and whose
``note`` says so.  The page renders it and labels it "SYNTHETIC fixture · not exchange data", so
a fixture can never be mistaken for a capture.  The values are invented on purpose; they are
shapes, not facts, and nothing here may be published as data.

    python3 tools/fixture_kalshi_sports.py                 # write docs/data/kalshi_sports.json
    python3 tools/fixture_kalshi_sports.py --out /tmp/x.json
    python3 tools/fixture_kalshi_sports.py --restore       # put the committed placeholder back

CI uses it like this (see .github/workflows/kalshi_sports.yml):

    python3 tools/fixture_kalshi_sports.py
    node tools/smoke_pages.mjs live-sports.html
    git checkout -- docs/data/kalshi_sports.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path

DEFAULT_OUT = Path("docs/data/kalshi_sports.json")
NOTE = (
    "SYNTHETIC FIXTURE for render testing only. These rows are invented shapes, not exchange "
    "data. The committed document is written by scripts/kalshi_sports.py from real HTTP "
    "responses; this file must never be published."
)


def build() -> dict:
    now = int(time.time())
    digest = lambda value: hashlib.sha256(str(value).encode()).hexdigest()  # noqa: E731

    def series_points(n: int, base: float) -> list[dict]:
        return [
            {
                "t": now - 3600 * (n - i),
                "bid": round(base - 0.02 + 0.001 * i, 4),
                "ask": round(base + 0.02 + 0.001 * i, 4),
                "px": round(base + 0.002 * i, 4),
                "px_src": "mid",
                "v": 10.0,
                "oi": 15.0,
            }
            for i in range(n)
        ]

    return {
        "generated_at": "2026-12-17T00:00:00Z",
        "schema": "kalshi_sports/1",
        "environment": "demo",
        "base_url": "https://external-api.demo.kalshi.co/trade-api/v2",
        "data_class": "SYNTHETIC",
        "note": NOTE,
        "exchange": {"http_status": 200, "exchange_active": True, "trading_active": True},
        "leagues": [
            {"key": "nba", "label": "NBA", "markets": 2, "resolutions": 2,
             "series": [{"ticker": "KXNBAGAME", "exists": True}]},
            {"key": "nfl", "label": "NFL", "markets": 1, "resolutions": 0,
             "series": [{"ticker": "KXNFLGAME", "exists": True}]},
        ],
        "markets": [
            {
                "ticker": "FIXTURE-NBA-A", "event_ticker": "FIXTURE-NBA-EVENT", "league": "nba",
                "kind": "game", "title": "Fixture home team wins", "status": "active", "yes_bid": 0.62,
                "yes_ask": 0.72, "yes_bid_size": 581.53, "yes_ask_size": 541.95, "spread": 0.10,
                "mid": 0.67, "last_price": 0.65, "volume_24h": 79.0, "volume": 79.0,
                "open_interest": 15.0, "close_time": "2026-12-23T01:00:00Z",
                "api_market_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/FIXTURE-NBA-A",
                "missing_fields": [], "result": None,
            },
            {
                "ticker": "FIXTURE-NBA-B", "event_ticker": "FIXTURE-NBA-EVENT2", "league": "nba",
                "kind": "game", "title": "Fixture away team wins", "status": "active", "yes_bid": 0.27,
                "yes_ask": 0.33, "yes_bid_size": 789.98, "yes_ask_size": 789.98, "spread": 0.06,
                "mid": 0.30, "last_price": 0.37, "volume_24h": 31.0, "volume": 31.0,
                "open_interest": 5.0, "close_time": "2026-12-24T01:00:00Z",
                "api_market_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/FIXTURE-NBA-B",
                "missing_fields": [], "result": None,
            },
            {
                "ticker": "FIXTURE-PROP-A", "event_ticker": "FIXTURE-NBA-EVENT", "league": "nba",
                "kind": "prop", "title": "Fixture Player: 15+ combined points, rebounds, assists",
                "status": "active", "yes_bid": 0.31, "yes_ask": 0.34, "yes_bid_size": 120.0,
                "yes_ask_size": 88.0, "spread": 0.03, "mid": 0.325, "last_price": 0.33,
                "volume_24h": 12.0, "volume": 40.0, "open_interest": 6.0,
                "close_time": "2026-12-18T03:00:00Z", "strike_type": "greater",
                "floor_strike": 14.5, "cap_strike": None,
                "primary_participant_key": "basketball_player",
                "api_market_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/FIXTURE-PROP-A",
                "missing_fields": [], "result": None,
            },
            {
                "ticker": "FIXTURE-NFL-A", "event_ticker": "FIXTURE-NFL-EVENT", "league": "nfl",
                "kind": "game", "title": "Fixture NFL market with unquoted sides", "status": "active",
                "yes_bid": None, "yes_ask": None, "yes_bid_size": None, "yes_ask_size": None,
                "spread": None, "mid": None, "last_price": None, "volume_24h": 0.0,
                "volume": 0.0, "open_interest": 0.0, "close_time": None,
                "api_market_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/FIXTURE-NFL-A",
                "missing_fields": ["yes_bid_dollars", "yes_ask_dollars"], "result": None,
            },
        ],
        "history": {
            "FIXTURE-NBA-A": series_points(30, 0.66),
            "FIXTURE-NBA-B": series_points(12, 0.30),
            "FIXTURE-PROP-A": series_points(8, 0.325),
            "FIXTURE-NFL-A": [],
        },
        "liquidity": {
            "FIXTURE-NBA-A": {
                "yes": [[0.60, 581.53], [0.61, 581.53], [0.62, 581.53]],
                "no": [[0.26, 581.53], [0.27, 581.53], [0.28, 581.53]],
                "best_bid": 0.62, "best_ask": 0.72, "spread": 0.10,
                "depth_yes": 1744.59, "depth_no": 1744.59, "levels": {"yes": 3, "no": 3},
                "source": "orderbook",
            },
        },
        "jumps": [
            {"t": now - 1800, "ticker": "FIXTURE-NBA-A", "league": "nba", "from": 0.55,
             "to": 0.67, "delta": 0.12, "direction": "up", "px_src": "mid",
             "api_market_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/FIXTURE-NBA-A"},
            {"t": now - 900, "ticker": "FIXTURE-NBA-A", "league": "nba", "from": 0.67,
             "to": 0.55, "delta": -0.12, "direction": "down", "px_src": "mid",
             "api_market_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/FIXTURE-NBA-A"},
        ],
        "resolutions": [
            {"ticker": "FIXTURE-NBA-A", "event_ticker": "FIXTURE-NBA-EVENT", "league": "nba",
             "title": "Fixture home team wins", "result": "yes", "status": "finalized",
             "settlement_ts": "2026-12-15T01:17:41.703587Z", "settlement_value_dollars": 1.0,
             "api_market_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/FIXTURE-NBA-A",
             "settlement_sources": [{"name": "the Governing League", "url": "https://www.nba.com"}]},
            {"ticker": "FIXTURE-NBA-B", "event_ticker": "FIXTURE-NBA-EVENT2", "league": "nba",
             "title": "Fixture away team wins", "result": "no", "status": "finalized",
             "settlement_ts": "2026-12-15T01:17:41.703587Z", "settlement_value_dollars": 0.0,
             "api_market_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/FIXTURE-NBA-B",
             "settlement_sources": [{"name": "the Governing League", "url": "https://www.nba.com"}]},
        ],
        "series_status": [
            {"league": "nba", "series_ticker": "KXNBAPTS", "http_status": 404, "exists": False,
             "detail": "fixture: a 404 series must render as absent"},
        ],
        "provenance": [
            {
                "url": f"https://external-api.demo.kalshi.co/trade-api/v2/fixture/{i}",
                "status": 200,
                "retrieved_at": "2026-12-17T00:00:00Z",
                "bytes": 1234,
                "sha256": digest(i),
            }
            for i in range(45)
        ],
        "errors": [{"url": "https://example.invalid/fixture", "kind": "http", "detail": "fixture error row"}],
        "counts": {
            "requests": 46, "requests_ok": 45, "series_checked": 17, "series_found": 6,
            "open_markets_seen": 12, "markets_published": 3, "resolutions": 2, "jumps": 2,
            "markets_with_book": 1, "history_points": 42,
        },
        "truncation": {"markets_seen": 12, "markets_published": 3, "top": 12},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--restore", action="store_true", help="git checkout the committed document")
    args = parser.parse_args(argv)

    if args.restore:
        subprocess.run(["git", "checkout", "--", args.out], check=True)
        print(f"restored {args.out} from git")
        return 0

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(build(), indent=1) + "\n")
    print(f"wrote synthetic fixture to {out} — data_class=SYNTHETIC, never publish this")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
