"""edgeboard command line.

    python -m edgeboard build            # replay family + observed capture -> docs/data/edge_board.json
    python -m edgeboard verify-specs     # every frozen spec sidecar verifies
    python -m edgeboard summary          # print the built document's headline

`build` never touches the network and never places an order: it reads the
capture already in the repository and the recorded replay inputs.
"""
from __future__ import annotations

import argparse
import json
import sys


def cmd_build(args: argparse.Namespace) -> int:
    from .build import build
    doc = build(capture_path=args.capture, out_path=args.out)
    head = {
        "ok": True,
        "out": args.out,
        "generated_at": doc["generated_at"],
        "capture_freshness": doc["capture"]["freshness"],
        "totals": doc["totals"],
        "strategies": [
            {"id": s["id"],
             "n_graded": s["n_graded"],
             "net_pnl_cents": s["net_pnl_cents"],
             "promising": (s["promotion"] or {}).get("promising"),
             "robust": (s["promotion"] or {}).get("robust_to_multiple_testing")}
            for s in doc["strategies"]],
    }
    print(json.dumps(head, indent=1))
    return 0


def cmd_verify_specs(_args: argparse.Namespace) -> int:
    from .family import load_family
    try:
        specs = load_family()
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1
    print(json.dumps({"ok": True, "specs": [
        {"id": s["id"], "frozen_at": s.get("frozen_at")} for s, _p in specs]}))
    return 0


def cmd_summary(_args: argparse.Namespace) -> int:
    import os
    from .build import DEFAULT_OUT
    if not os.path.exists(DEFAULT_OUT):
        print(json.dumps({"ok": False, "error": "no edge_board.json yet — run build"}))
        return 1
    doc = json.load(open(DEFAULT_OUT, encoding="utf-8"))
    print(json.dumps({
        "ok": True,
        "generated_at": doc.get("generated_at"),
        "capture": doc.get("capture", {}).get("freshness"),
        "totals": doc.get("totals"),
        "draftkings": doc.get("draftkings", {}).get("status"),
    }, indent=1))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="edgeboard")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="build docs/data/edge_board.json")
    b.add_argument("--capture", default=None, help="path to kalshi_sports.json")
    b.add_argument("--out", default=None, help="output path")
    b.set_defaults(fn=cmd_build)

    v = sub.add_parser("verify-specs", help="verify every frozen spec sidecar")
    v.set_defaults(fn=cmd_verify_specs)

    s = sub.add_parser("summary", help="print the headline of the built document")
    s.set_defaults(fn=cmd_summary)

    args = ap.parse_args(argv)
    # --capture/--out defaults resolved here so tests can pass explicit paths
    if getattr(args, "capture", None) is None:
        from .capture import DEFAULT_CAPTURE
        args.capture = DEFAULT_CAPTURE
    if getattr(args, "out", None) is None:
        from .build import DEFAULT_OUT
        args.out = DEFAULT_OUT
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
