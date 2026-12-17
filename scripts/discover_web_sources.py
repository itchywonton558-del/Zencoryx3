#!/usr/bin/env python3
"""Structural discovery for runner-reachable official pages (no guessing parsers).

The runner probe (scripts/probe_runner_sources.py, run 50091807153) measured:
  * cdn.nba.com JSON  -> HTTP 403 under all three request profiles
  * www.nba.com pages -> HTTP 200 with a browser User-Agent
  * ncaa.com scoreboards, nfl.com, ak-static injury PDFs, Kalshi demo -> HTTP 200

Writing a parser without seeing the page structure would be guessing, so this
script records, for each page: whether it embeds a ``__NEXT_DATA__`` JSON blob
(or other JSON island), the top-level keys, and a *shallow, truncated* sample of
the first game / team / player record. Values are truncated so the file stays
small and contains no bulk content.

Output: data/verification/web_source_structure.json
Run on a GitHub runner: python scripts/discover_web_sources.py
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "verification", "web_source_structure.json")

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# (label, url, extra headers, follow-up URL template for the second hop)
PAGES: list[tuple[str, str, dict[str, str]]] = [
    ("nba_games", "https://www.nba.com/games", {}),
    ("nba_schedule", "https://www.nba.com/schedule", {}),
    ("nba_standings", "https://www.nba.com/standings", {}),
    ("nba_injury_hub_players", "https://www.nba.com/players/injury-report", {}),
    ("nba_injury_hub_official", "https://official.nba.com/nba-injury-report-2026-27-season", {}),
    ("ncaa_mbb_scoreboard", "https://www.ncaa.com/scoreboard/basketball-men/d1", {}),
    ("ncaa_wbb_scoreboard", "https://www.ncaa.com/scoreboard/basketball-women/d1", {}),
    ("ncaa_fbs_scoreboard", "https://www.ncaa.com/scoreboard/football/fbs", {}),
    ("nfl_standings", "https://www.nfl.com/standings/", {}),
    ("nfl_injuries", "https://www.nfl.com/injuries/", {}),
    ("espn_nba_scoreboard",
     "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard", {}),
    ("espn_ncaam_scoreboard",
     "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-basketball/scoreboard", {}),
    ("cdn_schedule_with_referer",
     "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json",
     {"Referer": "https://www.nba.com/"}),
    ("cdn_scoreboard_with_referer",
     "https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json",
     {"Referer": "https://www.nba.com/"}),
]

MAX_BYTES = 3_000_000


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def get(url: str, headers: dict[str, str], timeout: float = 20.0) -> dict[str, Any]:
    hdrs = dict(BROWSER_HEADERS)
    hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    ctx = ssl.create_default_context()
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            body = resp.read(MAX_BYTES)
            return {"ok": resp.status == 200, "status": resp.status,
                    "content_type": resp.headers.get("Content-Type", ""),
                    "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                    "body": body, "elapsed_ms": int((time.time() - started) * 1000), "error": ""}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": exc.code, "content_type": "", "bytes": 0,
                "sha256": None, "body": b"", "elapsed_ms": int((time.time() - started) * 1000),
                "error": f"HTTP {exc.code}"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": None, "content_type": "", "bytes": 0, "sha256": None,
                "body": b"", "elapsed_ms": int((time.time() - started) * 1000),
                "error": f"{type(exc).__name__}: {str(exc)[:160]}"}


def truncate(v: Any, depth: int = 0, max_len: int = 160) -> Any:
    """Shallow, bounded sample of a JSON value so a parser can be written from fact."""
    if depth > 3:
        return "…"
    if isinstance(v, dict):
        return {k: truncate(val, depth + 1) for k, val in list(v.items())[:40]}
    if isinstance(v, list):
        return [truncate(x, depth + 1) for x in v[:2]] + ([f"… (+{len(v) - 2} more)"] if len(v) > 2 else [])
    if isinstance(v, str):
        return v if len(v) <= max_len else v[:max_len] + "…"
    return v


def find_json_islands(html: str) -> list[dict[str, Any]]:
    """Locate JSON islands embedded in a page and report their shape (not bulk content)."""
    out = []
    m = re.search(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if m:
        try:
            blob = json.loads(m.group(1))
            out.append({"island": "__NEXT_DATA__", "top_keys": list(blob.keys())[:20],
                        "sample": truncate(blob)})
        except Exception as exc:  # noqa: BLE001
            out.append({"island": "__NEXT_DATA__", "parse_error": str(exc)[:120],
                        "head": m.group(1)[:200]})
    for pat, name in ((r'<script[^>]+id="__NUXT__"[^>]*>(.*?)</script>', "__NUXT__"),
                      (r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\});?\s*</script>', "__INITIAL_STATE__")):
        mm = re.search(pat, html, re.S)
        if mm:
            out.append({"island": name, "found": True, "head": mm.group(1)[:200]})
    return out


def table_signature(html: str) -> dict[str, Any]:
    """Report <table> count, header cells of the first table, and a first-row sample."""
    tables = re.findall(r"<table[^>]*>(.*?)</table>", html, re.S | re.I)
    sig: dict[str, Any] = {"table_count": len(tables)}
    if tables:
        first = tables[0]
        ths = re.findall(r"<th[^>]*>(.*?)</th>", first, re.S | re.I)
        sig["first_table_headers"] = [re.sub(r"<[^>]+>", "", t).strip()[:40] for t in ths][:20]
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", first, re.S | re.I)
        sig["first_table_row_count"] = len(rows)
        if len(rows) > 1:
            tds = re.findall(r"<td[^>]*>(.*?)</td>", rows[1], re.S | re.I)
            sig["first_table_row_cells"] = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t)).strip()[:80]
                                            for t in tds][:20]
    return sig


def discover() -> dict[str, Any]:
    results = []
    for label, url, extra in PAGES:
        res = get(url, extra)
        row: dict[str, Any] = {"label": label, "url": url, "extra_headers": sorted(extra),
                               "ok": res["ok"], "status": res["status"],
                               "content_type": res["content_type"], "bytes": res["bytes"],
                               "sha256": res["sha256"], "elapsed_ms": res["elapsed_ms"],
                               "error": res["error"]}
        body: bytes = res["body"]
        if res["ok"] and body:
            ctype = res["content_type"]
            if "json" in ctype or body[:1] in (b"{", b"["):
                try:
                    blob = json.loads(body.decode("utf-8", "ignore"))
                    row["json_top_keys"] = list(blob.keys())[:30] if isinstance(blob, dict) else None
                    row["json_sample"] = truncate(blob)
                except Exception as exc:  # noqa: BLE001
                    row["json_parse_error"] = str(exc)[:160]
            else:
                html = body.decode("utf-8", "ignore")
                row["html_len"] = len(html)
                row["json_islands"] = find_json_islands(html)
                row["tables"] = table_signature(html)
                # Report which of the words a scoreboard would carry are present.
                for token in ("Final", "Scheduled", "am/pm ET", "PTS", "REB", "AST", "MIN"):
                    if token in html:
                        row.setdefault("tokens_present", []).append(token)
                # Show how a single game link looks (no bulk content).
                links = re.findall(r'href="(/game/[^"#?]+)', html)
                row["game_link_samples"] = sorted(set(links))[:5]
                row["game_link_count"] = len(set(links))
        results.append(row)

    # Second hop: a box-score page for a known finished game, to see the player stats shape.
    box_url = "https://www.nba.com/game/was-vs-bos-0022600368/box-score"
    res = get(box_url, {})
    box: dict[str, Any] = {"label": "nba_boxscore_page", "url": box_url, "ok": res["ok"],
                           "status": res["status"], "content_type": res["content_type"],
                           "bytes": res["bytes"], "sha256": res["sha256"], "error": res["error"]}
    if res["ok"] and res["body"]:
        html = res["body"].decode("utf-8", "ignore")
        box["json_islands"] = find_json_islands(html)
        box["tables"] = table_signature(html)
        for token in ("MIN", "PTS", "REB", "AST", "Did Not Play", "DNP"):
            if token in html:
                box.setdefault("tokens_present", []).append(token)
    results.append(box)

    return {
        "schema": "web_source_structure/v1",
        "captured_at": now_iso(),
        "runner": {"runner_name": os.environ.get("RUNNER_NAME"),
                   "github_run_id": os.environ.get("GITHUB_RUN_ID"),
                   "github_sha": os.environ.get("GITHUB_SHA"),
                   "python": __import__("sys").version.split()[0]},
        "browser_headers": {k: v for k, v in BROWSER_HEADERS.items() if k != "User-Agent"},
        "note": ("Structural samples only. 'ok' means HTTP 200. Samples are truncated; "
                 "they exist so a parser can be written from observed structure."),
        "pages": results,
    }


def main() -> int:
    doc = discover()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(json.dumps({"captured_at": doc["captured_at"],
                      "pages": [{"label": p["label"], "status": p["status"],
                                 "bytes": p["bytes"],
                                 "islands": len(p.get("json_islands", []))}
                                for p in doc["pages"]]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
