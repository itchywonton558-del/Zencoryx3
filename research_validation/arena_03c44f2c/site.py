"""Dependency-free static HTML for the standalone scoped review page."""
from __future__ import annotations

from html import escape
from urllib.parse import quote

from .reporting import (KALSHI_CANDLES_URL, KALSHI_FEES_URL, KALSHI_MARKETS_URL,
                        REPO_URL, _number)

MODULE_URL = f"{REPO_URL}/blob/main/research_validation/arena_03c44f2c"
JSON_URL = f"{MODULE_URL}/results/robustness.json"
MARKDOWN_URL = f"{MODULE_URL}/results/robustness.md"
README_URL = f"{MODULE_URL}/README.md"


def _spec_links(strategy_id: str) -> str:
    spec = f"{REPO_URL}/blob/main/marketlab/specs/{quote(strategy_id)}.json"
    return (f'<a href="{escape(spec, quote=True)}">frozen spec</a> · '
            f'<a href="{KALSHI_MARKETS_URL}">Kalshi demo markets</a>')


def _gate_badges(strategy: dict) -> str:
    return " ".join(
        f'<span class="badge {escape(gate["status"], quote=True)}">'
        f'{escape(name.split("_")[0])} {escape(gate["status"])}</span>'
        for name, gate in strategy["gates"].items())


