#!/usr/bin/env python3
"""Build docs/data/live_console.json for the Live Console page (session fa067b5e).

Joins three COMMITTED evidence files — nothing is fetched, nothing is inferred:

  * docs/data/kalshi_sports.json  LIVE Kalshi demo capture (markets, price
    history, order-book liquidity, >= $0.10 jumps, resolutions, provenance).
  * data/demo/summary.json + data/demo/trades.jsonl  OBSERVED demo-account
    evidence (orders placed by the demo-trades workflow, settlements, PnL).
  * docs/data/props_board.json    gate counts for the morning props board.

Rules (repo verification contract):
  * Every value is copied verbatim from a source row; a value that is absent
    in the source stays ``null`` here and is flagged, never filled in.
  * Jumps are the capture's own >= $0.10 detections. Each is enriched ONLY
    with links that already exist in the capture (its API market URL, the
    league series' settlement sources) plus a clearly-labelled web SEARCH
    link built from the market title. A search link is not a cause: the
    ``cause`` field is always ``null`` / "unverified".
  * Each jump is cross-checked against the capture's own price history:
    the point at jump time must reproduce ``to`` and some earlier point
    must reproduce ``from`` (2 dp). Partial reproductions (``to_only``)
    and mismatches are flagged, not hidden.
  * Demo PnL is summed ONLY over rows whose ``pnl_usd`` is non-null in the
    source; row counts come from the source rows themselves.

Usage:  python3 scripts/build_live_console.py            # defaults above
        python3 scripts/build_live_console.py --out docs/data/live_console.json
        python3 scripts/build_live_console.py --check    # fail if committed output is stale

``--check`` rebuilds in memory and compares every field except its own generation
timestamp. It never writes the output file, so a stale capture, demo summary,
trade ledger, props board, or source hash cannot pass as fresh.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CAPTURE = ROOT / "docs" / "data" / "kalshi_sports.json"
DEFAULT_DEMO_SUMMARY = ROOT / "data" / "demo" / "summary.json"
DEFAULT_DEMO_TRADES = ROOT / "data" / "demo" / "trades.jsonl"
DEFAULT_PROPS = ROOT / "docs" / "data" / "props_board.json"
DEFAULT_OUT = ROOT / "docs" / "data" / "live_console.json"

JUMP_THRESHOLD = 0.10
CAUSE_NOTE = (
    "Cause unverified. Links point at the market record, the league "
    "settlement sources named by the exchange, and a web search — none of "
    "them is evidence that any specific event caused this move."
)


def sha256_file(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def iso_from_epoch(t: float | int | None) -> str | None:
    if t is None:
        return None
    try:
        return datetime.fromtimestamp(float(t), tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def _settlement_sources_by_series(capture: dict) -> dict[str, list]:
    out: dict[str, list] = {}
    for league in capture.get("leagues") or []:
        for series in league.get("series") or []:
            ticker = series.get("ticker")
            if ticker:
                out[ticker] = series.get("settlement_sources") or []
    return out


def _round2(x):
    try:
        return round(float(x), 2)
    except (TypeError, ValueError):
        return None


def crosscheck_jump(jump: dict, history: dict) -> str:
    """Reproduce the jump from the capture's own history points.

    Two halves are checked separately because the capture's jump detector
    and its published history do not always sample identically (verified
    2026-12-18 on the committed capture: a game-market jump's ``from``
    price need not be the immediately preceding published point):

      * ``to``   — the history point AT the jump timestamp must carry it;
      * ``from`` — some EARLIER history point must carry it.

    Returns ``match`` (both halves), ``to_only`` (only the landing price
    is in the published history), ``mismatch`` (landing price absent) or
    ``unavailable`` (no history / no point at jump time).
    """
    points = history.get(jump.get("ticker")) or []
    if not points or jump.get("t") is None:
        return "unavailable"
    idx = None
    for i, p in enumerate(points):
        if p.get("t") == jump.get("t"):
            idx = i
            break
    if idx is None:
        return "unavailable"
    to_ok = _round2(points[idx].get("px")) == _round2(jump.get("to"))
    if not to_ok:
        return "mismatch"
    from_target = _round2(jump.get("from"))
    from_ok = any(_round2(p.get("px")) == from_target for p in points[:idx])
    return "match" if from_ok else "to_only"


def build_jumps(capture: dict) -> list[dict]:
    markets = {m.get("ticker"): m for m in capture.get("markets") or []}
    resolutions = {r.get("ticker"): r for r in capture.get("resolutions") or []}
    history = capture.get("history") or {}
    sources_by_series = _settlement_sources_by_series(capture)
    jumps = []
    for j in capture.get("jumps") or []:
        ticker = j.get("ticker")
        market = markets.get(ticker) or {}
        resolution = resolutions.get(ticker) or {}
        title = market.get("title") or resolution.get("title")
        series = market.get("series_ticker") or resolution.get("series_ticker")
        delta = j.get("delta")
        below = delta is not None and abs(float(delta)) < JUMP_THRESHOLD - 1e-9
        search_url = None
        if title:
            when = iso_from_epoch(j.get("t")) or ""
            search_url = (
                "https://www.google.com/search?q="
                + quote_plus(f"{title} {when[:10]}".strip())
            )
        jumps.append(
            {
                "ticker": ticker,
                "event_ticker": market.get("event_ticker")
                or resolution.get("event_ticker"),
                "series_ticker": series,
                "league": j.get("league") or market.get("league"),
                "title": title,
                "ts_epoch": j.get("t"),
                "ts": iso_from_epoch(j.get("t")),
                "from": j.get("from"),
                "to": j.get("to"),
                "delta": delta,
                "direction": j.get("direction"),
                "px_src": j.get("px_src"),
                "api_market_url": j.get("api_market_url")
                or market.get("api_market_url"),
                "settlement_sources": sources_by_series.get(series) or [],
                "news_search_url": search_url,
                "news_search_note": (
                    "Web search for this market around the jump time. A "
                    "search link is not a verified cause."
                    if search_url
                    else None
                ),
                "cause": None,
                "cause_note": CAUSE_NOTE,
                "below_threshold_in_source": bool(below),
                "history_crosscheck": crosscheck_jump(j, history),
            }
        )
    return sorted(jumps, key=lambda r: (r.get("ts_epoch") or 0), reverse=True)


def build_topics(capture: dict) -> list[dict]:
    """Markets grouped league -> event, with series + book copied verbatim."""
    history = capture.get("history") or {}
    liquidity = capture.get("liquidity") or {}
    by_league: dict[str, dict[str, dict]] = defaultdict(lambda: defaultdict(dict))
    for m in capture.get("markets") or []:
        league = m.get("league") or "unknown"
        event = m.get("event_ticker") or "unknown"
        points = [
            {
                "t": p.get("t"),
                "ts": iso_from_epoch(p.get("t")),
                "px": p.get("px"),
                "bid": p.get("bid"),
                "ask": p.get("ask"),
                "px_src": p.get("px_src"),
            }
            for p in (history.get(m.get("ticker")) or [])
        ]
        by_league[league][event].setdefault("markets", []).append(
            {
                "ticker": m.get("ticker"),
                "title": m.get("title"),
                "yes_sub_title": m.get("yes_sub_title"),
                "no_sub_title": m.get("no_sub_title"),
                "status": m.get("status"),
                "result": m.get("result"),
                "close_time": m.get("close_time"),
                "occurrence_datetime": m.get("occurrence_datetime"),
                "yes_bid": m.get("yes_bid"),
                "yes_ask": m.get("yes_ask"),
                "no_bid": m.get("no_bid"),
                "no_ask": m.get("no_ask"),
                "last_price": m.get("last_price"),
                "previous_price": m.get("previous_price"),
                "yes_bid_size": m.get("yes_bid_size"),
                "yes_ask_size": m.get("yes_ask_size"),
                "volume": m.get("volume"),
                "volume_24h": m.get("volume_24h"),
                "open_interest": m.get("open_interest"),
                "spread": m.get("spread"),
                "mid": m.get("mid"),
                "api_market_url": m.get("api_market_url"),
                "api_event_url": m.get("api_event_url"),
                "rules_primary": m.get("rules_primary"),
                "history": points,
                "history_points": len(points),
                "liquidity": liquidity.get(m.get("ticker")),
            }
        )
    topics = []
    for league in sorted(by_league):
        events = []
        for event_ticker in sorted(by_league[league]):
            ev = by_league[league][event_ticker]
            events.append(
                {"event_ticker": event_ticker, "markets": ev.get("markets", [])}
            )
        topics.append({"league": league, "events": events})
    return topics


def build_resolutions(capture: dict) -> list[dict]:
    """Settled markets grouped league -> event; result kept exactly as captured."""
    grouped: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for r in capture.get("resolutions") or []:
        grouped[r.get("league") or "unknown"][r.get("event_ticker") or "unknown"].append(
            {
                "ticker": r.get("ticker"),
                "title": r.get("title"),
                "result": r.get("result"),
                "status": r.get("status"),
                "settlement_ts": r.get("settlement_ts"),
                "settlement_value_dollars": r.get("settlement_value_dollars"),
                "api_market_url": r.get("api_market_url"),
            }
        )
    out = []
    for league in sorted(grouped):
        events = [
            {"event_ticker": ev, "markets": sorted(rows, key=lambda x: x["ticker"] or "")}
            for ev, rows in sorted(grouped[league].items())
        ]
        out.append({"league": league, "events": events})
    return out


def build_demo(demo_summary: dict | None, trade_rows: list[dict]) -> dict:
    """Categorize demo trades by strategy; PnL summed only over non-null rows."""
    by_strategy: dict[str, dict] = {}
    for row in trade_rows:
        sid = row.get("strategy_id") or "unknown"
        bucket = by_strategy.setdefault(
            sid,
            {
                "strategy_id": sid,
                "rows": 0,
                "settled_rows_with_pnl": 0,
                "pnl_usd_sum_nonnull": 0.0,
                "status_counts": Counter(),
                "topics": Counter(),
            },
        )
        bucket["rows"] += 1
        bucket["status_counts"][str(row.get("status"))] += 1
        if row.get("topic"):
            bucket["topics"][row["topic"]] += 1
        if row.get("pnl_usd") is not None:
            bucket["settled_rows_with_pnl"] += 1
            try:
                bucket["pnl_usd_sum_nonnull"] += float(row["pnl_usd"])
            except (TypeError, ValueError):
                pass
    strategies = []
    for sid in sorted(by_strategy):
        b = by_strategy[sid]
        strategies.append(
            {
                "strategy_id": sid,
                "trade_rows": b["rows"],
                "settled_rows_with_pnl": b["settled_rows_with_pnl"],
                "pnl_usd_sum_nonnull": round(b["pnl_usd_sum_nonnull"], 4),
                "status_counts": dict(sorted(b["status_counts"].items())),
                "topics": dict(sorted(b["topics"].items())),
            }
        )
    summary = demo_summary or {}
    return {
        "data_class": summary.get("data_class"),
        "generated_at": summary.get("generated_at"),
        "net_pnl_usd_settled": summary.get("net_pnl_usd_settled"),
        "fees_usd": summary.get("fees_usd"),
        "settled_total": summary.get("settled_total"),
        "gate_status": summary.get("gate_status"),
        "gate_min_settled": summary.get("gate_min_settled"),
        "by_topic": summary.get("by_topic"),
        "disclaimer": summary.get("disclaimer"),
        "ledger": summary.get("ledger"),
        "strategies": strategies,
        "trade_rows_total": len(trade_rows),
    }


def build_props_gate(props: dict | None) -> dict | None:
    if not props:
        return None
    return {
        "generated_at": props.get("generated_at"),
        "publishable_as_bet": props.get("publishable_as_bet"),
        "counts": props.get("counts"),
        "prereg_strategy_id": (props.get("prereg") or {}).get("strategy_id"),
        "surface": props.get("surface"),
        "note": props.get("note"),
    }


def build_console(
    capture: dict,
    demo_summary: dict | None,
    trade_rows: list[dict],
    props: dict | None,
    *,
    generated_at: str,
    source_meta: list[dict],
) -> dict:
    jumps = build_jumps(capture)
    crosscheck_counts = Counter(j["history_crosscheck"] for j in jumps)
    return {
        "schema": "live_console/1",
        "generated_at": generated_at,
        "capture_generated_at": capture.get("generated_at"),
        "capture_data_class": capture.get("data_class"),
        "capture_environment": capture.get("environment"),
        "base_url": capture.get("base_url"),
        "jump_threshold_usd": JUMP_THRESHOLD,
        "sources": source_meta,
        "counts": {
            "markets": (capture.get("counts") or {}).get("markets_published"),
            "history_points": (capture.get("counts") or {}).get("history_points"),
            "jumps": len(jumps),
            "resolutions": len(capture.get("resolutions") or []),
            "jump_history_crosscheck": dict(sorted(crosscheck_counts.items())),
            "jumps_below_threshold_in_source": sum(
                1 for j in jumps if j["below_threshold_in_source"]
            ),
        },
        "topics": build_topics(capture),
        "jumps": jumps,
        "resolutions": build_resolutions(capture),
        "demo": build_demo(demo_summary, trade_rows),
        "props_gate": build_props_gate(props),
        "notes": [
            "Every price, size and result below is copied verbatim from a committed source file listed in 'sources' (with its SHA-256). A null means the source did not carry the value — it is shown blank, never estimated.",
            "Jump causes are unverified by construction: the console links to the market record and the exchange-named settlement sources, plus a labelled web search. It never asserts what caused a move.",
            "History timestamps are epoch seconds in the capture; the chart's seconds/minutes/hours windows filter points relative to the newest point. Sparse windows are labelled sparse.",
            "Demo PnL is real demo-exchange evidence over a small settled sample; the demo summary's own gate line is reproduced verbatim. Paper/demo results are not evidence of profitability on any real account.",
        ],
    }


def _load_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _load_jsonl(path: Path) -> list[dict]:
    rows = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--capture", type=Path, default=DEFAULT_CAPTURE)
    ap.add_argument("--demo-summary", type=Path, default=DEFAULT_DEMO_SUMMARY)
    ap.add_argument("--demo-trades", type=Path, default=DEFAULT_DEMO_TRADES)
    ap.add_argument("--props", type=Path, default=DEFAULT_PROPS)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument(
        "--check", action="store_true",
        help="compare a fresh in-memory build with --out; never write; exit 1 if stale",
    )
    args = ap.parse_args(argv)

    capture = _load_json(args.capture) or {}
    source_meta = []
    for label, path in (
        ("kalshi_sports_capture", args.capture),
        ("demo_summary", args.demo_summary),
        ("demo_trades", args.demo_trades),
        ("props_board", args.props),
    ):
        source_meta.append(
            {
                "label": label,
                "file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                "sha256": sha256_file(path),
                "present": path.exists(),
            }
        )
    console = build_console(
        capture,
        _load_json(args.demo_summary),
        _load_jsonl(args.demo_trades),
        _load_json(args.props),
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        source_meta=source_meta,
    )
    out_name = (str(args.out.relative_to(ROOT)) if args.out.is_relative_to(ROOT)
                else str(args.out))
    if args.check:
        existing = _load_json(args.out)
        # Only the builder's own wall-clock stamp is allowed to differ. Every
        # source hash and derived value must match byte-for-byte as JSON data.
        expected = {k: v for k, v in console.items() if k != "generated_at"}
        actual = ({k: v for k, v in existing.items() if k != "generated_at"}
                  if isinstance(existing, dict) else None)
        if actual != expected:
            print(json.dumps({
                "ok": False,
                "error": "live console is stale; rerun scripts/build_live_console.py",
                "out": out_name,
                "committed_capture_generated_at": (existing.get("capture_generated_at")
                                                    if isinstance(existing, dict) else None),
                "fresh_capture_generated_at": console["capture_generated_at"],
            }), file=sys.stderr)
            return 1
        print(json.dumps({"ok": True, "out": out_name, "stale": False}))
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(console, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "out": out_name,
                "capture_data_class": console["capture_data_class"],
                "counts": console["counts"],
                "demo_trade_rows": console["demo"]["trade_rows_total"],
            },
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
