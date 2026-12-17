import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from tools.evaluate_strategy import brier, clustered_roi_interval, evaluate, load_rows


def row(day, profit, outcome=1, model_p=0.7, market_p=0.5):
    placed = datetime.fromisoformat(day + "T12:00:00+00:00")
    return {
        "strategy_id": "unit-test",
        "_day": day,
        "_placed": placed,
        "_market_p": market_p,
        "_close_p": market_p + 0.02,
        "model_p": model_p,
        "outcome": outcome,
        "settlement": "win" if outcome == 1 else "loss",
        "stake": 1.0,
        "net_profit": profit,
    }


class EvaluationTests(unittest.TestCase):
    def test_brier_score(self):
        self.assertAlmostEqual(brier([0.8, 0.2], [1, 0]), 0.04)

    def test_clustered_roi_bootstrap_is_reproducible(self):
        rows = [row("2026-01-01", 1), row("2026-01-02", -1), row("2026-01-03", 1)]
        first = clustered_roi_interval(rows, 1000, 11)
        second = clustered_roi_interval(rows, 1000, 11)
        self.assertEqual(first, second)
        self.assertLessEqual(first[0], first[1])

    def test_evaluation_fails_closed_on_small_sample(self):
        rows = [row("2026-01-01", 1)]
        result = evaluate(rows, min_bets=200, min_days=30, min_span_days=180, iterations=1000, seed=9)
        self.assertEqual(result["status"], "FAIL")
        self.assertFalse(result["gates"]["minimum_settled_win_loss_bets"])

    def test_loader_checks_prereg_hash_and_push_classification(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "obs.jsonl"
            digest = "a" * 64
            record = {
                "strategy_id": "unit-test", "prereg_sha256": digest,
                "placed_at": "2026-01-01T10:00:00Z", "event_start_at": "2026-01-01T12:00:00Z",
                "settled_at": "2026-01-01T14:00:00Z", "event_id": "synthetic-event",
                "sport": "synthetic", "side": "YES", "market_p_entry": 0.5,
                "market_p_close": 0.55, "model_p": 0.6, "outcome": None,
                "settlement": "push", "stake": 1, "net_profit": 0,
                "source_urls": ["https://example.org/source"],
            }
            path.write_text(json.dumps(record) + "\n", encoding="utf-8")
            rows = load_rows(path, digest)
            self.assertEqual(rows[0]["_market_p"], 0.5)
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                load_rows(path, "b" * 64)

    def test_no_rows_rejected(self):
        with self.assertRaises(ValueError):
            brier([], [])


if __name__ == "__main__":
    unittest.main()
