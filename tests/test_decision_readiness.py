from __future__ import annotations

import json
import sys
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import decision_readiness as audit  # noqa: E402


class DecisionReadinessTests(unittest.TestCase):
    def test_current_repo_report_is_fail_closed_and_explicit_about_domains(self):
        report = audit.build_report(ROOT, date(2026, 12, 18))
        summary = report["summary"]
        self.assertEqual(report["decision"], "NO_BET")
        self.assertEqual(summary["sports_prop_picks_published"], 0)
        self.assertFalse(summary["bet_surface_publishable"])
        self.assertFalse(summary["sports_prop_snapshot_current_for_as_of_date"])
        self.assertFalse(summary["draftkings_comparison_available"])
        self.assertEqual(summary["kalshi_replay_data_class"], "RECORDED-REPLAY")
        replay_date = date.fromisoformat(summary["latest_replay_snapshot"][:10])
        self.assertEqual(summary["replay_snapshot_current_for_as_of_date"], replay_date == date(2026, 12, 18))
        self.assertIsInstance(summary["replay_trades"], int)
        self.assertIsInstance(summary["replay_graded"], int)
        self.assertIsInstance(summary["replay_net_pnl_cents"], (int, float))
        self.assertIsInstance(summary["robust_strategies"], int)
        self.assertTrue(report["limitations"])
        self.assertTrue(all(url.startswith("https://") for url in report["official_source_links"].values()))

    def test_every_strategy_row_keeps_artifact_and_official_source(self):
        report = audit.build_report(ROOT, date(2026, 12, 18))
        self.assertEqual(len(report["market_replay_strategies"]), 4)
        for row in report["market_replay_strategies"]:
            self.assertTrue(row["artifact"])
            self.assertTrue(row["official_source_url"].startswith("https://"))
            self.assertFalse(row["robust_to_multiple_testing"])
        self.assertTrue(all(row["artifact"] and row["official_source_url"]
                            for row in report["official_slate_source_status"]))

    def test_build_is_offline(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("network is forbidden")):
            report = audit.build_report(ROOT, date(2026, 12, 18))
        self.assertEqual(report["decision"], "NO_BET")

    def test_writer_creates_json_and_markdown_with_honest_labels(self):
        with TemporaryDirectory() as directory:
            target = Path(directory)
            for rel in (audit.MARKETLAB_PATH, audit.PICKS_PATH, audit.SLATE_PATH, audit.INJURIES_PATH,
                        Path("data/marketlab/backfill_status.json")):
                dest = target / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((ROOT / rel).read_bytes())
            json_path, md_path, site_json_path, site_md_path = audit.write_report(target, date(2026, 12, 18))
            data = json.loads(json_path.read_text(encoding="utf-8"))
            text = md_path.read_text(encoding="utf-8")
            self.assertEqual(json.loads(site_json_path.read_text(encoding="utf-8")), data)
            self.assertEqual(site_md_path.read_text(encoding="utf-8"), text)
            self.assertEqual(data["decision"], "NO_BET")
            self.assertIn("not DraftKings props", text)
            self.assertIn("Security flag", text)
            self.assertIn("UNVERIFIED", text)
            self.assertIn("https://", text)

    def test_deployed_page_uses_colocated_audit_assets(self):
        page = (ROOT / "site/decision-readiness.html").read_text(encoding="utf-8")
        self.assertIn("fetch('decision-readiness.json'", page)
        self.assertIn('href="decision-readiness-report.md"', page)
        for name in ("decision-readiness.json", "decision-readiness-report.md"):
            self.assertTrue((ROOT / "site" / name).is_file())
        self.assertIn('href="decision-readiness.html"', (ROOT / "site/index.html").read_text(encoding="utf-8"))
        self.assertIn('(\"decision-readiness.html\", \"Decision readiness\")', (ROOT / "scripts/build_site.py").read_text(encoding="utf-8"))

    def test_missing_replay_source_url_fails_closed(self):
        with TemporaryDirectory() as directory:
            target = Path(directory)
            for rel in (audit.MARKETLAB_PATH, audit.PICKS_PATH, audit.SLATE_PATH, audit.INJURIES_PATH,
                        Path("data/marketlab/backfill_status.json")):
                dest = target / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((ROOT / rel).read_bytes())
            status = target / "data/marketlab/backfill_status.json"
            value = json.loads(status.read_text())
            value["base"] = ""
            status.write_text(json.dumps(value))
            with self.assertRaisesRegex(ValueError, "source URLs"):
                audit.build_report(target, date(2026, 12, 18))


if __name__ == "__main__":
    unittest.main()
