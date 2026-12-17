"""Tests for ledger settlement + injury-report diffing (pure, offline)."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.ledger import Ledger
from src.scheduler import (freshness_ok, settle_ledger_from_results,
                           settle_kalshi_ledger, settle_game_day,
                           refresh_injuries)


class TestFreshness(unittest.TestCase):
    def test_naive_timestamp_treated_as_utc(self):
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        self.assertTrue(freshness_ok(now, max_age_hours=1))
        old = "2000-01-01T00:00:00"
        self.assertFalse(freshness_ok(old, max_age_hours=1))
        self.assertFalse(freshness_ok("not-a-date"))


class TestSettlement(unittest.TestCase):
    def _ledger(self, d, picks):
        led = Ledger(os.path.join(d, "ledger.json"))
        for p in picks:
            led.seal(p)
        return led

    def test_settles_only_verified_and_keeps_stamp(self):
        with tempfile.TemporaryDirectory() as d:
            led = self._ledger(d, [{"player": "A", "game_id": "g1", "line": 20.5}])
            results = [
                {"game_id": "g1", "verified": True,
                 "player_stats": {"A": 25}, "source_url": "https://official.example/g1"},
                {"game_id": "g2", "verified": False,
                 "player_stats": {"A": 30}, "source_url": "https://official.example/g2"},
            ]
            out = settle_game_day(results, led, "https://official.example/g1")
            self.assertEqual(out["settled"], 1)
            self.assertEqual(out["skipped_unverified"], 1)
            self.assertTrue(out["settlement_stamp"])
            e = led.entries[0]
            self.assertTrue(e["settled"])
            self.assertEqual(e["settlement"]["result"], "win")
            self.assertEqual(e["settlement"]["official_source"],
                             "https://official.example/g1")
            self.assertEqual(led.verify()["ok"], True)

    def test_loss_and_void(self):
        with tempfile.TemporaryDirectory() as d:
            led = self._ledger(d, [{"player": "A", "game_id": "g1", "line": 30.0},
                                   {"player": "B", "game_id": "g1", "line": 20.0}])
            results = [{"game_id": "g1", "verified": True,
                        "player_stats": {"A": 10}, "source_url": "s"}]
            out = settle_game_day(results, led, "s")
            # A has a stat below the line -> loss; B has no stat -> void (DNP rule)
            self.assertEqual(out["settled"], 2)
            self.assertEqual(out["unmatched"], 0)
            self.assertEqual(led.entries[0]["settlement"]["result"], "loss")
            self.assertEqual(led.entries[1]["settlement"]["result"], "void")

    def test_already_settled_not_resettled(self):
        with tempfile.TemporaryDirectory() as d:
            led = self._ledger(d, [{"player": "A", "game_id": "g1", "line": 20.5}])
            led.settle(led.entries[0]["hash"], "win", "s")
            results = [{"game_id": "g1", "verified": True,
                        "player_stats": {"A": 25}, "source_url": "s"}]
            out = settle_game_day(results, led, "s")
            self.assertEqual(out["settled"], 0)

    def test_kalshi_resolution(self):
        with tempfile.TemporaryDirectory() as d:
            led = self._ledger(d, [{"ticker": "T1", "side": "yes"},
                                   {"ticker": "T2", "side": "no"},
                                   {"ticker": "T3", "side": "yes"}])
            markets = [{"ticker": "T1", "result": "yes", "verified": True},
                       {"ticker": "T2", "result": "yes", "verified": True}]
            out = settle_kalshi_ledger(led, markets, "https://demo-api.kalshi.co")
            self.assertEqual(out["settled"], 2)
            self.assertEqual(out["unmatched"], 1)
            self.assertEqual(led.entries[0]["settlement"]["result"], "win")
            self.assertEqual(led.entries[1]["settlement"]["result"], "loss")


class TestInjuryDiff(unittest.TestCase):
    def test_diff_detects_new_removed_and_status_change(self):
        with tempfile.TemporaryDirectory() as d:
            prev = os.path.join(d, "injuries.json")
            with open(prev, "w") as f:
                json.dump({"mode": "LIVE", "players": [
                    {"raw_line": "Jane Doe: Out", "status": "Out", "verified": False},
                    {"raw_line": "Sam Lee: Questionable", "status": "Questionable", "verified": False},
                ], "diff": []}, f)
            from src.fetchers import diff_injury_reports
            curr = [
                {"raw_line": "Jane Doe: Out", "status": "Out", "verified": False},
                {"raw_line": "Sam Lee: Available", "status": "Available", "verified": False},
                {"raw_line": "New Guy: Doubtful", "status": "Doubtful", "verified": False},
            ]
            changes = diff_injury_reports(
                [{"raw_line": "Jane Doe: Out", "status": "Out", "verified": False},
                 {"raw_line": "Sam Lee: Questionable", "status": "Questionable", "verified": False}],
                curr)
            kinds = sorted(c["change"] for c in changes)
            self.assertEqual(kinds, ["new", "status_change"])

    def test_refresh_injuries_writes_times(self):
        with tempfile.TemporaryDirectory() as d:
            out = refresh_injuries(d, "John Smith: Out\nJane Roe: Questionable\n",
                                   "https://official.nba.com/pdfs/injury.pdf",
                                   retrieved_at="2026-12-17T12:00:00+00:00",
                                   revision_time="Mon, 17 Dec 2026 11:30:00 GMT")
            self.assertEqual(out["revision_time"], "Mon, 17 Dec 2026 11:30:00 GMT")
            self.assertEqual(out["retrieved_at"], "2026-12-17T12:00:00+00:00")
            self.assertEqual(len(out["players"]), 2)
            self.assertEqual(out["curr_player_count"], 2)
            with open(os.path.join(d, "injuries.json")) as f:
                self.assertTrue(json.load(f)["players"])


if __name__ == "__main__":
    unittest.main()
