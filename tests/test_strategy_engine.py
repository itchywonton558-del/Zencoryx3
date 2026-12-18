import unittest
from datetime import datetime, timezone

from src.evidence_engine import (
    assess_publishability,
    correlation_matrix_from_residuals,
    expected_value_per_unit,
    fractional_kelly_stake,
    logloss_weighted_blend,
    no_vig_probabilities,
    price_parlay,
)


class StrategyEngineTests(unittest.TestCase):
    def test_no_vig_and_expected_value(self):
        probabilities = no_vig_probabilities([1.91, 1.91])
        self.assertAlmostEqual(probabilities[0], 0.5, places=12)
        self.assertAlmostEqual(sum(probabilities), 1.0, places=12)
        self.assertAlmostEqual(expected_value_per_unit(0.55, 2.0), 0.10, places=12)

    def test_loss_weighted_blend_reports_disagreement(self):
        result = logloss_weighted_blend(0.60, 0.50, 0.40, 0.50)
        self.assertGreater(result["model_weight"], result["market_weight"])
        self.assertAlmostEqual(result["absolute_disagreement"], 0.10)
        self.assertAlmostEqual(result["blended_probability"], 0.5555555555555556)

    def test_rho_adjusted_parlay_is_next_to_naive_product(self):
        independent = price_parlay([0.5, 0.5], [[1.0, 0.0], [0.0, 1.0]], draws=100_000)
        self.assertAlmostEqual(independent["naive_product_probability"], 0.25)
        self.assertAlmostEqual(independent["joint_probability"], 0.25, delta=0.01)
        correlated = price_parlay(
            [0.5, 0.5], [[1.0, 0.6], [0.6, 1.0]], quoted_decimal_odds=3.0, draws=100_000
        )
        self.assertGreater(correlated["joint_probability"], correlated["naive_product_probability"])
        self.assertIsNotNone(correlated["rho_adjusted_fair_decimal_odds"])
        self.assertIsNotNone(correlated["net_expected_value_per_unit"])
        self.assertEqual(correlated["draws"], 100_000)

    def test_correlation_matrix_is_shrunk_and_positive_semidefinite(self):
        matrix = correlation_matrix_from_residuals(
            [[-2, -1, 0, 1, 2], [-1, -0.5, 0, 0.5, 1]], shrinkage=10
        )
        self.assertAlmostEqual(matrix[0][0], 1.0)
        self.assertGreater(matrix[0][1], 0.0)
        self.assertLess(matrix[0][1], 1.0)

    def test_kelly_is_capped_and_zero_when_no_edge(self):
        self.assertEqual(fractional_kelly_stake(1000, 0.40, 2.0), 0.0)
        self.assertAlmostEqual(fractional_kelly_stake(1000, 0.60, 2.0), 10.0)

    def _valid_registration(self):
        return {
            "registered_at_utc": "2026-12-17T00:00:00Z",
            "registration_status": "locked_pre_bet",
            "first_bet_at_utc": None,
            "eligible_for_trading": False,
            "signal": {
                "minimum_absolute_edge_probability": 0.05,
                "maximum_estimator_line_disagreement_points": 2.0,
                "team_luck_noise_band_z": 2.0,
            },
            "validation_gates": {
                "minimum_time_ordered_oos_settled_bets": 500,
                "minimum_distinct_seasons": 3,
                "minimum_bootstrap_roi_95pct_lower_bound_after_vig_and_fees": 0.0,
                "must_beat_closing_market_log_loss": True,
            },
        }

    def _valid_evidence(self):
        source = {
            "url": "https://www.nba.com/stats/teams",
            "verified_official": True,
            "retrieved_at_utc": "2026-12-17T10:00:00Z",
            "sha256": "a" * 64,
        }
        return {
            "scheduled_start_utc": "2026-12-17T16:00:00Z",
            "source_records": [source],
            "freshness": {
                name: {"retrieved_at_utc": "2026-12-17T10:00:00Z", "max_age_seconds": 86400}
                for name in ("schedule", "team_stats", "injury_report", "market_price")
            },
            "price_timestamp_utc": "2026-12-17T12:00:00Z",
            "estimator_1_direction": "over",
            "estimator_2_direction": "over",
            "estimators_independently_versioned": True,
            "estimator_disagreement": 0.5,
            "team_luck_z_scores": {"synthetic-team-a": 0.3},
            "time_ordered_oos_settled_bets": 600,
            "distinct_seasons": 4,
            "net_roi_bootstrap_95pct": [0.01, 0.04],
            "model_oos_logloss": 0.60,
            "market_oos_logloss": 0.65,
            "edge_probability": 0.06,
            "selected_probability": 0.60,
            "quoted_decimal_odds": 2.0,
            "fee_per_unit": 0.0,
            "exact_market_rules_archived": True,
            "leakage_audit_passed": True,
            "multiple_testing_adjusted": True,
            "rotation_shares_verified": True,
            "leg_count": 1,
        }

    def test_publication_gate_passes_only_complete_synthetic_evidence(self):
        now = datetime(2026, 12, 17, 13, 0, tzinfo=timezone.utc)
        result = assess_publishability(self._valid_registration(), self._valid_evidence(), now)
        self.assertTrue(result["publishable"], result["blocked_by"])
        self.assertEqual(result["blocked_by"], [])

    def test_missing_provenance_or_late_price_fails_closed(self):
        now = datetime(2026, 12, 17, 13, 0, tzinfo=timezone.utc)
        evidence = self._valid_evidence()
        evidence["source_records"] = []
        evidence["price_timestamp_utc"] = "2026-12-17T16:01:00Z"
        result = assess_publishability(self._valid_registration(), evidence, now)
        self.assertFalse(result["publishable"])
        self.assertIn("source_provenance", result["blocked_by"])
        self.assertIn("price_before_tip", result["blocked_by"])

    def test_team_outside_noise_band_blocks_publication(self):
        now = datetime(2026, 12, 17, 13, 0, tzinfo=timezone.utc)
        evidence = self._valid_evidence()
        evidence["team_luck_z_scores"] = {"synthetic-team-a": 2.5}
        result = assess_publishability(self._valid_registration(), evidence, now)
        self.assertFalse(result["publishable"])
        self.assertIn("team_luck_within_noise_band", result["blocked_by"])


if __name__ == "__main__":
    unittest.main()
