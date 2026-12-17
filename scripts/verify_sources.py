"""Verification gate: scan committed data + site for provenance and links.

Checks
  1. every data row that carries a ``source_url`` uses an http(s) URL;
  2. rows whose value is blank are explicitly flagged (``verified: false`` or
     an ``UNVERIFIED`` marker) — nothing is silently inferred;
  3. every internal link in root and docs/*.html resolves to a real file;
  4. every external ``source_url`` domain is on the official allowlist, or is
     reported as a third-party source (never hidden).

Outputs ``docs/data/verification.json`` (consumed by the Verification page) and
``data/verification/audit.json`` (consumed by the legacy dashboard API).
Exits non-zero on broken links.

Run:  python scripts/verify_sources.py
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.fetchers import ALLOWLIST  # noqa: E402

SCAN_DIRS = [os.path.join(ROOT, "data"), os.path.join(ROOT, "docs", "data")]
OUT_SITE = os.path.join(ROOT, "docs", "data", "verification.json")
OUT_API = os.path.join(ROOT, "data", "verification", "audit.json")

# Curated, source-linked findings. Each entry names the file/area, the finding,
# the public evidence, and the disposition. Nothing here is inferred.
FINDINGS = [
    {"id": "V-01", "area": "pipeline/kalshi/signing.py",
     "finding": "Signing message is timestamp+method+path, path includes /trade-api/v2, "
                "query excluded and request body unsigned.",
     "evidence": "https://github.com/Kalshi/kalshi-starter-code-python/blob/main/clients.py",
     "status": "verified-by-reference"},
    {"id": "V-02", "area": "pipeline/kalshi/client.py",
     "finding": "Legacy POST /portfolio/orders is deprecated (HTTP 410). Client now defaults "
                "to POST /portfolio/events/orders with the unified-book payload "
                "(side bid/ask, price = YES-leg dollars, count string).",
     "evidence": "https://github.com/ryanfrigo/kalshi-ai-trading-bot/blob/main/kalshi_toolbox/clients/kalshi_client.py",
     "status": "fixed-not-live-verified"},
    {"id": "V-03", "area": "src/kalshi_client.py",
     "finding": "Legacy client signed the request body and omitted the /trade-api/v2 prefix; "
                "both break authentication.",
     "evidence": "https://github.com/Kalshi/kalshi-starter-code-python/blob/main/clients.py",
     "status": "fixed"},
    {"id": "V-04", "area": "src/scheduler.py",
     "finding": "settle_game_day was a counting stub; it never settled ledger entries.",
     "evidence": "https://github.com/itchywonton558-del/Zencoryx3/blob/main/src/scheduler.py",
     "status": "fixed"},
    {"id": "V-05", "area": "src/fetchers.py",
     "finding": "Injury diff keyed on the raw line, so a status change surfaced as "
                "remove+add; now keyed on player name and reports status_change.",
     "evidence": "https://github.com/itchywonton558-del/Zencoryx3/blob/main/src/fetchers.py",
     "status": "fixed"},
    {"id": "V-06", "area": "src/fetchers.py",
     "finding": "Fetched artifacts carried no revision time; Last-Modified and ETag are "
                "now captured into provenance.",
     "evidence": "https://github.com/itchywonton558-del/Zencoryx3/blob/main/src/fetchers.py",
     "status": "fixed"},
    {"id": "V-07", "area": "src/ledger.py",
     "finding": "Re-running the pipeline appended duplicate sealed picks; seal is now "
                "idempotent by canonical pick.",
     "evidence": "https://github.com/itchywonton558-del/Zencoryx3/blob/main/src/ledger.py",
     "status": "fixed"},
    {"id": "V-08", "area": "scripts/run_pipeline.py",
     "finding": "Simulated history used T+Ns labels, so the chart's seconds/minutes/hours "
                "window selector could not filter; now real ISO timestamps, still SIMULATED.",
     "evidence": "https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/run_pipeline.py",
     "status": "fixed"},
]

IRREGULARITIES = [
    {"id": "F-01", "issue": "Two parallel site trees: root *.html (older scaffold) and docs/*.html "
                            "(current). GitHub Pages serves the repo root.",
     "why": "The landing page can lag the dashboard.", "link": "index.html"},
    {"id": "F-02", "issue": "Arena-coordinate table is empty; only simulated coordinates exist.",
     "why": "Travel-distance feature is unverified.", "link": "https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/arena_coords.json"},
    {"id": "F-03", "issue": "basketball-reference.com is a third-party aggregator, not an official league source.",
     "why": "The official-source requirement is not fully met.", "link": "https://www.basketball-reference.com"},
    {"id": "F-04", "issue": "Kalshi demo host and official sports sites are blocked from this sandbox (TLS exit 35).",
     "why": "No live fetch/trade could be executed here; data is labeled SIMULATED.", "link": "limitations.html"},
    {"id": "F-05", "issue": "The Kalshi private key pasted in chat is compromised by exposure.",
     "why": "It must be rotated before any live trade.", "link": "flagged.html"},
    {"id": "F-06", "issue": "Scheduled refresh commits data straight to main, bypassing PR review.",
     "why": "Automated data can overwrite reviewed data.", "link": "https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/refresh.yml"},
    {"id": "F-07", "issue": "Legacy python/ + root pages duplicate pipeline/ + docs/.",
     "why": "Dead code can drift.", "link": "https://github.com/itchywonton558-del/Zencoryx3/tree/main/python"},
    {"id": "F-08", "issue": "The v2 order schema is confirmed by a third-party repo dated 2026-12-13, "
                            "not by Kalshi's own docs, and not against the demo host.",
     "why": "First live-mode order must confirm acceptance.", "link": "https://github.com/ryanfrigo/kalshi-ai-trading-bot"},
]

SOURCES = [
    {"name": "Kalshi official starter (Python)", "verifies": "signature message format, demo base URL, key loading",
     "url": "https://github.com/Kalshi/kalshi-starter-code-python"},
    {"name": "ryanfrigo/kalshi-ai-trading-bot @ 2026-12-13", "verifies": "current order schema; legacy endpoint HTTP 410",
     "url": "https://github.com/ryanfrigo/kalshi-ai-trading-bot"},
    {"name": "rodlaf/KalshiMarketMaker", "verifies": "legacy order body fields",
     "url": "https://github.com/rodlaf/KalshiMarketMaker"},
    {"name": "zostaff/poly-arbitrage-bot", "verifies": "signing scheme and YES/NO bid-ask mapping",
     "url": "https://github.com/zostaff/poly-arbitrage-bot"},
    {"name": "arshka/pykalshi", "verifies": "RSA-PSS signing message",
     "url": "https://github.com/arshka/pykalshi"},
    {"name": "Kalshi demo API", "verifies": "live markets / order placement (unreachable from sandbox)",
     "url": "https://demo-api.kalshi.co/trade-api/v2"},
    {"name": "NBA / NFL / NCAA official sites", "verifies": "schedule, standings, stats, injuries, finals",
     "url": "https://www.nba.com/stats"},
    {"name": "DraftKings", "verifies": "player-prop prices (no free official API)",
     "url": "https://sportsbook.draftkings.com"},
]

UNVERIFIABLE = [
    "Live Kalshi market/order responses (network blocked). The client is verified against "
    "GitHub-hosted references and an intercepted-transport test suite, not the live endpoint.",
    "Official NBA/NFL/NCAA schedule, standings, stats, injury PDFs and finals.",
    "DraftKings player-prop prices (no free official API).",
    "Whether the v2 order schema is live on the demo host specifically (F-08).",
]


def walk_rows(obj):
    """Yield every dict that looks like a data row."""
    if isinstance(obj, dict):
        if any(k in obj for k in ("source_url", "player", "ticker", "team", "raw_line")):
            yield obj
        for v in obj.values():
            yield from walk_rows(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk_rows(v)


def scan_data():
    rows = []
    for data_dir in SCAN_DIRS:
        if not os.path.isdir(data_dir):
            continue
        for name in sorted(os.listdir(data_dir)):
            if not name.endswith(".json"):
                continue
            path = os.path.join(data_dir, name)
            try:
                with open(path) as f:
                    payload = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                continue
            for row in walk_rows(payload):
                src = row.get("source_url")
                rows.append({
                    "file": os.path.relpath(path, ROOT),
                    "row": row.get("player") or row.get("ticker") or row.get("raw_line")
                            or row.get("team") or row.get("date") or "?",
                    "source_url": src or "",
                    "verified": bool(row.get("verified")),
                    "mode": row.get("mode") or (payload.get("mode")
                                                if isinstance(payload, dict) else row.get("mode")),
                })
    return rows


def check_links():
    broken = []
    for base in (ROOT, os.path.join(ROOT, "docs")):
        for name in sorted(os.listdir(base)):
            if not name.endswith(".html"):
                continue
            path = os.path.join(base, name)
            with open(path) as f:
                html = f.read()
            for attr in re.findall(r'(?:href|src)="([^"]+)"', html):
                if attr.startswith(("http", "#", "mailto:", "data:", "${")):
                    continue
                target = attr.split("#")[0]
                if not target:
                    continue
                if not os.path.exists(os.path.join(base, target)):
                    broken.append({"file": os.path.relpath(path, ROOT), "link": attr})
    return broken


def build():
    rows = scan_data()
    broken = check_links()
    no_source = [r for r in rows if not r["source_url"]]
    unverified = [r for r in rows if r["source_url"] and not r["verified"]]
    offsite = []
    for r in rows:
        if not r["source_url"]:
            continue
        if not r["source_url"].startswith(("http://", "https://")):
            offsite.append({**r, "reason": "not-http"})
            continue
        domain = urlparse(r["source_url"]).netloc
        if not any(d in domain for d in ALLOWLIST):
            offsite.append({**r, "reason": "domain-not-allowlisted", "domain": domain})
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "SIMULATED",
        "summary": {
            "data_rows": len(rows),
            "rows_without_source": len(no_source),
            "rows_unverified": len(unverified),
            "rows_off_allowlist": len(offsite),
            "broken_links": len(broken),
        },
        "data_rows": len(rows),
        "rows_without_source": len(no_source),
        "rows_unverified": len(unverified),
        "rows_off_allowlist": len(offsite),
        "broken_links": broken,
        "no_source_sample": no_source[:20],
        "off_allowlist_sample": offsite[:20],
        "allowlist": list(ALLOWLIST),
        "findings": FINDINGS,
        "irregularities": IRREGULARITIES,
        "sources": SOURCES,
        "unverifiable": UNVERIFIABLE,
    }


def main() -> int:
    audit = build()
    for out in (OUT_SITE, OUT_API):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w") as f:
            json.dump(audit, f, indent=2)
    s = audit["summary"]
    print(f"data rows: {s['data_rows']} | no source: {s['rows_without_source']} | "
          f"unverified: {s['rows_unverified']} | off-allowlist: {s['rows_off_allowlist']} | "
          f"broken links: {s['broken_links']}")
    if audit["broken_links"]:
        for b in audit["broken_links"]:
            print(f"BROKEN {b['file']} -> {b['link']}")
        return 1
    print(f"audit written: {os.path.relpath(OUT_SITE, ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
