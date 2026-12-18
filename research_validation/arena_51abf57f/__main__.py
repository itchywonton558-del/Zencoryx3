"""CLI for the session-scoped offline replay; no network or order path."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from .replay import (DEFAULT_RESOLUTIONS, DEFAULT_TICKS, ROOT, ReplayError,
                     load_protocol, render_report, replay)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticks", type=Path, default=DEFAULT_TICKS)
    parser.add_argument("--resolutions", type=Path, default=DEFAULT_RESOLUTIONS)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "research_validation/arena_51abf57f/results/replay.json")
    parser.add_argument("--report", type=Path,
                        default=ROOT / "reports/verification-2026-12-18-51abf57f.md")
    args = parser.parse_args()
    try:
        protocol = load_protocol()
        result = replay(protocol, args.ticks, args.resolutions)
        result["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
                               encoding="utf-8")
        args.report.write_text(render_report(result), encoding="utf-8")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(2, f"replay rejected: {exc}\n")
    print(json.dumps({
        "output": str(args.output), "report": str(args.report),
        "decision": result["decision"], "trading_authorized": result["trading_authorized"],
        "counts": result["counts"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
