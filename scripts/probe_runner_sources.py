#!/usr/bin/env python3
"""Reachability probe for official sports sources, meant to run on a GitHub runner.

Why this exists
---------------
The Arena sandbox has no outbound internet, so every earlier "source unreachable"
finding was measured in the sandbox or inferred. GitHub runners DO have egress
(proven by the Kalshi marketlab backfill), yet the scheduled NBA results collector
recorded `HTTP 403` from `cdn.nba.com` on every run since 2026-12-17T00:10Z
(`data/results/nba_flags.jsonl`).

This probe measures, from the runner itself, HTTP status / content type / byte size
/ SHA-256 for each official endpoint under three request profiles:

  * ``browser``  — a desktop-browser User-Agent + Accept-Language (some CDNs block
                   non-browser clients by UA);
  * ``research`` — the User-Agent the collectors currently send;
  * ``json``     — plain urllib defaults.

Observed results are written verbatim. A status is a measurement, not a claim that
the endpoint's content is what we want; ``ok`` only means HTTP 200 with a non-empty
body. Nothing is inferred, and failure rows are kept so they can be linked from the
Flagged for Review page.

Run:  python scripts/probe_runner_sources.py
Out:  data/verification/runner_sources_probe.json
      reports/runner_sources_probe.md
"""

from __future__ import annotations

import hashlib
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_JSON = os.path.join(ROOT, "data", "verification", "runner_sources_probe.json")
OUT_MD = os.path.join(ROOT, "reports", "runner_sources_probe.md")

RESEARCH_UA = "Zencoryx3-research/1.0 (verification bot; contact via GitHub repo issues)"
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

PROFILES: dict[str, dict[str, str]] = {
    "browser": {
        "User-Agent": BROWSER_UA,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    },
    "research": {"User-Agent": RESEARCH_UA, "Accept": "application/json,text/html;q=0.9,*/*;q=0.8"},
    "json": {},
}

# (group, label, url). Every URL is an official publisher property or the Kalshi
# demo exchange's public API. No credentials are sent and no query is personalised.
TARGETS: list[tuple[str, str, str]] = [
    ("NBA", "NBA CDN schedule (collector source)",
     "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json"),
    ("NBA", "NBA CDN today's scoreboard (public JSON)",
     "https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json"),
    ("NBA", "NBA CDN boxscore 0022600368 (public JSON)",
     "https://cdn.nba.com/static/json/liveData/boxscore/boxscore_0022600368.json"),
    ("NBA", "NBA.com games page (HTML scoreboard)",
     "https://www.nba.com/games"),
    ("NBA", "NBA.com schedule page",
     "https://www.nba.com/schedule"),
    ("NBA", "NBA.com standings page",
     "https://www.nba.com/standings"),
    ("NBA", "NBA.com team stats traditional (HTML shell)",
     "https://www.nba.com/stats/teams/traditional"),
    ("NBA", "stats.nba.com team stats traditional (JSON API)",
     "https://stats.nba.com/stats/leaguedashteamstats?Conference=&DateFrom=&DateTo=&Division=&"
     "GameScope=&GameSegment=&Height=&LastNGames=0&LeagueID=00&Location=&MeasureType=Base&"
     "Month=0&OpponentTeamID=0&Outcome=&PORound=0&PaceAdjust=N&PerMode=PerGame&Period=0&"
     "PlayerExperience=&PlayerPosition=&PlusMinus=N&Rank=N&Season=2026-27&SeasonSegment=&"
     "SeasonType=Regular+Season&ShotClockRange=&StarterBench=&TeamID=0&VsConference=&"
     "VsDivision=&Weight="),
    ("NBA", "official.nba.com injury report hub",
     "https://official.nba.com/nba-injury-report-2026-27-season"),
    ("NBA", "NBA.com players injury-report page",
     "https://www.nba.com/players/injury-report"),
    ("NBA", "ak-static injury PDF (2026-12-16 10:15 PM ET)",
     "https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-16_10_15PM.pdf"),
    ("NBA", "NBA.com box score page for 0022600368",
     "https://www.nba.com/game/was-vs-bos-0022600368/box-score"),
    ("NFL", "NFL.com standings", "https://www.nfl.com/standings/"),
    ("NFL", "NFL.com injuries", "https://www.nfl.com/injuries/"),
    ("NCAA", "NCAA men's basketball scoreboard",
     "https://www.ncaa.com/scoreboard/basketball-men/d1"),
    ("NCAA", "NCAA women's basketball scoreboard",
     "https://www.ncaa.com/scoreboard/basketball-women/d1"),
    ("NCAA", "NCAA FCS/FBS football scoreboard",
     "https://www.ncaa.com/scoreboard/football/fbs"),
    ("Kalshi", "Kalshi demo exchange status (public)",
     "https://external-api.demo.kalshi.co/trade-api/v2/exchange/status"),
    ("Kalshi", "Kalshi demo open markets page 1 (public)",
     "https://external-api.demo.kalshi.co/trade-api/v2/markets?status=open&limit=5"),
    ("Kalshi", "Kalshi demo events (public)",
     "https://external-api.demo.kalshi.co/trade-api/v2/events?status=open&limit=5"),
    ("DraftKings", "DraftKings sportsbook NBA league page",
     "https://sportsbook.draftkings.com/leagues/basketball/nba"),
    ("DraftKings", "DraftKings public eventgroups API (NBA group 42648)",
     "https://sportsbook.draftkings.com/sites/US-SB/api/v5/eventgroups/42648?format=json"),
]


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def probe_one(url: str, headers: dict[str, str], timeout: float = 15.0) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=headers)
    ctx = ssl.create_default_context()
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            body = resp.read(200_000)
            return {
                "http_status": resp.status,
                "ok": resp.status == 200 and len(body) > 0,
                "content_type": resp.headers.get("Content-Type", ""),
                "bytes_read": len(body),
                "sha256_of_read_bytes": hashlib.sha256(body).hexdigest(),
                "elapsed_ms": int((time.time() - started) * 1000),
                "error": "",
            }
    except urllib.error.HTTPError as exc:
        return {
            "http_status": exc.code, "ok": False, "content_type": "",
            "bytes_read": 0, "sha256_of_read_bytes": None,
            "elapsed_ms": int((time.time() - started) * 1000),
            "error": f"HTTP {exc.code}",
        }
    except Exception as exc:  # noqa: BLE001 - a probe records, never raises
        return {
            "http_status": None, "ok": False, "content_type": "",
            "bytes_read": 0, "sha256_of_read_bytes": None,
            "elapsed_ms": int((time.time() - started) * 1000),
            "error": f"{type(exc).__name__}: {str(exc)[:160]}",
        }


