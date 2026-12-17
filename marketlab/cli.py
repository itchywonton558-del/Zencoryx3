"""marketlab command line — the whole testbed in one entry point.

    python -m marketlab.cli run            # offline: replay recorded data -> report
    python -m marketlab.cli run --fetch    # CI: backfill public history first
    python -m marketlab.cli verify-specs   # frozen-spec integrity check

`run` never touches the network unless --fetch is passed, and never places an
order under any flag.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .report import build_report, write_report
from .replay import replay_all
from .series import build_series, load_resolutions
from .strategies import SpecError, load_specs


def cmd_verify_specs() -> int:
    try:
        specs = load_specs()
    except SpecError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1
    print(json.dumps({"ok": True, "specs": [
        {"id": s["id"], "frozen_at": s["frozen_at"]} for s in specs]}))
    return 0


def cmd_run(fetch: bool = False, max_tickers: int = 150) -> int:
    backfill_status = None
    status_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "..", "data", "marketlab", "backfill_status.json")
    if fetch:
        from .backfill import run as backfill_run
        backfill_status = backfill_run(max_tickers=max_tickers)
    elif os.path.exists(status_path):
        try:
            backfill_status = json.load(open(status_path, encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            backfill_status = None

    specs = load_specs()
    series, series_stats = build_series()
    resolutions = load_resolutions()
    replay_doc = replay_all(specs=specs, series=series, resolutions=resolutions)
    replay_doc["series_stats"] = series_stats
    report = build_report(replay_doc, series_stats=series_stats,
                          backfill_status=backfill_status)
    out_data, out_site = write_report(report)

    summary = {
        "ok": True,
        "data_class": report["data_class"],
        "series": series_stats,
        "backfill_status": (backfill_status or {}).get("status", "not_run"),
        "totals": report["totals"],
        "strategies": [
            {"id": s["id"], "n_graded": s["n_graded"], "n_open": s["n_open"],
             "net_pnl_cents": s["net_pnl_cents"],
             "promising": s["promotion"]["promising"],
             "robust": s["promotion"]["robust_to_multiple_testing"]}
            for s in report["strategies"]],
        "wrote": [os.path.relpath(out_data), os.path.relpath(out_site)],
    }
    print(json.dumps(summary, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if args else 2
    cmd = args[0]
    if cmd == "verify-specs":
        return cmd_verify_specs()
    if cmd == "run":
        fetch = "--fetch" in args
        max_tickers = 150
        if "--max-tickers" in args:
            try:
                max_tickers = int(args[args.index("--max-tickers") + 1])
            except (ValueError, IndexError):
                print("bad --max-tickers", file=sys.stderr)
                return 2
        return cmd_run(fetch=fetch, max_tickers=max_tickers)
    print(f"unknown command: {cmd}", file=sys.stderr)
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
