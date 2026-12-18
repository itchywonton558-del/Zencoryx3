"""Command line entry point for frozen NCAAB research runs (offline; never trades)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .prereg import PreregistrationError, verify
from .replay import (
    GAME_LOG_ROOT,
    PREREG_PATH,
    REPORT_PATH,
    RESULTS_PATH,
    OUTPUT_PATH,
    build_research_report,
    write_report,
)
from .replay_v2 import (
    OUTPUT_PATH_V2,
    PREREG_PATH_V2,
    REPORT_PATH_V2,
    build_report_v2,
    write_report_v2,
)


def _summary(report: dict[str, Any]) -> dict[str, Any]:
    input_artifact = report.get("input_artifact") or report.get("input_artifacts", {}).get("official_results", {})
    return {
        "decision": report["decision"],
        "data_class": report["data_class"],
        "input_sha256": input_artifact.get("sha256"),
        "preregistration": report["preregistration"],
        "upcoming_projection_gate": report["future_schedule_audit"],
        "total_model_status": report["method"]["total_status"],
        "leagues": {
            league: {
                "accepted_finals": item["accepted_final_games"],
                "oos_predictions": item["oos_predictions"],
                "residual_correlation": item["oos_residual_correlation_between_estimators"],
                "models": {
                    key: {
                        "mae_points": model["mae_points"],
                        "baseline_mae_points": model["baseline_mae_points"],
                        "mae_improvement_points": model["mae_improvement_points"],
                        "skill_gate": model["skill_gates"]["overall"],
                        "team_luck_gate": model["team_luck"]["gate"],
                    }
                    for key, model in item["models"].items()
                },
            }
            for league, item in report["leagues"].items()
        },
    }


def run(args: argparse.Namespace) -> int:
    try:
        registered = verify(args.prereg)
        if args.expected_sha256 and registered["sha256"] != args.expected_sha256:
            raise PreregistrationError("pre-registration SHA-256 does not match required value")
        report = build_research_report(args.results, args.game_logs)
        if report["preregistration"]["sha256"] != registered["sha256"]:
            raise PreregistrationError("registration changed while the run was being built")
        write_report(report, args.output, args.markdown)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 2
    print(json.dumps(_summary(report), indent=2, sort_keys=True))
    return 0


def run_v2(args: argparse.Namespace) -> int:
    try:
        registered = verify(args.prereg)
        if args.expected_sha256 and registered["sha256"] != args.expected_sha256:
            raise PreregistrationError("v2 pre-registration SHA-256 does not match required value")
        report = build_report_v2(args.results, args.game_logs)
        if report["preregistration"]["sha256"] != registered["sha256"]:
            raise PreregistrationError("v2 registration changed while the run was being built")
        write_report_v2(report, args.output, args.markdown)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 2
    print(json.dumps(_summary(report), indent=2, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline NCAAB line research; no orders or credentials")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("verify-prereg", help="verify the frozen strategy specification")
    check.add_argument("--prereg", default=str(PREREG_PATH))
    run_parser = sub.add_parser("run", help="run walk-forward research on committed official finals")
    run_parser.add_argument("--results", default=str(RESULTS_PATH))
    run_parser.add_argument("--game-logs", default=str(GAME_LOG_ROOT))
    run_parser.add_argument("--prereg", default=str(PREREG_PATH))
    run_parser.add_argument("--expected-sha256", default="")
    run_parser.add_argument("--output", default=str(OUTPUT_PATH))
    run_parser.add_argument("--markdown", default=str(REPORT_PATH))
    run_v2_parser = sub.add_parser("run-v2", help="run the separately frozen player-rotation spread experiment")
    run_v2_parser.add_argument("--results", default=str(RESULTS_PATH))
    run_v2_parser.add_argument("--game-logs", default=str(GAME_LOG_ROOT))
    run_v2_parser.add_argument("--prereg", default=str(PREREG_PATH_V2))
    run_v2_parser.add_argument("--expected-sha256", default="")
    run_v2_parser.add_argument("--output", default=str(OUTPUT_PATH_V2))
    run_v2_parser.add_argument("--markdown", default=str(REPORT_PATH_V2))
    args = parser.parse_args(argv)
    if args.command == "verify-prereg":
        try:
            print(json.dumps(verify(args.prereg), indent=2, sort_keys=True))
            return 0
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
            return 2
    if args.command == "run-v2":
        return run_v2(args)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
