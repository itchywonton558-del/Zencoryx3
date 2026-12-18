"""Offline CLI: python -m research_2f6d5539.cli verify-specs | run."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .data import (DataError, coverage_summary, load_fee_schedule,
                   load_resolutions, load_ticks, validate_fee_window)
from .report import DEFAULT_OUT, DEFAULT_SITE_OUT, ROOT, display_path, run
from .specs import SpecError, load_specs, verify_lockfile

STUDY_PATHS = ("research_2f6d5539", "tests/test_2f6d5539_research.py")


def _git(root: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args], cwd=root, text=True, capture_output=True, check=False,
    )
    if completed.returncode:
        raise SpecError(f"git {' '.join(args)} failed: {completed.stderr.strip()}")
    return completed.stdout.strip()


def shared_universe(specs: list[dict]) -> dict:
    identities = {
        (
            s["universe"]["ticks_path"], s["universe"]["ticks_sha256"],
            s["universe"]["resolutions_path"], s["universe"]["resolutions_sha256"],
            s["universe"]["fee_schedule_path"], s["universe"]["fee_schedule_sha256"],
            tuple(sorted(s["universe"]["include_series"])),
        )
        for s in specs
    }
    if len(identities) != 1:
        raise SpecError("strategies do not share one pinned input/fee universe")
    identity = next(iter(identities))
    return {
        "ticks_path": identity[0], "ticks_sha256": identity[1],
        "resolutions_path": identity[2], "resolutions_sha256": identity[3],
        "fee_schedule_path": identity[4], "fee_schedule_sha256": identity[5],
        "include_series": set(identity[6]),
    }


def _load_shared_fee(specs: list[dict]) -> tuple[dict, dict, dict]:
    universe = shared_universe(specs)
    fee_schedule, stats = load_fee_schedule(
        ROOT / universe["fee_schedule_path"], universe["include_series"]
    )
    stats["path"] = display_path(stats["path"])
    return universe, fee_schedule, stats


def verify() -> dict:
    """Verify hashes and schemas only; never call the replay or compute PnL."""
    specs, inputs = load_specs(ROOT)
    lock = verify_lockfile()
    universe, fee_schedule, fee_stats = _load_shared_fee(specs)
    series, tick_stats = load_ticks(ROOT / universe["ticks_path"])
    resolutions, resolution_stats = load_resolutions(ROOT / universe["resolutions_path"])
    validate_fee_window(fee_schedule, series)
    tick_stats["path"] = display_path(tick_stats["path"])
    resolution_stats["path"] = display_path(resolution_stats["path"])
    eligible = coverage_summary(series, resolutions, fee_schedule, universe["include_series"])
    return {
        "ok": True, "lockfile_revision": lock["revision"],
        "specs": [{"id": s["id"], "frozen_at": s["frozen_at"]} for s in specs],
        "inputs": inputs, "fee_evidence": fee_stats,
        "input_schema": {
            "ticks": tick_stats, "resolutions": resolution_stats,
            "eligible_coverage": {
                key: value for key, value in eligible.items() if key != "series"
            },
        },
        "replay_executed": False,
    }


def git_preflight(paths: list[str]) -> dict:
    """Require the exact study/evidence paths to be clean at a named commit."""
    head = _git(ROOT, "rev-parse", "HEAD")
    branch = _git(ROOT, "branch", "--show-current")
    status = _git(ROOT, "status", "--short", "--untracked-files=all", "--", *paths)
    if status:
        raise SpecError(f"pinned study paths are not clean at {head}:\n{status}")
    source_commits = {
        path: _git(ROOT, "log", "-1", "--format=%H", "--", path)
        for path in paths
    }
    return {
        "specs_and_inputs_verified": True,
        "git_head": head, "branch": branch, "pinned_paths_clean": True,
        "input_source_commits": source_commits,
    }


def execute(out_dir: Path = DEFAULT_OUT, site_out: Path = DEFAULT_SITE_OUT) -> dict:
    specs, inputs = load_specs(ROOT)
    universe, fee_schedule, fee_stats = _load_shared_fee(specs)
    pinned_paths = [
        universe["ticks_path"], universe["resolutions_path"],
        universe["fee_schedule_path"], *STUDY_PATHS,
    ]
    preflight = git_preflight(pinned_paths)
    preflight["lockfile_revision"] = verify_lockfile()["revision"]
    preflight["fee_evidence"] = fee_stats
    series, tick_stats = load_ticks(ROOT / universe["ticks_path"])
    resolutions, resolution_stats = load_resolutions(ROOT / universe["resolutions_path"])
    validate_fee_window(fee_schedule, series)
    tick_stats["path"] = display_path(tick_stats["path"])
    resolution_stats["path"] = display_path(resolution_stats["path"])
    eligible = coverage_summary(series, resolutions, fee_schedule, universe["include_series"])
    coverage = {
        "ticks": tick_stats, "resolutions": resolution_stats,
        "fee_evidence": fee_stats, "eligible": eligible,
    }
    report = run(
        specs, inputs, series, resolutions, coverage, fee_schedule, preflight,
        out_dir=out_dir, site_out=site_out,
    )
    return {
        "ok": True, "data_class": report["data_class"], "totals": report["totals"],
        "strategies": [{
            "id": row["id"], "n_graded": row["n_graded"], "n_open": row["n_open"],
            "net_pnl_cents": row["net_pnl_cents"],
            "promising": row["promotion"]["promising"], "robust": row["promotion"]["robust"],
        } for row in report["strategies"]],
        "artifacts": report["artifacts"],
    }


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("verify-specs", help="verify frozen hashes/schemas; do not replay")
    run_parser = commands.add_parser("run", help="run the pinned offline recorded replay")
    run_parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    run_parser.add_argument("--site-out", type=Path, default=DEFAULT_SITE_OUT)
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        result = verify() if args.command == "verify-specs" else execute(
            out_dir=args.out, site_out=args.site_out
        )
        print(json.dumps(result, indent=1, ensure_ascii=False))
        return 0
    except (SpecError, DataError, OSError, ValueError, KeyError, ArithmeticError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=1), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
