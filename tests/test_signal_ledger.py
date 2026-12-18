import unittest

from tools.ledger import GENESIS_HASH, seal_pick, verify_pick_entry


class LedgerTests(unittest.TestCase):
    def _entry(self):
        return seal_pick(
            pick={"strategy_id": "synthetic-test-only", "market": "example"},
            registration_sha256="b" * 64,
            published_at_utc="2026-12-17T14:00:00Z",
            scheduled_start_utc="2026-12-17T16:00:00Z",
            source_records=[{
                "url": "https://www.nba.com/stats/teams",
                "verified_official": True,
                "retrieved_at_utc": "2026-12-17T13:00:00Z",
                "sha256": "a" * 64,
            }],
        )

    def test_sealed_entry_verifies(self):
        entry = self._entry()
        valid, reason = verify_pick_entry(entry)
        self.assertTrue(valid, reason)
        self.assertEqual(entry["previous_entry_sha256"], GENESIS_HASH)

    def test_tampering_is_detected(self):
        entry = self._entry()
        entry["pick"]["market"] = "changed"
        valid, reason = verify_pick_entry(entry)
        self.assertFalse(valid)
        self.assertEqual(reason, "pick payload hash mismatch")

    def test_late_pick_is_rejected(self):
        with self.assertRaises(ValueError):
            seal_pick(
                pick={"market": "synthetic"},
                registration_sha256="b" * 64,
                published_at_utc="2026-12-17T16:00:00Z",
                scheduled_start_utc="2026-12-17T16:00:00Z",
                source_records=[{
                    "url": "https://www.nba.com/stats/teams",
                    "verified_official": True,
                    "retrieved_at_utc": "2026-12-17T13:00:00Z",
                    "sha256": "a" * 64,
                }],
            )


if __name__ == "__main__":
    unittest.main()
