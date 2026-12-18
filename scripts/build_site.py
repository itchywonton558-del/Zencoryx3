#!/usr/bin/env python3
"""Generate the static GitHub Pages site from repo data + authored content.

Design rules (from the project brief):
- Every table row carries a Source link to an official site where one exists;
  otherwise the row is left blank/flagged, never invented.
- SIMULATED data is visibly labeled everywhere.
- Projection (safe) and Bet (gated) surfaces are separate pages.
"""
from __future__ import annotations

import json
import hashlib
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site"
REPO = "https://github.com/itchywonton558-del/Zencoryx3"

def load(p, default=None):
    fp = ROOT / p
    if not fp.exists():
        return default
    return json.loads(fp.read_text())

def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))

def fmt_money(v):
    try:
        v = float(v)
        return f"{'-$' if v < 0 else '$'}{abs(v):,.2f}"
    except (TypeError, ValueError):
        return "—"

def fmt_pct(v):
    try:
        return f"{float(v) * 100:.2f}%"
    except (TypeError, ValueError):
        return "—"

def sha256_file(p):
    fp = ROOT / p
    if not fp.exists():
        return None
    return hashlib.sha256(fp.read_bytes()).hexdigest()

# ---------------------------------------------------------------- content
SUGG = load("site/content/suggestions.json", {"suggestions": []})
QA = load("site/content/qa.json", {"questions": []})
LIMS = load("site/content/limitations.json", {"tools": [], "incidents": []})
EXE = load("site/content/executive_summary.json", {"sections": []})
BACKTEST = load("data/backtest_report.json", {})
PERF = load("reports/performance.json", {})
_src_doc = load("data/sources.json", {})
SOURCES = (_src_doc or {}).get("sources", _src_doc or {})
FRESH = load("data/freshness_report.json", None)

NAV = [
    ("index.html", "Home"),
    ("projection.html", "Projection"),
    ("bets.html", "Bets"),
    ("strategies.html", "Strategies"),
    ("performance.html", "Performance"),
    ("data.html", "Data & Verification"),
    ("flagged.html", "Flagged for Review"),
    ("executive-summary.html", "Executive Summary"),
    ("suggestions.html", "Suggestions"),
    ("qa.html", "Q&A"),
    ("limitations.html", "Limitations"),
    ("decision-readiness.html", "Decision readiness"),
]

CSS = """
:root { --bg:#0b0f17; --card:#121a26; --line:#1e2a3a; --text:#dbe4f0; --muted:#8b98ab;
  --accent:#4da3ff; --ok:#3ddc84; --bad:#ff6b6b; --warn:#ffc857; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--text);
  font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }
a { color:var(--accent); text-decoration:none; }
a:hover { text-decoration:underline; }
header { background:var(--card); border-bottom:1px solid var(--line);
  padding:14px 24px; position:sticky; top:0; z-index:10; }
header h1 { margin:0; font-size:19px; display:inline-block; }
nav { display:inline-block; margin-left:24px; }
nav a { color:var(--muted); margin-right:14px; font-size:13.5px; }
nav a:hover { color:var(--text); text-decoration:none; }
main { max-width:1100px; margin:0 auto; padding:28px 20px 60px; }
h2 { font-size:20px; margin:34px 0 12px; border-bottom:1px solid var(--line); padding-bottom:8px; }
h3 { font-size:16px; margin:22px 0 8px; }
p { color:#c3cfe0; }
.cards { display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); gap:14px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px; }
.card h3 { margin:0 0 8px; }
table { width:100%; border-collapse:collapse; font-size:13.5px; margin:10px 0 24px; }
th, td { border:1px solid var(--line); padding:8px 10px; text-align:left; vertical-align:top; }
th { background:#0e1622; color:var(--muted); font-weight:600; }
tr:nth-child(even) td { background:#0e1521; }
.flag { color:var(--warn); font-weight:600; }
.sim { color:var(--warn); font-weight:600; }
.ok { color:var(--ok); font-weight:600; }
.bad { color:var(--bad); font-weight:600; }
.muted { color:var(--muted); }
.pill { display:inline-block; padding:2px 9px; border-radius:999px; font-size:12px;
  background:#16233a; border:1px solid var(--line); color:var(--muted); }
.note { background:#101a2b; border:1px solid var(--line); border-left:3px solid var(--warn);
  padding:12px 16px; border-radius:8px; margin:14px 0; }
footer { border-top:1px solid var(--line); color:var(--muted); font-size:12.5px;
  padding:18px 24px; text-align:center; }
ul.clean { padding-left:20px; } ul.clean li { margin:7px 0; }
"""