def run() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for group, label, url in TARGETS:
        for profile, headers in PROFILES.items():
            res = probe_one(url, headers)
            rows.append({"group": group, "label": label, "url": url,
                         "profile": profile, **res})
    doc = {
        "schema": "runner_sources_probe/v1",
        "probed_at": now_iso(),
        "runner": {
            "runner_os": os.environ.get("RUNNER_OS"),
            "runner_name": os.environ.get("RUNNER_NAME"),
            "github_run_id": os.environ.get("GITHUB_RUN_ID"),
            "github_sha": os.environ.get("GITHUB_SHA"),
            "python": sys.version.split()[0],
            "note": "Probe executed on a GitHub-hosted runner (has public internet egress).",
        },
        "profiles": {k: sorted(v) for k, v in PROFILES.items()},
        "targets": len(TARGETS),
        "requests": len(rows),
        "any_profile_ok": len({r["url"] for r in rows if r["ok"]}),
        "rows": rows,
        "note": ("ok=true only means HTTP 200 with a non-empty body using that profile. "
                 "A 403/404/network row is an observed failure, not proof the publisher is down."),
    }
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
        fh.write("\n")
    return doc


def write_report(doc: dict[str, Any]) -> None:
    by_url: dict[str, dict[str, dict[str, Any]]] = {}
    order: list[str] = []
    for r in doc["rows"]:
        if r["url"] not in by_url:
            by_url[r["url"]] = {}
            order.append(r["url"])
        by_url[r["url"]][r["profile"]] = r

    lines = [
        "# Runner source reachability probe",
        "",
        f"Probed at **{doc['probed_at']}** from GitHub Actions runner "
        f"`{doc['runner'].get('runner_name')}` (run `{doc['runner'].get('github_run_id')}`, "
        f"sha `{(doc['runner'].get('github_sha') or '')[:12]}`).",
        "",
        "Profiles: [`browser`](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/User-Agent) "
        "(desktop UA + Accept-Language), `research` (the collector UA), `json` (urllib defaults).",
        "",
        "`ok` means HTTP 200 with a non-empty body. Failure rows are measurements, kept on purpose.",
        "",
        "| Group | Endpoint | browser | research | json |",
        "|---|---|---|---|---|",
    ]
    groups = {r["url"]: r["group"] for r in doc["rows"]}
    labels = {r["url"]: r["label"] for r in doc["rows"]}
    for url in order:
        cells = []
        for p in ("browser", "research", "json"):
            r = by_url[url][p]
            if r["ok"]:
                cells.append(f"200 · {r['bytes_read']} B")
            elif r["http_status"]:
                cells.append(f"{r['http_status']}")
            else:
                cells.append("err")
        lines.append(f"| {groups[url]} | [{labels[url]}]({url}) | " + " | ".join(cells) + " |")
    lines += [
        "",
        f"Endpoints answering 200 under at least one profile: **{doc['any_profile_ok']} of "
        f"{doc['targets']}** ({doc['requests']} requests total).",
        "",
        "Raw rows (status, content type, bytes, SHA-256 of the bytes read): "
        "`data/verification/runner_sources_probe.json`.",
        "",
    ]
    os.makedirs(os.path.dirname(OUT_MD), exist_ok=True)
    with open(OUT_MD, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def main() -> int:
    doc = run()
    write_report(doc)
    print(json.dumps({"probed_at": doc["probed_at"], "requests": doc["requests"],
                      "endpoints_ok": doc["any_profile_ok"], "targets": doc["targets"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
