"""marketlab command line — the whole testbed in one entry point.

    python -m marketlab.cli run            # offline: replay recorded data -> report
    python -m marketlab.cli run --force    # offline: rebuild even if inputs are unchanged
    python -m marketlab.cli run --force --replay-out data/review/replay.json
                                           # also preserve the complete replay
    python -m marketlab.cli run --fetch    # CI: backfill public history first
    python -m marketlab.cli run --fetch --min-interval-min 55
                                           # rate guard: skip the network leg when
                                           # the last fetch is fresher than N minutes
    python -m marketlab.cli verify-specs   # frozen-spec integrity check

`run` never touches the network unless --fetch is passed, and never places an
order under any flag.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

from .report import build_report, write_report
from .replay import replay_all
from .series import build_series, load_resolutions
from .strategies import SpecError, load_specs

REPORT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                           "data", "marketlab", "report.json")
STATUS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                           "data", "marketlab", "backfill_status.json")


def cmd_verify_specs() -> int:
    try:
        specs = load_specs()
    except SpecError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1
    print(json.dumps({"ok": True, "specs": [
        {"id": s["id"], "frozen_at": s["frozen_at"]} for s in specs]}))
    return 0


def _inputs_fingerprint() -> str:
    """Cheap content hash of every replay input — used to skip no-op runs."""
    import hashlib
    h = hashlib.sha256()
    paths = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                          "data", "site", "kalshi", "ticks.jsonl"),
             os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                          "data", "marketlab", "resolutions.json")]
    candles_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                               "data", "marketlab", "candles")
    if os.path.isdir(candles_dir):
        for fn in sorted(os.listdir(candles_dir)):
            paths.append(os.path.join(candles_dir, fn))
    for p in paths:
        h.update(os.path.basename(p).encode())
        if os.path.exists(p):
            with open(p, "rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    h.update(chunk)
        else:
            h.update(b"<absent>")
    return h.hexdigest()


def cmd_run(fetch: bool = False, max_tickers: int = 150,
            min_interval_min: int = 0, force: bool = False,
            replay_out: str | None = None) -> int:
    backfill_status = None
    status_path = STATUS_PATH
    if os.path.exists(status_path):
        try:
            backfill_status = json.load(open(status_path, encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            backfill_status = None

    # Rate-limit / churn guard: a scheduled or workflow_run trigger may fire
    # right after a fresh fetch; re-fetching adds nothing (and hammers the
    # public API), so skip the network leg but still replay if inputs moved.
    fetch_now = fetch
    fetch_skipped_reason = None
    if fetch and min_interval_min > 0 and backfill_status:
        from .series import parse_ts
        try:
            age_min = (datetime.now(timezone.utc) -
                       parse_ts(backfill_status.get("fetched_at"))).total_seconds() / 60.0
            if age_min < min_interval_min:
                fetch_now = False
                fetch_skipped_reason = (f"last fetch {age_min:.0f} min ago < "
                                        f"{min_interval_min} min interval")
        except (TypeError, ValueError, KeyError):
            pass  # no usable timestamp: fetch fresh

    inputs_fp = _inputs_fingerprint()
    report_path = REPORT_PATH
    last_fp = None
    if os.path.exists(report_path):
        try:
            last_fp = json.load(open(report_path, encoding="utf-8")).get(
                "inputs_fingerprint")
        except (json.JSONDecodeError, OSError, AttributeError):
            last_fp = None

    if not fetch_now and not force and last_fp == inputs_fp:
        print(json.dumps({"ok": True, "skipped": "inputs unchanged; fetch "
                          f"not due ({fetch_skipped_reason or 'no fetch requested'})",
                          "inputs_fingerprint": inputs_fp[:16]}))
        return 0

    if fetch_now:
        from .backfill import run as backfill_run
        backfill_status = backfill_run(max_tickers=max_tickers)
        # Backfill changes the very inputs being hashed. Label the report with
        # the bytes actually replayed, not the pre-fetch fingerprint used above
        # for the no-op decision.
        inputs_fp = _inputs_fingerprint()

    specs = load_specs()
    series, series_stats = build_series()
    resolutions = load_resolutions()
    replay_doc = replay_all(specs=specs, series=series, resolutions=resolutions)
    replay_doc["series_stats"] = series_stats
    replay_path = None
    if replay_out is not None:
        # Optional complete evidence for independent audits. The published report
        # remains truncated; this file is written only by an explicit request.
        replay_path = os.path.abspath(replay_out)
        os.makedirs(os.path.dirname(replay_path), exist_ok=True)
        with open(replay_path, "w", encoding="utf-8") as fh:
            json.dump(replay_doc, fh, indent=1, ensure_ascii=False, allow_nan=False)
            fh.write("\n")
    report = build_report(replay_doc, series_stats=series_stats,
                          backfill_status=backfill_status)
    report["inputs_fingerprint"] = inputs_fp
    report["fetch_skipped_reason"] = fetch_skipped_reason
    out_data, out_site = write_report(report)

    summary = {
        "ok": True,
        "data_class": report["data_class"],
        "series": series_stats,
        "backfill_status": (backfill_status or {}).get("status", "not_run"),
        "fetch_skipped_reason": fetch_skipped_reason,
        "totals": report["totals"],
        "strategies": [
            {"id": s["id"], "n_graded": s["n_graded"], "n_open": s["n_open"],
             "net_pnl_cents": s["net_pnl_cents"],
             "promising": s["promotion"]["promising"],
             "robust": s["promotion"]["robust_to_multiple_testing"]}
            for s in report["strategies"]],
        "wrote": [os.path.relpath(out_data), os.path.relpath(out_site)]
                 + ([os.path.relpath(replay_path)] if replay_path else []),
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
        min_interval = 0
        replay_out = None
        if "--replay-out" in args:
            try:
                replay_out = args[args.index("--replay-out") + 1]
            except IndexError:
                print("bad --replay-out", file=sys.stderr)
                return 2
            if not replay_out or replay_out.startswith("--"):
                print("bad --replay-out", file=sys.stderr)
                return 2
        for flag, sink in (("--max-tickers", "max_tickers"),
                           ("--min-interval-min", "min_interval")):
            if flag in args:
                try:
                    val = int(args[args.index(flag) + 1])
                except (ValueError, IndexError):
                    print(f"bad {flag}", file=sys.stderr)
                    return 2
                if sink == "max_tickers":
                    max_tickers = val
                else:
                    min_interval = val
        return cmd_run(fetch=fetch, max_tickers=max_tickers,
                       min_interval_min=min_interval, force="--force" in args,
                       replay_out=replay_out)
    print(f"unknown command: {cmd}", file=sys.stderr)
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
