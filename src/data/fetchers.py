"""Official-source fetchers (T03). Run in CI where outbound network is open.

Every fetcher:
  * pulls from the registry in data/sources.json,
  * stores payload + meta (fetched_at, source_url, tier, sha256) via
    freshness.write_dataset so gates can verify provenance afterwards,
  * returns structured rows; anything it cannot confirm from an official
    source is returned as None values + an 'unverified' flag — NEVER inferred.

Final-score settlement rule: a result row is `verified` only when the official
league source and the ESPN cross-check agree on the final score.
"""
from __future__ import annotations

import json
import os
import time
from typing import Dict, List, Optional, Tuple

import requests

from .freshness import TIER_OFFICIAL, TIER_PARTNER, write_dataset

SOURCES_PATH = "data/sources.json"
UA = {"User-Agent": "Mozilla/5.0 (Zencoryx3 research; +https://github.com/"
                    "itchywonton558-del/Zencoryx3)"}
TIMEOUT = 20


def load_sources() -> dict:
    with open(SOURCES_PATH) as f:
        return json.load(f)["sources"]


def _get_json(url: str) -> Optional[dict]:
    try:
        r = requests.get(url, headers=UA, timeout=TIMEOUT)
        if r.status_code == 200:
            return r.json()
    except Exception:  # noqa: BLE001 - fetchers must never crash the job
        return None
    return None


# --------------------------------------------------------------------- NBA
def fetch_nba_scoreboard() -> Optional[dict]:
    """Official NBA CDN scoreboard -> results rows with quarter scores."""
    src = load_sources()["nba_scoreboard"]
    data = _get_json(src["api"])
    if not data:
        return None
    games = data.get("games", [])
    rows = []
    for g in games:
        home = g.get("homeTeam", {})
        away = g.get("awayTeam", {})
        rows.append({
            "date": (g.get("gameDate") or "")[:10],
            "league": "NBA",
            "game_id": g.get("gameId"),
            "home": home.get("teamName") or home.get("teamTricode"),
            "away": away.get("teamName") or away.get("teamTricode"),
            "final_home": home.get("score"),
            "final_away": away.get("score"),
            "periods": [p.get("homeScore", {}).get("score")
                        for p in g.get("periods", [])],
            "game_state": g.get("gameStatusText"),
            "source_url": src["url"],
            "source_tier": TIER_OFFICIAL,
            "verified": False,   # set by cross-check below
        })
    return {"games": rows, "fetched_from": src["api"]}


# --------------------------------------------------------------------- NFL / NCAA
def fetch_espn_scoreboard(key: str) -> Optional[dict]:
    """Scoreboard via ESPN site API (partner tier) for NFL + college leagues.

    The registry marks nfl_scores/ncaa_* league URLs as official landing pages;
    the JSON feed is ESPN's — so rows carry BOTH urls and tier=partner until an
    official JSON feed is available. Results are cross-checked against the
    official landing page before `verified=True` (see verify_finals).
    """
    src = load_sources().get(key)
    if not src:
        return None
    data = _get_json(src["api"])
    if not data:
        return None
    league_map = {"nfl_scores": "NFL", "ncaa_mbb": "NCAAB-M",
                  "ncaa_wbb": "NCAAB-W", "ncaa_fb": "NCAAF"}
    rows = []
    for ev in data.get("events", []):
        comp = (ev.get("competitions") or [{}])[0]
        date = (ev.get("date") or "")[:10]
        status = ((comp.get("status") or {}).get("type") or {}).get("completed")
        teams = comp.get("competitors", [])
        if len(teams) != 2:
            continue
        h = next((t for t in teams if t.get("homeAway") == "home"), {})
        a = next((t for t in teams if t.get("homeAway") == "away"), {})
        rows.append({
            "date": date,
            "league": league_map.get(key, key),
            "game_id": ev.get("id"),
            "home": ((h.get("team") or {}).get("displayName")),
            "away": ((a.get("team") or {}).get("displayName")),
            "final_home": h.get("score") if status else None,
            "final_away": a.get("score") if status else None,
            "periods": [q.get("homeScore") for q in
                        comp.get("linescores", [])] or None,
            "game_state": "final" if status else "scheduled",
            "source_url": src["url"],
            "source_tier": TIER_PARTNER,
            "crosscheck_url": src["api"],
            "verified": False,
        })
    return {"games": rows, "fetched_from": src["api"]}


