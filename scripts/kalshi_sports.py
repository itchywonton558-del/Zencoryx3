#!/usr/bin/env python3
"""Capture the Kalshi *sports* market universe from the demo exchange, with provenance.

Why this exists
---------------
The Arena sandbox cannot open a socket to ``external-api.demo.kalshi.co`` (the egress proxy
resets the TLS handshake), but GitHub-hosted runners can, and so can this repository's page
fetcher.  So the capture runs on a runner, writes a single JSON document into ``docs/data/``,
and every number in that document carries the URL it came from plus the SHA-256 of the exact
payload.  The published page reads that document and nothing else.

Rules this script enforces
--------------------------
1. **Never invent.**  A field that is absent from the API response is written as ``null`` and
   listed under ``missing_fields``.  Nothing is defaulted, estimated or carried over from a
   previous run's price.
2. **Fail open per series, closed per value.**  A series that 404s is recorded with its status
   and contributes no markets.  A network failure records the error and leaves the previous
   good document untouched (``--keep-on-total-failure``, the default).
3. **Provenance beats prettiness.**  ``provenance`` holds one row per HTTP request: url, status,
   retrieval time, byte count, SHA-256.  ``generated_at`` is only advanced when at least one
   request succeeded.
4. **Bounded output.**  The document is capped by ``--top`` markets, ``--max-points`` per series
   and ``--max-resolutions`` per series, so the scheduled job cannot grow the repo without limit.

Verified against the live demo exchange on 2026-12-17 (see docs/live-sports.html and
COORDINATION.md, session arena/643c3124):

  GET /exchange/status                                  -> {"exchange_active": true, ...}
  GET /series/KXNBAGAME                                  -> series metadata incl. settlement_sources
  GET /markets?series_ticker=KXNBAGAME&limit=3           -> markets with *_dollars / *_fp fields
  GET /markets/{ticker}/orderbook?depth=3                -> {"orderbook_fp": {"yes_dollars": [[p, s]]}}
  GET /series/{s}/markets/{t}/candlesticks?period_interval=60&start_ts&end_ts
                                                         -> [{"end_period_ts", "price"...,"yes_bid"..}]
  GET /markets?series_ticker=KXNBAGAME&status=settled    -> result "yes"/"no", settlement_ts

Usage
-----
    python3 scripts/kalshi_sports.py                 # write docs/data/kalshi_sports.json
    python3 scripts/kalshi_sports.py --check         # same, but exit 3 if nothing was captured
    python3 scripts/kalshi_sports.py --base URL      # point at another deployment

Standard library only.  No credentials are read, written or required: every endpoint used here
is public market data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

DEFAULT_BASE = os.environ.get(
    "KALSHI_SPORTS_BASE", "https://external-api.demo.kalshi.co/trade-api/v2"
)
USER_AGENT = (
    "zencoryx3-live-sports/1.0 "
"(+https://github.com/itchywonton558-del/Zencoryx3; public market data only)"
)
DEFAULT_OUT = Path("docs/data/kalshi_sports.json")

# Series tickers are *candidates*: each run asks the exchange which ones exist and records the
# HTTP status.  A ticker that 404s is published as absent, never as an empty market list that
# could be mistaken for "no games today".
LEAGUES: list[dict[str, Any]] = [
    {
        "key": "nba",
        "label": "NBA",
        "series": ["KXNBAGAME", "KXNBAPTS", "KXNBAREB", "KXNBAAST", "KXNBAPRA", "KXNBATHREES"],
    },
    {
        "key": "nfl",
        "label": "NFL",
        "series": ["KXNFLGAME", "KXNFLPASSYDS", "KXNFLRUSHYDS", "KXNFLRECYDS", "KXNFLRECEPTIONS"],
    },
    {
        "key": "ncaaf",
        "label": "NCAA Football (FBS)",
        "series": ["KXNCAAFGAME"],
    },
    {
        "key": "ncaab",
        "label": "NCAA Men's Basketball",
        "series": ["KXNCAABGAME", "KXNCAABPTS"],
    },
    {
        "key": "ncaawb",
        "label": "NCAA Women's Basketball",
        "series": ["KXNCAAWBGAME", "KXNCAAWBPTS"],
    },
    {
        "key": "wnba",
        "label": "WNBA",
        "series": ["KXWNBAGAME"],
    },
]

# The requested morning universe. WNBA remains an optional captured league but
# does not consume a reserved core slot. Caps smaller than the core universe are
# reported as shortfalls rather than silently claiming full coverage.
CORE_LEAGUES = ("nba", "nfl", "ncaaf", "ncaab", "ncaawb")

MONEY_FIELDS = (
    "yes_bid_dollars",
    "yes_ask_dollars",
    "no_bid_dollars",
    "no_ask_dollars",
    "last_price_dollars",
    "previous_price_dollars",
)
SIZE_FIELDS = ("yes_bid_size_fp", "yes_ask_size_fp")
COUNT_FIELDS = ("volume_fp", "volume_24h_fp", "open_interest_fp")


# --------------------------------------------------------------------------------------- utils


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def as_float(value: Any) -> float | None:
    """Dollar and fixed-point fields arrive as strings.  Anything unparseable is null."""
    if value is None or value == "":
        return None
    try:
        return round(float(value), 6)
    except (TypeError, ValueError):
        return None


def sha256_hex(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


# ------------------------------------------------------------------------------------ transport


class Fetcher:
    """Tiny HTTP client that records one provenance row for every request it makes."""

    def __init__(self, base: str, *, timeout: float = 20.0, retries: int = 2) -> None:
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.retries = retries
        self.provenance: list[dict[str, Any]] = []
        self.errors: list[dict[str, Any]] = []
        self.ok_count = 0

    def url(self, path: str) -> str:
        return f"{self.base}{path}"

    def get_json(self, path: str, *, allow_404: bool = True) -> tuple[int, Any]:
        url = self.url(path)
        last_error: str | None = None
        for attempt in range(self.retries + 1):
            if attempt:
                time.sleep(min(4.0, 0.5 * (2 ** (attempt - 1))))
            request = urllib.request.Request(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            )
            started = utc_now()
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    body = response.read()
                    status = response.status
                self.provenance.append(
                    {
                        "url": url,
                        "status": status,
                        "retrieved_at": iso(started),
                        "bytes": len(body),
                        "sha256": sha256_hex(body),
                    }
                )
                self.ok_count += 1
                try:
                    return status, json.loads(body)
                except json.JSONDecodeError as exc:
                    self.errors.append({"url": url, "kind": "json", "detail": str(exc)})
                    return status, None
            except urllib.error.HTTPError as exc:
                detail = exc.read()[:400].decode("utf-8", "replace")
                last_error = f"HTTP {exc.code}: {detail}"
                if exc.code == 404 and allow_404:
                    self.provenance.append(
                        {
                            "url": url,
                            "status": 404,
                            "retrieved_at": iso(started),
                            "bytes": len(detail),
                            "sha256": sha256_hex(detail.encode()),
                        }
                    )
                    self.ok_count += 1  # a 404 is a real, recorded answer about the exchange
                    return 404, None
                if exc.code in (401, 403, 429) or exc.code >= 500:
                    continue  # transient/auth-ish: retry, then record
                self.errors.append({"url": url, "kind": "http", "detail": last_error})
                self.provenance.append(
                    {
                        "url": url,
                        "status": exc.code,
                        "retrieved_at": iso(started),
                        "bytes": len(detail),
                        "sha256": sha256_hex(detail.encode()),
                    }
                )
                return exc.code, None
            except Exception as exc:  # noqa: BLE001 - transport errors are recorded, not raised
                last_error = f"{type(exc).__name__}: {exc}"
                # A refused socket or an unresolvable host will not heal inside this run, and
                # urllib wraps both in URLError, so inspect the reason as well as the type.
                reason = getattr(exc, "reason", None)
                if isinstance(exc, (ConnectionRefusedError, socket.gaierror)) or isinstance(
                    reason, (ConnectionRefusedError, socket.gaierror)
                ):
                    break
                continue
        self.errors.append({"url": url, "kind": "transport", "detail": last_error or "unknown"})
        return 0, None


# --------------------------------------------------------------------------------- market model


def parse_market(raw: dict[str, Any], *, series_ticker: str, league: str, base: str) -> dict[str, Any]:
    """Flatten one API market into the row the page renders.  Absent field -> null + missing_fields."""
    missing: list[str] = []
    row: dict[str, Any] = {
        "ticker": raw.get("ticker"),
        "event_ticker": raw.get("event_ticker"),
        "series_ticker": raw.get("series_ticker") or series_ticker,
        "league": league,
        "title": raw.get("title"),
        "yes_sub_title": raw.get("yes_sub_title"),
        "no_sub_title": raw.get("no_sub_title"),
        "status": raw.get("status"),
        "market_type": raw.get("market_type"),
        "strike_type": raw.get("strike_type"),
        # Player props carry the line here: "Nembhard 15+ PRA" is floor_strike 14.5 with
        # strike_type "greater". Without it a prop row is unreadable, so it is captured verbatim.
        "floor_strike": as_float(raw.get("floor_strike")),
        "cap_strike": as_float(raw.get("cap_strike")),
        "primary_participant_key": raw.get("primary_participant_key"),
        "custom_strike_keys": sorted((raw.get("custom_strike") or {}).keys()) or None,
        "open_time": raw.get("open_time"),
        "close_time": raw.get("close_time"),
        "occurrence_datetime": raw.get("occurrence_datetime"),
        "expected_expiration_time": raw.get("expected_expiration_time"),
        "rules_primary": raw.get("rules_primary"),
        "result": raw.get("result") or None,
        "settlement_ts": raw.get("settlement_ts"),
        "settlement_value_dollars": as_float(raw.get("settlement_value_dollars")),
        "api_market_url": f"{base}/markets/{raw.get('ticker')}" if raw.get("ticker") else None,
        "api_event_url": f"{base}/events/{raw.get('event_ticker')}" if raw.get("event_ticker") else None,
    }
    for field in MONEY_FIELDS + SIZE_FIELDS + COUNT_FIELDS:
        key = field.replace("_dollars", "").replace("_fp", "")
        value = as_float(raw.get(field))
        row[key] = value
        if value is None:
            missing.append(field)
    # A spread is only meaningful when both sides are quoted and the ask is above the bid.
    bid, ask = row.get("yes_bid"), row.get("yes_ask")
    if bid is not None and ask is not None and 0 <= bid <= ask <= 1:
        row["spread"] = round(ask - bid, 6)
        row["mid"] = round((ask + bid) / 2, 6)
    else:
        row["spread"] = None
        row["mid"] = None
    row["missing_fields"] = missing
    return row


def candles_to_points(candles: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Candlestick -> chart point.  ``px`` prefers a real trade close, then the bid/ask mid."""
    points: list[dict[str, Any]] = []
    for candle in candles:
        ts = candle.get("end_period_ts")
        if not isinstance(ts, (int, float)):
            continue
        price = candle.get("price") or {}
        bid = (candle.get("yes_bid") or {}).get("close_dollars")
        ask = (candle.get("yes_ask") or {}).get("close_dollars")
        bid_f, ask_f = as_float(bid), as_float(ask)
        trade = as_float(price.get("close_dollars"))
        mid = round((bid_f + ask_f) / 2, 6) if (bid_f is not None and ask_f is not None) else None
        points.append(
            {
                "t": int(ts),
                "bid": bid_f,
                "ask": ask_f,
                "px": trade if trade is not None else mid,
                "px_src": "trade" if trade is not None else ("mid" if mid is not None else None),
                "v": as_float(candle.get("volume_fp")),
                "oi": as_float(candle.get("open_interest_fp")),
            }
        )
    return points


