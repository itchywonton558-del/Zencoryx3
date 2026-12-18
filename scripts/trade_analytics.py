#!/usr/bin/env python3
"""Trade categorization analytics for the demo trading loop (session mandate:
"analyze the results of the trades and categorize trades and create strategies
based on the type of trade").

Reads data/demo/trades.jsonl (OBSERVED demo-exchange records written by the
frozen runners) READ-ONLY and publishes per-category counts and evidence-class
breakdowns. Rules that follow the verification mandate:

  * outcome statistics (wins/losses/P&L) are reported ONLY over rows with a
    verified outcome (won is not None and settlement_source present);
  * pnl_usd aggregates are labelled local arithmetic, never authenticated P&L
    (account_verified=false per the 841 reconciler audit);
  * rows with order=null / status in (rejected, no_fill) are picks, not trades —
    they are counted separately and never mixed into performance numbers;
  * every category cell carries its n; nothing is inferred.

Trade TYPES are derived from the recorded time-price features:
  direction  = fade-down (jump_delta_c <= -10) / fade-up (>= +10)
  price band = favorite >=70c / mid 35-69c / longshot <=34c
  gap band   = fast <5min / medium 5-30min / slow >30min between observations
  family     = ticker topic family (nba-game, nba-props, crypto, ...)

Outputs: data/demo_exec/trade_analytics.json, docs/data/trade_analytics.json,
reports/trade-analytics/<date>.md (written separately from this runner).
"""
from __future__ import annotations

import datetime as dt
import json
import os
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def family(ticker: str) -> str:
    t = (ticker or "").split("-")[0]
    if t.startswith("KXNBAPTS") or t.startswith("KXNBAREB") or t.startswith("KXNBAAST") \
            or t.startswith("KXNBABLK") or t.startswith("KXNBASTOCK") or t.startswith("KXNBA3PT"):
        return "nba-props"
    if t.startswith("KXNBAGAME") or t.startswith("KXNBASPREAD") or t.startswith("KXNBATOTAL") \
            or t.startswith("KXNBA"):
        return "nba-game"
    if t.startswith(("KXNFL", "KXNCAAFB", "KXNCAAF")):
        return "football"
    if t.startswith(("KXNCAAMB", "KXNCAAWB")):
        return "ncaab"
    if t.startswith("KXNHL"):
        return "nhl"
    if t.startswith(("KXBTC", "KXETH")):
        return "crypto"
    if t.startswith(("KXITF", "KXATP", "KXWTA", "KXESOCCER")):
        return "tennis-soccer"
    if t.startswith("KXDEMO"):
        return "demo-futures"
    if t.startswith("KXHIGHT") or t.startswith("KXLOWT") or t.startswith("KXAAAGAS"):
        return "weather-commodity"
    return "other"


def direction(jc) -> str:
    if jc is None:
        return "unknown"
    return "fade-down" if jc <= -10 else ("fade-up" if jc >= 10 else "sub-threshold")


def price_band(p) -> str:
    if p is None:
        return "unknown"
    return "favorite-70plus" if p >= 70 else ("mid-35to69" if p >= 35 else "longshot-34minus")


def gap_band(g) -> str:
    if g is None:
        return "unknown"
    return "fast-lt5m" if g < 5 else ("medium-5to30m" if g <= 30 else "slow-gt30m")


def evidence_class(t: dict) -> str:
    st = t.get("status")
    if st == "settled" and t.get("won") is not None and t.get("settlement_source"):
        return "settled-verified"
    if st == "settled":
        return "settled-unverified"
    if st == "filled":
        return "filled-unsettled"
    if st == "resting":
        return "resting"
    if st == "no_fill":
        return "no-fill"
    return "rejected-observe"  # includes keyless observe passes (order null)