def render_html(document: dict) -> str:
    protocol = document["protocol"]
    provenance = document.get("input_provenance") or {}
    fingerprint = provenance.get("fingerprint") or {}
    code = document.get("code_provenance") or {}
    totals = document["totals"]
    parts = [
        "<!doctype html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>Flagged for Review · Recorded-replay robustness</title>",
        """<style>
:root{color-scheme:light;--ink:#172033;--muted:#5c667a;--line:#dce2ec;--bg:#f5f7fb;--card:#fff;--bad:#a61b1b;--badbg:#fff1f0;--ok:#176b43;--wait:#875d00}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
header{background:#172033;color:#fff;padding:28px max(20px,calc((100% - 1280px)/2))}header h1{margin:0 0 6px;font-size:26px}header p{margin:4px 0;color:#dbe4f5}
nav{display:flex;flex-wrap:wrap;gap:14px;padding:14px max(20px,calc((100% - 1280px)/2));background:#fff;border-bottom:1px solid var(--line)}nav a{color:#175cd3;text-decoration:none;font-weight:600}
main{max-width:1280px;margin:24px auto;padding:0 20px 40px}.warning{background:var(--badbg);color:var(--bad);border:1px solid #f2c7c3;border-radius:10px;padding:16px 18px;font-weight:700;margin-bottom:18px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:18px 0}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}.card b{display:block;font-size:23px}.card span{color:var(--muted);font-size:13px}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px;margin:18px 0}h2{font-size:19px;margin:0 0 10px}h3{font-size:16px}.muted{color:var(--muted)}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;vertical-align:top;padding:10px;border-bottom:1px solid var(--line);white-space:nowrap}th{background:#f0f3f8;color:#344054}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}td.wrap{white-space:normal;min-width:260px}a{color:#175cd3}.badge{display:inline-block;border-radius:999px;padding:2px 7px;margin:2px;background:#eef2f6;font-size:11px}.badge.pass{color:var(--ok);background:#e9f7ef}.badge.fail{color:var(--bad);background:var(--badbg)}.badge.not_evaluable{color:var(--wait);background:#fff6db}code{overflow-wrap:anywhere}li{margin:7px 0}footer{color:var(--muted);font-size:13px;margin-top:22px}
@media(max-width:640px){header{padding:22px 18px}main{padding:0 12px 28px}section{padding:13px}th,td{padding:8px}}
</style></head><body>""",
        "<header><h1>Recorded-replay robustness</h1>",
        f"<p>Flagged for Review · {escape(document['data_class'])} · generated {escape(document.get('generated_at', '—'))}</p>",
        f"<p>Protocol <code>{escape(protocol['protocol_id'])}</code> · SHA-256 <code>{escape(protocol['sha256'])}</code></p></header>",
        '<nav><a href="../docs/index.html">Dashboard</a><a href="../docs/flagged.html">Main flagged register</a>',
        f'<a href="{JSON_URL}">JSON evidence</a><a href="{MARKDOWN_URL}">Full Markdown report</a><a href="{README_URL}">Method + correction log</a></nav>',
        "<main>",
        '<div class="warning">NOT CERTIFIED · NO BET · NO TRADE AUTHORIZATION. Simulated fills on recorded demo prices are not an executable track record. No strategy is promoted, including when all diagnostic gates pass.</div>',
        '<div class="cards">',
        f'<div class="card"><b>{totals["strategies"]}</b><span>Strategies evaluated</span></div>',
        f'<div class="card"><b>{totals["graded"]:,}</b><span>Graded simulated rows</span></div>',
        f'<div class="card"><b>{totals["open"]:,}</b><span>Open / ungraded rows</span></div>',
        f'<div class="card"><b>{_number(100 * totals["settlement_coverage"], "%")}</b><span>Settlement coverage</span></div>',
        f'<div class="card"><b>{totals["all_diagnostic_gates_pass"]}</b><span>All diagnostic gates pass (not promotion)</span></div>',
        "</div>",
        f'<p class="muted">Input manifest <code>{escape(str(fingerprint.get("combined_sha256", "—")))}</code><br>Evaluator code manifest <code>{escape(str(code.get("combined_sha256", "—")))}</code></p>',
        "<section><h2>Evidence and settlement coverage</h2>",
        '<p class="muted">Open rows are excluded from observed PnL. Drawdown uses settlement-observation order. Best/worst open-position bounds are arithmetic scenarios, not forecasts.</p>',
        '<div class="scroll"><table><thead><tr><th>Strategy</th><th class="num">Graded / open</th><th class="num">Coverage</th><th class="num">Net ¢</th><th class="num">ROI</th><th class="num">Max DD ¢</th><th class="num">All-open worst / best ¢</th><th>Sources</th></tr></thead><tbody>',
    ]
    for strategy in document["strategies"]:
        bounds = strategy["open_position_bounds"]
        roi = (_number(100 * strategy["roi_on_recorded_stake"], "%")
               if strategy["roi_on_recorded_stake"] is not None else "—")
        parts.append(
            f'<tr><td><code>{escape(strategy["strategy_id"])}</code></td>'
            f'<td class="num">{strategy["n_graded"]} / {strategy["n_open"]}</td>'
            f'<td class="num">{_number(100 * strategy["settlement_coverage"], "%")}</td>'
            f'<td class="num">{_number(strategy["observed_net_pnl_cents"])}</td>'
            f'<td class="num">{roi}</td><td class="num">{_number(strategy["max_drawdown_cents"])}</td>'
            f'<td class="num">{_number(bounds["observed_plus_all_open_worst_cents"])} / '
            f'{_number(bounds["observed_plus_all_open_best_cents"])}</td>'
            f'<td class="wrap">{_spec_links(strategy["strategy_id"])}</td></tr>')
    parts.extend([
        "</tbody></table></div></section>",
        "<section><h2>Dependence, time, and execution robustness</h2>",
        '<p class="muted">FW lower is a descriptive one-sided familywise bootstrap bound at α/k. Blank means not evaluable; it never means pass.</p>',
        '<div class="scroll"><table><thead><tr><th>Strategy</th><th class="num">Event / day clusters</th><th class="num">Event FW ¢</th><th class="num">Day FW ¢</th><th class="num">Moving block FW ¢</th><th>Fold nets ¢</th><th class="num">Combined stress ¢</th><th>Gates</th><th>Sources</th></tr></thead><tbody>',
    ])
    for strategy in document["strategies"]:
        uncertainty = strategy["uncertainty"]
        folds = ", ".join(_number(fold["net_pnl_cents"]) for fold in strategy["chronological_folds"])
        parts.append(
            f'<tr><td><code>{escape(strategy["strategy_id"])}</code></td>'
            f'<td class="num">{strategy["clusters"]["event"]} / {strategy["clusters"]["utc_entry_day"]}</td>'
            f'<td class="num">{_number(uncertainty["event_cluster"]["familywise_lower"])}</td>'
            f'<td class="num">{_number(uncertainty["day_cluster"]["familywise_lower"])}</td>'
            f'<td class="num">{_number(uncertainty["moving_block_day"]["familywise_lower"])}</td>'
            f'<td>{escape(folds)}</td><td class="num">{_number(strategy["combined_execution_stress_net_cents"])}</td>'
            f'<td class="wrap">{_gate_badges(strategy)}</td><td class="wrap">{_spec_links(strategy["strategy_id"])}</td></tr>')
    parts.extend([
        "</tbody></table></div></section>",
        "<section><h2>Cross-strategy dependence</h2>",
        '<p class="muted">Pearson is conditional on both strategies trading that UTC entry day. It is not zero-fill portfolio correlation. Jaccard uses all signal tickers.</p>',
        '<div class="scroll"><table><thead><tr><th>Pair</th><th class="num">Shared days</th><th class="num">Pearson</th><th class="num">Shared tickers</th><th class="num">Jaccard</th><th>Sources</th></tr></thead><tbody>',
    ])
    for correlation in document["correlations"]:
        parts.append(
            f'<tr><td><code>{escape(correlation["a"])}</code> / <code>{escape(correlation["b"])}</code></td>'
            f'<td class="num">{correlation["shared_utc_entry_days"]}</td>'
            f'<td class="num">{_number(correlation["shared_day_pearson"])}</td>'
            f'<td class="num">{correlation["shared_tickers"]}</td>'
            f'<td class="num">{_number(correlation["ticker_overlap_jaccard"])}</td>'
            f'<td class="wrap"><a href="{KALSHI_MARKETS_URL}">Kalshi demo markets</a> · '
            f'{_spec_links(correlation["a"])} · {_spec_links(correlation["b"])}</td></tr>')
    parts.extend([
        "</tbody></table></div></section>",
        "<section><h2>Flagged limitations and missing information</h2><ul>",
    ])
    parts.extend(f"<li>{escape(item)}</li>" for item in document["limitations"])
    luck = document.get("luck_adjustment") or {}
    parts.extend([
        f'<li>Team luck z-score: <b>{escape(str(luck.get("team_z_score", "not_computed")))}</b> — {escape(str(luck.get("reason", "required inputs unavailable")))}</li>',
        "</ul></section>",
        "<section><h2>Provenance and official references</h2><div class=\"scroll\"><table><thead><tr><th>Item</th><th>Verified in this run</th><th>Source</th></tr></thead><tbody>",
        f'<tr><td>Market inputs</td><td>{fingerprint.get("file_count", "—")} hashed; missing={escape(str(fingerprint.get("missing", [])))}</td><td><a href="{REPO_URL}">GitHub repository</a></td></tr>',
        f'<tr><td>Evaluator code</td><td><code>{escape(str(code.get("combined_sha256", "—")))}</code></td><td><a href="{MODULE_URL}">Scoped module</a></td></tr>',
        f'<tr><td>Network / credentials / orders</td><td>{escape(str(provenance.get("network", False)))} / {escape(str(provenance.get("credentials", False)))} / {escape(str(provenance.get("orders_attempted", False)))}</td><td><a href="https://docs.kalshi.com/getting_started/api_keys">Kalshi API keys</a></td></tr>',
        f'<tr><td>Price history</td><td>Origin reference only; not refetched</td><td><a href="{KALSHI_CANDLES_URL}">Kalshi candlesticks</a></td></tr>',
        f'<tr><td>Fees</td><td>Existing replay formula; not independently refetched</td><td><a href="{KALSHI_FEES_URL}">Kalshi fee schedule</a></td></tr>',
        "</tbody></table></div></section>",
        f'<p class="muted">{escape(document.get("aggregate_warning", ""))}</p>',
        '<footer>Standalone scoped review page; shared navigation and shared generated tables were not edited. Source links support manual review and do not imply that current external content was fetched in this offline run.</footer>',
        "</main></body></html>",
    ])
    return "\n".join(parts) + "\n"
