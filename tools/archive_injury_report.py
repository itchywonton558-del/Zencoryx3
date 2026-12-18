#!/usr/bin/env python3
"""Archive an already retrieved official injury-report PDF and diff its text.

This utility does not download reports and does not establish source authority.
It records bytes, hashes, retrieval/revision times, and a best-effort text diff.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evidence_engine import is_official_https_url, parse_utc


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip(".-_")
    if not cleaned:
        raise ValueError("League/team values must contain at least one safe character")
    return cleaned.lower()


def _extract_text(pdf_path: Path) -> tuple[str | None, str]:
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]
        reader = PdfReader(str(pdf_path))
        return "\n".join(page.extract_text() or "" for page in reader.pages), f"pypdf:{getattr(__import__('pypdf'), '__version__', 'unknown')}"
    except ImportError:
        pass
    except Exception as exc:  # A parser error must not hide the original PDF.
        return None, f"pypdf_error:{type(exc).__name__}"
    if shutil.which("pdftotext"):
        try:
            result = subprocess.run(["pdftotext", "-layout", str(pdf_path), "-"], check=True, capture_output=True, text=True)
            return result.stdout, "pdftotext"
        except (OSError, subprocess.CalledProcessError) as exc:
            return None, f"pdftotext_error:{type(exc).__name__}"
    return None, "no_pdf_text_parser_available"


def archive_report(pdf_path: Path, *, league: str, team: str, source_url: str,
                   report_revision_time_utc: str | None, retrieved_at_utc: str | None = None,
                   archive_root: Path = Path("data/injuries")) -> dict[str, Any]:
    if not pdf_path.is_file():
        raise ValueError(f"PDF file not found: {pdf_path}")
    if not is_official_https_url(source_url):
        raise ValueError("Source must be HTTPS on an allowlisted official-domain suffix")
    retrieved = parse_utc(retrieved_at_utc) if retrieved_at_utc else datetime.now(timezone.utc)
    if retrieved is None:
        raise ValueError("Retrieval time must be timezone-aware ISO-8601")
    revision = parse_utc(report_revision_time_utc)
    raw = pdf_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    day = retrieved.strftime("%Y-%m-%d")
    timestamp = retrieved.strftime("%Y-%m-%dT%H-%M-%SZ")
    team_dir = archive_root / _slug(league) / _slug(team)
    destination_dir = team_dir / day
    destination_dir.mkdir(parents=True, exist_ok=True)
    archive_pdf = destination_dir / f"{timestamp}_{digest[:16]}.pdf"
    archive_pdf.write_bytes(raw)
    text, parser = _extract_text(archive_pdf)
    text_path = archive_pdf.with_suffix(".txt")
    diff_path = archive_pdf.with_suffix(".diff.txt")
    metadata_path = archive_pdf.with_suffix(".json")

    previous_metadata = None
    previous_metadata_path = None
    previous_candidates = []
    for candidate in team_dir.rglob("*.json"):
        if candidate == metadata_path:
            continue
        try:
            record = json.loads(candidate.read_text(encoding="utf-8"))
            observed = parse_utc(record.get("retrieved_at_utc"))
            if observed is not None and observed < retrieved:
                previous_candidates.append((observed, candidate, record))
        except (OSError, json.JSONDecodeError):
            continue
    if previous_candidates:
        _, previous_metadata_path, previous_metadata = max(previous_candidates, key=lambda item: item[0])

    if text is not None:
        text_path.write_text(text, encoding="utf-8")
    diff_status = "text_unavailable"
    changed_lines = None
    if text is not None and previous_metadata and previous_metadata_path:
        previous_text_name = previous_metadata.get("text_file")
        previous_text_path = previous_metadata_path.parent / previous_text_name if previous_text_name else None
        if previous_text_path and previous_text_path.is_file():
            old_text = previous_text_path.read_text(encoding="utf-8", errors="replace")
            diff_lines = list(difflib.unified_diff(
                old_text.splitlines(), text.splitlines(),
                fromfile=str(previous_metadata.get("pdf_sha256", "previous")),
                tofile=digest,
                lineterm="",
            ))
            diff_path.write_text("\n".join(diff_lines) + ("\n" if diff_lines else ""), encoding="utf-8")
            changed_lines = sum(1 for line in diff_lines if line.startswith(("+", "-")) and not line.startswith(("+++", "---")))
            diff_status = "changed" if changed_lines else "no_text_change"
        else:
            diff_status = "previous_text_unavailable"
    elif text is not None:
        diff_status = "baseline_no_previous_report"

    metadata = {
        "schema_version": 1,
        "league": league,
        "team": team,
        "source_url": source_url,
        "source_authority_independently_verified": False,
        "report_revision_time_utc": revision.isoformat().replace("+00:00", "Z") if revision else None,
        "retrieved_at_utc": retrieved.isoformat().replace("+00:00", "Z"),
        "archive_pdf": str(archive_pdf),
        "pdf_sha256": digest,
        "previous_pdf_sha256": previous_metadata.get("pdf_sha256") if previous_metadata else None,
        "text_file": text_path.name if text is not None else None,
        "diff_file": diff_path.name if diff_path.exists() else None,
        "diff_status": diff_status,
        "changed_text_lines": changed_lines,
        "text_parser": parser,
        "verification_status": "unverified_source_or_revision" if revision is None else "archived_source_not_independently_verified",
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="Already-retrieved source PDF")
    parser.add_argument("--league", required=True)
    parser.add_argument("--team", required=True)
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--report-revision-time", help="Exact source revision timestamp, if present")
    parser.add_argument("--retrieved-at", help="Timezone-aware ISO timestamp; defaults to current UTC")
    parser.add_argument("--archive-root", type=Path, default=Path("data/injuries"))
    args = parser.parse_args()
    try:
        result = archive_report(
            args.pdf, league=args.league, team=args.team, source_url=args.source_url,
            report_revision_time_utc=args.report_revision_time,
            retrieved_at_utc=args.retrieved_at, archive_root=args.archive_root,
        )
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    if result["verification_status"] != "archived_source_not_independently_verified":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
