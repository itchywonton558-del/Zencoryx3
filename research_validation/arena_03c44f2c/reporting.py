"""Source-linked Markdown rendering for the non-trading robustness report."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote

REPO_URL = "https://github.com/itchywonton558-del/Zencoryx3"
KALSHI_MARKETS_URL = "https://external-api.demo.kalshi.co/trade-api/v2/markets"
KALSHI_CANDLES_URL = "https://external-api.demo.kalshi.co/trade-api/v2/markets/candlesticks"
KALSHI_FEES_URL = "https://kalshi.com/docs/kalshi-fee-schedule.pdf"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _number(value: Optional[float], suffix: str = "") -> str:
    if value is None:
        return "—"
    return f"{value:,.4f}{suffix}"


def _spec_source(strategy_id: str) -> str:
    spec = f"{REPO_URL}/blob/main/marketlab/specs/{quote(strategy_id)}.json"
    return f"[frozen spec]({spec}) · [Kalshi demo markets]({KALSHI_MARKETS_URL})"


def _gate_cell(strategy: dict) -> str:
    return "; ".join(f"{name.split('_')[0]} {gate['status']}"
                     for name, gate in strategy["gates"].items())


def render_markdown(document: dict, *, generated_at: Optional[str] = None) -> str:
    generated = generated_at or document.get("generated_at") or _now()
    protocol = document["protocol"]
    provenance = document.get("input_provenance") or {}
    fingerprint = provenance.get("fingerprint") or {}
    code = document.get("code_provenance") or {}
    lines = [
        "# Recorded-replay robustness diagnostics — arena-03c44f2c",
        "",
        f"Generated: **{generated}** · Data class: **{document['data_class']}**",
        f"Protocol: `{protocol['protocol_id']}` · SHA-256: `{protocol['sha256']}`",
        f"Input manifest: `{fingerprint.get('combined_sha256', 'not supplied')}`",
        f"Evaluator code manifest: `{code.get('combined_sha256', 'not supplied')}`",
        "",
        "> **NOT CERTIFIED · NO BET · NO TRADE AUTHORIZATION.** These are simulated fills "
        "on recorded demo prices, not an executable track record. Every strategy remains "
        "`strategy_promotion=not_implemented`, `publishable_as_bet=false`, and "
        "`trading_authorized=false`, even if every diagnostic gate passes.",
        "",
        "## Read this first",
        "",
        f"- {protocol.get('preregistration_limit')}",
        "- The evaluator consumes full `results[].trades` from a fresh offline replay; it does not use the published, truncated `trades[]` display table.",
        "- Source links identify the frozen rule and official origin endpoints. Derived values come from the fingerprinted local replay and were **not independently refetched** from those endpoints in this run.",
        "- Open positions are excluded from observed PnL. Best/worst columns are arithmetic settlement scenarios that expose censoring, not confidence intervals.",
        "- Strategy results overlap; do not sum them as independent portfolio performance. Familywise correction covers only the strategies in this replay, not all prior research choices.",
        "",
        "## Evidence and settlement coverage",
        "",
        "Max drawdown is ordered by `settlement_observed_at`, never by eventual PnL at entry time; it is blank when any graded row lacks that timestamp.",
        "",
        "| Strategy | Graded | Open | Coverage | Observed net ¢ | ROI on recorded stake | Max drawdown ¢ | All-open worst ¢ | All-open best ¢ | Sources |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for strategy in document["strategies"]:
        bounds = strategy["open_position_bounds"]
        lines.append(
            f"| `{strategy['strategy_id']}` | {strategy['n_graded']} | {strategy['n_open']} | "
            f"{_number(100 * strategy['settlement_coverage'], '%')} | "
            f"{_number(strategy['observed_net_pnl_cents'])} | "
            f"{_number(100 * strategy['roi_on_recorded_stake'], '%') if strategy['roi_on_recorded_stake'] is not None else '—'} | "
            f"{_number(strategy['max_drawdown_cents'])} | "
            f"{_number(bounds['observed_plus_all_open_worst_cents'])} | "
            f"{_number(bounds['observed_plus_all_open_best_cents'])} | "
            f"{_spec_source(strategy['strategy_id'])} |")
    lines.extend([
        "",
        "## Dependence, time, and execution robustness",
        "",
        "FW lower = one-sided familywise bootstrap lower bound at α/k. Event and day methods resample whole clusters; moving block resamples chronological UTC days. These are descriptive intervals, not exact tests.",
        "",
        "| Strategy | Event / day clusters | Event FW lower ¢ | Day FW lower ¢ | Moving-block FW lower ¢ | Chronological fold nets ¢ | Combined stress net ¢ | Diagnostic gates | Sources |",
        "|---|---:|---:|---:|---:|---|---:|---|---|",
    ])
    for strategy in document["strategies"]:
        uncertainty = strategy["uncertainty"]
        folds = ", ".join(_number(fold["net_pnl_cents"]) for fold in strategy["chronological_folds"])
        lines.append(
            f"| `{strategy['strategy_id']}` | {strategy['clusters']['event']} / "
            f"{strategy['clusters']['utc_entry_day']} | "
            f"{_number(uncertainty['event_cluster']['familywise_lower'])} | "
            f"{_number(uncertainty['day_cluster']['familywise_lower'])} | "
            f"{_number(uncertainty['moving_block_day']['familywise_lower'])} | {folds} | "
            f"{_number(strategy['combined_execution_stress_net_cents'])} | "
            f"{_gate_cell(strategy)} | {_spec_source(strategy['strategy_id'])} |")
    lines.extend([
        "",
        "## Cross-strategy dependence",
        "",
        "Pearson is computed on days where **both** strategies traded; it is conditional and is not a zero-fill portfolio correlation. Jaccard uses all signal tickers, including open rows.",
        "",
        "| Strategy pair | Shared days | Shared-day Pearson | Shared tickers | Ticker Jaccard | Sources |",
        "|---|---:|---:|---:|---:|---|",
    ])
    if document["correlations"]:
        for correlation in document["correlations"]:
            lines.append(
                f"| `{correlation['a']}` / `{correlation['b']}` | "
                f"{correlation['shared_utc_entry_days']} | "
                f"{_number(correlation['shared_day_pearson'])} | {correlation['shared_tickers']} | "
                f"{_number(correlation['ticker_overlap_jaccard'])} | "
                f"[Kalshi demo markets]({KALSHI_MARKETS_URL}) · [{correlation['a']} spec]({REPO_URL}/blob/main/marketlab/specs/{quote(correlation['a'])}.json) · [{correlation['b']} spec]({REPO_URL}/blob/main/marketlab/specs/{quote(correlation['b'])}.json) |")
    else:
        lines.append(f"| No strategy pairs | — | — | — | — | [Kalshi demo markets]({KALSHI_MARKETS_URL}) |")
    lines.extend([
        "",
        "## Provenance and official references",
        "",
        "| Item | Verified in this run | Source |",
        "|---|---|---|",
        f"| Input files | {fingerprint.get('file_count', '—')} hashed; missing={fingerprint.get('missing', [])} | [Repository]({REPO_URL}) |",
        f"| Evaluator code | combined SHA-256 `{code.get('combined_sha256', '—')}` | [Scoped module]({REPO_URL}/blob/main/research_validation/arena_03c44f2c) |",
        f"| Frozen protocol | SHA-256 `{protocol['sha256']}` | [Protocol]({REPO_URL}/blob/main/research_validation/arena_03c44f2c/protocol.json) |",
        f"| Network / credentials | network={provenance.get('network', False)}; credentials={provenance.get('credentials', False)} | [Kalshi API keys](https://docs.kalshi.com/getting_started/api_keys) |",
        f"| Price history reference | Origin endpoint only; not refetched | [Kalshi candlesticks]({KALSHI_CANDLES_URL}) |",
        f"| Fee reference | Existing replay fee formula; not independently refetched | [Kalshi fee schedule]({KALSHI_FEES_URL}) |",
        "",
        "## Limitations / flagged for review",
        "",
    ])
    lines.extend(f"- {item}" for item in document["limitations"])
    luck = document.get("luck_adjustment") or {}
    lines.extend([
        f"- Team luck z-score: **{luck.get('team_z_score', 'not_computed')}** — {luck.get('reason', 'required inputs unavailable')}",
        "",
        "The complete per-topic, per-fill-quality, per-fold, stress-scenario, uncertainty, correlation, and per-input-hash data are in the companion JSON document.",
        "",
    ])
    return "\n".join(lines)
