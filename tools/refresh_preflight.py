#!/usr/bin/env python3
"""Daily fail-closed source freshness preflight; does not fetch or publish data."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evidence_engine import is_official_https_url, parse_utc


def inspect_snapshot(snapshot, now: datetime) -> list[str]:
    errors: list[str] = []
    if not isinstance(snapshot, dict):
        return ["snapshot row is not an object"]
    if snapshot.get("verified_official") is not True:
        errors.append("source not independently verified")
    if not is_official_https_url(str(snapshot.get("official_source_url", ""))):
        errors.append("official HTTPS source URL missing or outside allowlist")
    digest = snapshot.get("source_sha256")
    if not isinstance(digest, str) or len(digest) != 64:
        errors.append("source SHA-256 missing")
    else:
        try:
            int(digest, 16)
        except ValueError:
            errors.append("source SHA-256 is not hexadecimal")
    retrieved = parse_utc(snapshot.get("retrieved_at_utc"))
    if retrieved is None:
        errors.append("retrieval timestamp missing or timezone-naive")
    elif retrieved > now:
        errors.append("retrieval timestamp is in the future")
    max_age = snapshot.get("freshness_max_age_seconds")
    if not isinstance(max_age, (int, float)) or max_age <= 0:
        errors.append("positive freshness_max_age_seconds is required")
    elif retrieved is not None and (now - retrieved).total_seconds() > max_age:
        errors.append("snapshot is stale")
    if snapshot.get("family") == "injury_report" and parse_utc(snapshot.get("report_revision_time_utc")) is None:
        errors.append("injury report revision time missing")
    if snapshot.get("family") in {"schedule", "standings", "team_stats_traditional", "team_stats_opponent", "team_stats_advanced"}:
        if not snapshot.get("season"):
            errors.append("season/as-of coverage missing")
    return errors


def main() -> int:
    signal_data = ROOT / "data/site/signal-desk"
    manifest = json.loads((signal_data / "snapshot_manifest.json").read_text(encoding="utf-8"))
    requirements = json.loads((signal_data / "requirements.json").read_text(encoding="utf-8"))["requirements"]
    picks = json.loads((signal_data / "picks.json").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    snapshots = manifest.get("snapshots", [])
    missing: list[str] = []
    invalid: list[str] = []
    for required in manifest.get("required_snapshots", []):
        match = next((snapshot for snapshot in snapshots if isinstance(snapshot, dict)
                      and snapshot.get("family") == required.get("family")
                      and snapshot.get("scope") == required.get("scope")), None)
        label = f"{required.get('family')} / {required.get('scope')}"
        if match is None:
            missing.append(label)
            continue
        reasons = inspect_snapshot(match, now)
        if reasons:
            invalid.append(f"{label}: " + "; ".join(reasons))

    blocked_requirements = [row for row in requirements if row.get("status") != "verified"]
    timestamp = now.isoformat().replace("+00:00", "Z")
    decision = "BLOCKED" if missing or invalid or blocked_requirements else "INPUTS FRESH — REBUILD ADAPTER STILL REQUIRED"
    lines = [
        "# Daily source freshness preflight",
        "",
        f"Run time (UTC): `{timestamp}`",
        "",
        f"**Result: {decision}.**",
        "",
        "This job does not fetch external sites, rebuild projections, publish picks, settle games, or place trades.",
        "It validates archived snapshot provenance/freshness and refuses downstream publication when anything is absent.",
        "",
        f"- Required snapshot scopes: **{len(manifest.get('required_snapshots', []))}**",
        f"- Missing snapshot scopes: **{len(missing)}**",
        f"- Invalid/stale snapshot scopes: **{len(invalid)}**",
        f"- Unverified source requirements: **{len(blocked_requirements)} / {len(requirements)}**",
        f"- Published picks in checked-in snapshot: **{len(picks.get('picks', []))}**",
    ]
    if missing:
        lines += ["", "## Missing", *[f"- {item}" for item in missing]]
    if invalid:
        lines += ["", "## Invalid or stale", *[f"- {item}" for item in invalid]]
    lines += ["", "No source adapters or rebuild step are configured in this checkout."]
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    if picks.get("picks") and (missing or invalid or blocked_requirements):
        print("ERROR: picks exist while required source gates are blocked.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
