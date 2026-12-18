#!/usr/bin/env python3
"""Targeted shape capture for the two NBA.com payloads the collectors will parse.

Captures only *shapes and bounded samples* (never bulk content):
  * www.nba.com/games        -> __NEXT_DATA__.props.pageProps.gameCardFeed.modules
  * www.nba.com/game/<slug>/box-score -> __NEXT_DATA__.props.pageProps.game
  * www.nba.com/players/injury-report -> the PDF link list on the hub page

Output: data/verification/nba_web_shapes.json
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
OUT = os.path.join(ROOT, "data", "verification", "nba_web_shapes.json")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def get(url: str, timeout: float = 25.0) -> tuple[int | None, bytes, str]:
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
            return r.status, r.read(4_000_000), ""
    except urllib.error.HTTPError as exc:
        return exc.code, b"", f"HTTP {exc.code}"
    except Exception as exc:  # noqa: BLE001
        return None, b"", f"{type(exc).__name__}: {str(exc)[:140]}"


def next_data(html: str) -> dict[str, Any] | None:
    m = re.search(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:  # noqa: BLE001
        return None


def bound(v: Any, depth: int = 0, max_list: int = 1, max_len: int = 220) -> Any:
    if depth > 5:
        return "…depth"
    if isinstance(v, dict):
        return {k: bound(val, depth + 1, max_list, max_len) for k, val in list(v.items())[:30]}
    if isinstance(v, list):
        items = [bound(x, depth + 1, max_list, max_len) for x in v[:max_list]]
        if len(v) > max_list:
            items.append(f"…(+{len(v) - max_list})")
        return items
    if isinstance(v, str):
        return v if len(v) <= max_len else v[:max_len] + "…"
    return v


def main() -> int:
    out: dict[str, Any] = {"schema": "nba_web_shapes/v1", "captured_at": now_iso(),
                           "runner": os.environ.get("RUNNER_NAME"),
                           "github_run_id": os.environ.get("GITHUB_RUN_ID"), "payloads": {}}

    # 1) games page
    status, body, err = get("https://www.nba.com/games")
    row: dict[str, Any] = {"url": "https://www.nba.com/games", "status": status, "error": err,
                           "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest() if body else None}
    if body:
        nd = next_data(body.decode("utf-8", "ignore"))
        if nd:
            pp = nd.get("props", {}).get("pageProps", {})
            row["pageProps_keys"] = sorted(pp.keys())
            feed = pp.get("gameCardFeed", {})
            row["gameCardFeed_keys"] = sorted(feed.keys()) if isinstance(feed, dict) else None
            mods = feed.get("modules") if isinstance(feed, dict) else None
            if isinstance(mods, list):
                row["modules_len"] = len(mods)
                row["modules"] = bound(mods, 0, max_list=2)
            row["selectedDate"] = pp.get("selectedDate")
    out["payloads"]["games"] = row

    # 2) box-score page for a known final
    box_url = "https://www.nba.com/game/was-vs-bos-0022600368/box-score"
    status, body, err = get(box_url)
    row = {"url": box_url, "status": status, "error": err, "bytes": len(body),
           "sha256": hashlib.sha256(body).hexdigest() if body else None}
    if body:
        nd = next_data(body.decode("utf-8", "ignore"))
        if nd:
            pp = nd.get("props", {}).get("pageProps", {})
            game = pp.get("game", {})
            row["game_keys"] = sorted(game.keys()) if isinstance(game, dict) else None
            row["game_scalars"] = {k: bound(v, 4) for k, v in (game or {}).items()
                                   if not isinstance(v, (list, dict))}
            for side in ("homeTeam", "awayTeam"):
                team = game.get(side) if isinstance(game, dict) else None
                row[f"{side}_keys"] = sorted(team.keys()) if isinstance(team, dict) else None
                row[f"{side}_sample"] = bound(team, 0)
            for side in ("homeTeamPlayers", "awayTeamPlayers"):
                pl = game.get(side) if isinstance(game, dict) else None
                if isinstance(pl, list):
                    row[f"{side}_len"] = len(pl)
                    row[f"{side}_sample"] = bound(pl, 0, max_list=1)
                    if pl and isinstance(pl[0], dict):
                        row[f"{side}_player_keys"] = sorted(pl[0].keys())
                        st = pl[0].get("statistics")
                        if isinstance(st, dict):
                            row[f"{side}_statistics_keys"] = sorted(st.keys())
    out["payloads"]["boxscore"] = row

    # 3) injury hub: how the PDF links are embedded in the HTML
    hub_url = "https://www.nba.com/players/injury-report"
    status, body, err = get(hub_url)
    row = {"url": hub_url, "status": status, "error": err, "bytes": len(body)}
    if body:
        html = body.decode("utf-8", "ignore")
        pdfs = sorted(set(re.findall(r"https://ak-static\.cms\.nba\.com/referee/injury/[A-Za-z0-9_\-]+\.pdf", html)))
        rel = sorted(set(re.findall(r"/referee/injury/[A-Za-z0-9_\-]+\.pdf", html)))
        row["pdf_links_absolute_count"] = len(pdfs)
        row["pdf_links_absolute_last"] = pdfs[-5:]
        row["pdf_links_relative_count"] = len(rel)
        nd = next_data(html)
        row["has_next_data"] = nd is not None
        if nd:
            pp = nd.get("props", {}).get("pageProps", {})
            row["pageProps_keys"] = sorted(pp.keys())[:25]
    out["payloads"]["injury_hub"] = row

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(json.dumps({k: {"status": v.get("status"), "bytes": v.get("bytes")}
                      for k, v in out["payloads"].items()}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
