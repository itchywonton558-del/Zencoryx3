import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.archive_injury_report import archive_report


class InjuryArchiveTests(unittest.TestCase):
    def test_archives_timestamped_pdfs_and_diffs_across_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "archive"
            first_pdf = Path(tmp) / "first.pdf"
            second_pdf = Path(tmp) / "second.pdf"
            first_pdf.write_bytes(b"synthetic-pdf-one")
            second_pdf.write_bytes(b"synthetic-pdf-two")
            with patch("tools.archive_injury_report._extract_text", side_effect=[("Player A: questionable", "test"), ("Player A: out", "test")]):
                first = archive_report(
                    first_pdf, league="NBA", team="Test Team",
                    source_url="https://official.nba.com/injury-report",
                    report_revision_time_utc="2026-12-16T10:00:00Z",
                    retrieved_at_utc="2026-12-16T10:05:00Z",
                    archive_root=root,
                )
                second = archive_report(
                    second_pdf, league="NBA", team="Test Team",
                    source_url="https://official.nba.com/injury-report",
                    report_revision_time_utc="2026-12-17T10:00:00Z",
                    retrieved_at_utc="2026-12-17T10:05:00Z",
                    archive_root=root,
                )
            self.assertEqual(second["previous_pdf_sha256"], first["pdf_sha256"])
            self.assertEqual(second["diff_status"], "changed")
            diff_path = Path(second["archive_pdf"]).with_suffix(".diff.txt")
            self.assertTrue(diff_path.is_file())
            self.assertIn("questionable", diff_path.read_text(encoding="utf-8"))
            metadata_path = Path(second["archive_pdf"]).with_suffix(".json")
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            self.assertFalse(metadata["source_authority_independently_verified"])
            self.assertEqual(metadata["report_revision_time_utc"], "2026-12-17T10:00:00Z")


if __name__ == "__main__":
    unittest.main()
