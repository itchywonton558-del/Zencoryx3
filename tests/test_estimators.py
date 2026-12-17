import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.estimators import (hca_points, luck_z, haversine_miles, rest_features,
    redistribute_minutes, two_estimator_prob, total_possessions_ppp,
    parlay_price, implied_prob, log_loss)
from src.ledger import Ledger, hash_pick
from src.strategy_engine import qualifies_9of10, edge, passes_gates, leaderboard, bootstrap_roi
from src.dashboard_server import detect_jumps
import tempfile, json


class TestEstimators(unittest.TestCase):
    def test_hca_pinned(self):
        self.assertGreater(hca_points(0.58), 0)
        self.assertEqual(hca_points(0.5), 0.0)
    def test_luck_z(self):
        self.assertAlmostEqual(luck_z(10, 10.0, 20), 0.0)
        self.assertGreater(abs(luck_z(18, 10.0, 20)), 2.58)
    def test_haversine(self):
        self.assertAlmostEqual(haversine_miles(42.36, -71.05, 42.36, -71.05), 0.0, places=1)
        self.assertGreater(haversine_miles(42.36, -71.05, 40.75, -73.99), 100)
    def test_rest(self):
        r = rest_features(["2026-12-10", "2026-12-11", "2026-12-12"], "T")
        self.assertTrue(r["back_to_back"])
        self.assertTrue(r["three_in_four"])
    def test_minutes(self):
        shares = {"A": 0.3, "B": 0.25, "C": 0.2, "D": 0.25}
        out = redistribute_minutes(shares, "A")
        self.assertNotIn("A", out)
        self.assertAlmostEqual(sum(out.values()), 1.0, places=6)
    def test_two_estimator(self):
        e = two_estimator_prob(100, 1.10, 1.05, 112, 108, 110, 110, 0.58, 0.65, 0.68)
        self.assertTrue(0 < e.prob < 1)
        self.assertGreaterEqual(e.disagreement, 0)
    def test_total(self):
        self.assertAlmostEqual(total_possessions_ppp(100, 100, 1.1, 1.1), 110.0)
    def test_parlay(self):
        p = parlay_price([0.7, 0.7], rho=0.0)
        self.assertAlmostEqual(p["naive"], 0.49, places=3)
        self.assertAlmostEqual(p["rho_adjusted"], 0.49, places=2)
        p2 = parlay_price([0.7, 0.7], rho=0.5)
        self.assertGreater(p2["rho_adjusted"], p2["naive"])
    def test_implied(self):
        self.assertAlmostEqual(implied_prob(-110), 110/210, places=4)
        self.assertAlmostEqual(implied_prob(100), 0.5, places=4)
    def test_logloss(self):
        self.assertLess(log_loss([0.9], [1]), log_loss([0.5], [1]))


class TestLedger(unittest.TestCase):
    def test_chain(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "ledger.json")
            led = Ledger(path)
            e1 = led.seal({"player": "X", "edge": 0.1})
            e2 = led.seal({"player": "Y", "edge": 0.2})
            self.assertNotEqual(e1["hash"], e2["hash"])
            self.assertEqual(led.verify()["ok"], True)
            led.settle(e1["hash"], "win", "https://www.nba.com/stats")
            self.assertEqual(led.verify()["ok"], True)
            # Tamper detection
            led.entries[0]["pick"]["edge"] = 0.99
            self.assertEqual(led.verify()["ok"], False)


class TestStrategy(unittest.TestCase):
    def test_9of10(self):
        self.assertTrue(qualifies_9of10([True]*9 + [False]))
        self.assertFalse(qualifies_9of10([True]*8 + [False]*2))
    def test_edge_none(self):
        self.assertIsNone(edge(0.6, None))
    def test_gates(self):
        pick = {"freshness_ok": True, "sample_n": 35, "edge": 0.10,
                "disagreement": 0.05, "luck_z": 0.5, "oos_logloss": 0.6,
                "baseline_logloss": 0.69, "ledger_sealed": True, "strategy": "prop-9of10-edge"}
        ok, failed = passes_gates(pick, {"min_sample": 30, "min_edge": 0.05, "max_disagreement": 0.10, "max_luck_z": 2.58})
        self.assertTrue(ok)
        pick["edge"] = 0.01
        ok2, _ = passes_gates(pick, {"min_sample": 30, "min_edge": 0.05, "max_disagreement": 0.10, "max_luck_z": 2.58})
        self.assertFalse(ok2)
    def test_leaderboard(self):
        board = leaderboard([{"strategy": "S", "bets": [{"model_prob": 0.6, "result": "win", "pnl_units": 1.0}]}])
        self.assertEqual(board[0]["n"], 1)
    def test_bootstrap(self):
        b = bootstrap_roi([1.0]*10)
        self.assertTrue(b["promote"])


class TestJumps(unittest.TestCase):
    def test_detect(self):
        hist = [{"ts": "t0", "price": 0.50}, {"ts": "t1", "price": 0.65}]
        jumps = detect_jumps(hist)
        self.assertEqual(len(jumps), 1)
        self.assertEqual(jumps[0]["direction"], "up")
        hist2 = [{"ts": "t0", "price": 0.50}, {"ts": "t1", "price": 0.55}]
        self.assertEqual(len(detect_jumps(hist2)), 0)


if __name__ == "__main__":
    unittest.main()
