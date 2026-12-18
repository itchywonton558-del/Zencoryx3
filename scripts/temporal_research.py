#!/usr/bin/env python3
"""Evaluate the frozen S4 time/price hypothesis using archived Kalshi demo evidence.

The report is deliberately fail-closed: only same-ticker, pre-close, two-sided quotes matched
with a finalized YES/NO exchange result are eligible. It never calls the network or places orders.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "docs/data/kalshi_sports.json"
DEFAULT_OUTPUT = ROOT / "docs/data/temporal_research.json"
STRATEGY_ID = "S4_kalshi_preclose_momentum_60m"
MAX_STALENESS_SECONDS = 300
MIN_HELDOUT_TRADES = 200
MIN_HELDOUT_EVENTS = 100
MIN_LEAGUE_TRADES = 25


def _epoch(value: Any) -> int | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return None
        return int(dt.timestamp())
    except (ValueError, OverflowError):
        return None


def _valid_price(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value) and 0 < value < 1


def _asof(points: list[dict[str, Any]], cutoff: int) -> dict[str, Any] | None:
    eligible = [
        p for p in points
        if isinstance(p.get("t"), int)
        and p["t"] <= cutoff
        and _valid_price(p.get("bid"))
        and _valid_price(p.get("ask"))
        and p["bid"] <= p["ask"]
    ]
    if not eligible:
        return None
    point = max(eligible, key=lambda p: p["t"])
    if cutoff - point["t"] > MAX_STALENESS_SECONDS:
        return None
    return point


def _roi(trades: list[dict[str, Any]]) -> float | None:
    if not trades:
        return None
    cost = sum(t["entry_price"] for t in trades)
    return sum(t["gross_pnl_per_contract"] for t in trades) / cost if cost else None


def _cluster_bootstrap_low(trades: list[dict[str, Any]], *, iterations: int = 2000) -> float | None:
    """Percentile lower 95% bound, resampling whole events (not correlated market rows)."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for trade in trades:
        grouped.setdefault(trade["event_ticker"] or trade["ticker"], []).append(trade)
    groups = list(grouped.values())
    if len(groups) < 10:
        return None
    rng = random.Random(20261218)
    estimates: list[float] = []
    for _ in range(iterations):
        sample = [group for _ in groups for group in [rng.choice(groups)]]
        flat = [trade for group in sample for trade in group]
        value = _roi(flat)
        if value is not None:
            estimates.append(value)
    if not estimates:
        return None
    estimates.sort()
    return round(estimates[max(0, math.floor(0.05 * len(estimates)) - 1)], 6)


