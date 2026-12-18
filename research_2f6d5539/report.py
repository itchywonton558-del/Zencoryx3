"""Build session-scoped recorded-replay reports and full trade artifacts."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import DATA_CLASS, VERSION
from .fees import FEE_SCHEDULE_URL
from .replay import replay_all
from .stats import (cluster_bootstrap, evaluate_gates, strategy_correlations,
                    strategy_summary)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "review" / "2f6d5539"
DEFAULT_SITE_OUT = ROOT / "docs" / "data" / "review_2f6d5539.json"
MAX_PUBLISHED_TRADES = 250
MAX_PUBLISHED_SKIPS = 100


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def display_path(path: str | Path) -> str:
    path = Path(path)
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def build_report(results: list[dict], inputs: list[dict], coverage: dict,
                 preflight: dict) -> dict:
    if not results:
        raise ValueError("at least one replay result is required")
    fee_evidence = results[0]["fee_schedule"]
    if any(result["fee_schedule"] != fee_evidence for result in results[1:]):
        raise ValueError("strategies used different fee evidence")
    k = len(results)
    summaries = []
    for result in results:
        analysis = result["spec"]["analysis"]
        bootstrap = cluster_bootstrap(
            result["trades"],
            resamples=int(analysis["bootstrap_resamples"]),
            seed=int(analysis["bootstrap_seed"]),
            k_strategies=k,
        )
        gates, promotion = evaluate_gates(result["spec"], result, bootstrap, k)
        summaries.append(strategy_summary(result, bootstrap, gates, promotion))
    all_trades = [trade for result in results for trade in result["trades"]]
    all_skips = [skip for result in results for skip in result["skips"]]
    all_trades.sort(key=lambda row: (row["entry_ts"], row["strategy_id"], row["ticker"]), reverse=True)
    all_skips.sort(key=lambda row: (row["signal_ts"], row["strategy_id"], row["ticker"]), reverse=True)
    ranked = sorted(
        summaries,
        key=lambda row: (
            bool(row["promotion"]["robust"]), bool(row["promotion"]["promising"]),
            row["net_pnl_cents"] if row["net_pnl_cents"] is not None else float("-inf"),
        ),
        reverse=True,
    )
    leaderboard = [{
        "rank": index + 1, "strategy_id": row["id"],
        "promising": row["promotion"]["promising"], "robust": row["promotion"]["robust"],
        "n_graded": row["n_graded"], "net_pnl_cents": row["net_pnl_cents"],
        "roi_on_total_cost": row["roi_on_total_cost"],
    } for index, row in enumerate(ranked)]
    first_spec = results[0]["spec"]
    eligible_coverage = coverage.get("eligible") or {}
    no_depth = eligible_coverage.get("no_ask_size") or {}
    flags = [{
        "id": "2F-FEE-HISTORY-01",
        "status": "needs manual review",
        "source": fee_evidence["series_fee_changes"]["source_url"],
        "evidence_path": first_spec["universe"]["fee_schedule_path"],
        "evidence_sha256": first_spec["universe"]["fee_schedule_sha256"],
        "observation": ("Official current demo series metadata and returned historical changes were pinned; "
                        "no eligible series appeared in the returned changes and event overrides were empty. "
                        "This is not an exchange-certified historical fee invoice."),
        "impact": (f"Included series: {len(fee_evidence['series'])}; multiplier values: "
                   f"{sorted({str(row['taker_multiplier']) for row in fee_evidence['series'].values()})}; "
                   "any unmodeled change fails closed."),
    }, {
        "id": "2F-LIQUIDITY-01",
        "status": "needs manual review",
        "source": first_spec["universe"]["ticks_path"],
        "source_sha256": first_spec["universe"]["ticks_sha256"],
        "observation": f"Eligible raw-row NO ask-size coverage: {no_depth}.",
        "impact": ("Nonpositive displayed size skips an entry; missing size is only liquidity_unverified. "
                   "Sparse/asymmetric depth can prevent a representative two-sided test."),
    }]
    error_count = sum(len(result.get("errors", [])) for result in results)
    if error_count:
        flags.append({
            "id": "2F-PROVENANCE-01", "status": "needs manual review",
            "source": first_spec["universe"]["resolutions_path"],
            "source_sha256": first_spec["universe"]["resolutions_sha256"],
            "observation": f"{error_count} replay provenance/timing errors; see provenance_errors.jsonl.",
            "impact": "Affected verified rows remain open with null PnL; G0 fails.",
        })
    return {
        "schema": VERSION,
        "data_class": DATA_CLASS,
        "generated_at": now_iso(),
        "note": ("RECORDED-REPLAY over pinned public Kalshi demo snapshots. Simulated fills only; "
                 "no orders or credentials. Alternative strategies are not additive portfolio PnL. "
                 "Demo prices are play money and this is not evidence of real-money profitability."),
        "preflight": preflight,
        "fee_schedule_url": FEE_SCHEDULE_URL,
        "fee_evidence": fee_evidence,
        "inputs": inputs,
        "coverage": coverage,
        "totals": {
            "strategies": k,
            "simulated_fills": len(all_trades),
            "graded": sum(row["n_graded"] for row in summaries),
            "open": sum(row["n_open"] for row in summaries),
            "skips": len(all_skips),
            "promising": sum(row["promotion"]["promising"] for row in summaries),
            "robust": sum(row["promotion"]["robust"] for row in summaries),
            "net_pnl_cents_by_strategy": {row["id"]: row["net_pnl_cents"] for row in summaries},
            "combined_portfolio_pnl": None,
            "combined_portfolio_note": "Not computed: these are alternative strategies, not a portfolio.",
        },
        "strategies": summaries,
        "correlations": strategy_correlations(results),
        "leaderboard": leaderboard,
        "reward_program": {"verified": False, "rewards": None,
                           "note": "No reward program or prize terms were verified; ranks are research only."},
        "trades": all_trades[:MAX_PUBLISHED_TRADES],
        "trades_truncated": len(all_trades) > MAX_PUBLISHED_TRADES,
        "trades_total": len(all_trades),
        "skips": all_skips[:MAX_PUBLISHED_SKIPS],
        "skips_truncated": len(all_skips) > MAX_PUBLISHED_SKIPS,
        "skips_total": len(all_skips),
        "artifacts": {
            "full_trades": "data/review/2f6d5539/trades.jsonl",
            "full_skips": "data/review/2f6d5539/skips.jsonl",
            "provenance_errors": "data/review/2f6d5539/provenance_errors.jsonl",
        },
        "flags": flags,
        "limitations": [
            "Recorded snapshots are sparse and may not represent executable real-time queues.",
            "Single-snapshot-only series are excluded; the pinned NCAA football rows have no eligible multi-point series, so no NCAA football strategy result is claimed.",
            "Depth is reported as raw-row coverage; nonpositive size skips and missing size never counts as checked liquidity.",
            "Open and unverified positions are excluded from PnL, wins, losses, stake and ROI.",
            "Event-cluster bootstrap quantifies sampled uncertainty; it does not remove luck or prove causation.",
            "Official fee metadata is not an exchange-certified historical fee invoice; see Flagged for Review.",
            "Kalshi demo funds and prices are not real-money performance.",
            "Connected apps were not written; this session used GitHub/local evidence and direct official public reads only.",
        ],
    }


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")


def write_outputs(report: dict, results: list[dict], out_dir: str | Path = DEFAULT_OUT,
                  site_out: str | Path = DEFAULT_SITE_OUT) -> list[Path]:
    out_dir, site_out = Path(out_dir), Path(site_out)
    out_dir.mkdir(parents=True, exist_ok=True)
    site_out.parent.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "report.json"
    trades = [trade for result in results for trade in result["trades"]]
    skips = [skip for result in results for skip in result["skips"]]
    errors = [dict(error, strategy_id=result["spec"]["id"])
              for result in results for error in result.get("errors", [])]
    paths = [report_path, site_out]
    for name, rows in (("trades.jsonl", trades), ("skips.jsonl", skips),
                       ("provenance_errors.jsonl", errors)):
        path = out_dir / name
        write_jsonl(path, rows)
        paths.append(path)
    report["artifacts"]["written"] = [display_path(path) for path in paths]
    payload = json.dumps(report, indent=1, ensure_ascii=False) + "\n"
    report_path.write_text(payload, encoding="utf-8")
    site_out.write_text(payload, encoding="utf-8")
    return paths


def run(specs: list[dict], inputs: list[dict], series: dict[str, list[dict]],
        resolutions: dict[str, dict], coverage: dict, fee_schedule: dict,
        preflight: dict, out_dir: str | Path = DEFAULT_OUT,
        site_out: str | Path = DEFAULT_SITE_OUT) -> dict:
    results = replay_all(specs, series, resolutions, fee_schedule)
    for result in results:
        result["preflight"] = preflight
    report = build_report(results, inputs, coverage, preflight)
    write_outputs(report, results, out_dir=out_dir, site_out=site_out)
    return report
