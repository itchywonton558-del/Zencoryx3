"""Strategy framework: frozen pre-registration, validation gates, paper trades.

A strategy may place demo trades ONLY after passing every gate in
docs/HYPOTHESIS.md. Gates are computed from settled trade history — no gate
can be waived by hand.
"""
from __future__ import annotations
import json, math, os, time
from typing import Any, Optional

STRATEGY_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "strategies")
TRADES_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "trades.jsonl")


def load_strategy(strategy_id: str) -> dict:
    with open(os.path.join(STRATEGY_DIR, f"{strategy_id}.json")) as f:
        return json.load(f)


def log_trade(trade: dict, path: str = TRADES_PATH) -> None:
    trade.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(trade) + "\n")


def load_trades(strategy_id: Optional[str] = None, path: str = TRADES_PATH) -> list:
    if not os.path.exists(path):
        return []
    rows = [json.loads(l) for l in open(path)]
    return [r for r in rows if strategy_id is None or r.get("strategy_id") == strategy_id]


def _log_loss(probs: list, outcomes: list) -> float:
    eps = 1e-9
    return -sum(o * math.log(max(p, eps)) + (1 - o) * math.log(max(1 - p, eps))
                for p, o in zip(probs, outcomes)) / max(len(probs), 1)


def evaluate_gates(strategy_id: str, trades: Optional[list] = None) -> dict:
    """Return gate results. All must pass for the strategy to trade."""
    s = load_strategy(strategy_id)
    trades = trades if trades is not None else load_trades(strategy_id)
    settled = [t for t in trades if t.get("settled")]
    n = len(settled)
    gates = {}

    # G1 pre-registration frozen before first bet
    first_bet = min((t["ts"] for t in trades), default=None)
    gates["pre_registered"] = bool(s.get("frozen_at")) and (first_bet is None or s["frozen_at"] <= first_bet)

    # G2 out-of-sample log-loss vs market prior
    if n >= s["gates"]["min_settled_bets"]:
        probs = [t["model_prob"] for t in settled]
        outs = [1 if t["outcome"] == "YES" else 0 for t in settled]
        mkt = [t["market_prob"] for t in settled]
        gates["oos_log_loss"] = _log_loss(probs, outs) < _log_loss(mkt, outs)
    else:
        gates["oos_log_loss"] = False

    # G3 walk-forward stability (4 folds)
    if n >= 40:
        ordered = sorted(settled, key=lambda t: t["ts"])
        folds = [ordered[i*n//4:(i+1)*n//4] for i in range(4)]
        fold_pnl = [sum(t["pnl_cents"] for t in f) for f in folds]
        total = sum(fold_pnl) or 1
        gates["walk_forward"] = sum(1 for p in fold_pnl if p > 0) >= 3 and max(fold_pnl) / total <= 0.4
    else:
        gates["walk_forward"] = False

    # G4 multiple-testing correction (Bonferroni across all strategies in dir)
    all_ids = [f[:-5] for f in os.listdir(STRATEGY_DIR) if f.endswith(".json")]
    # No valid clustered/null-resampling test implemented: do not fabricate a p-value.
    gates["multiple_testing"] = False
    gates["independent_oos_evidence"] = False

    # G5 luck z-score within noise band
    gates["luck_band"] = all(abs(t.get("luck_z", float("inf"))) < 2 for t in settled) if settled else False

    # G6 estimator disagreement within tolerance
    gates["disagreement"] = all(t.get("disagreement", float("inf")) <= s["thresholds"]["max_disagreement"] for t in settled) if settled else False

    # G7 paper-trade probation: >=30 demo trades, positive net after fees
    gates["probation"] = n >= 30 and sum(t["pnl_cents"] for t in settled) > 0

    gates["all_pass"] = all(gates.values())
    gates["settled_bets"] = n
    gates["net_pnl_cents"] = sum(t["pnl_cents"] for t in settled)
    return gates


def maybe_trade(strategy_id: str, signal: dict, client: Any = None) -> dict:
    """Place a demo trade only if gates pass and signal clears thresholds.
    signal: {ticker, side, model_prob, market_prob, disagreement, luck_z, count, price_cents}"""
    s = load_strategy(strategy_id)
    gates = evaluate_gates(strategy_id)
    if not gates["all_pass"]:
        return {"placed": False, "reason": "gates not passed", "gates": gates}
    if signal["disagreement"] > s["thresholds"]["max_disagreement"]:
        return {"placed": False, "reason": "disagreement too high"}
    if abs(signal["luck_z"]) >= 2:
        return {"placed": False, "reason": "luck outside noise band"}
    edge = signal["model_prob"] - signal["market_prob"]
    if edge < s["thresholds"]["min_edge"]:
        return {"placed": False, "reason": "edge below threshold"}
    if client is None:
        return {"placed": False, "reason": "no client (dry run)"}
    resp = client.place_order(signal["ticker"], "bid", signal["count"], signal["price_cents"])
    log_trade({"strategy_id": strategy_id, "ticker": signal["ticker"],
               "model_prob": signal["model_prob"], "market_prob": signal["market_prob"],
               "disagreement": signal["disagreement"], "luck_z": signal["luck_z"],
               "order": resp, "settled": False, "pnl_cents": 0})
    return {"placed": True, "order": resp}
