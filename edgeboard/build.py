"""Assemble docs/data/edge_board.json — the published edge board document.

Deterministic given its inputs (capture file + recorded replay inputs): same
inputs -> same rows, same verdicts. The document carries the frozen publish
rule, per-strategy gate verdicts, per-row measured edge vs the current ask,
and a source URL for every row.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Optional


def _now_str(now: Optional[datetime]) -> str:
    n = now or datetime.now(timezone.utc)
    if n.tzinfo is None:
        n = n.replace(tzinfo=timezone.utc)
    return n.strftime("%Y-%m-%dT%H:%M:%SZ")

from . import DATA_CLASS, SCHEMA, VERSION
from .capture import (DEFAULT_CAPTURE, FRESH_LIMIT_MINUTES, freshness,
                      load_capture, provenance_summary, sha256_file)
from .family import replay_family
from .signals import (MAX_SPREAD_CENTS, MIN_EV_CENTS, MIN_GRADED_FOR_EV,
                      signal_row)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_OUT = os.path.join(ROOT, "docs", "data", "edge_board.json")

FEE_SCHEDULE_URL = "https://kalshi.com/docs/kalshi-fee-schedule.pdf"
REQUIRED_LEAGUES = (
    ("nba", "NBA"),
    ("nfl", "NFL"),
    ("ncaaf", "NCAA football"),
    ("ncaab", "NCAA men's basketball"),
    ("ncaawb", "NCAA women's basketball"),
)

# The frozen publish rule. Changing these constants changes what the board is
# allowed to say; they are recorded verbatim in every generated document.
PUBLISH_RULE = {
    "capture_fresh_minutes": FRESH_LIMIT_MINUTES,
    "min_ev_cents": MIN_EV_CENTS,
    "min_graded_for_ev": MIN_GRADED_FOR_EV,
    "max_spread_cents": MAX_SPREAD_CENTS,
    "strategy": "G1-G5 all pass (promising) AND Bonferroni one-sided "
                "bootstrap lower bound > 0 (robust) over the whole tested "
                "family k",
    "row": "capture fresh, market active and undecided, close_time in the "
           "future, two-sided quote with spread <= max_spread_cents, entry "
           "ask size >= 1, measured EV at the current ask >= min_ev_cents; "
           "player props additionally require an exact verified DraftKings "
           "player/stat/line/side comparison (unavailable => blocked)",
    "verdicts": {
        "published": "row + strategy + price test all clear for exchange "
                     "research; never a DraftKings-qualified player-prop bet "
                     "while the DK gate is unavailable",
        "candidate": "row + price test clear, strategy promising but not yet "
                     "robust — watchlist only, NOT a bet",
        "blocked": "anything else, with blockers listed",
    },
}

DRAFTKINGS = {
    "status": "unavailable",
    "scope": "player props and any sportsbook-qualified bet",
    "price_column": None,
    "reason": "No verified DraftKings player-prop price has been matched to the "
              "exact player, stat, line and side of a captured prop. Existing "
              "DraftKings moneyline captures are different markets and are not "
              "substituted. The price stays blank and every prop signal carries "
              "draftkings_price_unverified rather than inventing a number.",
    "flag": "F-2 (flagged.json) — DraftKings player-prop price channel missing",
    "comparable_price_used": "the Kalshi ask of the entry side for exchange "
                             "research only; never represented as a DK price",
    "player_prop_blocker": "draftkings_price_unverified",
}

NOTES = [
    "Projection/research surface: 'published' rows clear the frozen exchange "
    "strategy gates and Bonferroni bound. They are not DraftKings-qualified "
    "player-prop bets; prop signals are blocked while that exact price is "
    "unavailable. See docs/edge-board.html.",
    "p_win is the strategy's POOLED win rate over graded replay trades "
    "(RECORDED-REPLAY data class) — a price comparison, not a per-market "
    "probability model. Per-market projection lives on the projections "
    "surface; this board never mixes the two.",
    "Three specs (eb_*) are post-hoc universe/threshold variants of "
    "marketlab specs chosen after seeing v1 results; their spec files say "
    "so. The Bonferroni k counts the whole family (marketlab 4 + edgeboard "
    "3), which is the only honest correction for that selection.",
    "DraftKings price column is blank by design (F-2). No row may claim to "
    "beat a DraftKings price until that exact feed exists; in particular, "
    "every player-prop signal is blocked with draftkings_price_unverified.",
    "No credentials are read by this build. No order is placed. Public "
    "market data only.",
]


def _summary_by_id(family: dict) -> dict:
    return {s["id"]: s for s in family["summaries"]}


def _strategy_block(spec: dict, summary: dict, expanded=None) -> dict:
    promo = summary.get("promotion") or {}
    return {
        "id": summary["id"],
        "title": summary.get("title") or spec.get("title"),
        "frozen_at": summary.get("frozen_at") or spec.get("frozen_at"),
        "spec_sha256": summary.get("spec_sha256"),
        "source_dir": ("edgeboard/specs" if spec["id"].startswith("eb_")
                       else "marketlab/specs"),
        "signal": spec.get("signal"),
        "thresholds": spec.get("thresholds"),
        "post_hoc_variant_note": spec.get("post_hoc_variant_note"),
        "n_trades": summary.get("n_trades"),
        "n_graded": summary.get("n_graded"),
        "n_open": summary.get("n_open"),
        "net_pnl_cents": summary.get("net_pnl_cents"),
        "staked_cents": summary.get("staked_cents"),
        "roi": summary.get("roi"),
        "win_rate": summary.get("win_rate"),
        "gates": summary.get("gates"),
        "promotion": promo,
        "expanded_topics": expanded,
    }


def _league_coverage(capture: dict, rows: list[dict]) -> list[dict]:
    """Coverage for every requested league; absence is visible, never inferred."""
    metadata = {entry.get("key"): entry for entry in capture.get("leagues") or []}
    coverage = []
    for key, label in REQUIRED_LEAGUES:
        selected = [row for row in rows if row.get("league") == key]
        series = []
        for item in (metadata.get(key) or {}).get("series") or []:
            series.append({
                "series_ticker": item.get("series_ticker") or item.get("ticker"),
                "exists": item.get("exists"),
                "http_status": item.get("http_status"),
            })
        sourced = bool(selected) and all(
            str(row.get("source_url") or "").startswith("https://")
            for row in selected
        )
        games = sum(1 for row in selected if row.get("kind") == "game")
        props = sum(1 for row in selected if row.get("kind") == "prop")
        shortfalls = [
            kind for kind, count in (("game", games), ("player_prop", props))
            if count == 0
        ]
        observed = (metadata.get(key) or {}).get("markets")
        if not isinstance(observed, int):
            observed = len(selected)
        status = (
            "OBSERVED" if sourced and not shortfalls
            else "PARTIAL" if sourced
            else "UNVERIFIED"
        )
        coverage.append({
            "league": key,
            "label": label,
            "capture_markets": observed,
            "selected_markets": len(selected),
            "games": games,
            "player_props": props,
            "published_rows": sum(1 for row in selected if row.get("verdict") == "published"),
            "series": series,
            "source_url": next(
                (row.get("source_url") for row in selected
                 if str(row.get("source_url") or "").startswith("https://")),
                None,
            ),
            "verified": status == "OBSERVED",
            "status": status,
            "coverage_shortfalls": shortfalls,
            "flag": (
                None if status == "OBSERVED"
                else "INCOMPLETE_SELECTED_COVERAGE:" + ",".join(shortfalls)
                if sourced
                else "NO_VERIFIED_MARKET_ROWS_IN_LATEST_CAPTURE"
            ),
        })
    return coverage


def build_document(capture_path: str = DEFAULT_CAPTURE,
                   family: Optional[dict] = None,
                   now=None) -> dict:
    """Build the edge-board document in memory (family injected in tests)."""
    evaluation_now = now or datetime.now(timezone.utc)
    if evaluation_now.tzinfo is None:
        evaluation_now = evaluation_now.replace(tzinfo=timezone.utc)
    capture = load_capture(capture_path)
    fresh = freshness(capture, now=evaluation_now)
    family = family if family is not None else replay_family()
    summaries = _summary_by_id(family)

    rows_out = []
    counts = {"markets": 0, "signals": 0, "published": 0, "candidates": 0,
              "blocked": 0, "no_signal": 0}
    for m in capture.get("markets") or []:
        counts["markets"] += 1
        signals = []
        # Evaluate every frozen spec against this row.
        for spec in family.get("specs") or []:
            res = signal_row(spec, summaries.get(spec["id"], {}), m, capture, fresh,
                             now=evaluation_now)
            if res is not None:
                signals.append(res)
        signals.sort(key=lambda r: r.get("spec_id") or "")
        for s in signals:
            counts["signals"] += 1
            counts[s.get("verdict") or "blocked"] = counts.get(
                s.get("verdict") or "blocked", 0) + 1
        if not signals:
            counts["no_signal"] += 1
        liq = (capture.get("liquidity") or {}).get(m.get("ticker"))
        hist = (capture.get("history") or {}).get(m.get("ticker")) or []
        rows_out.append({
            "ticker": m.get("ticker"),
            "event_ticker": m.get("event_ticker"),
            "league": m.get("league"),
            "kind": m.get("kind"),
            "title": m.get("title"),
            "yes_sub_title": m.get("yes_sub_title"),
            "status": m.get("status"),
            "close_time": m.get("close_time"),
            "occurrence_datetime": m.get("occurrence_datetime"),
            "quote": {
                "yes_bid": m.get("yes_bid"),
                "yes_ask": m.get("yes_ask"),
                "no_bid": m.get("no_bid"),
                "no_ask": m.get("no_ask"),
                "yes_bid_size": m.get("yes_bid_size"),
                "yes_ask_size": m.get("yes_ask_size"),
                "spread": m.get("spread"),
                "mid": m.get("mid"),
                "last_price": m.get("last_price"),
                "volume_24h": m.get("volume_24h"),
                "open_interest": m.get("open_interest"),
                "missing_fields": m.get("missing_fields"),
            },
            "liquidity": (None if not liq else {
                "best_bid": liq.get("best_bid"),
                "best_ask": liq.get("best_ask"),
                "spread": liq.get("spread"),
                "depth_yes": liq.get("depth_yes"),
                "depth_no": liq.get("depth_no"),
                "levels": liq.get("levels"),
                "source": liq.get("source"),
            }),
            "history_points": len(hist),
            "signals": signals,
            "verdict": (
                "published" if any(s["verdict"] == "published" for s in signals)
                else "candidate" if any(s["verdict"] == "candidate" for s in signals)
                else "blocked"),
            # Top-level source_url: the repo-wide row auditor
            # (scripts/verify_session_83f3916d.py) reads source_url/source_link/url
            # per row; `source` stays the structured provenance object.
            "source_url": m.get("api_market_url"),
            "source": {
                "api_market_url": m.get("api_market_url"),
                "api_event_url": m.get("api_event_url"),
                "capture_generated_at": capture.get("generated_at"),
                "capture_sha256": sha256_file(capture_path),
            },
        })
    rows_out.sort(key=lambda r: (str(r.get("league") or ""),
                                 str(r.get("ticker") or "")))

    strategies_out = []
    for spec in family.get("specs") or []:
        s = summaries.get(spec["id"])
        if s:
            strategies_out.append(_strategy_block(
                spec, s,
                (family.get("expanded_topics") or {}).get(spec["id"])))

    coverage = _league_coverage(capture, rows_out)
    published_rows = [r for r in rows_out if r["verdict"] == "published"]
    candidate_rows = [r for r in rows_out if r["verdict"] == "candidate"]
    prop_rows = [r for r in rows_out if r.get("kind") == "prop"]

    return {
        "schema": SCHEMA,
        "version": VERSION,
        "data_class": DATA_CLASS,
        "generated_at": _now_str(evaluation_now),
        "capture": {
            "path": os.path.relpath(capture_path, ROOT),
            "generated_at": capture.get("generated_at"),
            "data_class": capture.get("data_class"),
            "sha256": sha256_file(capture_path),
            "freshness": fresh,
            "provenance": provenance_summary(capture),
            "exchange": capture.get("exchange"),
        },
        "replay": {
            "data_class": "RECORDED-REPLAY",
            "k_strategies": family.get("k"),
            "inputs": family.get("inputs"),
            "series_stats": family.get("series_stats"),
            "expanded_topics": family.get("expanded_topics"),
        },
        "fee_schedule_url": FEE_SCHEDULE_URL,
        "publish_rule": PUBLISH_RULE,
        "draftkings": DRAFTKINGS,
        "league_coverage": coverage,
        "totals": {
            "markets_evaluated": counts["markets"],
            "player_props_evaluated": len(prop_rows),
            "player_props_published": sum(
                1 for row in prop_rows if row.get("verdict") == "published"),
            "required_leagues": len(REQUIRED_LEAGUES),
            "leagues_with_sourced_markets": sum(
                1 for row in coverage
                if str(row.get("source_url") or "").startswith("https://")),
            "leagues_with_complete_selected_coverage": sum(
                1 for row in coverage if row.get("verified") is True),
            "leagues_partial": sum(1 for row in coverage if row.get("status") == "PARTIAL"),
            "leagues_unverified": sum(
                1 for row in coverage if row.get("status") == "UNVERIFIED"),
            "signals_fired": counts["signals"],
            "published_rows": len(published_rows),
            "candidate_rows": len(candidate_rows),
            "rows_without_signal": counts["no_signal"],
            "strategies": len(strategies_out),
            "strategies_promising": sum(
                1 for s in strategies_out
                if (s.get("promotion") or {}).get("promising")),
            "strategies_robust": sum(
                1 for s in strategies_out
                if (s.get("promotion") or {}).get("robust_to_multiple_testing")),
        },
        "strategies": strategies_out,
        "rows": rows_out,
        "notes": NOTES,
    }


def write_document(doc: dict, out_path: str = DEFAULT_OUT) -> str:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=False, ensure_ascii=False)
        fh.write("\n")
    return out_path


def build(capture_path: str = DEFAULT_CAPTURE, out_path: str = DEFAULT_OUT,
          family: Optional[dict] = None, now=None) -> dict:
    doc = build_document(capture_path=capture_path, family=family, now=now)
    write_document(doc, out_path)
    return doc