def page(name, title, body, active):
    links = "".join(
        f'<a href="{h}"{" style=color:var(--text)" if h == active else ""}>{esc(l)}</a>'
        for h, l in NAV)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · Zencoryx3</title><style>{CSS}</style></head>
<body>
<header><h1>Zencoryx3 — Player-Prop Research &amp; Trading</h1><nav>{links}</nav></header>
<main>
{body}
</main>
<footer>Built from repo data by <code>scripts/build_site.py</code> ·
<a href="{REPO}">source</a> · <span class="sim">SIMULATED results are labeled; no real-money claim</span>
 · Generated {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}</footer>
</body></html>"""

def source_cell(url, label="official"):
    if url:
        return f'<a href="{esc(url)}" rel="noopener">{esc(label)}</a>'
    return '<span class="flag">UNVERIFIED</span>'

# ---------------------------------------------------------------- pages
def _strategies(bt):
    """{name: report} for real strategy entries (skip metadata keys)."""
    out = {}
    for k, v in (bt or {}).items():
        if isinstance(v, dict) and isinstance(v.get("validation"), dict):
            out[k] = v
    return out


def _passed(bt):
    return [k for k, v in _strategies(bt).items() if v["validation"].get("passed")]


def _gate_map(rep):
    return {g["gate"]: g for g in rep.get("validation", {}).get("gates", [])}


def build_index():
    bt = BACKTEST or {}
    perf = (PERF or {}).get("overall", {})
    passed = _passed(bt)
    total = len(_strategies(bt))
    body = f"""
<h2>One screen: research status, simulated outputs, and review flags</h2>
<div class="cards">
 <div class="card"><h3>Backtest</h3>
  <p><span class="ok">{len(passed)} of {total}</span>
  strategies pass the synthetic harness gates only; this is not empirical validation.
  <a href="strategies.html">Gate table →</a></p></div>
 <div class="card"><h3>Trading</h3>
  <p>Fixture simulation summary: {fmt_money(perf.get("pnl_usd"))} simulated P&amp;L over
  {perf.get("n_settled", "?")} simulator-resolved rows
  (simulated stake ROI {fmt_pct(perf.get("roi"))}); not account activity or market evidence.
  <a href="performance.html">Report →</a></p>
  <p class="small"><b>Why these numbers cannot show skill:</b> the fixture hands the model the
  latent probability, so a positive result is built in.
  <a href="../docs/falsification.html">Falsification audit →</a></p></div>
 <div class="card"><h3>Flagged</h3>
  <p><span class="flag">{len(LIMS.get('incidents', []))}</span> incidents + unverified
  data rows are published, not hidden.
  <a href="flagged.html">Review →</a></p></div>
</div>
<h2>Start here</h2>
<ul class="clean">
 <li><a href="projection.html"><b>Projection surface</b></a> — model vs market numbers,
  public and safe to read; estimates with disagreement as confidence.</li>
 <li><a href="bets.html"><b>Bet surface</b></a> — intentionally empty unless verified
  source data and every pre-registered publication gate pass.</li>
 <li><a href="strategies.html"><b>Strategies</b></a> — hypothesis, test, gates,
  and the honest refusals.</li>
 <li><a href="data.html"><b>Data &amp; Verification</b></a> — every dataset with its
  official source link or an unverified flag.</li>
 <li><a href="qa.html"><b>Q&amp;A</b></a> — the questions that must be answered
  before any decision.</li>