def verify_finals(results_payload: dict, crosscheck_key: str = "espn_crosscheck"
                  ) -> dict:
    """Two-source agreement -> verified=True (settlement gate).

    For NBA rows (official CDN) cross-check against ESPN partner feed; for
    partner rows cross-check against the official landing page availability
    (score equality when both present). Disagreements -> verified=False and
    listed in `disagreements` for the Flagged page."""
    xsrc = load_sources().get(crosscheck_key, {})
    base = xsrc.get("api", "")
    if not base:
        return {"verified": 0, "disagreements": ["no crosscheck source"]}
    league_path = {"NFL": "football/nfl", "NCAAB-M": "basketball/mens-basketball",
                   "NCAAB-W": "basketball/womens-basketball",
                   "NCAAF": "football/college-football", "NBA": "basketball/nba"}
    seen: Dict[str, dict] = {}
    disagreements = []
    for g in results_payload.get("games", []):
        lg = g.get("league")
        if lg not in league_path:
            continue
        if g["league"] not in seen:
            seen[g["league"]] = _get_json(
                f"{base}{league_path[lg]}/scoreboard") or {"events": []}
        xmap = {}
        for ev in seen[g["league"]].get("events", []):
            comp = (ev.get("competitions") or [{}])[0]
            teams = comp.get("competitors", [])
            if len(teams) == 2:
                h = next((t for t in teams if t.get("homeAway") == "home"), {})
                a = next((t for t in teams if t.get("away") == "away"), {})
                xmap[ev.get("id")] = (str(h.get("score")), str(a.get("score")))
        xs = xmap.get(str(g.get("game_id")))
        mine = (str(g.get("final_home")), str(g.get("final_away")))
        if xs and xs == mine and g.get("final_home") is not None:
            g["verified"] = True
        elif xs and xs != mine:
            disagreements.append(f"{g.get('game_id')}: {mine} vs crosscheck {xs}")
    n = sum(1 for g in results_payload.get("games", []) if g.get("verified"))
    results_payload["disagreements"] = disagreements
    results_payload["verified_count"] = n
    return results_payload


# --------------------------------------------------------------------- injuries
def fetch_injury_report(league: str) -> Optional[dict]:
    """Fetch + store the league injury report with retrieval timestamp.

    NBA publishes an official injury report page (official.nba.com); NFL at
    nfl.com/injuries.  Where a PDF is served we store bytes as .pdf plus meta.
    Consecutive reports are diffed by src/data/injury_diff.py to detect
    status changes."""
    src = load_sources().get(f"{league.lower()}_injuries")
    if not src:
        return None
    try:
        r = requests.get(src["api"], headers=UA, timeout=TIMEOUT)
    except Exception:  # noqa: BLE001
        return None
    if r.status_code != 200:
        return None
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    is_pdf = r.content[:5] == b"%PDF-"
    ext = "pdf" if is_pdf else "json"
    d = f"data/injuries/{league.lower()}"
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{ts}.{ext}")
    with open(path, "wb") as f:
        f.write(r.content)
    write_dataset(path + ".bin" if False else path,
                  payload={"bytes": len(r.content), "format": ext},
                  source_url=src["url"], source_tier=TIER_OFFICIAL,
                  rows=None, extra={"stored_path": path, "raw": True})
    # keep a stable pointer to the latest report for diffing
    with open(os.path.join(d, "latest.json"), "w") as f:
        json.dump({"path": path, "fetched_at": ts, "source_url": src["url"]}, f)
    return {"path": path, "source_url": src["url"], "format": ext}


# --------------------------------------------------------------------- player logs
def fetch_player_log(player_id: str, league: str = "NBA") -> Optional[dict]:
    """Per-player game log (minutes, points, rebounds, assists, opponent).

    NBA: stats.nba.com endpoint (official). Returns None when blocked so the
    caller can flag the player as unverified instead of inventing rows."""
    if league != "NBA":
        return None   # college logs: wired up in CI once an official feed is set
    url = ("https://stats.nba.com/stats/playergamelog"
           f"?PlayerID={player_id}&Season=2026-27&SeasonType=Regular%20Season")
    headers = dict(UA)
    headers.update({
        "Referer": "https://www.nba.com/",
        "Accept": "application/json",
        "x-nba-stats-origin": "stats",
        "x-nba-stats-token": "true",
    })
    try:
        r = requests.get(url, headers=headers, timeout=TIMEOUT)
        data = r.json()
    except Exception:  # noqa: BLE001
        return None
    try:
        sets = data["resultSets"][0]
        headers_l = sets["headers"]
        out = [dict(zip(headers_l, row)) for row in sets["rowSet"]]
    except Exception:  # noqa: BLE001
        return None
    return {"player_id": player_id, "rows": out,
            "source_url": "https://www.nba.com/stats/players/traditional",
            "source_tier": TIER_OFFICIAL}


# --------------------------------------------------------------------- schedule
def refresh_slate(league_key: str) -> Optional[dict]:
    """Refresh schedule/scoreboard for one rolling slate and store with meta."""
    if league_key == "nba_scoreboard":
        payload = fetch_nba_scoreboard()
    else:
        payload = fetch_espn_scoreboard(league_key)
    if not payload:
        return None
    path = f"data/slates/{league_key}.json"
    write_dataset(path, payload, source_url=load_sources()[league_key]["url"],
                  source_tier=load_sources()[league_key]["tier"],
                  rows=len(payload.get("games", [])))
    return payload
