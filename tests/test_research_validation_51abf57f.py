"""Adversarial offline tests for the arena-51abf57f replay.

All market rows in these tests are invented fixtures, not official records.
"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from marketlab.fees import settlement_pnl_cents, taker_fee_cents
from research_validation.arena_51abf57f.replay import (
    ReplayError, fold_for, load_protocol, parse_ts, replay,
)


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.protocol = load_protocol()
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.ticks = self.root / "ticks.jsonl"
        self.resolutions = self.root / "resolutions.json"

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def tick(ts, yes_bid, yes_ask, no_ask, *, ticker="XTEST", close="2026-12-17T02:00:00Z",
             yes_size=5, no_size=5, result=None):
        return {
            "ts": ts, "ticker": ticker, "event_ticker": f"EVENT-{ticker}",
            "topic": ticker, "status": "active", "yes_bid": yes_bid,
            "yes_ask": yes_ask, "no_bid": 100 - yes_ask, "no_ask": no_ask,
            "yes_ask_size": yes_size, "no_ask_size": no_size,
            "close_time": close, "result": result,
        }

    @staticmethod
    def resolution(result="yes", *, verified=True, source=None, fetched="2026-12-17T03:00:00Z"):
        return {
            "close_time": "2026-12-17T02:00:00Z", "fetched_at": fetched,
            "result": result, "status": "finalized", "verified": verified,
            "source_url": source or "https://demo-api.kalshi.co/trade-api/v2/markets/XTEST",
        }

    def write_inputs(self, rows, resolutions):
        self.ticks.write_text("\n".join(json.dumps(row) for row in rows) + "\n",
                              encoding="utf-8")
        self.resolutions.write_text(json.dumps({"markets": resolutions}), encoding="utf-8")

    def run_replay(self, rows, resolutions):
        self.write_inputs(rows, resolutions)
        return replay(self.protocol, self.ticks, self.resolutions)

    def jump_rows(self, ticker="XTEST"):
        return [
            self.tick("2026-12-17T00:00:00Z", 49, 51, 49, ticker=ticker),
            self.tick("2026-12-17T00:10:00Z", 61, 63, 39, ticker=ticker),
        ]

    def test_actual_opposite_side_asks_not_derived_price(self):
        rows = self.jump_rows()
        result = self.run_replay(rows, {"XTEST": self.resolution("yes")})
        self.assertEqual(len(result["trades"]), 2)
        by_strategy = {row["strategy"]: row for row in result["trades"]}
        fade = by_strategy["fade"]
        momentum = by_strategy["momentum_control"]
        self.assertEqual(fade["side"], "no")
        self.assertEqual(fade["entry_price_cents"], 39.0)
        self.assertEqual(fade["entry_price_source"], "snapshot.no_ask")
        self.assertEqual(momentum["side"], "yes")
        self.assertEqual(momentum["entry_price_cents"], 63.0)
        self.assertEqual(momentum["entry_price_source"], "snapshot.yes_ask")
        self.assertEqual(fade["pnl_cents"], settlement_pnl_cents(
            "no", 39.0, taker_fee_cents(39.0), "yes"))
        self.assertEqual(momentum["pnl_cents"], settlement_pnl_cents(
            "yes", 63.0, taker_fee_cents(63.0), "yes"))
        # The old 100-fade-ask shortcut would have used 61c for momentum.
        self.assertNotEqual(momentum["entry_price_cents"], 100 - fade["entry_price_cents"])

    def test_downward_jump_uses_yes_for_fade_and_no_for_control(self):
        rows = [
            self.tick("2026-12-17T00:00:00Z", 71, 73, 29),
            self.tick("2026-12-17T00:10:00Z", 21, 23, 79),
        ]
        result = self.run_replay(rows, {"XTEST": self.resolution("no")})
        by_strategy = {row["strategy"]: row for row in result["trades"]}
        self.assertEqual(by_strategy["fade"]["side"], "yes")
        self.assertEqual(by_strategy["fade"]["entry_price_cents"], 23.0)
        self.assertEqual(by_strategy["momentum_control"]["side"], "no")
        self.assertEqual(by_strategy["momentum_control"]["entry_price_cents"], 79.0)
        self.assertEqual(by_strategy["fade"]["pnl_cents"], settlement_pnl_cents(
            "yes", 23.0, taker_fee_cents(23.0), "no"))
        self.assertEqual(by_strategy["momentum_control"]["pnl_cents"], settlement_pnl_cents(
            "no", 79.0, taker_fee_cents(79.0), "no"))

    def test_fee_and_slippage_stress_do_not_invent_holdout_results(self):
        rows = self.jump_rows()
        rows.extend([
            self.tick("2026-12-18T00:00:00Z", 49, 51, 49,
                      ticker="XHOLDOUT", close="2026-12-18T02:00:00Z"),
            self.tick("2026-12-18T00:10:00Z", 61, 63, 39,
                      ticker="XHOLDOUT", close="2026-12-18T02:00:00Z"),
        ])
        # The holdout jump has no resolution and must remain blank.
        result = self.run_replay(rows, {"XTEST": self.resolution("yes")})
        stress = result["strategies"]["fade"]["stress"]
        self.assertEqual(len(stress), len({
            (row["slippage_cents_per_contract"], row["fee_multiplier"]) for row in stress}))
        self.assertTrue(all(row["holdout_net_pnl_cents"] is None for row in stress))
        baseline = next(row for row in stress if row["slippage_cents_per_contract"] == 0
                        and row["fee_multiplier"] == 1.0)
        stressed = next(row for row in stress if row["slippage_cents_per_contract"] == 2
                        and row["fee_multiplier"] == 2.0)
        self.assertAlmostEqual(stressed["net_pnl_cents"],
                               baseline["net_pnl_cents"] - 2 - sum(
                                   row["fee_cents"] for row in result["trades"]
                                   if row["strategy"] == "fade" and row["graded"]))

    def test_zero_and_missing_liquidity_are_skipped(self):
        rows = self.jump_rows()
        rows[1]["no_ask_size"] = 0
        result = self.run_replay(rows, {"XTEST": self.resolution("yes")})
        self.assertEqual([row["strategy"] for row in result["trades"]], ["momentum_control"])
        self.assertEqual(result["counts"]["skip_counts"]["no_displayed_liquidity"], 1)

        rows = self.jump_rows()
        rows[1]["no_ask_size"] = None
        result = self.run_replay(rows, {"XTEST": self.resolution("yes")})
        self.assertEqual([row["strategy"] for row in result["trades"]], ["momentum_control"])
        self.assertEqual(result["counts"]["skip_counts"]["liquidity_unverified"], 1)

    def test_tick_result_alone_does_not_settle(self):
        rows = self.jump_rows()
        rows[1]["result"] = "yes"
        result = self.run_replay(rows, {})
        self.assertEqual(len(result["trades"]), 2)
        self.assertTrue(all(not row["graded"] and row["pnl_cents"] is None
                            for row in result["trades"]))
        self.assertEqual(result["counts"]["skip_counts"].get("no_explicit_resolution"), None)
        self.assertTrue(all(row["settlement_skip_reason"] == "no_explicit_resolution"
                            for row in result["trades"]))

    def test_unverified_resolution_and_sports_final_gate_fail_closed(self):
        result = self.run_replay(self.jump_rows(), {
            "XTEST": self.resolution("yes", verified=False),
        })
        self.assertTrue(all(not row["graded"] for row in result["trades"]))
        self.assertTrue(all(row["settlement_skip_reason"] == "resolution_not_verified_finalized"
                            for row in result["trades"]))

        ticker = "KXNBA-TEST"
        resolution = self.resolution("yes")
        resolution["source_url"] = f"https://demo-api.kalshi.co/trade-api/v2/markets/{ticker}"
        result = self.run_replay(self.jump_rows(ticker), {ticker: resolution})
        self.assertTrue(all(not row["graded"] for row in result["trades"]))
        self.assertTrue(all(row["settlement_skip_reason"] ==
                            "sports_official_final_or_rule_unverified" for row in result["trades"]))

    def test_no_lookahead_and_one_position_per_market(self):
        rows = self.jump_rows()
        rows.append(self.tick("2026-12-17T00:20:00Z", 30, 32, 68))
        full = self.run_replay(rows, {"XTEST": self.resolution("yes")})
        truncated = self.run_replay(rows[:2], {"XTEST": self.resolution("yes")})
        self.assertEqual(len(full["trades"]), 2)
        self.assertEqual(
            [(row["strategy"], row["entry_ts"], row["entry_price_cents"]) for row in full["trades"]],
            [(row["strategy"], row["entry_ts"], row["entry_price_cents"])
             for row in truncated["trades"]])

    def test_conflicting_duplicate_timestamp_is_a_barrier(self):
        rows = self.jump_rows()
        rows.append(dict(rows[1], yes_ask=99, no_ask=1))
        result = self.run_replay(rows, {"XTEST": self.resolution("yes")})
        self.assertEqual(result["trades"], [])
        self.assertEqual(result["inputs"]["ticks"]["conflicting_duplicate_timestamps"], 1)

    def test_folds_are_chronological_and_holdout_is_explicit(self):
        protocol = self.protocol
        self.assertEqual(fold_for(parse_ts("2026-12-17T11:59:59Z"), protocol), "fold_1")
        self.assertEqual(fold_for(parse_ts("2026-12-17T12:00:00Z"), protocol), "fold_2")
        self.assertEqual(fold_for(parse_ts("2026-12-18T00:00:00Z"), protocol),
                         "fold_3_holdout")
        self.assertEqual(protocol["holdout_fold"], "fold_3_holdout")

    def test_protocol_tamper_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "protocol.json"
            path.write_text(json.dumps(self.protocol), encoding="utf-8")
            Path(str(path) + ".sha256").write_text("0" * 64 + "  protocol.json\n",
                                                   encoding="utf-8")
            with self.assertRaises(ReplayError):
                load_protocol(path)

    def test_output_always_refuses_trading_and_publication(self):
        result = self.run_replay(self.jump_rows(), {"XTEST": self.resolution("yes")})
        self.assertIs(result["publishable"], False)
        self.assertIs(result["trading_authorized"], False)
        self.assertEqual(result["decision"], "NO_BET")
        self.assertEqual(result["diagnostic_gates"]["promotion"]["promising"], False)
        self.assertEqual(result["execution_audit"]["derived_opposite_price_rows"], 0)
        self.assertRegex(result["evaluator_sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