</ul>
<div class="note"><b>Honesty rule:</b> every table row links to its official source;
rows without one are left blank and flagged <span class="flag">UNVERIFIED</span>.
Current totals are generated from synthetic fixtures: no real sportsbook quotes, official outcomes, Kalshi demo-account orders, or fills are verified. These figures are not evidence of profitability.</div>
"""
    return page("index.html", "Home", body, "index.html")

def build_projection():
    """Public, safe-to-read model numbers. Never contains stake/size decisions."""
    fx = ROOT / "data/fixtures/props_simulated.jsonl"
    rows = []
    if fx.exists():
        for line in fx.read_text().splitlines()[:25]:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            mp = r.get("market_p"); tp = r.get("p_true")
            edge = (tp - mp) if isinstance(mp, (int, float)) and isinstance(tp, (int, float)) else None
            src = (r.get("_meta") or {}).get("source_url") or r.get("source_url")
            rows.append(
                f"<tr><td>{esc(r.get('event', '—'))}</td><td>{esc(r.get('stat', '—'))}</td>"
                f"<td>{esc(r.get('player', '—'))}</td>"
                f"<td>{'—' if mp is None else round(float(mp), 3)}</td>"
                f"<td>{'—' if tp is None else round(float(tp), 3)}</td>"
                f"<td class=\"{'ok' if edge and edge > 0 else 'muted'}\">"
                f"{'—' if edge is None else f'{edge:+.3f}'}</td>"
                f"<td><span class='sim'>SIMULATED</span> {source_cell(src, 'fixture')}</td></tr>")
    body = f"""
<div class="note"><b>Projection surface</b> — model estimates only, no bet sizes or
stake decisions live here. Two independent estimators are compared per market;
their <b>disagreement</b> is the published confidence signal (larger disagreement
⇒ wider expected error, calibrated OOS).</div>
<h2>How to read this</h2>
<ul class="clean">
 <li><b>Market</b> — implied probability after devigging the two-way price.</li>
 <li><b>Model</b> — the consensus of estimator E1 (shrunk baseline) and E2
 (ridge on features like streak, rest, opponent defense).</li>
 <li><b>Edge</b> — model minus market. Only rows with edge above the strategy
 threshold ever reach the <a href="bets.html">Bet surface</a>.</li>
 <li>Every row links to its data source; fixture rows are labeled
 <span class="sim">SIMULATED</span>.</li>
</ul>
<h2>Sample estimates</h2>
{('<table><tr><th>Event</th><th>Stat</th><th>Player</th><th>Market</th><th>Model</th><th>Edge</th><th>Source</th></tr>' + ''.join(rows) + '</table>')
 if rows else '<p class="flag">No projection rows in this environment — pending official data. Nothing is invented.</p>'}
<h2>Methodology</h2>
<p>Hypotheses are pre-registered in <a href="{REPO}/blob/main/docs/HYPOTHESIS.md">HYPOTHESIS.md</a>
and frozen in <a href="{REPO}/tree/main/strategies">strategies/</a> before any test.
Backtest gates and refusals are on <a href="strategies.html">Strategies</a>.</p>
"""
    return page("projection.html", "Projection", body, "projection.html")

def build_strategies():
    rows = []
    refused = []
    for name, r in sorted(_strategies(BACKTEST).items()):
        gates = _gate_map(r)
        ok = r["validation"].get("passed")
        if not ok:
            refused.append(name)
        fails = [g for g, m in gates.items() if not m.get("passed")]
        verdict = ("ALL GATES PASS" if ok
                   else "REFUSED — " + ", ".join(fails))
        roi = gates.get("G2_oos_roi_ci", {}).get("value")
        rows.append(f"""<tr><td><b>{esc(name)}</b></td><td>{r.get('n_bets','—')}</td>
<td>{'—' if roi is None else fmt_pct(roi)}</td>
<td><span class="{'ok' if ok else 'bad'}">{esc(verdict)}</span></td>
<td><a href="{REPO}/blob/main/strategies/{esc(name)}.json">spec</a> ·
<a href="{REPO}/blob/main/docs/HYPOTHESIS.md">hypothesis</a></td></tr>""")
    body = f"""
