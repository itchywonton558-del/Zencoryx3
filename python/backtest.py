"""Backtest harness: replay settled trades through the gates and report
robustness (walk-forward folds, log-loss, luck sensitivity, disagreement).

Usage:  python python/backtest.py [strategy_id] [trades_jsonl_path]
Default trades file is data/trades.jsonl; the Kalshi paper strategy
(kalshi_jump_reversion_v2) records to data/paper_trades.jsonl instead.
"""
from __future__ import annotations
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from strategies import evaluate_gates, load_trades  # noqa: E402


def robustness_report(strategy_id: str, trades_path: str | None = None) -> dict:
    trades = load_trades(strategy_id, path=trades_path) if trades_path else load_trades(strategy_id)
    settled = [t for t in trades if t.get("settled")]
    rep = {"strategy_id": strategy_id, "settled": len(settled), "gates": evaluate_gates(strategy_id, trades)}
    # Aggregates skip rows without a numeric pnl_cents instead of raising:
    # a malformed row must never crash the daily report (it fails the gates
    # anyway via evaluate_gates).
    pnl_rows = [t for t in settled if isinstance(t.get("pnl_cents"), (int, float))]
    rep["settled_with_pnl"] = len(pnl_rows)
    if pnl_rows:
        rep["win_rate"] = sum(1 for t in pnl_rows if t["pnl_cents"] > 0) / len(pnl_rows)
        rep["net_pnl_cents"] = sum(t["pnl_cents"] for t in pnl_rows)
        rep["max_luck_z"] = max(abs(t.get("luck_z", 0)) for t in pnl_rows)
        rep["mean_disagreement"] = sum(t.get("disagreement", 0) for t in pnl_rows) / len(pnl_rows)
        # luck sensitivity: P&L if the luckiest 10% of bets are removed
        by_luck = sorted(pnl_rows, key=lambda t: abs(t.get("luck_z", 0)), reverse=True)
        cut = max(1, len(pnl_rows) // 10)
        rep["pnl_without_luckiest_10pct"] = sum(t["pnl_cents"] for t in by_luck[cut:])
    return rep


if __name__ == "__main__":
    sid = sys.argv[1] if len(sys.argv) > 1 else "kalshi_jump_reversion"
    path = sys.argv[2] if len(sys.argv) > 2 else None
    print(json.dumps(robustness_report(sid, path), indent=2))
