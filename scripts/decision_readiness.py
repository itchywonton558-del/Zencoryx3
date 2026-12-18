#!/usr/bin/env python3
"""Build a source-linked, fail-closed readiness report from committed evidence.

This is an offline audit: it does not fetch feeds, call connectors, place orders,
or infer missing data. The report distinguishes recorded Kalshi replay from
sports player-prop evidence and copies only values found in committed inputs.
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MARKETLAB_PATH = Path("data/marketlab/report.json")
PICKS_PATH = Path("docs/data/picks.json")
SLATE_PATH = Path("docs/data/slate.json")
INJURIES_PATH = Path("docs/data/injuries.json")


def _read(root: Path, relative: Path) -> dict[str, Any]:
    with (root / relative).open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object in {relative}")
    return value


def _official_url(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("https://") and " " not in value


def build_report(root: Path = ROOT, as_of: date | None = None) -> dict[str, Any]:
    """Create an audit object from local snapshots. No network is used."""
    as_of = as_of or datetime.now(timezone.utc).date()
    replay = _read(root, MARKETLAB_PATH)
    picks = _read(root, PICKS_PATH)
    slate = _read(root, SLATE_PATH)
    injuries = _read(root, INJURIES_PATH)

    totals = replay.get("totals")
    strategies = replay.get("strategies")
    if not isinstance(totals, dict) or not isinstance(strategies, list):
        raise ValueError("Market replay report is missing totals or strategy rows")
    replay_url = _read(root, Path("data/marketlab/backfill_status.json")).get("base")
    fee_url = replay.get("fee_schedule_url")
    if not _official_url(replay_url) or not _official_url(fee_url):
        raise ValueError("Replay source URLs must be explicit HTTPS links")

    generated = replay.get("generated_at")
    if not isinstance(generated, str):
        raise ValueError("Replay report has no generated_at timestamp")
    try:
        snapshot_date = datetime.fromisoformat(generated.replace("Z", "+00:00")).date()
    except ValueError as exc:
        raise ValueError("Replay report generated_at is not ISO-8601") from exc

    slate_rows = slate.get("gates")
    if not isinstance(slate_rows, list):
        raise ValueError("Slate artifact has no gates list")
    source_rows = []
    for row in slate_rows:
        if not isinstance(row, dict):
            continue
        url = row.get("source_url")
        provenance_reasons = row.get("provenance_gate", {}).get("reasons", [])
        first_reason = provenance_reasons[0] if provenance_reasons else ""
        source_rows.append({
            "dataset": row.get("dataset", ""),
            "status": row.get("status", "UNVERIFIED"),
            "reason": row.get("reason") or first_reason,
            "official_source_url": url if _official_url(url) else None,
            "source_link_valid_format": _official_url(url),
            "artifact": str(SLATE_PATH),
        })

    strategy_rows = []
    for strategy in strategies:
        if not isinstance(strategy, dict):
            continue
        gates = strategy.get("gates", {})
        strategy_rows.append({
            "strategy_id": strategy.get("id"),
            "graded": strategy.get("n_graded"),
            "open": strategy.get("n_open"),
            "net_pnl_cents": strategy.get("net_pnl_cents"),
            "roi": strategy.get("roi"),
            "bootstrap_95pct": {
                "lower_cents": strategy.get("bootstrap", {}).get("ci95_lb"),
                "upper_cents": strategy.get("bootstrap", {}).get("ci95_ub"),
            },
            "bonferroni_lower_cents": strategy.get("promotion", {}).get("bonferroni_lb"),
            "gate_status": {name: gate.get("status") for name, gate in gates.items()},
            "promising": strategy.get("promotion", {}).get("promising") is True,
            "robust_to_multiple_testing": strategy.get("promotion", {}).get("robust_to_multiple_testing") is True,
            "artifact": str(MARKETLAB_PATH),
            "official_source_url": replay_url,
        })

    slate_passed = [row["dataset"] for row in source_rows if row["status"] == "VERIFIED"]
    slate_failed = [row["dataset"] for row in source_rows if row["status"] != "VERIFIED"]

    inj_banner = injuries.get("banner", {})
    injury_source = inj_banner.get("hub_url") if _official_url(inj_banner.get("hub_url")) else None
    injury_pdf = inj_banner.get("pdf_url") if _official_url(inj_banner.get("pdf_url")) else None

    return {
        "report_id": "decision-readiness-2026-12-18",
        "as_of_date": as_of.isoformat(),
        "data_class": "LOCAL_EVIDENCE_AUDIT",
        "decision": "NO_BET",
        "publication_rule": "Do not publish or place a sports player-prop bet without fresh, verified official player/stat/injury data, an independently validated out-of-sample model, and a verified DraftKings market quote.",
        "summary": {
            "latest_replay_snapshot": generated,
            "replay_snapshot_current_for_as_of_date": snapshot_date == as_of,
            "sports_prop_picks_published": len(picks.get("picks", [])) if isinstance(picks.get("picks"), list) else None,
            "sports_prop_artifact_snapshot": picks.get("generated_at"),
            "sports_prop_snapshot_current_for_as_of_date": picks.get("generated_at", "")[:10] == as_of.isoformat(),
            "bet_surface_publishable": picks.get("publishable") is True,
            "draftkings_comparison_available": False,
            "reason": picks.get("comparison_note"),
            "kalshi_replay_data_class": replay.get("data_class"),
            "replay_strategies": totals.get("strategies"),
            "replay_trades": totals.get("trades"),
            "replay_graded": totals.get("graded"),
            "replay_open": totals.get("open"),
            "replay_net_pnl_cents": totals.get("net_pnl_cents"),
            "replay_roi": totals.get("roi"),
            "promising_strategies": totals.get("promising"),
            "robust_strategies": totals.get("robust"),
            "slate_inputs_verified_in_snapshot": slate_passed,
            "slate_inputs_unverified_in_snapshot": slate_failed,
            "injury_report_revision_time": inj_banner.get("report_revision_time"),
            "injury_report_retrieval_time": inj_banner.get("retrieval_time"),
        },
        "evidence": {
            "replay": str(MARKETLAB_PATH),
            "picks": str(PICKS_PATH),
            "slate": str(SLATE_PATH),
            "injuries": str(INJURIES_PATH),
        },
        "official_source_links": {
            "kalshi_demo_market_api": replay_url,
            "kalshi_fee_schedule": fee_url,
            "injury_report_pdf": injury_pdf,
            "injury_report_hub": injury_source,
        },
        "market_replay_strategies": strategy_rows,
        "official_slate_source_status": source_rows,
        "blocking_questions": [
            {
                "question": "Can we obtain a permitted, timestamped DraftKings player-prop feed for each supported league?",
                "known": "The committed BET artifact says the DraftKings comparison is unavailable.",
                "needed": "A licensed/authorized feed, player/market identifiers, capture timestamp, price and settlement terms.",
                "discovery": "Confirm feed access and terms, then archive raw quote snapshots with retrieval timestamps and hashes.",
                "source_url": "https://sportsbook.draftkings.com/",
                "artifact": str(PICKS_PATH),
            },
            {
                "question": "Are all claimed schedule, statistics and injury inputs fresh and source-verified for the slate?",
                "known": f"{len(slate_failed)} slate input rows are not marked VERIFIED in the committed snapshot.",
                "needed": "Successful retrieval, parsed payload hash, source timestamp, and official-source validation for each row.",
                "discovery": "Repair the source adapters and require freshness plus provenance gates to pass before model execution.",
                "source_url": "https://www.nba.com/stats/teams/traditional",
                "artifact": str(SLATE_PATH),
            },
            {
                "question": "Are model estimates independent and calibrated on chronological out-of-sample player-prop outcomes?",
                "known": "The props engine labels its simple local estimators as correlated proxies and requires upstream validation before eligibility.",
                "needed": "Frozen features/model versions, settled historical lines, market prices, calibration, walk-forward holdout and confidence intervals.",
                "discovery": "Use purged chronological folds, retain all rejected/void/open observations, and compare against fee-inclusive market baselines.",
                "source_url": "https://www.nba.com/stats/players/boxscores",
                "artifact": "python/props_engine.py",
            },
            {
                "question": "Can demo execution use a rotated credential safely and can order fills be reconciled without enabling live-money execution?",
                "known": "A private key was disclosed in conversation; repository limitations mark it compromised and advise rotation. This session did not use it.",
                "needed": "Owner-rotated demo-only key stored as a GitHub Actions secret, least privilege, kill switch, idempotency and order reconciliation tests.",
                "discovery": "Rotate/revoke the exposed key outside chat; then use only the repository's secret-backed, demo-scoped workflow after paper gates pass.",
                "source_url": "https://demo-api.kalshi.co/trade-api/v2",
                "artifact": "LIMITATIONS.md",
            },
        ],
        "limitations": [
            "This is a local-file audit; no external official page was fetched during this run.",
            "Kalshi replay strategies are not NBA/NFL/NCAA player-prop strategies and do not establish DraftKings value.",
            "Replay fills use simulated execution assumptions; this report is not a live account statement.",
            "A source URL is a manual-review pointer, not proof that the linked page was reachable or that its contents match a snapshot.",
            "No credentials or connector services were used; no orders were placed.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Decision readiness audit — 2026-12-18",
        "",
        f"**Decision: {report['decision']}** — no sports player-prop bet is supported by the committed evidence.",
        "",
        "## Executive readout",
        "",
        "| Item | Observed value | Evidence | Official manual-review source |",
        "|---|---|---|---|",
        f"| Bet surface | publishable={str(summary['bet_surface_publishable']).lower()}, picks={summary['sports_prop_picks_published']}, snapshot={summary['sports_prop_artifact_snapshot']}, current={str(summary['sports_prop_snapshot_current_for_as_of_date']).lower()} | `{report['evidence']['picks']}` | [DraftKings Sportsbook](https://sportsbook.draftkings.com/)", 
        f"| DraftKings comparison | unavailable per artifact | `{report['evidence']['picks']}` | [DraftKings Sportsbook](https://sportsbook.draftkings.com/) ",
        f"| Kalshi replay | {summary['replay_trades']} trades; {summary['replay_graded']} graded; {summary['replay_open']} open | `{report['evidence']['replay']}` | [Kalshi demo API]({report['official_source_links']['kalshi_demo_market_api']})",
        f"| Replay result | net {summary['replay_net_pnl_cents']}¢; ROI {summary['replay_roi']}; robust strategies={summary['robust_strategies']} | `{report['evidence']['replay']}` | [Kalshi fee schedule]({report['official_source_links']['kalshi_fee_schedule']})",
        f"| Snapshot age | generated {summary['latest_replay_snapshot']}; current for {report['as_of_date']}={str(summary['replay_snapshot_current_for_as_of_date']).lower()} | `{report['evidence']['replay']}` | [Kalshi demo API]({report['official_source_links']['kalshi_demo_market_api']})",
        f"| NBA injury report times | revision={summary['injury_report_revision_time']}; retrieval={summary['injury_report_retrieval_time']} | `{report['evidence']['injuries']}` | [NBA injury report]({report['official_source_links']['injury_report_pdf'] or report['official_source_links']['injury_report_hub']})",
        "",
        "The replay summary is separate from player-prop performance: these are Kalshi market replay strategies, not DraftKings props. The available sports BET artifact is empty and explicitly non-publishable. No new pick or profitability claim is made.",
        "",
        "## Replay strategy results",
        "",
        "All values below are copied from the committed report artifact. Confidence intervals and gate states are replay outputs, not independent validation by this audit.",
        "",
        "| Strategy | Graded | Net P&L (¢) | ROI | 95% bootstrap CI (¢) | Bonferroni LB (¢) | Failed gates | Promising | Robust | Official source |",
        "|---|---:|---:|---:|---:|---:|---|---|---|---|",
    ]
    for row in report["market_replay_strategies"]:
        ci = row["bootstrap_95pct"]
        failed_gates = ", ".join(name for name, status in row["gate_status"].items() if status != "pass") or "none"
        lines.append(
            f"| `{row['strategy_id']}` | {row['graded']} | {row['net_pnl_cents']} | {row['roi']} | [{ci['lower_cents']}, {ci['upper_cents']}] | {row['bonferroni_lower_cents']} | {failed_gates} | {str(row['promising']).lower()} | {str(row['robust_to_multiple_testing']).lower()} | [Kalshi demo API]({row['official_source_url']}) |"
        )
    lines += [
        "",
        "## Official slate inputs — snapshot status",
        "",
        "Status is copied from the local gated artifact; it does not mean the source was freshly reached in this session.",
        "",
        "| Dataset | Status | Reason | Artifact | Official source |",
        "|---|---|---|---|---|",
    ]
    for row in report["official_slate_source_status"]:
        link = f"[{row['official_source_url']}]({row['official_source_url']})" if row["official_source_url"] else "UNVERIFIED—no URL"
        lines.append(f"| {row['dataset']} | {row['status']} | {row['reason']} | `{row['artifact']}` | {link} |")
    lines += [
        "",
        "## Questions that block a reasonable decision",
        "",
    ]
    for i, item in enumerate(report["blocking_questions"], 1):
        lines += [
            f"### {i}. {item['question']}",
            f"- **Known:** {item['known']}",
            f"- **Needed:** {item['needed']}",
            f"- **How to discover:** {item['discovery']}",
            f"- **Artifact:** `{item['artifact']}`",
            f"- **Official manual-review link:** [{item['source_url']}]({item['source_url']})",
            "",
        ]
    lines += [
        "## Limitations and review flags",
        "",
    ]
    lines.extend(f"- {note}" for note in report["limitations"])
    lines += [
        "",
        "**Security flag:** the private key pasted in the request must be treated as compromised and rotated/revoked. It is not reproduced, stored, or used here. No credential material is required in this repository or report.",
        "",
        "**Next safe action:** keep all picks blocked until a timestamped, licensed DraftKings feed and independently validated out-of-sample player-prop data exist. Continue read-only or paper-only testing after an owner rotates the demo key and stores the replacement only as a GitHub Actions secret.",
        "",
    ]
    return "\n".join(lines)


def write_report(root: Path = ROOT, as_of: date | None = None) -> tuple[Path, Path]:
    report = build_report(root, as_of)
    data_dir = root / "data/review"
    data_dir.mkdir(parents=True, exist_ok=True)
    json_path = data_dir / "decision_readiness_2026-12-18.json"
    md_path = root / "reports/decision-readiness-2026-12-18.md"
    site_dir = root / "site"
    site_dir.mkdir(parents=True, exist_ok=True)
    site_json_path = site_dir / "decision-readiness.json"
    site_md_path = site_dir / "decision-readiness-report.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    json_text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    markdown = render_markdown(report)
    json_path.write_text(json_text, encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")
    site_json_path.write_text(json_text, encoding="utf-8")
    site_md_path.write_text(markdown, encoding="utf-8")
    return json_path, md_path, site_json_path, site_md_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    parser.add_argument("--as-of", type=date.fromisoformat, default=None, help="UTC date for freshness labeling (YYYY-MM-DD)")
    args = parser.parse_args()
    for path in write_report(args.root.resolve(), args.as_of):
        print(path.relative_to(args.root.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