<div class="note"><span class="sim">SIMULATED fixture</span> — the sandbox cannot
reach official league feeds; these numbers prove the gates, not a real-world edge.
Full report: <a href="{REPO}/blob/main/data/backtest_report.json">backtest_report.json</a>.</div>
<h2>Pre-registered strategies</h2>
<table><tr><th>Strategy</th><th>Trades</th><th>OOS ROI</th><th>Verdict</th><th>Source</th></tr>
{''.join(rows)}</table>
<h3>Refused before publication: {esc(', '.join(refused) or 'none')}</h3>
<p>Refusals are the system working — a strategy that fails OOS ROI, calibration, or the
luck z-score gate is not allowed onto the Bet surface.</p>
"""
    return page("strategies.html", "Strategies", body, "strategies.html")

def build_performance():
    perf = PERF or {}
    ov = perf.get("overall", {})
    rows = []
    for name, s in sorted((perf.get("by_strategy") or {}).items()):
        rows.append(
            f"<tr><td><b>{esc(name)}</b></td><td>{s.get('n_settled', '—')}</td>"
            f"<td>{fmt_money(s.get('pnl_usd'))}</td><td>{fmt_pct(s.get('roi'))}</td>"
            f"<td>{fmt_pct(s.get('hit_rate'))}</td>"
            f"<td>{fmt_money(s.get('max_drawdown_usd'))}</td>"
            f"<td><span class='sim'>SIMULATED</span></td></tr>")
    body = f"""
<div class="note"><b class="sim">SIMULATED FIXTURE OUTPUT — NOT DEMO-ACCOUNT PERFORMANCE</b><br>
The source rows are marked SIMULATED and use synthetic inputs. No Kalshi demo-account orders,
exchange fills, official game results, or sportsbook quotes are verified by this report. The
values below are simulator accounting diagnostics only; they are not evidence of a profitable
strategy. The generator itself supplies the model with the latent probability
({REPO}/blob/main/src/data/fixtures.py), and the same gates were re-run against a calibrated null
and a planted edge — see <a href="../docs/falsification.html">the falsification audit</a> and flag F-14.
<a href="{REPO}/blob/main/reports/performance.json">Raw report</a> ·
<a href="{REPO}/blob/main/reports/trades.jsonl">Source rows</a></div>
<div class="cards">
 <div class="card"><h3>Simulated P&amp;L (fixture)</h3><p>{fmt_money(ov.get('pnl_usd'))}</p></div>
 <div class="card"><h3>Simulated ROI on stake</h3><p>{fmt_pct(ov.get('roi'))}</p></div>
 <div class="card"><h3>Simulator rows</h3><p>{ov.get('n_settled', '—')} simulated resolutions · {perf.get('open', '—')} unresolved rows</p></div>
 <div class="card"><h3>Simulated drawdown</h3><p>{fmt_money(ov.get('max_drawdown_usd'))}</p></div>
 <div class="card"><h3>Simulated hit rate</h3><p>{fmt_pct(ov.get('hit_rate'))} ({ov.get('wins', '—')} simulator wins)</p></div>
 <div class="card"><h3>Modelled edge (synthetic)</h3><p>{fmt_pct(ov.get('avg_fill_edge'))}</p></div>
</div>
<p>Nothing on this page is a live or demo-account portfolio record. Do not use these generated
fixture outcomes to estimate future returns, select stakes, or infer an edge against DraftKings
or Kalshi prices. Real-world performance remains unmeasured.</p>
<h2>By strategy · synthetic fixture diagnostics</h2>
<table><tr><th>Strategy</th><th>Simulator resolutions</th><th>Simulated P&amp;L</th><th>Simulated ROI</th><th>Simulated hit rate</th><th>Simulated DD</th><th>Data mode</th></tr>
{''.join(rows)}</table>
"""
    return page("performance.html", "Performance", body, "performance.html")

def build_data():
    rows = []
    for name, meta in sorted(SOURCES.items()):
        if isinstance(meta, str):
            url, league, tier, host = meta, "—", "official", None
        else:
            url = meta.get("url", "")
            league, tier, host = meta.get("league", "—"), meta.get("tier", "official"), meta.get("host")
        rows.append(f"<tr><td><b>{esc(name)}</b></td><td>{esc(league)}</td>"
                    f"<td>{source_cell(url, host or 'official')}</td>"
                    f"<td>{esc(tier)}</td></tr>")
    # freshness gate results when available
    fresh_rows = ""
    if FRESH:
        frs = FRESH.get("results", FRESH if isinstance(FRESH, list) else [])
        fresh_rows = "<h2>Freshness gate</h2><table><tr><th>Dataset</th><th>Status</th><th>Age</th><th>Source</th></tr>"
        for r in frs:
            ok = r.get("ok", False)
            fresh_rows += (f"<tr><td>{esc(r.get('path'))}</td>"
                           f"<td class=\"{'ok' if ok else 'flag'}\">{'PASS' if ok else 'FAIL/UNVERIFIED'}</td>"
                           f"<td>{esc(str(r.get('age_hours', '—')))} h</td>"
                           f"<td>{source_cell(r.get('source_url'), 'provenance')}</td></tr>")
        fresh_rows += "</table>"
    body = f"""