def evaluate(document: dict[str, Any], source_sha256: str) -> dict[str, Any]:
    captured_at = document.get("generated_at")
    is_live = document.get("data_class") == "LIVE" and document.get("environment") == "demo"
    results: list[dict[str, Any]] = []
    history = document.get("history") if isinstance(document.get("history"), dict) else {}

    for resolution in document.get("resolutions") or []:
        ticker = resolution.get("ticker")
        result = resolution.get("result")
        close_ts = _epoch(resolution.get("close_time"))
        settle_ts = _epoch(resolution.get("settlement_ts"))
        if not is_live or not isinstance(ticker, str) or result not in {"yes", "no"}:
            continue
        if resolution.get("status") not in {"finalized", "settled"} or close_ts is None or settle_ts is None:
            continue
        if settle_ts < close_ts:
            continue
        points = history.get(ticker)
        if not isinstance(points, list):
            continue
        # Both reference and entry quotes are strictly before close; use only the same market.
        old = _asof(points, close_ts - 2 * 3600)
        entry = _asof(points, close_ts - 3600)
        if old is None or entry is None or entry["t"] <= old["t"]:
            continue
        old_mid = (old["bid"] + old["ask"]) / 2
        entry_mid = (entry["bid"] + entry["ask"]) / 2
        move = entry_mid - old_mid
        side: str | None = None
        if move >= 0.05 and entry["ask"] <= 0.80:
            side = "YES"
            entry_price = entry["ask"]
            won = result == "yes"
        elif move <= -0.05 and (1 - entry["bid"]) <= 0.80:
            side = "NO"
            entry_price = round(1 - entry["bid"], 6)
            won = result == "no"
        else:
            continue
        pnl = (1 - entry_price) if won else -entry_price
        results.append({
            "ticker": ticker,
            "event_ticker": resolution.get("event_ticker"),
            "league": resolution.get("league"),
            "title": resolution.get("title"),
            "side": side,
            "signal_move": round(move, 6),
            "entry_timestamp": datetime.fromtimestamp(entry["t"], timezone.utc).isoformat().replace("+00:00", "Z"),
            "entry_price": round(entry_price, 6),
            "result": result,
            "won": won,
            "gross_pnl_per_contract": round(pnl, 6),
            "settlement_timestamp": resolution.get("settlement_ts"),
            "source_url": resolution.get("api_market_url"),
        })

    results.sort(key=lambda row: (row.get("settlement_timestamp") or "", row["ticker"]))
    split = math.floor(0.70 * len(results))
    development, heldout = results[:split], results[split:]
    heldout_events = len({row.get("event_ticker") or row["ticker"] for row in heldout})
    league_counts: dict[str, int] = {}
    for row in heldout:
        league_counts[row.get("league") or "unknown"] = league_counts.get(row.get("league") or "unknown", 0) + 1
    roi = _roi(heldout)
    ci_low = _cluster_bootstrap_low(heldout)
    gates = [
        {"id": "G-LIVE", "pass": is_live, "detail": "input is explicitly classified LIVE demo data" if is_live else "input is not LIVE demo data"},
        {"id": "G-N", "pass": len(heldout) >= MIN_HELDOUT_TRADES, "detail": f"held-out trades {len(heldout)} / required {MIN_HELDOUT_TRADES}"},
        {"id": "G-EVENTS", "pass": heldout_events >= MIN_HELDOUT_EVENTS, "detail": f"held-out independent events {heldout_events} / required {MIN_HELDOUT_EVENTS}"},
        {"id": "G-LEAGUES", "pass": sum(1 for count in league_counts.values() if count >= MIN_LEAGUE_TRADES) >= 3, "detail": f"leagues with at least {MIN_LEAGUE_TRADES} held-out trades: {sum(1 for count in league_counts.values() if count >= MIN_LEAGUE_TRADES)} / required 3"},
        {"id": "G-BOOTSTRAP", "pass": ci_low is not None and ci_low > 0, "detail": "event-cluster bootstrap lower 95% ROI bound must be positive; unavailable is fail"},
        {"id": "G-COSTS", "pass": False, "detail": "fees, executable slippage and queue/partial-fill effects are not verified; gross result is insufficient"},
    ]
    ready = all(gate["pass"] for gate in gates)
    return {
        "generated_at": captured_at,
        "strategy_id": STRATEGY_ID,
        "preregistration": "PRE_REGISTRATIONS/S4-kalshi-preclose-momentum.md",
        "status": "READY_FOR_REVIEW" if ready else "BLOCKED",
        "publishable_as_bet": False,
        "orders_authorized": False,
        "input": {
            "path": "docs/data/kalshi_sports.json",
            "data_class": document.get("data_class"),
            "environment": document.get("environment"),
            "source_generated_at": captured_at,
            "sha256": source_sha256,
        },
        "protocol": {
            "signal": "At T-60m, compare recorded YES midpoint with T-120m; momentum >= +$0.05 buys YES at ask, <= -$0.05 buys NO at 1-YES-bid; quote staleness <=300s; entry price <=$0.80.",
            "settlement": "Exchange finalized YES/NO result for the same market ticker; gross P&L only, one contract, no fees.",
            "chronological_split": "earliest 70% development, latest 30% held-out; fixed frozen parameters; no tuning",
            "ineligible_rows": "missing same-ticker history, missing two-sided quote, stale quote, non-final/unknown outcome, missing timestamps, or post-close data",
        },
        "counts": {
            "resolved_markets": len(document.get("resolutions") or []),
            "same_ticker_quote_histories": sum(1 for r in document.get("resolutions") or [] if r.get("ticker") in history),
            "candidate_trades": len(results),
            "development_trades": len(development),
            "heldout_trades": len(heldout),
            "heldout_events": heldout_events,
            "heldout_by_league": dict(sorted(league_counts.items())),
        },
        "heldout_metrics": {
            "win_rate": round(sum(1 for row in heldout if row["won"]) / len(heldout), 6) if heldout else None,
            "gross_roi": round(roi, 6) if roi is not None else None,
            "gross_pnl_per_contract_sum": round(sum(row["gross_pnl_per_contract"] for row in heldout), 6),
            "event_cluster_bootstrap_roi_lower_95": ci_low,
            "fees_included": False,
        },
        "gates": gates,
        "trades": results,
        "source": "https://external-api.demo.kalshi.co/trade-api/v2",
        "limitations": [
            "This is an offline research audit, not a backtest claim unless every gate passes.",
            "Selection is limited to markets that the capture tracked while open; survivorship and volume-selection bias remain.",
            "A static-site quote archive is not an order-book replay and cannot establish fillability.",
            "Current data may have zero matched resolved tickers; no row is fabricated to fill the sample.",
            "No DraftKings odds are used or imputed.",
        ],
    }


def build(input_path: Path = DEFAULT_INPUT, output_path: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    raw = input_path.read_bytes()
    doc = json.loads(raw)
    report = evaluate(doc, hashlib.sha256(raw).hexdigest())
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = build(args.input, args.output)
    print(f"{report['status']}: {report['counts']['candidate_trades']} trades; "
          f"{sum(g['pass'] for g in report['gates'])}/{len(report['gates'])} gates; "
          f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
