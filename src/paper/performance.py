"""Categorized performance analytics over reports/trades.jsonl (T07).

Categories: strategy, league, market type (prop/total/winner), edge bucket,
combo vs single, data_mode (SIMULATED vs LIVE_DEMO).
Metrics: ROI, hit rate, PnL, avg edge vs realized, Brier/calibration,
max drawdown on the trade equity curve.
"""
from __future__ import annotations

import json
import os
from collections import defaultdict
from typing import Dict, List, Optional

REPORTS = "reports"
TRADES_PATH = os.path.join(REPORTS, "trades.jsonl")
PERF_JSON = os.path.join(REPORTS, "performance.json")
PERF_MD = os.path.join(REPORTS, "performance.md")


def load_trades(path: str = TRADES_PATH) -> List[dict]:
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(l) for l in f if l.strip()]


def _bucket_edge(e: float) -> str:
    if e < 0.03:
        return "<3c"
    if e < 0.06:
        return "3-6c"
    if e < 0.10:
        return "6-10c"
    return ">=10c"


def _metrics(rows: List[dict]) -> dict:
    settled = [r for r in rows if r.get("settlement")]
    if not rows:
        return {"n": 0}
    stakes = sum(r["stake_usd"] for r in rows)
    pnl = sum(r["settlement"]["pnl_usd"] for r in settled)
    wins = sum(r["settlement"]["won"] for r in settled)
    # equity curve (trade order) for drawdown
    eq, peak, max_dd = 0.0, 0.0, 0.0
    for r in sorted(settled, key=lambda x: x["ts"]):
        eq += r["settlement"]["pnl_usd"]
        peak = max(peak, eq)
        max_dd = max(max_dd, peak - eq)
    # calibration: model_p vs realized among settled
    brier = None
    if settled:
        ys = [r["settlement"]["won"] for r in settled]
        ps = [r["model_p"] for r in settled]
        brier = round(sum((p - y) ** 2 for p, y in zip(ps, ys)) / len(ys), 4)
    edges = [r.get("fill_edge", r.get("edge", 0)) for r in rows]
    return {
        "n": len(rows), "n_settled": len(settled),
        "stake_usd": round(stakes, 2),
        "pnl_usd": round(pnl, 2),
        "roi": round(pnl / stakes, 4) if stakes else None,
        "hit_rate": round(wins / len(settled), 4) if settled else None,
        "avg_fill_edge": round(sum(edges) / len(edges), 4) if edges else None,
        "brier_model": brier,
        "max_drawdown_usd": round(max_dd, 2),
        "wins": wins,
    }


def summarize(path: Optional[str] = None) -> dict:
    trades = load_trades(path or TRADES_PATH)
    by = lambda key: _group(trades, key)  # noqa: E731
    return {
        "generated_from": path,
        "overall": _metrics(trades),
        "by_strategy": by("strategy_id"),
        "by_league": by("league"),
        "by_stat": by("stat"),
        "by_edge_bucket": _group(trades,
                                 lambda r: _bucket_edge(r.get("edge", 0.0))),
        "by_data_mode": by("data_mode"),
        "combos": sum(1 for r in trades if r.get("combo")),
        "open": sum(1 for r in trades if not r.get("settlement")),
        "settled": sum(1 for r in trades if r.get("settlement")),
    }


def _group(trades: List[dict], key) -> Dict[str, dict]:  # noqa: ANN001
    g: Dict[str, List[dict]] = defaultdict(list)
    for r in trades:
        k = key(r) if callable(key) else r.get(key)
        g[str(k)].append(r)
    return {k: _metrics(v) for k, v in sorted(g.items())}


def write_markdown(summary: Optional[dict] = None,
                   path: Optional[str] = None) -> str:
    path = path or PERF_MD
    s = summary or summarize()
    o = s["overall"]
    lines = [
        "# Paper trading performance",
        "",
        f"- Source: `{s['generated_from']}`",
        f"- Settled: **{s['settled']}** | Open: {s['open']} | "
        f"Combo legs: {s['combos']}",
        f"- Total staked: ${o.get('stake_usd', 0)} | PnL: **"
        f"${o.get('pnl_usd', 0)}** | ROI: {o.get('roi')}",
        f"- Hit rate: {o.get('hit_rate')} | avg fill edge: "
        f"{o.get('avg_fill_edge')} | Brier(model): {o.get('brier_model')} | "
        f"max DD: ${o.get('max_drawdown_usd')}",
        "",
        "## By strategy",
        "| strategy | n | settled | pnl | roi | hit |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for k, m in s["by_strategy"].items():
        lines.append(f"| {k} | {m.get('n', 0)} | {m.get('n_settled', 0)} | "
                     f"${m.get('pnl_usd', 0)} | {m.get('roi')} | "
                     f"{m.get('hit_rate')} |")
    lines += ["", "## By league",
              "| league | n | settled | pnl | roi | hit |",
              "|---|---:|---:|---:|---:|---:|"]
    for k, m in s["by_league"].items():
        lines.append(f"| {k} | {m.get('n', 0)} | {m.get('n_settled', 0)} | "
                     f"${m.get('pnl_usd', 0)} | {m.get('roi')} | "
                     f"{m.get('hit_rate')} |")
    lines += ["", "## By edge bucket",
              "| edge | n | settled | pnl | roi |",
              "|---|---:|---:|---:|---:|"]
    for k, m in s["by_edge_bucket"].items():
        lines.append(f"| {k} | {m.get('n', 0)} | {m.get('n_settled', 0)} | "
                     f"${m.get('pnl_usd', 0)} | {m.get('roi')} |")
    lines += ["", f"## Data modes",
              "| mode | n | settled | pnl |",
              "|---|---:|---:|---:|"]
    for k, m in s["by_data_mode"].items():
        lines.append(f"| {k} | {m.get('n', 0)} | {m.get('n_settled', 0)} | "
                     f"${m.get('pnl_usd', 0)} |")
    text = "\n".join(lines) + "\n"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    # resolved at call time so a scheduled/test run can redirect the summary
    json_path = os.environ.get("PERF_JSON") or PERF_JSON
    with open(json_path, "w") as f:
        json.dump(s, f, indent=2, sort_keys=True)
    return text