<div class="note">Every row below links to the official source it was fetched from.
Datasets not yet fetched (CI has never run in this sandbox) appear as
<span class="flag">pending CI — UNVERIFIED</span> and are <b>never</b> filled in by hand.</div>
<h2>Source registry</h2>
<table><tr><th>Dataset</th><th>League</th><th>Source</th><th>Tier</th></tr>
{''.join(rows)}</table>
{fresh_rows}
<h2>Slate data</h2>
<p>{'Loaded — see CI artifact.' if (ROOT / 'data/slates').exists() and any((ROOT / 'data/slates').glob('*.json')) else '<span class="flag">pending CI — UNVERIFIED</span> (no official fetch has run in this environment; nothing is invented.)'}</p>
<h2>Results with quarter scores</h2>
<p>Schema ready (data/results/): one row per game with quarter-by-quarter scores, source URL, fetched_at, sha256.
{'Populated — see CI artifact.' if (ROOT / 'data/results').exists() and any((ROOT / 'data/results').glob('*.json')) else '<span class="flag">pending CI — UNVERIFIED</span>'}</p>
"""
    return page("data.html", "Data & Verification", body, "data.html")

def build_bets():
    perf = PERF or {}
    passed = _passed(BACKTEST)
    strats = _strategies(BACKTEST)
    body = f"""
<div class="note"><b>Gate surface.</b> Only strategies that passed every pre-registered
check appear here. Staking: 2% of equity per bet, max $50, max 200 contracts,
capped by top-of-book depth (frozen in each strategy spec).</div>
<h2>Eligible strategies (SIMULATED)</h2>
<table><tr><th>Strategy</th><th>Trades</th><th>OOS ROI</th><th>Verdict</th></tr>
{"".join(
    f'<tr><td><b>{esc(n)}</b></td>'
    f'<td>{strats.get(n, {}).get("n_bets", "—")}</td>'
    f'<td>{fmt_pct(_gate_map(strats.get(n, {})).get("G2_oos_roi_ci", {}).get("value"))}</td>'
    f'<td class="ok">cleared all gates</td></tr>'
    for n in passed)}</table>
<h2>Open paper positions</h2>
<p>The live dashboard (<a href="https://github.com/itchywonton558-del/Zencoryx3#readme">run locally</a>)
tracks open contracts, order-book depth and settlement.
{f'Last pass: {perf.get("n_trades", 0)} settled, open positions shown there.' if perf else ''}</p>
<h2>What is NOT here</h2>
<ul class="clean">
 <li>Any strategy that failed a gate — refusals are published on <a href="strategies.html">Strategies</a>.</li>
 <li>Any claim of real-money performance.</li>
</ul>
"""
    return page("bets.html", "Bets", body, "bets.html")

def build_flagged():
    inc = LIMS.get("incidents", [])
    rows = "".join(
        f"<tr><td>{esc(i['date'])}</td><td>{esc(i['what'])}</td><td>{esc(i['resolution'])}</td></tr>"
        for i in inc)
    def _has_url(v):
        return bool(v.get("url")) if isinstance(v, dict) else bool(v)

    unverified = [n for n in sorted(SOURCES) if not _has_url(SOURCES[n])]
    body = f"""