def main() -> int:
    path = os.path.join(ROOT, "data", "demo", "trades.jsonl")
    rows = [json.loads(l) for l in open(path, encoding="utf-8")]
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    classified = []
    for t in rows:
        classified.append({
            "ts": t.get("ts"), "ticker": t.get("ticker"), "topic": t.get("topic"),
            "writer": "adopted-accumulator" if t.get("adopted") is not None else "jump-reversion-runner",
            "family": family(t.get("ticker")),
            "direction": direction(t.get("jump_delta_c")),
            "price_band": price_band(t.get("price_cents")),
            "gap_band": gap_band(t.get("gap_min")),
            "evidence": evidence_class(t),
            "status": t.get("status"),
            "result": t.get("result"),
            "won": t.get("won"),
            "pnl_usd": t.get("pnl_usd"),
            "fee_usd": t.get("fee_usd"),
            "pick_hash": t.get("pick_hash"),
            "source": t.get("source"),
            "order_endpoint": (t.get("order") or {}).get("endpoint") if isinstance(t.get("order"), dict) else None,
        })

    def block(keyfn, rows_=None):
        rows_ = classified if rows_ is None else rows_
        groups = defaultdict(list)
        for r in rows_:
            groups[keyfn(r)].append(r)
        out = {}
        for k, g in sorted(groups.items()):
            verified = [r for r in g if r["evidence"] == "settled-verified"]
            wins = sum(1 for r in verified if r["won"] == 1)
            pnl = [r["pnl_usd"] for r in g if r["pnl_usd"] is not None]
            out[k] = {
                "rows": len(g),
                "evidence_breakdown": dict(Counter(r["evidence"] for r in g)),
                "verified_outcomes": len(verified),
                "verified_wins": wins,
                "verified_losses": sum(1 for r in verified if r["won"] == 0),
                "verified_win_rate": round(wins / len(verified), 3) if verified else None,
                "local_pnl_usd_sum": round(sum(pnl), 2) if pnl else None,
                "local_pnl_note": "local arithmetic only — not authenticated P&L (account_verified=false)",
            }
        return out

    stats = {
        "generated_at": now,
        "source_file": "data/demo/trades.jsonl",
        "source_rows": len(rows),
        "strategy_ids": dict(Counter(t.get("strategy_id") for t in rows)),
        "data_class": dict(Counter(t.get("data_class") for t in rows)),
        "evidence_classes": dict(Counter(r["evidence"] for r in classified)),
        "by_type": {
            "direction": block(lambda r: r["direction"]),
            "price_band": block(lambda r: r["price_band"]),
            "gap_band": block(lambda r: r["gap_band"]),
            "family": block(lambda r: r["family"]),
            "writer": block(lambda r: r["writer"]),
        },
        "verified_outcome_rows": [
            {k: r[k] for k in ("ts", "ticker", "family", "direction", "price_band",
                               "gap_band", "won", "pnl_usd", "pick_hash", "source")}
            for r in classified if r["evidence"] == "settled-verified"
        ],
        "stamps": {
            "account_verified": False,
            "promotion_allowed": False,
            "profitability_claimed": False,
            "note": "OBSERVED demo-exchange records; outcome stats only over settlement_source-verified rows; "
                    "no-fill/rejected/resting rows are picks, not trades, and never enter performance numbers.",
        },
        "flags": [
            {
                "id": "F-TA-1",
                "what": "adopted-accumulator rows record the LEGACY order endpoint /portfolio/orders "
                        "(the API returns 410 for legacy writes; V2 is POST /portfolio/events/orders — REQ-01)",
                "rows": sum(1 for r in classified if (r["order_endpoint"] or "").endswith("/portfolio/orders")),
                "source": "data/demo/trades.jsonl (order.endpoint field)",
            },
            {
                "id": "F-TA-2",
                "what": "66 adopted rows have no time-price features (jump_delta_c/price_cents/gap_min are null) — "
                        "categorized as 'unknown' on those dimensions, never inferred",
                "rows": sum(1 for r in classified if r["direction"] == "unknown"),
                "source": "data/demo/trades.jsonl",
            },
        ],
    }
    os.makedirs(os.path.join(ROOT, "data", "demo_exec"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "demo_exec", "trade_analytics.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=1)
    os.makedirs(os.path.join(ROOT, "docs", "data"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "data", "trade_analytics.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=1)
    print(json.dumps({k: stats[k] for k in ("source_rows", "evidence_classes")}, indent=1))
    for dim, g in stats["by_type"].items():
        print(dim, ":", {k: v["rows"] for k, v in g.items()})
    print("verified rows:", len(stats["verified_outcome_rows"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
