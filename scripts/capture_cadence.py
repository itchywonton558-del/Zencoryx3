#!/usr/bin/env python3
"""Measure the scheduled-capture cadence from a GitHub Actions run list.

Input: JSON produced by
  gh run list --workflow=kalshi_sports.yml --branch main --limit 200 \
    --json databaseId,conclusion,createdAt,event
Output: reports/capture_cadence.json (no network access in this script).

Definitions (fixed, so the result is reproducible):
  * only runs with event == "schedule" count as scheduled captures;
  * gap = time between consecutive scheduled run starts;
  * expected_runs = span / cron interval + 1 (default 30 min, from the workflow cron);
  * status:
      "on_cadence"  if max gap <= 2 x cron interval
      "degraded"    if mean gap <= 2 h and not on_cadence
      "stalled"     otherwise (or no scheduled runs at all)
  Thresholds are stated in the output so a reviewer can change them.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

CRON_MINUTES = 30
REPO = "itchywonton558-del/Zencoryx3"


def _ts(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def analyse(runs: list[dict], cron_minutes: int = CRON_MINUTES, repo: str = REPO) -> dict:
    sched = sorted(
        (r for r in runs if r.get("event") == "schedule"),
        key=lambda r: r["createdAt"],
    )
    failures = [r for r in sched if r.get("conclusion") not in ("success", None, "")]
    base = {
        "schema": "capture_cadence/1",
        "cron_minutes": cron_minutes,
        "thresholds": {
            "on_cadence_max_gap_min": 2 * cron_minutes,
            "degraded_mean_gap_h": 2,
        },
        "scheduled_runs": len(sched),
        "failed_runs": len(failures),
        "runs": [
            {
                "run_id": r["databaseId"],
                "started_utc": r["createdAt"],
                "conclusion": r.get("conclusion") or "unknown",
                "url": f"https://github.com/{repo}/actions/runs/{r['databaseId']}",
            }
            for r in sched
        ],
    }
    if len(sched) < 2:
        base.update(status="stalled", reason="fewer than two scheduled runs",
                    span_h=0.0, gaps_min=[], mean_gap_min=None, max_gap_min=None,
                    expected_runs=None, observed_over_expected=None)
        return base
    times = [_ts(r["createdAt"]) for r in sched]
    gaps = [(b - a).total_seconds() / 60 for a, b in zip(times, times[1:])]
    span_min = (times[-1] - times[0]).total_seconds() / 60
    mean_gap = sum(gaps) / len(gaps)
    max_gap = max(gaps)
    if max_gap <= 2 * cron_minutes:
        status = "on_cadence"
    elif mean_gap <= 2 * 60:
        status = "degraded"
    else:
        status = "stalled"
    # Runs that a perfect cron would start in the same window, including the first one.
    expected = span_min / cron_minutes + 1
    base.update(
        status=status,
        span_h=round(span_min / 60, 2),
        gaps_min=[round(g, 1) for g in gaps],
        mean_gap_min=round(mean_gap, 1),
        max_gap_min=round(max_gap, 1),
        expected_runs=round(expected, 1),
        observed_over_expected=round(len(sched) / expected, 3) if expected else None,
    )
    return base


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("input", type=Path, help="gh run list JSON export")
    ap.add_argument("--out", type=Path, default=Path("reports/capture_cadence.json"))
    ap.add_argument("--cron-minutes", type=int, default=CRON_MINUTES)
    args = ap.parse_args()
    runs = json.loads(args.input.read_text(encoding="utf-8"))
    out = analyse(runs, cron_minutes=args.cron_minutes)
    out["source"] = "gh run list export (see docstring for the command)"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"{out['status']}: {out['scheduled_runs']} scheduled runs, {out['failed_runs']} failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
