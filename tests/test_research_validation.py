"""Offline synthetic regression tests; no market or player data."""
import copy
import unittest

from research_validation.evaluate import evaluate


def sample():
    return {
        "pick_id": "test-1", "strategy_id": "synthetic", "game_id": "example-1",
        "prereg_sha256": "a" * 64, "data_class": "SIMULATED",
        "price_source": "https://example.invalid/quote", "result_source": "https://example.invalid/result",
        "frozen_at": "2025-01-01T00:00:00Z", "inputs_available_at": "2025-02-01T10:00:00Z",
        "quote_at": "2025-02-01T11:00:00Z", "decision_at": "2025-02-01T12:00:00Z",
        "event_start_at": "2025-02-01T13:00:00Z", "settled_at": "2025-02-01T16:00:00Z",
        "result_observed_at": "2025-02-01T16:01:00Z", "price": .4, "quantity": 2,
        "fee": .02, "model_probability": .6, "market_probability": .4, "outcome": "win",
    }


class ResearchValidationTests(unittest.TestCase):
    def run_rows(self, rows):
        return evaluate(rows, "2025-02-01T00:00:00Z", seed=3, resamples=100)

    def test_costs_probabilities_and_no_publication(self):
        win = sample()
        loss = {**sample(), "pick_id": "test-2", "outcome": "loss"}
        void = {**sample(), "pick_id": "test-3", "outcome": "void"}
        result = self.run_rows([win, loss, void])
        self.assertAlmostEqual(result["staked"], 2.4)
        self.assertAlmostEqual(result["net_pnl_after_recorded_fees"], .34)
        self.assertEqual((result["wins"], result["losses"], result["voids"]), (1, 1, 1))
        self.assertAlmostEqual(result["model_scores"]["brier"], .26)
        self.assertIsNone(result["cluster_bootstrap_roi_95pct"])
        self.assertFalse(result["publishable"])
        self.assertFalse(result["trading_authorized"])

    def test_cluster_bootstrap_reproducible(self):
        one = sample()
        two = {**sample(), "pick_id": "two", "outcome": "loss",
               "inputs_available_at": "2025-02-02T10:00:00Z", "quote_at": "2025-02-02T11:00:00Z",
               "decision_at": "2025-02-02T12:00:00Z", "event_start_at": "2025-02-02T13:00:00Z",
               "settled_at": "2025-02-02T16:00:00Z", "result_observed_at": "2025-02-02T16:01:00Z"}
        first = self.run_rows([one, two])
        self.assertEqual(first["event_day_clusters_utc"], 2)
        self.assertEqual(first["cluster_bootstrap_roi_95pct"], self.run_rows([one, two])["cluster_bootstrap_roi_95pct"])

    def test_invalid_and_lookahead_inputs_fail_closed(self):
        changes = [
            {"price": float("nan")}, {"price": 0}, {"fee": -1}, {"quantity": True},
            {"model_probability": 1}, {"outcome": "pending"}, {"result_source": "http://bad.invalid"},
            {"quote_at": "2025-02-01T12:01:00Z"}, {"inputs_available_at": "2025-02-01T12:01:00Z"},
            {"decision_at": "2025-02-01T13:00:00Z"}, {"settled_at": "2025-02-01T12:59:00Z"},
            {"frozen_at": "2025-02-01T00:00:00Z"}, {"decision_at": "2025-02-01T12:00:00"},
            {"prereg_sha256": "fake"}, {"data_class": "LIVE"},
        ]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_rows([{**sample(), **change}])
        with self.assertRaises(ValueError):
            self.run_rows([sample(), sample()])
        with self.assertRaises(ValueError):
            self.run_rows([sample(), {**sample(), "pick_id": "two", "data_class": "OBSERVED"}])

    def test_holdout_excludes_prior_decision(self):
        old = copy.deepcopy(sample())
        old.update({"pick_id": "old", "inputs_available_at": "2025-01-30T10:00:00Z", "quote_at": "2025-01-30T11:00:00Z",
                    "decision_at": "2025-01-30T12:00:00Z", "event_start_at": "2025-01-30T13:00:00Z",
                    "settled_at": "2025-01-30T16:00:00Z", "result_observed_at": "2025-01-30T16:01:00Z"})
        result = self.run_rows([old, sample()])
        self.assertEqual(result["holdout_rows"], 1)
        self.assertEqual(result["pre_holdout_rows_excluded"], 1)


if __name__ == "__main__":
    unittest.main()