def merge_points(*series: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Union of point lists, keyed by timestamp, finest source winning for a duplicate stamp."""
    merged: dict[int, dict[str, Any]] = {}
    for points in series:
        for point in points:
            prior = merged.get(point["t"])
            if prior is None or (prior.get("px") is None and point.get("px") is not None):
                merged[point["t"]] = point
    return [merged[t] for t in sorted(merged)]


def downsample(points: list[dict[str, Any]], max_points: int) -> tuple[list[dict[str, Any]], bool]:
    """Keep the shape, cap the size: stride-sample the middle, always keep the endpoints."""
    if max_points <= 0 or len(points) <= max_points:
        return points, False
    stride = (len(points) + max_points - 1) // max_points
    kept = points[::stride]
    if kept[-1]["t"] != points[-1]["t"]:
        kept.append(points[-1])
    if kept[0]["t"] != points[0]["t"]:
        kept.insert(0, points[0])
    return kept, True


def detect_jumps(
    points: list[dict[str, Any]], *, threshold: float = 0.10, max_jumps: int = 40
) -> list[dict[str, Any]]:
    """Moves of >= $0.10 between consecutive quoted points.

    The comparison is like-for-like: a trade close is compared with the previous trade close,
    and a mid with the previous mid, so a bid/ask vs trade change cannot masquerade as a jump.
    """
    jumps: list[dict[str, Any]] = []
    previous: dict[str, dict[str, Any]] = {}
    for point in points:
        source = point.get("px_src")
        if source is None or point.get("px") is None:
            continue
        prior = previous.get(source)
        if prior is not None:
            delta = round(point["px"] - prior["px"], 6)
            if abs(delta) >= threshold - 1e-9:
                jumps.append(
                    {
                        "t": point["t"],
                        "from": prior["px"],
                        "to": point["px"],
                        "delta": delta,
                        "direction": "up" if delta > 0 else "down",
                        "px_src": source,
                    }
                )
        previous[source] = point
    jumps.sort(key=lambda j: j["t"], reverse=True)
    return jumps[:max_jumps]


def summarise_book(orderbook: Any) -> dict[str, Any] | None:
    """Order book -> the numbers a trader needs: best levels, cumulative depth, spread."""
    if not isinstance(orderbook, dict):
        return None
    book = orderbook.get("orderbook_fp") or orderbook.get("orderbook") or {}
    yes = [[as_float(p), as_float(s)] for p, s in (book.get("yes_dollars") or book.get("yes") or [])]
    no = [[as_float(p), as_float(s)] for p, s in (book.get("no_dollars") or book.get("no") or [])]
    yes = [row for row in yes if row[0] is not None and row[1] is not None]
    no = [row for row in no if row[0] is not None and row[1] is not None]
    yes.sort(key=lambda row: row[0])
    no.sort(key=lambda row: row[0])
    if not yes and not no:
        return {"yes": [], "no": [], "best_bid": None, "best_ask": None, "source": "orderbook"}
    best_bid = yes[-1][0] if yes else None
    # A YES ask is the mirror of the best NO bid: ask = 1 - no_bid.
    best_ask = round(1 - no[-1][0], 6) if no else None
    return {
        "yes": [[round(p, 4), round(s, 4)] for p, s in yes],
        "no": [[round(p, 4), round(s, 4)] for p, s in no],
        "best_bid": best_bid,
        "best_ask": best_ask,
        "spread": round(best_ask - best_bid, 6)
        if (best_bid is not None and best_ask is not None and best_ask >= best_bid)
        else None,
        "depth_yes": round(sum(row[1] for row in yes), 4),
        "depth_no": round(sum(row[1] for row in no), 4),
        "levels": {"yes": len(yes), "no": len(no)},
        "source": "orderbook",
    }


def series_provenance_urls(meta: dict[str, Any] | None) -> dict[str, Any]:
    """Settlement sources and contract terms come from the exchange's own series record."""
    if not isinstance(meta, dict):
        return {"settlement_sources": [], "contract_terms_url": None, "contract_url": None}
    series = meta.get("series") or {}
    sources = [
        {"name": s.get("name"), "url": s.get("url")}
        for s in (series.get("settlement_sources") or [])
        if isinstance(s, dict) and s.get("url")
    ]
    return {
        "settlement_sources": sources,
        "contract_terms_url": series.get("contract_terms_url"),
        "contract_url": series.get("contract_url"),
        "title": series.get("title"),
        "category": series.get("category"),
        "tags": series.get("tags") or [],
        "fee_type": series.get("fee_type"),
        "fee_multiplier": series.get("fee_multiplier"),
    }


# --------------------------------------------------------------------------------------- build


def capture(
    base: str,
    *,
    top: int = 16,
    top_props: int = 32,
    max_points: int = 400,
    max_resolutions: int = 25,
    market_pages: int = 2,
    history_hours: int = 72,
    fine_hours: int = 3,
    snapshot_cap: int = 5000,
) -> dict[str, Any]:
    fetcher = Fetcher(base)
    now = utc_now()
    document: dict[str, Any] = {
        "generated_at": None,
        "schema": "kalshi_sports/1",
        "environment": "demo",
        "base_url": base,
        "data_class": "LIVE",
        "readme": (
            "Public market data captured from the Kalshi demo exchange. Every price is a real "
            "quote from an HTTP response listed in 'provenance'. Nothing here is a prediction, "
            "an order, or a fill. No credentials are used."
        ),
        "exchange": None,
        "leagues": [],
        "markets": [],
        "history": {},
        "liquidity": {},
        "jumps": [],
        "resolutions": [],
        "series_status": [],
        "provenance": [],
        "errors": [],
        "counts": {},
        "truncation": {},
    }

    status_code, exchange = fetcher.get_json("/exchange/status")
    document["exchange"] = {
        "http_status": status_code,
        "exchange_active": (exchange or {}).get("exchange_active"),
        "trading_active": (exchange or {}).get("trading_active"),
        "raw_present": exchange is not None,
    }

    open_markets: list[dict[str, Any]] = []
    settled_markets: list[dict[str, Any]] = []
    league_rows: list[dict[str, Any]] = []

    for league in LEAGUES:
        league_row = {
            "key": league["key"],
            "label": league["label"],
            "series": [],
            "markets": 0,
            "resolutions": 0,
        }
        for series_ticker in league["series"]:
            code, meta = fetcher.get_json(f"/series/{series_ticker}")
            prov = series_provenance_urls(meta if code == 200 else None)
            series_row = {
                "ticker": series_ticker,
                "http_status": code,
                "exists": code == 200,
                **prov,
            }
            document["series_status"].append(
                {
                    "league": league["key"],
                    "series_ticker": series_ticker,
                    "http_status": code,
                    "exists": code == 200,
                    "detail": None if code == 200 else f"HTTP {code} from {fetcher.url('/series/' + series_ticker)}",
                }
            )
            if code != 200:
                league_row["series"].append(series_row)
                continue

            # --- open markets (paginated, capped)
            cursor: str | None = None
            for _page in range(market_pages):
                path = f"/markets?series_ticker={series_ticker}&status=open&limit=200"
                if cursor:
                    path += f"&cursor={urllib.parse.quote(cursor)}"
                page_code, page = fetcher.get_json(path)
                if page_code != 200 or not isinstance(page, dict):
                    break
                for raw in page.get("markets") or []:
                    open_markets.append(
                        parse_market(raw, series_ticker=series_ticker, league=league["key"], base=base)
                    )
                cursor = page.get("cursor")
                if not cursor or not page.get("markets"):
                    break

            # --- resolutions: settled markets carry the yes/no outcome
            settled_path = f"/markets?series_ticker={series_ticker}&status=settled&limit=100"
            settled_code, settled = fetcher.get_json(settled_path)
            if settled_code == 200 and isinstance(settled, dict):
                for raw in (settled.get("markets") or [])[:max_resolutions]:
                    settled_markets.append(
                        {
                            "ticker": raw.get("ticker"),
                            "event_ticker": raw.get("event_ticker"),
                            "series_ticker": series_ticker,
                            "league": league["key"],
                            "title": raw.get("title"),
                            "result": raw.get("result") or None,
                            "status": raw.get("status"),
                            "settlement_ts": raw.get("settlement_ts"),
                            "settlement_value_dollars": as_float(raw.get("settlement_value_dollars")),
                            "floor_strike": as_float(raw.get("floor_strike")),
                            "cap_strike": as_float(raw.get("cap_strike")),
                            "strike_type": raw.get("strike_type"),
                            "primary_participant_key": raw.get("primary_participant_key"),
                            "result_value": raw.get("expiration_value") or None,
                            "close_time": raw.get("close_time"),
                            "rules_primary": raw.get("rules_primary"),
                            "api_market_url": f"{base}/markets/{raw.get('ticker')}",
                            "api_event_url": f"{base}/events/{raw.get('event_ticker')}",
                            "settlement_sources": prov["settlement_sources"],
                        }
                    )
            series_row["markets_found"] = sum(
                1 for m in open_markets if m["series_ticker"] == series_ticker
            )
            league_row["series"].append(series_row)

        league_row["markets"] = sum(1 for m in open_markets if m["league"] == league["key"])
        league_row["resolutions"] = sum(
            1 for r in settled_markets if r["league"] == league["key"]
        )
        league_rows.append(league_row)

    # --- rank open markets by 24h volume, then open interest; keep the tradable head.
    # "Open" on the exchange still includes games that are effectively decided (0.00 / 1.00).
    # Those are counted and excluded from the head: a board of decided markets is noise.
    def is_decided(market: dict[str, Any]) -> bool:
        """A market with an empty side is not tradable, even though its mid reads 0.50.

        A prop quoting 0.00 / 1.00 is finished or never traded; averaging that into a 0.50 mid
        was how the first props-only board ended up full of decided markets. The test is on the
        two quotes, never on their average.
        """
        bid, ask = market.get("yes_bid"), market.get("yes_ask")
        if bid is None or ask is None:
            return True
        if bid <= 0.01 or ask >= 0.99:
            return True
        return ask <= bid

    def rank(market: dict[str, Any]) -> tuple[float, float, float]:
        return (
            market.get("volume_24h") or 0.0,
            market.get("open_interest") or 0.0,
            market.get("volume") or 0.0,
        )

    tradable = [m for m in open_markets if not is_decided(m)]
    decided = [m for m in open_markets if is_decided(m)]

    # A player prop carries a strike and a participant; a game market carries neither. They are
    # published as two groups, because game-winner volume would otherwise bury every prop.
    for market in tradable + decided:
        market["kind"] = (
            "prop"
            if (
                market.get("floor_strike") is not None
                or market.get("cap_strike") is not None
                or market.get("primary_participant_key") is not None
            )
            else "game"
        )

    # Prefer games that have not started yet, then volume: a board of finished games is history,
    # not a board. Markets with no occurrence time keep their volume order.
    def upcoming(market: dict[str, Any]) -> int:
        when = parse_iso(market.get("occurrence_datetime")) or parse_iso(market.get("close_time"))
        return 1 if (when is not None and when >= now) else 0

    def order(market: dict[str, Any]) -> tuple[int, float, float, float]:
        return (upcoming(market), *rank(market))

    games = sorted((m for m in tradable if m["kind"] == "game"), key=order, reverse=True)
    props = sorted((m for m in tradable if m["kind"] == "prop"), key=order, reverse=True)

    tracked_games, game_shortfalls = select_bounded_markets(games, top)
    tracked_props, prop_shortfalls = select_diverse_props(props, top_props)
    tracked = tracked_games + tracked_props
    document["markets"] = tracked
    document["truncation"] = {
        "markets_seen": len(open_markets),
        "markets_tradable": len(tradable),
        "markets_excluded_decided": len(decided),
        "decided_rule": "no yes_bid, no yes_ask, bid > 0.01, ask < 0.99, ask > bid",
        "markets_published": len(tracked),
        "games_tradable": len(games),
        "props_tradable": len(props),
        "top": top,
        "top_props": top_props,
        "core_leagues": list(CORE_LEAGUES),
        "game_selection_shortfalls": game_shortfalls,
        "prop_selection_shortfalls": prop_shortfalls,
        "distinct_prop_players": len({
            prop_player_key(m) for m in tracked_props if m.get("kind") == "prop"
        }),
        "selection_rule": (
            "Games: reserve up to one slot per requested core league, then fill the fixed cap "
            "by upcoming/volume rank. Props: reserve one slot per core league, then one "
            "highest-ranked strike per distinct (event, player), then rank fill — a plain "
            "volume cap returns many strikes of one player, which the 9-of-10 board cannot "
            "use. Absent leagues/players stay shortfalls, never invented."
        ),
        "note": (
            "Only open markets that are not effectively decided "
            "(mid outside 0.02-0.98, or unquoted) get books, candles and chart space. "
            "Decided markets are counted, not published."
        ),
    }

    end_ts = int(now.timestamp())
    for market in tracked:
        ticker = market["ticker"]
        series_ticker = market["series_ticker"]
        code, book = fetcher.get_json(f"/markets/{ticker}/orderbook?depth=10")
        document["liquidity"][ticker] = summarise_book(book) or {
            "yes": [],
            "no": [],
            "best_bid": None,
            "best_ask": None,
            "source": f"orderbook HTTP {code}",
        }

        fine_start = end_ts - fine_hours * 3600
        coarse_start = end_ts - history_hours * 3600
        _, fine = fetcher.get_json(
            f"/series/{series_ticker}/markets/{ticker}/candlesticks"
            f"?period_interval=1&start_ts={fine_start}&end_ts={end_ts}"
        )
        _, coarse = fetcher.get_json(
            f"/series/{series_ticker}/markets/{ticker}/candlesticks"
            f"?period_interval=60&start_ts={coarse_start}&end_ts={end_ts}"
        )
        fine_points = candles_to_points((fine or {}).get("candlesticks") or [])
        coarse_points = candles_to_points((coarse or {}).get("candlesticks") or [])
        merged = merge_points(fine_points, coarse_points)

        # One live snapshot per run gives the chart sub-candle detail between polls.
        snapshot = {
            "t": end_ts,
            "bid": market.get("yes_bid"),
            "ask": market.get("yes_ask"),
            "px": market.get("yes_ask") if market.get("yes_ask") is not None else market.get("last_price"),
            "px_src": "snapshot_ask" if market.get("yes_ask") is not None else "snapshot_last",
            "v": market.get("volume"),
            "oi": market.get("open_interest"),
        }
        merged = merge_points(merged, [snapshot])
        points, truncated = downsample(merged, max_points)
        document["history"][ticker] = points
        if truncated:
            document["truncation"].setdefault("history_downsampled", []).append(ticker)
        document["jumps"].extend(
            {**jump, "ticker": ticker, "league": market["league"], "api_market_url": market["api_market_url"]}
            for jump in detect_jumps(points)
        )

    document["jumps"].sort(key=lambda j: j["t"], reverse=True)
    document["jumps"] = document["jumps"][:60]

    settled_markets.sort(key=lambda r: r.get("settlement_ts") or "", reverse=True)
    document["resolutions"] = settled_markets[: max(20, max_resolutions * 2)]
    document["leagues"] = league_rows
    document["provenance"] = fetcher.provenance
    document["errors"] = fetcher.errors
    document["counts"] = {
        "games_published": sum(1 for m in tracked if m.get("kind") == "game"),
        "props_published": sum(1 for m in tracked if m.get("kind") == "prop"),
        "requests": len(fetcher.provenance),
        "requests_ok": sum(1 for p in fetcher.provenance if p["status"] == 200),
        "series_checked": len(document["series_status"]),
        "series_found": sum(1 for s in document["series_status"] if s["exists"]),
        "open_markets_seen": len(open_markets),
        "markets_published": len(tracked),
        "resolutions": len(document["resolutions"]),
        "jumps": len(document["jumps"]),
        "markets_with_book": sum(1 for b in document["liquidity"].values() if b.get("yes") or b.get("no")),
        "history_points": sum(len(points) for points in document["history"].values()),
    }

    if fetcher.ok_count:
        document["generated_at"] = iso(now)
        document["data_class"] = "LIVE"
    else:
        document["data_class"] = "NONE"
        document["note"] = "No exchange response was received; this document holds no prices."
    return document


def select_bounded_markets(
    pool: list[dict[str, Any]], limit: int
) -> tuple[list[dict[str, Any]], list[str]]:
    """Reserve available core-league slots, then rank-fill a hard output cap.

    The input pool is already sorted by the capture's upcoming/volume rank.
    Missing or cap-starved leagues are returned as shortfalls; no row is invented.
    """
    if limit <= 0:
        return [], list(CORE_LEAGUES)
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()
    for league in CORE_LEAGUES:
        candidate = next((m for m in pool if m.get("league") == league), None)
        if candidate is not None and len(selected) < limit:
            selected.append(candidate)
            selected_ids.add(candidate["ticker"])
    for candidate in pool:
        if len(selected) >= limit:
            break
        if candidate["ticker"] not in selected_ids:
            selected.append(candidate)
            selected_ids.add(candidate["ticker"])
    shortfalls = [
        league for league in CORE_LEAGUES
        if not any(m.get("league") == league for m in selected)
    ]
    return selected, shortfalls


def prop_player_key(market: dict[str, Any]) -> str:
    """The player a prop is about, taken from the market's own title ("Name: 15+ points").

    No inference: when the title carries no "Name:" prefix the ticker is used, so a market
    is never silently attributed to a player it does not name.
    """
    title = str(market.get("title") or "")
    head = title.split(":", 1)[0].strip()
    return head.lower() or str(market.get("ticker") or "")


def select_diverse_props(
    pool: list[dict[str, Any]], limit: int
) -> tuple[list[dict[str, Any]], list[str]]:
    """Publish a player-diverse prop set instead of the loudest few names.

    A plain volume cap on player props returns many strikes of one or two players, which the
    9-of-10 board (prereg S1) can never turn into a card: it needs *players*, one line each.
    So the cap is filled in three passes, all fail-closed:

      1. one slot per requested core league (highest-ranked market of that league),
      2. one highest-ranked strike per distinct (event, player),
      3. rank fill — extra strikes of already-seen players, only if slots remain.

    Nothing is invented: a league or player absent from the pool is reported as a shortfall.
    """
    if limit <= 0:
        return [], list(CORE_LEAGUES)
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()

    def take(market: dict[str, Any]) -> None:
        selected.append(market)
        selected_ids.add(market["ticker"])

    for league in CORE_LEAGUES:
        if len(selected) >= limit:
            break
        candidate = next((m for m in pool if m.get("league") == league), None)
        if candidate is not None:
            take(candidate)

    # Pass 2 must know which players pass 1 already published, or it would spend a slot on a
    # second strike of a player who is already on the board.
    seen_players: set[tuple[Any, str]] = {
        (m.get("event_ticker"), prop_player_key(m)) for m in selected
    }
    for market in pool:
        if len(selected) >= limit:
            break
        if market["ticker"] in selected_ids:
            continue
        key = (market.get("event_ticker"), prop_player_key(market))
        if key in seen_players:
            continue
        seen_players.add(key)
        take(market)

    for market in pool:
        if len(selected) >= limit:
            break
        if market["ticker"] not in selected_ids:
            take(market)

    shortfalls = [
        league for league in CORE_LEAGUES
        if not any(m.get("league") == league for m in selected)
    ]
    return selected, shortfalls


def load_previous(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def merge_previous_ticks(document: dict[str, Any], previous: dict[str, Any] | None, cap: int) -> None:
    """Carry prior quotes for tracked markets and preserve histories through settlement.

    Open markets carry forward their earlier captured points. When a tracked market settles,
    its existing history is retained only while its ticker remains in the current bounded
    resolution feed. This creates a same-ticker pre-close sample for later validation without
    synthesizing prices or fetching unverified post-settlement data. No other stale history is
    kept, and the cap applies to both open and just-resolved tickers.
    """
    if not previous or previous.get("data_class") != "LIVE":
        return
    old_history = previous.get("history") or {}
    current_history = document.setdefault("history", {})
    resolved_tickers = {
        row.get("ticker") for row in document.get("resolutions", [])
        if isinstance(row, dict) and row.get("ticker")
    }
    retained = set(current_history) | resolved_tickers
    for ticker in retained:
        previous_points = old_history.get(ticker) or []
        if not isinstance(previous_points, list):
            continue
        current_points = current_history.get(ticker) or []
        if not isinstance(current_points, list):
            current_points = []
        merged = merge_points(previous_points, current_points)
        if merged:
            current_history[ticker] = merged[-cap:] if len(merged) > cap else merged
    counts = document.get("counts")
    if isinstance(counts, dict):
        counts["history_points"] = sum(len(points) for points in current_history.values())
        counts["resolved_markets_with_history"] = sum(
            1 for ticker in resolved_tickers if current_history.get(ticker)
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default=DEFAULT_BASE, help="Trade API base URL (default: demo)")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="output JSON path")
    parser.add_argument("--top", type=int, default=16, help="game markets to publish in detail")
    parser.add_argument("--top-props", type=int, default=32, help="player-prop markets to publish")
    parser.add_argument("--max-points", type=int, default=400, help="chart points per market")
    parser.add_argument("--max-resolutions", type=int, default=25, help="settled rows per series")
    parser.add_argument("--market-pages", type=int, default=2, help="pages of 200 open markets per series")
    parser.add_argument("--check", action="store_true", help="exit 3 when nothing was captured")
    parser.add_argument(
        "--keep-on-total-failure",
        action="store_true",
        default=True,
        help="leave the previous document in place if every request failed (default)",
    )
    args = parser.parse_args(argv)

    out = Path(args.out)
    previous = load_previous(out)
    document = capture(
        args.base,
        top=args.top,
        top_props=args.top_props,
        max_points=args.max_points,
        max_resolutions=args.max_resolutions,
        market_pages=args.market_pages,
    )
    merge_previous_ticks(document, previous, cap=args.max_points * 2)

    if document["data_class"] != "LIVE":
        if args.keep_on_total_failure and previous and previous.get("data_class") == "LIVE":
            print("capture failed; keeping the previous document in place", file=sys.stderr)
            for error in document["errors"][:5]:
                print(f"  {error['url']}: {error['detail']}", file=sys.stderr)
            return 3 if args.check else 0
        print("capture failed and no previous document exists", file=sys.stderr)

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(document, indent=1, sort_keys=False) + "\n")
    counts = document["counts"]
    print(
        f"wrote {out} at {document['generated_at']}: "
        f"{counts['markets_published']} markets, {counts['resolutions']} resolutions, "
        f"{counts['jumps']} jumps, {counts['history_points']} chart points, "
        f"{counts['requests_ok']}/{counts['requests']} requests ok, "
        f"{counts['series_found']}/{counts['series_checked']} series found"
    )
    if document["errors"]:
        print(f"{len(document['errors'])} recorded errors (see 'errors' in the document)", file=sys.stderr)
    return 3 if (args.check and document["data_class"] != "LIVE") else 0


if __name__ == "__main__":
    raise SystemExit(main())