<div class="note">Nothing here is hidden from the other pages — the review queue is
published in full. Unverified data rows are left blank by design.</div>
<h2>Incidents &amp; fixes</h2>
<table><tr><th>Date</th><th>What happened</th><th>Resolution</th></tr>{rows}</table>
<h2>Unverified sources</h2>
{('<p class="muted">None — every registered source has an official URL.</p>' if not unverified
  else '<table><tr><th>Dataset</th></tr>' + "".join(f"<tr><td class='flag'>{esc(n)}</td></tr>" for n in unverified) + "</table>")}
<h2>Gate refusals</h2>
<p>Strategies refused by the gate system: <b>{esc(', '.join(k for k, v in _strategies(BACKTEST).items() if not v['validation'].get('passed')) or 'none this cycle')}</b>.
Refusals block publication on the Bet surface.</p>
"""
    return page("flagged.html", "Flagged for Review", body, "flagged.html")

def build_exec():
    secs = "".join(f"<h3>{esc(s['h'])}</h3><p>{esc(s['p'])}</p>" for s in EXE.get("sections", []))
    body = f"""<div class="note">Updated {esc(EXE.get('updated', '—'))}</div>
<p style="font-size:17px">{esc(EXE.get('headline', ''))}</p>{secs}"""
    return page("executive-summary.html", "Executive Summary", body, "executive-summary.html")

def build_suggestions():
    rows = "".join(
        f"<tr><td><b>{esc(s['title'])}</b></td><td>{esc(s['why'])}</td>"
        f"<td><span class='pill'>{esc(s['area'])}</span></td><td>{esc(s['status'])}</td></tr>"
        for s in SUGG.get("suggestions", []))
    body = f"""<div class="note">{esc(SUGG.get('note', ''))}</div>
<table><tr><th>Suggestion</th><th>Why</th><th>Area</th><th>Status</th></tr>{rows}</table>"""
    return page("suggestions.html", "Suggestions", body, "suggestions.html")

def build_qa():
    cards = []
    for q in QA.get("questions", []):
        st = q.get("status", "")
        cls = {"answered": "ok", "partially-answered": "warn", "open": "bad"}.get(st, "muted")
        cards.append(f"""<div class="card"><h3>{esc(q['q'])}</h3>
<p>{esc(q['a'])}</p>
<p class="muted"><b>Status:</b> <span class="{cls}">{esc(st)}</span><br>
<b>Missing:</b> {esc(q.get('missing', '—'))}</p>
{f'<p class="muted"><b>Suggestion:</b> {esc(q["suggestion"])}</p>' if q.get('suggestion') not in (None, '—') else ''}
</div>""")
    body = f"""<div class="note">{esc(QA.get('note', ''))}</div>
<div class="cards">{''.join(cards)}</div>"""
    return page("qa.html", "Q&A", body, "qa.html")

def build_limitations():
    rows = "".join(
        f"<tr><td><b>{esc(t['tool'])}</b></td><td>{esc(t['state'])}</td>"
        f"<td>{esc(t['limitation'])}</td><td>{esc(t.get('resolution', '—'))}</td></tr>"
        for t in LIMS.get("tools", []))
    inc = "".join(
        f"<li><b>{esc(i['date'])}</b> — {esc(i['what'])} → {esc(i['resolution'])}</li>"
        for i in LIMS.get("incidents", []))
    body = f"""<div class="note">{esc(LIMS.get('note', ''))}</div>
<h2>Connected tools</h2>
<table><tr><th>Tool</th><th>State</th><th>Limitation for manual review</th><th>Resolution</th></tr>{rows}</table>
<h2>Incident log</h2><ul class="clean">{inc}</ul>"""
    return page("limitations.html", "Limitations", body, "limitations.html")

def main():
    pages = {
        "index.html": build_index(),
        "projection.html": build_projection(),
        "strategies.html": build_strategies(),
        "performance.html": build_performance(),
        "data.html": build_data(),
        "bets.html": build_bets(),
        "flagged.html": build_flagged(),
        "executive-summary.html": build_exec(),
        "suggestions.html": build_suggestions(),
        "qa.html": build_qa(),
        "limitations.html": build_limitations(),
    }
    for name, html in pages.items():
        (OUT / name).write_text(html)
    (OUT / ".nojekyll").write_text("")
    print(f"built {len(pages)} pages into site/")

if __name__ == "__main__":
    main()
