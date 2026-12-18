import unittest
from datetime import datetime, timezone

from src.paper_simulator import PaperSimulator


class PaperSimulatorTests(unittest.TestCase):
    def setUp(self):
        self.sim = PaperSimulator(1000.0)
        self.candidate = {
            "publication_gate_passed": True,
            "strategy_registration_status": "locked_pre_bet",
            "registration_sha256": "b" * 64,
            "market_ticker": "SYNTHETIC-TEST-MARKET",
            "side": "yes",
            "published_at_utc": "2026-12-17T13:59:00Z",
            "market_close_time_utc": "2026-12-17T16:00:00Z",
            "market_status": "open",
            "source_records": [{
                "url": "https://demo-api.kalshi.co/trade-api/v2/markets/SYNTHETIC-TEST-MARKET",
                "verified_official": True,
                "retrieved_at_utc": "2026-12-17T13:00:00Z",
                "sha256": "a" * 64,
            }, {
                "url": "https://kalshi.com/markets/example/rules",
                "verified_official": True,
                "retrieved_at_utc": "2026-12-17T13:00:00Z",
                "sha256": "d" * 64,
            }],
            "market_rule_url": "https://kalshi.com/markets/example/rules",
            "probability_yes": 0.60,
            "price_dollars": 0.50,
            "fee_per_contract": 0.01,
        }

    def test_paper_order_is_sized_capped_and_settled_from_verified_result(self):
        now = datetime(2026, 12, 17, 14, 0, tzinfo=timezone.utc)
        order = self.sim.submit(self.candidate, now)
        self.assertTrue(order["paper_only"])
        self.assertFalse(order["actual_order_sent"])
        self.assertGreaterEqual(order["contracts"], 1)
        self.assertLessEqual(order["entry_cost_dollars"], 10.0)
        self.assertLess(self.sim.cash, 1000.0)
        settlement = self.sim.settle(
            order["order_id"], outcome="yes",
            official_source_url="https://www.nba.com/schedule",
            source_sha256="c" * 64,
            source_retrieved_at_utc="2026-12-17T17:00:00Z",
            settled_at_utc="2026-12-17T17:01:00Z",
            final_verified=True,
        )
        self.assertGreater(settlement["pnl_dollars"], 0)
        self.assertEqual(self.sim.summary()["actual_orders_sent"], 0)
        self.assertEqual(self.sim.summary()["settled_order_count"], 1)

    def test_missing_gate_and_nonpositive_edge_are_rejected(self):
        now = datetime(2026, 12, 17, 14, 0, tzinfo=timezone.utc)
        blocked = dict(self.candidate, publication_gate_passed=False)
        with self.assertRaises(ValueError):
            self.sim.submit(blocked, now)
        no_edge = dict(self.candidate, probability_yes=0.40)
        with self.assertRaises(ValueError):
            self.sim.submit(no_edge, now)

    def test_unverified_final_cannot_settle(self):
        now = datetime(2026, 12, 17, 14, 0, tzinfo=timezone.utc)
        order = self.sim.submit(self.candidate, now)
        with self.assertRaises(ValueError):
            self.sim.settle(
                order["order_id"], outcome="yes",
                official_source_url="https://www.nba.com/schedule",
                source_sha256="c" * 64,
                source_retrieved_at_utc="2026-12-17T17:00:00Z",
                settled_at_utc="2026-12-17T17:01:00Z",
                final_verified=False,
            )


if __name__ == "__main__":
    unittest.main()
