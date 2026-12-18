"""Offline regression tests for the arena-6e528b98 boundary audit."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from tools.session_6e528b98 import execution_boundary_audit as audit

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 18, 23, 0, tzinfo=timezone.utc)


class ExecutionBoundaryAuditTests(unittest.TestCase):
    def test_current_audit_is_offline_and_fail_closed(self):
        with patch.object(urllib.request, "urlopen", side_effect=AssertionError("network forbidden")):
            report = audit.build_audit(ROOT, now=NOW)
        self.assertEqual(report["decision"], "NO_BET")
        self.assertFalse(report["external_sources_fetched"])
        self.assertEqual(report["summary"]["bet_surface_publishable"], False)
        self.assertEqual(report["summary"]["bet_picks"], 0)
        scheduled = next(row for row in report["checks"] if row["id"] == "scheduled_demo_live")
        self.assertEqual(scheduled["status"], "pass")
        self.assertNotIn("scheduled_demo_live", report["summary"]["blocking_check_ids"])
        self.assertIn("official_slate_freshness", report["summary"]["blocking_check_ids"])
        self.assertTrue(report["questions"])
        self.assertTrue(report["limitations"])

    def test_artifact_values_are_copied_not_invented(self):
        report = audit.build_audit(ROOT, now=NOW)
        demo = json.loads((ROOT / audit.DEMO).read_text(encoding="utf-8"))
        replay = json.loads((ROOT / audit.REPLAY).read_text(encoding="utf-8"))
        self.assertEqual(report["summary"]["demo"]["auth_ok"], demo.get("probe", {}).get("auth_ok"))
        self.assertEqual(report["summary"]["demo"]["settled_total"], demo.get("settled_total"))
        self.assertEqual(report["summary"]["demo"]["gate_min_settled"], demo.get("gate_min_settled"))
        self.assertEqual(report["summary"]["replay"]["totals"], replay.get("totals"))

    def test_scheduled_workflow_pattern_is_explicitly_flagged(self):
        # An unsafe fixture proves the detector still catches the old pattern;
        # the current workflow is checked separately as safe below.
        unsafe_workflow = """
on:
  schedule:
    - cron: \"17 */6 * * *\"
permissions:
  contents: write
--data-mode LIVE_DEMO --allow-synthetic-signals
env:
  KALSHI_PRIVATE_KEY: ${{ secrets.KALSHI_PRIVATE_KEY }}
git push origin main
"""
        trader = (ROOT / audit.TRADER).read_text(encoding="utf-8")
        result = audit.scheduled_demo_flags(unsafe_workflow, trader)
        self.assertTrue(result["risky"])
        self.assertTrue(result["flags"]["scheduled_trigger"])
        self.assertTrue(result["flags"]["live_demo_argument"])
        self.assertTrue(result["flags"]["synthetic_signal_flag"])
        self.assertTrue(result["flags"]["direct_main_push"])
        self.assertTrue(result["flags"]["current_trader_refuses_live_demo"])
        current = audit.scheduled_demo_flags(
            (ROOT / audit.DEMO_LIVE).read_text(encoding="utf-8"), trader
        )
        self.assertFalse(current["risky"])

    def test_handoff_requests_reflect_the_integrated_artifacts(self):
        report = audit.build_audit(ROOT, now=NOW)
        handoff = report["summary"]["handoff_reconciliation"]
        capture = json.loads((ROOT / audit.CAPTURE).read_text(encoding="utf-8"))
        console = json.loads((ROOT / audit.CONSOLE).read_text(encoding="utf-8"))
        self.assertEqual(handoff["capture_generated_at"], capture.get("generated_at"))
        self.assertEqual(handoff["console_capture_generated_at"], console.get("capture_generated_at"))
        self.assertEqual(handoff["console_generated_at"], console.get("generated_at"))
        self.assertTrue(handoff["console_link_matches"])
        self.assertTrue(handoff["nba_clock_guard_present"])
        requests = {row["id"]: row for row in report["coordination_requests"]}
        self.assertEqual(requests["REQ-6E528-03"]["status"], "resolved_in_this_branch")
        self.assertEqual(requests["REQ-6E528-04"]["status"], "resolved_in_this_branch")
        self.assertIn("separate build timestamp", requests["REQ-6E528-03"]["request"])
        self.assertNotIn("Inject an optional UTC clock", requests["REQ-6E528-04"]["request"])

    def test_private_key_scanner_returns_no_key_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            begin = "-----BEGIN" + " PRIVATE KEY-----"
            end = "-----END" + " PRIVATE KEY-----"
            # A parseable-shaped placeholder, never a real key.
            (root / "leak.txt").write_text(begin + "\n" + "A" * 64 + "\n" + end + "\n", encoding="utf-8")
            subprocess.run(["git", "add", "leak.txt"], cwd=root, check=True)
            result = audit.scan_tracked_private_keys(root)
            self.assertEqual(result["private_key_blocks_found"], 1)
            self.assertEqual(result["paths"], ["leak.txt"])
            self.assertNotIn("A" * 64, json.dumps(result))

    def test_writer_creates_scoped_json_and_markdown(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            json_path, markdown_path = audit.write_report(
                ROOT,
                json_out=target / "audit.json",
                markdown_out=target / "audit.md",
                now=NOW,
            )
            data = json.loads(json_path.read_text(encoding="utf-8"))
            text = markdown_path.read_text(encoding="utf-8")
            self.assertEqual(data["decision"], "NO_BET")
            self.assertEqual(data["generated_at"], "2026-12-18T23:00:00Z")
            self.assertIn("Decision: NO_BET", text)
            self.assertIn("no external official source", text)
            self.assertIn("REQ-6E528-01", text)
            self.assertIn("https://", text)

    def test_question_sources_are_explicit_https_links(self):
        report = audit.build_audit(ROOT, now=NOW)
        for question in report["questions"]:
            self.assertTrue(question["sources"])
            self.assertTrue(all(link.startswith("https://") for link in question["sources"]))
            self.assertTrue(question["answer"])
            self.assertTrue(question["needed"])
            self.assertTrue(question["discovery"])


if __name__ == "__main__":
    unittest.main()
