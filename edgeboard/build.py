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
           "ask size >= 1, measured EV at the current ask >= min_ev_cents",
    "verdicts": {
        "published": "row + strategy + price test all clear — the only rows "
                     "that may be treated as bets",
        "candidate": "row + price test clear, strategy promising but not yet "
                     "robust — watchlist only, NOT a bet",
        "blocked": "anything else, with blockers listed",
    },
}

DRAFTKINGS = {
    "status": "unavailable",
    "price_column": None,
    "reason": "No verified DraftKings price feed exists in this repository: "
              "the DK probe channels (data/strategy_lab/dk_probe.json, "
              "supabase relay) recorded 429s / unreachable endpoints and "
              "never a both-sides price for a live line. The column stays "
              "blank rather than inventing a number.",
    "flag": "F-2 (flagged.json) — DraftKings price channel missing",
    "comparable_price_used": "the Kalshi ask of the entry side, from the "
                             "observed capture (this board's price test)",
}

NOTES = [
    "Projection surface: rows here are measurements, not bets, except "
    "'published' rows which additionally require the frozen strategy gates "
    "and the Bonferroni robustness bound. See docs/edge-board.html.",
    "p_win is the strategy's POOLED win rate over graded replay trades "
    "(RECORDED-REPLAY data class) — a price comparison, not a per-market "
    "probability model. Per-market projection lives on the projections "
    "surface; this board never mixes the two.",
    "Three specs (eb_*) are post-hoc universe/threshold variants of "
    "marketlab specs chosen after seeing v1 results; their spec files say "
    "so. The Bonferroni k counts the whole family (marketlab 4 + edgeboard "
    "3), which is the only honest correction for that selection.",
    "DraftKings price column is blank by design (F-2). No row may claim to "
    "beat a DraftKings price until that feed exists.",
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


def build_document(capture_path: str = DEFAULT_CAPTURE,
                   family: Optional[dict] = None,
                   now=None) -> dict:
    """Build the edge-board document in memory (family injected in tests)."""
    capture = load_capture(capture_path)
    fresh = freshness(capture, now=now)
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
            res = signal_row(spec, summaries.get(spec["id"], {}), m, capture, fresh)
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

    published_rows = [r for r in rows_out if r["verdict"] == "published"]
    candidate_rows = [r for r in rows_out if r["verdict"] == "candidate"]

    return {
        "schema": SCHEMA,
        "version": VERSION,
        "data_class": DATA_CLASS,
        "generated_at": _now_str(now),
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
        "totals": {
            "markets_evaluated": counts["markets"],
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
