"""Backtest harness: replay settled trades through the gates and report
robustness (walk-forward folds, log-loss, luck sensitivity, disagreement)."""
from __future__ import annotations
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from strategies import evaluate_gates, load_trades  # noqa: E402


def robustness_report(strategy_id: str) -> dict:
    trades = load_trades(strategy_id)
    settled = [t for t in trades if t.get("settled")]
    rep = {"strategy_id": strategy_id, "settled": len(settled), "gates": evaluate_gates(strategy_id, trades)}
    # Unknown luck/disagreement is not evidence of zero luck or agreement.
    if settled and all(isinstance(t.get("luck_z"), (int, float)) and
                       isinstance(t.get("disagreement"), (int, float)) for t in settled):
        rep["win_rate"] = sum(1 for t in settled if t["pnl_cents"] > 0) / len(settled)
        rep["net_pnl_cents"] = sum(t["pnl_cents"] for t in settled)
        rep["max_luck_z"] = max(abs(t.get("luck_z", 0)) for t in settled)
        rep["mean_disagreement"] = sum(t.get("disagreement", 0) for t in settled) / len(settled)
        # luck sensitivity: P&L if the luckiest 10% of bets are removed
        by_luck = sorted(settled, key=lambda t: abs(t.get("luck_z", 0)), reverse=True)
        cut = max(1, len(settled) // 10)
        rep["pnl_without_luckiest_10pct"] = sum(t["pnl_cents"] for t in by_luck[cut:])
    return rep


if __name__ == "__main__":
    sid = sys.argv[1] if len(sys.argv) > 1 else "kalshi_jump_reversion"
    print(json.dumps(robustness_report(sid), indent=2))
