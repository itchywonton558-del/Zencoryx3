"""Build official-data.html from official_data/*.csv (static, no JS needed).

Every cell is shown as-is. A blank cell is rendered as UNVERIFIED so nothing
looks filled-in when it was not captured. Every row links to its source_url.
Run: python scripts/build_official_page.py   (writes ./official-data.html)
"""
from __future__ import annotations
import csv, glob, html, json, os

ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(ROOT, "official-data.html")

SECTIONS = [
    ("nba_team_traditional_2026-12-17.csv", "NBA team traditional stats (2026-27, regular season)",
     "6 of 30 teams captured on 2026-12-17. Remaining 24 teams are not in this file and are not estimated."),
    ("kalshi_demo_markets_2026-12-17.csv", "Kalshi demo — first open markets (API capture)",
     "Demo environment only. Sample shows zero volume and no quotes, so no liquidity is measurable from this capture."),
    ("draftkings_nba_matchups_2026-12-17.csv", "DraftKings NBA matchups (listing page capture)",
     "Matchups only. No DraftKings price was captured, so every price cell is UNVERIFIED and no bet can be derived from this table."),
]
JSON_SECTION = ("kalshi_demo_exchange_status_2026-12-17.json", "Kalshi demo exchange status (point-in-time)")
NAV = [("index.html", "Home"), ("dashboard.html", "Kalshi Dashboard"), ("picks.html", "Picks"),
       ("strategies.html", "Strategies"), ("ledger.html", "Ledger"), ("injuries.html", "Injuries"),
       ("results.html", "Results"), ("official-data.html", "Official Data"),
       ("suggestions.html", "Suggestions"), ("limitations.html", "Limitations"),
       ("questions.html", "Questions"), ("flagged.html", "Flagged for Review")]
REVIEW_URL = "https://github.com/itchywonton558-del/Zencoryx3/blob/arena/4fcedff8-zencoryx3/reviews/REVIEW_arena-4fcedff8.md"


def _cell(col: str, val: str, url_hint: str | None) -> str:
    if col == "source_url" or col == "event_url":
        if not val:
            return "<td class='unv'>UNVERIFIED</td>"
        return f"<td><a href='{html.escape(val)}' rel='noopener'>source</a></td>"
    if val == "":
        return "<td class='unv'>UNVERIFIED</td>"
    return f"<td>{html.escape(val)}</td>"


def _table(path: str) -> str:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return "<p>No rows.</p>"
    cols = list(rows[0].keys())
    head = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    body = []
    for r in rows:
        tds = "".join(_cell(c, r[c], None) for c in cols)
        body.append(f"<tr>{tds}</tr>")
    return (f"<div class='scroll'><table><thead><tr>{head}</tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table></div>")


def _json_block(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    resp = data.get("response", {})
    rows = "".join(
        f"<tr><td>{html.escape(str(x['exchange_index']))}</td><td>{html.escape(x['description'] or '(blank)')}</td>"
        f"<td>{'yes' if x['exchange_active'] else 'no'}</td><td>{'yes' if x['trading_active'] else 'no'}</td></tr>"
        for x in resp.get("exchange_index_statuses", []))
    top = (f"exchange_active={resp.get('exchange_active')}, trading_active={resp.get('trading_active')}, "
           f"intra_exchange_transfers_active={resp.get('intra_exchange_transfers_active')}")
    return (f"<p class='mut'>Retrieved {html.escape(data['retrieved_date'])} · "
            f"<a href='{html.escape(data['source_url'])}'>source</a> · "
            f"<a href='{html.escape(data['official_docs'])}'>official docs</a></p>"
            f"<p>{html.escape(top)}</p>"
            f"<div class='scroll'><table><thead><tr><th>exchange_index</th><th>description</th>"
            f"<th>exchange_active</th><th>trading_active</th></tr></thead><tbody>{rows}</tbody></table></div>"
            f"<p class='mut'>{html.escape(data.get('note',''))}</p>")


def build() -> str:
    base = os.path.join(ROOT, "official_data")
    nav = "".join(f"<a href='{h}'>{html.escape(t)}</a>" for h, t in NAV)
    parts = []
    for fname, title, note in SECTIONS:
        parts.append(f"<div class='card'><h2>{html.escape(title)}</h2><p class='mut'>{html.escape(note)}</p>"
                     f"{_table(os.path.join(base, fname))}</div>")
    jf, jt = JSON_SECTION
    parts.append(f"<div class='card'><h2>{html.escape(jt)}</h2>{_json_block(os.path.join(base, jf))}</div>")
    body = "\n".join(parts)
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Official Data — Zencoryx3</title>
<link rel="stylesheet" href="assets/style.css">
<style>
.scroll{{overflow-x:auto}} table{{border-collapse:collapse;font-size:13px;width:100%}}
th,td{{border-bottom:1px solid #ddd;padding:4px 6px;text-align:left;vertical-align:top}}
th{{background:#f3f4f6}} .unv{{color:#b45309;font-weight:600}} .mut{{color:#666}}
.card{{margin:12px 0;padding:12px;border:1px solid #e5e7eb;border-radius:6px}}
nav a{{margin-right:10px}}
</style></head>
<body><header><b>Zencoryx3</b><nav>{nav}</nav></header><main>
<h1>Official Data — captured with sources</h1>
<div class="card"><p><b>What this page is:</b> raw values captured from official sites and APIs on 2026-12-17.
Every row links to its source. A cell shown as <span class="unv">UNVERIFIED</span> was not present in the capture
and has <b>not</b> been filled in.</p>
<p><b>Not betting advice.</b> No picks, odds-based edges, or settled trades are shown here.
Kalshi demo data is simulated trading money. Full review log: <a href="{REVIEW_URL}">reviews/REVIEW_arena-4fcedff8.md</a>.</p></div>
{body}
</main><footer>Zencoryx3 · Every value must trace to an official source or it is flagged UNVERIFIED. Generated by scripts/build_official_page.py.</footer></body></html>
"""


if __name__ == "__main__":
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(build())
    print("wrote", os.path.relpath(OUT, ROOT))
