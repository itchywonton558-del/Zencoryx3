"""Freeze pre-registration files for every strategy that passed all gates on the
latest backtest, publishing each hash to the tamper-evident ledger BEFORE any
bet is placed (user requirement: freeze signal, thresholds, universe, and the
exact settlement rule per strategy before its first bet).

Run once after a backtest run:  .venv/bin/python scripts/freeze_strategies.py
Idempotent: identical specs report 'already frozen'.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.strategy.backtest import default_spec  # noqa: E402
from src.strategy.ledger import Ledger  # noqa: E402
from src.strategy.pre_registration import freeze  # noqa: E402

BACKTEST_PATH = "data/backtest_report.json"
LEDGER_PATH = "ledger/picks.jsonl"

SETTLEMENT_RULE = (
    "Kalshi contract settles YES iff the official final result meets the "
    "market condition (official league final stats / final score only). "
    "Our outcome column mirrors that rule: outcome=1 iff the player cleared "
    "the posted line (or the backed side won). One settlement row per game: "
    "date, teams, final score, quarter scores."
)

SIGNALS = {
    "value_edge_v1": "Both estimators agree on side of line; worst-of-pair "
                     "probability exceeds devigged market price by >= edge",
    "streak_9of10": "Player cleared the line in >=9 of last 10 games; both "
                    "estimators agree; edge >= threshold on the shaded streak price",
    "market_anchored_blend": "p = w*model + (1-w)*market, w fit by rolling OOS "
                             "log-loss grid on train folds only; bet when "
                             "p_side - price >= edge",
    "totals_ppp": "total = possessions x PPP; P(over) from normal residuals "
                  "with train-measured signed sd; bet when edge >= threshold",
    "home_court_pinned": "Home-win probability pinned to measured train-window "
                         "home-win rate (never freely fit); bet when pinned "
                         "rate beats devigged market by >= edge",
    "rest_travel": "Base estimate plus FROZEN rest/B2B/3-in-4/travel "
                   "adjustments measured on train; edge >= threshold",
    "minutes_redistribution": "p = market price + frozen beta * projected "
                              "minutes shift (market slow to rotation news); "
                              "estimator agreement required; edge >= threshold",
}

UNIVERSES = {
    "value_edge_v1": "NBA/NFL/NCAAB/NCAAF player props + game winners, "
                     "liquidity >= 2% of top-of-book depth",
    "streak_9of10": "Player props only, streak_hits >= 9",
    "market_anchored_blend": "All prop/winner rows with market quote",
    "totals_ppp": "Game totals (all four leagues)",
    "home_court_pinned": "Game winners (all four leagues)",
    "rest_travel": "All rows with rest/travel features present",
    "minutes_redistribution": "Player props on the injury/rotation report "
                              "with |minutes_shift| >= min_shift",
}


def main() -> int:
    with open(BACKTEST_PATH) as f:
        report = json.load(f)
    ledger = Ledger(LEDGER_PATH)
    results = {}
    for sid, res in sorted(report.items()):
        if not isinstance(res, dict) or not res.get("validation", {}).get("passed"):
            results[sid] = "skipped (gates not passed)"
            continue
        spec = default_spec(sid)
        spec.update({
            "hypothesis_ref": f"docs/HYPOTHESIS.md#{sid}",
            "signal": SIGNALS.get(sid, spec.get("signal", sid)),
            "universe": UNIVERSES.get(sid, "as declared in signal"),
            "settlement_rule": SETTLEMENT_RULE,
            "created_utc": dt.datetime.now(dt.timezone.utc)
                           .strftime("%Y-%m-%dT%H:%M:%SZ"),
            "author": "arena-1936f527",
            "sizing": spec.get("sizing",
                               {"pct_equity": 0.02, "max_usd": 50.0,
                                "max_contracts": 200}),
            "tuning_note": "Thresholds tuned on the SIMULATED sandbox fixture "
                           "during research (pre-freeze). Frozen now, before "
                           "first bet; must re-pass all gates on official data "
                           "before any LIVE publication.",
            "backtest_snapshot": {
                "n_bets": res.get("n_bets"),
                "roi": res.get("metrics", {}).get("roi"),
                "data_mode": "SIMULATED",
            },
        })
        results[sid] = freeze(spec, ledger)
    print(json.dumps(results, indent=2, default=str))
    ok = ledger.verify()
    print("ledger verify:", ok)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
