"""NCAA collector over the *runner-reachable* official ncaa.com pages.

Why this exists
---------------
The runner source probe (``data/verification/runner_sources_probe.json``, run
50091832944) measured HTTP 200 for the NCAA scoreboards (MBB / WBB / FBS), but
no collector consumed them, so the official per-game result feed and the
player-game-log evidence base stayed empty outside the NBA. This module closes
that gap for NCAAB-M, NCAAB-W and NCAAF.

Observed structure (no guessed selectors)
-----------------------------------------
Written against verbatim captures under ``data/verification/ncaa_raw/`` and
live reads of the official endpoints (all on 2026-12-18):

1. **Scoreboard slate** — the scoreboard HTML embeds a JSON island
   ``<script ... data-drupal-selector="drupal-settings-json">`` whose
   ``scoreboard.initialGames`` carries every contest: ``contestId``,
   ``url`` (``/game/<id>``), ``gameState`` (``F``/``P``/``I``), ``startDate``
   (``MM/DD/YYYY``) and ``teams[]`` with ``isHome``/``nameShort``/``score``.
   (Captures ``ncaab_m_scoreboard.html`` etc., 2026-12-18T03:27Z.)
2. **Dated scoreboard URLs** — ``/scoreboard/<sport>/<YYYY>/<MM>/<DD>/all-conf``
   for basketball (observed 200, capture v2). Football is **week-based**:
   the observed navigation target is ``/scoreboard/football/fbs/<year>/<week>/all-conf``
   with week tokens ``1..15`` and ``P`` (postseason) — a *dated* football URL
   answers 404 (measured), so football slates come from the bare page, which
   defaults to the current week, filtered by each contest's ``startDate``.
3. **Game data (second source)** — the official GraphQL endpoint
   ``https://sdataprod.ncaa.com?meta=GetGamecenterGameById_web&extensions=…&variables={"id":…}``
   (URL built exactly as the site's own ``gc-game.min.js`` builds it; host and
   sha256 read from the game page's ``drupalSettings.core.gqlHost`` /
   ``gamecenter.gqlShas``, never hard-coded) returns ``data.contests[0]`` with
   ``gameState``, ``teams[]`` (``isHome``/``nameShort``/``score``) and
   ``linescores[]`` (``period``/``home``/``visit``) — observed on game
   6653164 (Queens (NC) 89 @ Sacred Heart 85; linescores 37+52 / 34+51).
4. **Box score (third source + player logs)** —
   ``meta=NCAA_GetGamecenterBoxscoreBasketballById_web`` / ``…FootballById_web``
   with ``variables={"contestId":…}`` (variable name observed in the site's
   own ``SecondaryFeeds`` construction in ``gc-game.min.js``). Basketball
   returns per-player ``PlayerStatsBasketball`` rows (``minutesPlayed``,
   ``points``, ``totalRebounds``, ``assists``, …) and per-team
   ``teamStats.points``; football returns per-player rows tagged with
   ``category`` ∈ {passing, rushing, receiving, …} and the matching
   ``passingYards``/``rushingYards``/``receivingYards`` fields — both observed
   verbatim (games 6653164 and 6679716).

Fail-closed rules (mirrors ``nba_web.py``)
------------------------------------------
* a fetch that fails is recorded as a failure — never as an empty success;
* a game enters the results feed only when **three** sources agree: the
  scoreboard island and the gamecenter payload both report FINAL with the same
  teams/scores, the linescores sum to the finals, and the boxscore reports the
  same contest in state F with matching team ids (and, when present, matching
  team points);
* each stored row carries URL + retrieval time + SHA-256 of every payload it
  was derived from;
* a player game-log row is written only from a verified boxscore payload;
* values that cannot be confirmed stay blank; nothing is inferred.

Outputs
-------
``data/results/ncaa_results_web.json``   verified finals + upcoming (one row per game)
``data/game_logs/<league>/<date>.jsonl`` per-player game logs from verified boxes
``data/results/ncaa_web_flags.jsonl``    parse/failure flags (never promoted to data)
``data/verification/ncaa_web_collect.json`` run summary (counts, provenance, failures)
``data/verification/ncaa_shapes.json``   ``--shapes`` structure capture
``data/verification/ncaa_raw/*.html|json`` size-capped verbatim captures for parser + tests

Run on a host with egress (GitHub runner):
    python -m pipeline.collectors.ncaa_web --shapes
    python -m pipeline.collectors.ncaa_web --start 2026-12-16 --end 2026-12-18
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA = os.path.join(ROOT, "data")
RESULTS_PATH = os.path.join(DATA, "results", "ncaa_results_web.json")
FLAGS_PATH = os.path.join(DATA, "results", "ncaa_web_flags.jsonl")
STATUS_PATH = os.path.join(DATA, "verification", "ncaa_web_collect.json")
SHAPES_PATH = os.path.join(DATA, "verification", "ncaa_shapes.json")
RAW_DIR = os.path.join(DATA, "verification", "ncaa_raw")

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# league key -> (ncaa.com scoreboard sport path, sportCode, gql box meta)
LEAGUES: dict[str, tuple[str, str, str]] = {
    "ncaab_m": ("basketball-men/d1", "MBB",
                "NCAA_GetGamecenterBoxscoreBasketballById_web"),
    "ncaab_w": ("basketball-women/d1", "WBB",
                "NCAA_GetGamecenterBoxscoreBasketballById_web"),
    "ncaaf": ("football/fbs", "MFB",
              "NCAA_GetGamecenterBoxscoreFootballById_web"),
}

GAME_META = "GetGamecenterGameById_web"

SCOREBOARD_BARE = {
    key: f"https://www.ncaa.com/scoreboard/{sport}"
    for key, (sport, _, _) in LEAGUES.items()
}

RAW_CAP_BYTES = 400_000          # per captured payload, so git stays bounded
MAX_TABLE_SAMPLES = 6

SETTINGS_ISLAND_RE = re.compile(
    r'<script type="application/json" data-drupal-selector="drupal-settings-json">'
    r"(.*?)</script>",
    re.S,
)


# --------------------------------------------------------------------------- fetch
def _fetch(
    url: str,
    *,
    timeout: float = 20.0,
    headers: Optional[dict[str, str]] = None,
    max_bytes: int = 6_000_000,
    fetch_fn: Optional[Callable[..., Any]] = None,
) -> dict[str, Any]:
    """Fail-closed fetch: never raises, records status/redirect/sha256/body."""
    if fetch_fn is not None:
        return fetch_fn(url, headers=headers or BROWSER_HEADERS, timeout=timeout,
                        max_bytes=max_bytes)
    hdrs = dict(BROWSER_HEADERS)
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    started = time.time()
    ctx = ssl.create_default_context()
    out: dict[str, Any] = {
        "url": url, "final_url": url, "ok": False, "status": None,
        "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sha256": None, "content_length": None, "body": b"",
        "error": "", "error_kind": "", "elapsed_ms": 0,
    }
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as fh:
            body = fh.read(max_bytes)
            out["status"] = fh.status
            out["final_url"] = fh.geturl() or url
        out["ok"] = out["status"] == 200
        out["sha256"] = hashlib.sha256(body).hexdigest()
        out["content_length"] = len(body)
        out["body"] = body
        if not out["ok"]:
            out["error"] = f"HTTP {out['status']}"
            out["error_kind"] = "http"
    except urllib.error.HTTPError as exc:
        out["status"] = exc.code
        out["error"] = f"HTTP {exc.code}"
        out["error_kind"] = "http"
    except Exception as exc:  # noqa: BLE001 - fail-closed by design
        out["error"] = f"{type(exc).__name__}: {exc}"
        out["error_kind"] = "network"
    out["elapsed_ms"] = int((time.time() - started) * 1000)
    return out


def _fetch_retry(
    url: str,
    *,
    attempts: int = 3,
    delay: float = 4.0,
    fetch_fn: Optional[Callable[..., Any]] = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """``_fetch`` with bounded backoff for transient failures.

    Observed: bulk scoreboard sweeps (33 pages/run) intermittently hit
    TLS-EOF/429 from the origin or egress while small probes minutes later
    succeed — a single attempt turned those windows into collect failures
    (exit 1, no data committed). Retry only retryable kinds; HTTP 4xx other
    than 429/503 fails immediately (fail-closed, no retry storm).
    """
    last: dict[str, Any] = {}
    for i in range(attempts):
        last = _fetch(url, fetch_fn=fetch_fn, **kwargs)
        if last.get("ok"):
            return last
        kind = last.get("error_kind") or ""
        status = last.get("status")
        retryable = kind == "network" or status in (429, 500, 502, 503, 504)
        if not retryable or i == attempts - 1:
            return last
        time.sleep(delay * (i + 1))
    return last


def _decode(body: bytes) -> str:
    return body.decode("utf-8", "ignore")


def scoreboard_url(league: str, date_str: str) -> str:
    """Dated basketball URL (observed). Football uses the bare current-week
    page — see ``league_scoreboard_urls``."""
    sport = LEAGUES[league][0]
    y, m, d = date_str.split("-")
    return f"https://www.ncaa.com/scoreboard/{sport}/{y}/{m}/{d}/all-conf"


def league_scoreboard_urls(league: str, dates: list[str]) -> list[tuple[str, str]]:
    """Return [(url, coverage_date)] fetches that cover ``dates`` for league.

    * basketball: one dated URL per date (observed pattern, HTTP 200);
    * football: the bare page (observed default = current week; dated URLs
      answer 404) covers every date by ``startDate`` filtering — returned once
      with coverage_date="" meaning "filter by contest startDate".
    """
    if league == "ncaaf":
        return [(SCOREBOARD_BARE[league], "")]
    return [(scoreboard_url(league, d), d) for d in dates]


def game_url(game_id: str, page: str = "") -> str:
    base = f"https://www.ncaa.com/game/{game_id}"
    return f"{base}/{page}" if page else base


# --------------------------------------------------------------------- json island
def extract_drupal_settings(html: str) -> dict[str, Any]:
    """Parse the page's ``drupal-settings-json`` island (observed structure)."""
    m = SETTINGS_ISLAND_RE.search(html)
    if not m:
        return {}
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return {}


def parse_scoreboard(html: str) -> list[dict[str, Any]]:
    """Extract game entries from the scoreboard's JSON island (observed keys)."""
    settings = extract_drupal_settings(html)
    games = (settings.get("scoreboard") or {}).get("initialGames") or []
    entries: list[dict[str, Any]] = []
    for g in games:
        teams = g.get("teams") or []
        home = next((t for t in teams if t.get("isHome")), None)
        away = next((t for t in teams if not t.get("isHome")), None)
        gid = g.get("contestId")
        if gid is None:
            continue
        state = g.get("gameState")
        entries.append({
            "game_id": str(gid),
            "state": state,
            "is_final": state == "F",
            "status_text": (g.get("finalMessage") or g.get("currentPeriod") or
                            g.get("statusCodeDisplay") or ""),
            "start_date": g.get("startDate"),          # observed MM/DD/YYYY
            "start_time": g.get("startTime"),
            "start_epoch": g.get("startTimeEpoch"),
            "url_path": g.get("url"),                  # observed /game/<id>
            "home_team": (home or {}).get("nameShort"),
            "home_score": (home or {}).get("score"),
            "home_rank": (home or {}).get("teamRank"),
            "away_team": (away or {}).get("nameShort"),
            "away_score": (away or {}).get("score"),
            "away_rank": (away or {}).get("teamRank"),
        })
    return entries


def date_from_entry(entry: dict[str, Any], fallback: str = "") -> str:
    """Convert the observed ``MM/DD/YYYY`` startDate to ``YYYY-MM-DD``.

    Unparseable dates fall back to ``fallback`` (the caller's known date) —
    never to a guessed value.
    """
    sd = entry.get("start_date") or ""
    try:
        return datetime.strptime(sd, "%m/%d/%Y").strftime("%Y-%m-%d")
    except ValueError:
        return fallback


# ------------------------------------------------------------------- graphql (observed)
def gql_url(host: str, meta: str, sha256_hash: str, variables: dict[str, Any]) -> str:
    """Build the persisted-query URL exactly as the site's gc-game.min.js does:

    ``host + "?meta=" + meta + '&extensions={"persistedQuery":{"version":1,'
    'sha256Hash":"'+hash+'"}}&variables=' + JSON.stringify(variables)``
    (observed in /modules/custom/casablanca_gamecenter/pkg/gc-game.min.js).
    The JSON is percent-encoded for transport; content is identical.
    """
    extensions = json.dumps({"persistedQuery": {"version": 1,
                                                "sha256Hash": sha256_hash}},
                            separators=(",", ":"))
    variables_json = json.dumps(variables, separators=(",", ":"))
    return (f"{host}?meta={urllib.parse.quote(meta)}"
            f"&extensions={urllib.parse.quote(extensions)}"
            f"&variables={urllib.parse.quote(variables_json)}")


def gql_fetch(
    host: str,
    meta: str,
    sha256_hash: str,
    variables: dict[str, Any],
    *,
    fetch_fn: Optional[Callable[..., Any]] = None,
) -> dict[str, Any]:
    """Fetch one GraphQL payload fail-closed. Returns provenance + parsed JSON."""
    url = gql_url(host, meta, sha256_hash, variables)
    f = _fetch_retry(url, fetch_fn=fetch_fn)
    out: dict[str, Any] = {
        "url": url, "ok": False, "retrieved_at": f["retrieved_at"],
        "sha256": f["sha256"], "status": f["status"], "error": f["error"],
        "payload": None,
    }
    if not f["ok"]:
        return out
    try:
        doc = json.loads(_decode(f["body"]))
    except json.JSONDecodeError:
        out["error"] = "invalid JSON"
        return out
    if isinstance(doc, dict) and doc.get("errors") and not doc.get("data"):
        out["error"] = f"graphql errors: {json.dumps(doc['errors'])[:200]}"
        return out
    out["payload"] = doc
    out["ok"] = True
    return out


def load_gql_config(
    game_id: str, *, fetch_fn: Optional[Callable[..., Any]] = None
) -> dict[str, Any]:
    """Read ``gqlHost`` + ``gqlShas`` from a game page's drupalSettings island.

    Observed: both live under ``core.gqlHost`` and ``gamecenter.gqlShas`` on
    any /game/<id> page (captures ncaab_m_game_6653164.html,
    ncaab_w_game_6650253.html). Fail-closed: missing keys -> not ok.
    """
    f = _fetch_retry(game_url(game_id), fetch_fn=fetch_fn)
    out: dict[str, Any] = {"ok": False, "retrieved_at": f["retrieved_at"],
                           "sha256": f["sha256"], "url": f["url"],
                           "error": f["error"], "host": None, "shas": {}}
    if not f["ok"]:
        return out
    settings = extract_drupal_settings(_decode(f["body"]))
    host = (settings.get("core") or {}).get("gqlHost")
    shas = (settings.get("gamecenter") or {}).get("gqlShas") or {}
    if not host or not shas.get(GAME_META):
        out["error"] = "gqlHost/gqlShas missing from island"
        return out
    out.update({"ok": True, "host": host, "shas": shas})
    return out


# ------------------------------------------------------------------ payload parsers
def parse_gamecenter(payload: Any) -> Optional[dict[str, Any]]:
    """Parse ``data.contests[0]`` (observed shape) into a normalized contest."""
    if not isinstance(payload, dict):
        return None
    contests = (payload.get("data") or {}).get("contests") or []
    if not contests:
        return None
    c = contests[0]
    teams = c.get("teams") or []
    home = next((t for t in teams if t.get("isHome")), None)
    away = next((t for t in teams if not t.get("isHome")), None)
    linescores = c.get("linescores") or []
    return {
        "contest_id": str(c.get("id")),
        "state": c.get("gameState"),
        "is_final": c.get("gameState") == "F",
        "final_message": c.get("finalMessage") or c.get("currentPeriod") or "",
        "home_team": (home or {}).get("nameShort"),
        "home_score": (home or {}).get("score"),
        "away_team": (away or {}).get("nameShort"),
        "away_score": (away or {}).get("score"),
        "linescores": [
            {"period": ls.get("period"),
             "home": _maybe_int(ls.get("home")),
             "visit": _maybe_int(ls.get("visit"))}
            for ls in linescores
        ],
        "sport_code": c.get("sportCode"),
        "start_epoch": c.get("startTimeEpoch"),
    }


def parse_boxscore(payload: Any) -> Optional[dict[str, Any]]:
    """Parse ``data.boxscore`` (observed basketball + football shapes)."""
    if not isinstance(payload, dict):
        return None
    box = (payload.get("data") or {}).get("boxscore")
    if not isinstance(box, dict):
        return None
    # Observed: teams[].teamId is a string while teamBoxscore[].teamId is an
    # int in the same payload — normalize both sides before the lookup.
    teams = {str(t.get("teamId")): t for t in (box.get("teams") or [])}
    team_boxes = []
    for tb in box.get("teamBoxscore") or []:
        team_id = tb.get("teamId")
        team = teams.get(str(team_id)) or {}
        team_boxes.append({
            "team_id": team_id,
            "team": team.get("nameShort"),
            "is_home": team.get("isHome"),
            "team_points": _maybe_int((tb.get("teamStats") or {}).get("points")),
            "players": tb.get("playerStats") or [],
        })
    return {
        "contest_id": str(box.get("contestId")),
        "status": box.get("status"),
        "sport_code": box.get("sportCode"),
        "team_boxes": team_boxes,
    }


def _maybe_int(v: Any) -> Optional[int]:
    if v is None or v == "":
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _maybe_float(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def basketball_player_rows(box: dict[str, Any]) -> list[dict[str, Any]]:
    """One log row per player per team from an observed basketball boxshape.

    Observed fields (game 6653164): firstName/lastName/number/position/
    minutesPlayed/points/totalRebounds/assists/… under ``PlayerStatsBasketball``.
    """
    rows: list[dict[str, Any]] = []
    team_by_id = {b["team_id"]: b for b in box["team_boxes"]}
    for b in box["team_boxes"]:
        opponent = next((o["team"] for o in box["team_boxes"]
                         if o["team_id"] != b["team_id"]), None)
        for p in b["players"]:
            if not isinstance(p, dict):
                continue
            if "points" not in p and "minutesPlayed" not in p:
                continue  # not an observed basketball stat row
            name = " ".join(x for x in (p.get("firstName"), p.get("lastName")) if x)
            if not name:
                continue
            rows.append({
                "player": name,
                "number": p.get("number"),
                "position": p.get("position"),
                "team": b["team"],
                "team_id": b["team_id"],
                "opponent": opponent,
                "starter": p.get("starter"),
                "minutes": _maybe_float(p.get("minutesPlayed")),
                "points": _maybe_float(p.get("points")),
                "rebounds": _maybe_float(p.get("totalRebounds")),
                "assists": _maybe_float(p.get("assists")),
                "turnovers": _maybe_float(p.get("turnovers")),
                "steals": _maybe_float(p.get("steals")),
                "blocks": _maybe_float(p.get("blockedShots")),
                "fg_made": _maybe_float(p.get("fieldGoalsMade")),
                "fg_attempted": _maybe_float(p.get("fieldGoalsAttempted")),
                "three_made": _maybe_float(p.get("threePointsMade")),
                "three_attempted": _maybe_float(p.get("threePointsAttempted")),
                "ft_made": _maybe_float(p.get("freeThrowsMade")),
                "ft_attempted": _maybe_float(p.get("freeThrowsAttempted")),
            })
    _ = team_by_id
    return rows


# Football stat categories, mapped from the observed payload
# (game 6679716: category ∈ passing/rushing/receiving/punting/… with the
# matching *Yards/*Attempts/… fields on each row).
_FOOTBALL_CATEGORY_FIELDS = {
    "passing": {"passing_yards": "passingYards",
                "passing_completions": "passingCompletions",
                "passing_attempts": "passingAttempts",
                "passing_tds": "passingTDs",
                "passing_ints": "passingInterceptions"},
    "rushing": {"rushing_yards": "rushingYards",
                "rushing_attempts": "rushingAttempts",
                "rushing_tds": "rushingTDs"},
    "receiving": {"receiving_yards": "receivingYards",
                  "receptions": "receivingReceptions",
                  "receiving_tds": "receivingTDs"},
}


def football_player_rows(box: dict[str, Any]) -> list[dict[str, Any]]:
    """One log row per (player, category) from an observed football boxshape.

    Only the three prop-relevant observed categories are written
    (passing / rushing / receiving); other observed categories (punting,
    returns, defense) are not player-prop inputs and are skipped.
    """
    rows: list[dict[str, Any]] = []
    for b in box["team_boxes"]:
        opponent = next((o["team"] for o in box["team_boxes"]
                         if o["team_id"] != b["team_id"]), None)
        for p in b["players"]:
            if not isinstance(p, dict):
                continue
            cat = p.get("category")
            fields = _FOOTBALL_CATEGORY_FIELDS.get(cat)
            if not fields:
                continue
            name = " ".join(x for x in (p.get("firstName"), p.get("lastName")) if x)
            if not name:
                continue
            row = {
                "player": name,
                "number": p.get("number"),
                "team": b["team"],
                "team_id": b["team_id"],
                "opponent": opponent,
                "stat_category": cat,
            }
            for out_key, src_key in fields.items():
                row[out_key] = _maybe_float(p.get(src_key))
            rows.append(row)
    return rows


def player_rows_for(box: dict[str, Any]) -> list[dict[str, Any]]:
    sport = (box.get("sport_code") or "").upper()
    if sport in ("MBB", "WBB"):
        return basketball_player_rows(box)
    if sport == "MFB":
        return football_player_rows(box)
    return []


# --------------------------------------------------------------------- flags/status
def _append_jsonl(path: str, row: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")


def _load_json(path: str) -> dict[str, Any]:
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def _write_json(path: str, obj: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, sort_keys=True)
        fh.write("\n")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _flag(kind: str, detail: dict[str, Any]) -> None:
    _append_jsonl(FLAGS_PATH, {"at": _now(), "kind": kind, **detail})


# ------------------------------------------------------------------------ shapes
def _save_raw(name: str, body: bytes) -> dict[str, Any]:
    os.makedirs(RAW_DIR, exist_ok=True)
    cap = body[:RAW_CAP_BYTES]
    path = os.path.join(RAW_DIR, name)
    with open(path, "wb") as fh:
        fh.write(cap)
    return {
        "raw_file": os.path.relpath(path, ROOT),
        "raw_sha256": hashlib.sha256(cap).hexdigest(),
        "raw_capped": len(body) > RAW_CAP_BYTES,
        "raw_bytes": len(cap),
    }


def _island_summary(html: str) -> dict[str, Any]:
    settings = extract_drupal_settings(html)
    sb = settings.get("scoreboard") or {}
    games = sb.get("initialGames") or []
    return {
        "settings_keys": sorted(settings.keys()),
        "scoreboard_keys": sorted(sb.keys()),
        "initial_games": len(games),
        "states": sorted({g.get("gameState") for g in games if g.get("gameState")}),
        "sample_contest": games[0] if games else None,
    }


def capture_shapes(fetch_fn: Optional[Callable[..., Any]] = None) -> dict[str, Any]:
    """Fetch live pages + GraphQL payloads, record bounded structure samples."""
    out: dict[str, Any] = {
        "schema": "ncaa_shapes/v3",
        "captured_at": _now(),
        "note": ("Verbatim structure capture from official ncaa.com pages and the "
                 "sdataprod.ncaa.com GraphQL endpoint. Raw payloads under "
                 "data/verification/ncaa_raw/ are size-capped and used to write "
                 "and test the parsers."),
        "pages": [],
    }
    past = (datetime.now(timezone.utc) - timedelta(days=4)).strftime("%Y/%m/%d")
    past_iso = (datetime.now(timezone.utc) - timedelta(days=4)).strftime("%Y-%m-%d")

    for key, (_, _, box_meta) in LEAGUES.items():
        rec: dict[str, Any] = {"league": key, "url": SCOREBOARD_BARE[key]}
        f = _fetch_retry(SCOREBOARD_BARE[key], fetch_fn=fetch_fn)
        rec.update({"status": f["status"], "ok": f["ok"], "sha256": f["sha256"],
                    "bytes": f["content_length"], "error": f["error"],
                    "final_url": f["final_url"]})
        final_gid = None
        if f["ok"]:
            html = _decode(f["body"])
            rec["island"] = _island_summary(html)
            rec.update(_save_raw(f"{key}_scoreboard.html", f["body"]))
            finals = [g for g in (extract_drupal_settings(html)
                                  .get("scoreboard", {}).get("initialGames") or [])
                      if g.get("gameState") == "F"]
            if finals:
                final_gid = str(finals[0]["contestId"])
        # dated/week page (basketball: dated; football: current-week only)
        if key != "ncaaf":
            dated_url = f"{SCOREBOARD_BARE[key]}/{past}/all-conf"
            df = _fetch_retry(dated_url, fetch_fn=fetch_fn)
            drec: dict[str, Any] = {"url": dated_url, "status": df["status"],
                                    "ok": df["ok"], "sha256": df["sha256"],
                                    "bytes": df["content_length"],
                                    "error": df["error"]}
            if df["ok"]:
                dhtml = _decode(df["body"])
                dis = _island_summary(dhtml)
                drec["island"] = {k: dis[k] for k in dis if k != "sample_contest"}
                drec["sample_final"] = next(
                    (g for g in (extract_drupal_settings(dhtml)
                                 .get("scoreboard", {}).get("initialGames") or [])
                     if g.get("gameState") == "F"), None)
                if drec["sample_final"] and not final_gid:
                    final_gid = str(drec["sample_final"]["contestId"])
                drec.update(_save_raw(f"{key}_scoreboard_{past_iso}.html", df["body"]))
            rec["dated"] = drec
        if final_gid:
            # GraphQL payloads (observed endpoint + observed variables)
            cfg = load_gql_config(final_gid, fetch_fn=fetch_fn)
            rec["gql_config"] = {"ok": cfg["ok"], "host": cfg["host"],
                                 "error": cfg["error"],
                                 "sha_keys": sorted((cfg.get("shas") or {}).keys())}
            if cfg["ok"]:
                game_p = gql_fetch(cfg["host"], GAME_META,
                                   cfg["shas"][GAME_META],
                                   {"id": final_gid}, fetch_fn=fetch_fn)
                rec["game_gql"] = {"ok": game_p["ok"], "url": game_p["url"],
                                   "sha256": game_p["sha256"],
                                   "error": game_p["error"]}
                if game_p["ok"]:
                    rec["game_gql"]["parsed"] = parse_gamecenter(game_p["payload"])
                    rec.update(_save_raw(f"{key}_gamegql_{final_gid}.json",
                                         json.dumps(game_p["payload"]).encode()))
                sha = cfg["shas"].get(box_meta)
                if sha:
                    box_p = gql_fetch(cfg["host"], box_meta, sha,
                                      {"contestId": final_gid}, fetch_fn=fetch_fn)
                    rec["box_gql"] = {"ok": box_p["ok"], "url": box_p["url"],
                                      "sha256": box_p["sha256"],
                                      "error": box_p["error"]}
                    if box_p["ok"]:
                        parsed = parse_boxscore(box_p["payload"])
                        rec["box_gql"]["parsed_summary"] = {
                            "contest_id": parsed and parsed["contest_id"],
                            "status": parsed and parsed["status"],
                            "sport_code": parsed and parsed["sport_code"],
                            "teams": [b["team"] for b in (parsed or {}).get("team_boxes", [])],
                            "player_rows": len(player_rows_for(parsed)) if parsed else 0,
                        }
                        rec.update(_save_raw(f"{key}_boxgql_{final_gid}.json",
                                             json.dumps(box_p["payload"]).encode()))
        out["pages"].append(rec)
    _write_json(SHAPES_PATH, out)
    return out


# ------------------------------------------------------------------------- collect
def _results_doc() -> dict[str, Any]:
    doc = _load_json(RESULTS_PATH)
    if not doc:
        doc = {
            "schema": "ncaa_results_web/v1",
            "collector": "pipeline/collectors/ncaa_web.py",
            "league": "NCAA",
            "rule": ("Three-source verified: the ncaa.com scoreboard island and the "
                     "gamecenter GraphQL payload both report FINAL with the same "
                     "teams and scores, the linescores sum to the finals, and the "
                     "boxscore payload reports the same contest in state F with "
                     "matching team ids."),
            "rows": [],
            "upcoming": [],
            "source_urls": [],
            "counts": {},
            "generated_at": _now(),
        }
    return doc


def collect(
    start: str,
    end: str,
    leagues: Optional[list[str]] = None,
    fetch_fn: Optional[Callable[..., Any]] = None,
    max_new_per_page: int = 80,
) -> dict[str, Any]:
    """Collect verified finals + upcoming rows for ``start..end`` (YYYY-MM-DD)."""
    keys = leagues or list(LEAGUES.keys())
    doc = _results_doc()
    rows_by_id = {r.get("game_id"): r for r in doc.get("rows", [])}
    upcoming_by_id = {u.get("game_id"): u for u in doc.get("upcoming", [])}
    source_urls = list(dict.fromkeys(doc.get("source_urls", [])))
    counts = {
        "scoreboards_fetched": 0, "scoreboard_failures": 0,
        "games_seen": 0, "final_candidates": 0, "new_verified_this_run": 0,
        "agreement_failures": 0, "upcoming": 0, "flags_this_run": 0,
        "player_log_rows": 0, "gql_config_failures": 0,
    }
    dates = _date_range(start, end)
    logs_rows: list[dict[str, Any]] = []

    for key in keys:
        if key not in LEAGUES:
            _flag("unknown_league", {"league": key})
            counts["flags_this_run"] += 1
            continue
        box_meta = LEAGUES[key][2]
        gql_cfg: Optional[dict[str, Any]] = None
        for url, coverage_date in league_scoreboard_urls(key, dates):
            # per-page verification budget: one date's finals must not consume
            # the whole league's allowance (a per-league cap silently skipped
            # later dates — observed on the 2026-12-18 run)
            n_final_page = 0
            f = _fetch_retry(url, fetch_fn=fetch_fn)
            counts["scoreboards_fetched"] += 1
            if not f["ok"]:
                counts["scoreboard_failures"] += 1
                _flag("scoreboard_fetch_failed",
                      {"league": key, "url": url, "error": f["error"],
                       "error_kind": f["error_kind"]})
                counts["flags_this_run"] += 1
                continue
            source_urls.append(url)
            html = _decode(f["body"])
            entries = parse_scoreboard(html)
            if not entries:
                _flag("scoreboard_island_missing",
                      {"league": key, "url": url, "sha256": f["sha256"]})
                counts["flags_this_run"] += 1
                continue
            counts["games_seen"] += len(entries)
            for entry in entries:
                game_date = date_from_entry(entry, fallback=coverage_date)
                in_window = bool(game_date) and start <= game_date <= end
                if not entry["is_final"]:
                    gid = entry["game_id"]
                    if (in_window and gid not in rows_by_id
                            and gid not in upcoming_by_id):
                        upcoming_by_id[gid] = {
                            "game_id": gid, "league": key, "date": game_date,
                            "away_team": entry["away_team"],
                            "home_team": entry["home_team"],
                            "status_text": (entry["status_text"][:80]
                                            or entry["state"]),
                            "source_url": url,
                        }
                        counts["upcoming"] += 1
                    continue
                if not in_window:
                    continue
                n_final_page += 1
                counts["final_candidates"] += 1
                if n_final_page > max_new_per_page:
                    break
                if gql_cfg is None:
                    # one game page read gives host + shas for every game
                    gql_cfg = load_gql_config(entry["game_id"], fetch_fn=fetch_fn)
                    if not gql_cfg["ok"]:
                        counts["gql_config_failures"] += 1
                        _flag("gql_config_failed",
                              {"league": key, "game_id": entry["game_id"],
                               "error": gql_cfg["error"]})
                        counts["flags_this_run"] += 1
                if not gql_cfg or not gql_cfg["ok"]:
                    counts["agreement_failures"] += 1
                    continue
                row = _verify_final(key, entry, url, f["retrieved_at"],
                                    f["sha256"], gql_cfg, box_meta, fetch_fn)
                if row is None:
                    counts["agreement_failures"] += 1
                    continue
                if row["game_id"] not in rows_by_id:
                    counts["new_verified_this_run"] += 1
                rows_by_id[row["game_id"]] = row
                upcoming_by_id.pop(row["game_id"], None)
                for pl in row.pop("_player_rows", []):
                    pl.update({
                        "league": key, "game_id": row["game_id"],
                        "date": row["date"],
                        "opponent": pl.get("opponent"),
                        "source_url": row["box_source_url"],
                        "source_sha256": row["box_sha256"],
                        "retrieved_at": row["box_retrieved_at"],
                    })
                    logs_rows.append(pl)
                    counts["player_log_rows"] += 1

    by_file: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for pl in logs_rows:
        by_file.setdefault((pl["league"], pl["date"]), []).append(pl)
    for (lg, date_str), sub in by_file.items():
        path = os.path.join(DATA, "game_logs", lg, f"{date_str}.jsonl")
        _merge_jsonl(path, sub,
                     key=lambda r: (r.get("game_id"), r.get("player"),
                                    r.get("stat_category")))

    doc["rows"] = sorted(rows_by_id.values(),
                         key=lambda r: (r.get("date", ""), r.get("game_id", "")))
    doc["upcoming"] = sorted(upcoming_by_id.values(),
                             key=lambda r: (r.get("date", ""), r.get("game_id", "")))
    doc["source_urls"] = list(dict.fromkeys(source_urls))
    doc["generated_at"] = _now()
    doc["counts"] = {"rows_total": len(doc["rows"]),
                     "upcoming": len(doc["upcoming"]), **counts}
    _write_json(RESULTS_PATH, doc)
    _write_json(STATUS_PATH, {
        "collector": "pipeline/collectors/ncaa_web.py",
        "mode": "collect", "window": {"start": start, "end": end},
        "leagues": keys, "generated_at": _now(), "counts": counts,
    })
    return doc


def _verify_final(
    key: str,
    entry: dict[str, Any],
    board_url: str,
    board_fetched_at: str,
    board_sha: str,
    gql_cfg: dict[str, Any],
    box_meta: str,
    fetch_fn: Optional[Callable[..., Any]],
) -> Optional[dict[str, Any]]:
    """Three-source verify: scoreboard island + gamecenter + boxscore."""
    gid = entry["game_id"]
    if entry.get("home_score") is None or entry.get("away_score") is None:
        _flag("entry_missing_score",
              {"league": key, "game_id": gid,
               "entry": {k: entry.get(k) for k in
                         ("home_team", "away_team", "home_score", "away_score")}})
        return None
    host, shas = gql_cfg["host"], gql_cfg["shas"]

    game_p = gql_fetch(host, GAME_META, shas[GAME_META], {"id": gid},
                       fetch_fn=fetch_fn)
    if not game_p["ok"]:
        _flag("game_gql_failed", {"league": key, "game_id": gid,
                                  "error": game_p["error"],
                                  "url": game_p["url"]})
        return None
    gc = parse_gamecenter(game_p["payload"])
    if gc is None:
        _flag("gamecenter_parse_failed", {"league": key, "game_id": gid})
        return None
    if gc["contest_id"] != gid:
        _flag("gamecenter_contest_mismatch",
              {"league": key, "game_id": gid, "got": gc["contest_id"]})
        return None
    if not gc["is_final"]:
        _flag("gamecenter_not_final", {"league": key, "game_id": gid,
                                       "state": gc["state"]})
        return None
    # teams/scores must match the scoreboard island (matched by home/away role)
    if (gc["home_score"] != entry["home_score"]
            or gc["away_score"] != entry["away_score"]):
        _flag("score_mismatch_board_vs_gamecenter",
              {"league": key, "game_id": gid,
               "board": [entry["away_score"], entry["home_score"]],
               "gamecenter": [gc["away_score"], gc["home_score"]]})
        return None
    if gc["home_team"] != entry["home_team"] or gc["away_team"] != entry["away_team"]:
        _flag("team_name_mismatch_board_vs_gamecenter",
              {"league": key, "game_id": gid,
               "board": [entry["away_team"], entry["home_team"]],
               "gamecenter": [gc["away_team"], gc["home_team"]]})
        return None
    # linescores must sum to the finals
    if not gc["linescores"]:
        _flag("linescores_missing", {"league": key, "game_id": gid})
        return None
    home_sum = sum(ls["home"] or 0 for ls in gc["linescores"])
    away_sum = sum(ls["visit"] or 0 for ls in gc["linescores"])
    if home_sum != gc["home_score"] or away_sum != gc["away_score"]:
        _flag("linescore_sum_mismatch",
              {"league": key, "game_id": gid,
               "linescores": gc["linescores"],
               "finals": [gc["away_score"], gc["home_score"]]})
        return None

    box_sha = shas.get(box_meta)
    if not box_sha:
        _flag("box_sha_missing", {"league": key, "game_id": gid,
                                  "meta": box_meta})
        return None
    box_p = gql_fetch(host, box_meta, box_sha, {"contestId": gid},
                      fetch_fn=fetch_fn)
    if not box_p["ok"]:
        _flag("box_gql_failed", {"league": key, "game_id": gid,
                                 "error": box_p["error"], "url": box_p["url"]})
        return None
    box = parse_boxscore(box_p["payload"])
    if box is None or box["contest_id"] != gid:
        _flag("box_contest_mismatch", {"league": key, "game_id": gid})
        return None
    if box["status"] != "F":
        _flag("box_not_final", {"league": key, "game_id": gid,
                                "status": box["status"]})
        return None
    board_ids = {entry["home_team"], entry["away_team"]}
    box_teams = {b["team"] for b in box["team_boxes"]}
    if board_ids != box_teams:
        _flag("box_team_mismatch", {"league": key, "game_id": gid,
                                    "board": sorted(board_ids),
                                    "box": sorted(box_teams)})
        return None
    # team points, when present (observed on basketball), must match
    for b in box["team_boxes"]:
        if b["team_points"] is None:
            continue
        expected = (entry["home_score"] if b["is_home"]
                    else entry["away_score"])
        if b["team_points"] != expected:
            _flag("box_team_points_mismatch",
                  {"league": key, "game_id": gid, "team": b["team"],
                   "box_points": b["team_points"], "expected": expected})
            return None

    player_rows = player_rows_for(box)
    if not player_rows:
        _flag("box_no_player_rows", {"league": key, "game_id": gid,
                                     "sport": box.get("sport_code")})

    return {
        "game_id": gid, "league": key, "date": date_from_entry(entry),
        "away_team": entry["away_team"], "home_team": entry["home_team"],
        "away_final": entry["away_score"], "home_final": entry["home_score"],
        "away_periods": [ls["visit"] for ls in gc["linescores"]],
        "home_periods": [ls["home"] for ls in gc["linescores"]],
        "period_labels": [ls["period"] for ls in gc["linescores"]],
        "ot": None,  # no OT column is asserted; period labels carry the count
        "status": "FINAL",
        "schedule_source": board_url,
        "verified_source": game_p["url"],
        "box_source_url": box_p["url"],
        "retrieved_at": game_p["retrieved_at"],
        "scoreboard_retrieved_at": board_fetched_at,
        "box_retrieved_at": box_p["retrieved_at"],
        "scoreboard_sha256": board_sha,
        "game_gql_sha256": game_p["sha256"],
        "box_sha256": box_p["sha256"],
        "verification": ("three-source verified (scoreboard island + gamecenter "
                         "agree; linescores sum to final; boxscore state F and "
                         "team ids match)"),
        "_player_rows": player_rows,
    }


def _merge_jsonl(path: str, rows: list[dict[str, Any]],
                 key: Callable[[dict[str, Any]], Any]) -> None:
    existing: dict[Any, dict[str, Any]] = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                existing[key(r)] = r
    for r in rows:
        existing[key(r)] = r
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in existing.values():
            fh.write(json.dumps(r, sort_keys=True) + "\n")


def _date_range(start: str, end: str) -> list[str]:
    d0 = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    d1 = datetime.strptime(end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    if d1 < d0:
        d0, d1 = d1, d0
    out = []
    cur = d0
    while cur <= d1:
        out.append(cur.strftime("%Y-%m-%d"))
        cur += timedelta(days=1)
    return out


def _default_window() -> tuple[str, str]:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    yday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    return yday, today


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="NCAA official-page collector (ncaa.com)")
    ap.add_argument("--shapes", action="store_true",
                    help="capture observed structure samples instead of collecting")
    ap.add_argument("--start", default="", help="window start YYYY-MM-DD")
    ap.add_argument("--end", default="", help="window end YYYY-MM-DD")
    ap.add_argument("--leagues", default="",
                    help="comma list subset of: " + ",".join(LEAGUES))
    args = ap.parse_args(argv)

    if args.shapes:
        out = capture_shapes()
        ok = sum(1 for p in out["pages"] if p.get("ok"))
        print(f"shapes: {ok}/{len(out['pages'])} scoreboards captured -> {SHAPES_PATH}")
        return 0 if ok else 1

    start = args.start or _default_window()[0]
    end = args.end or _default_window()[1]
    leagues = [x.strip() for x in args.leagues.split(",") if x.strip()] or None
    doc = collect(start, end, leagues=leagues)
    c = doc.get("counts", {})
    print(f"collect {start}..{end}: rows_total={c.get('rows_total')} "
          f"new_verified={c.get('new_verified_this_run')} "
          f"player_log_rows={c.get('player_log_rows')} "
          f"scoreboard_failures={c.get('scoreboard_failures')} "
          f"agreement_failures={c.get('agreement_failures')}")
    return 0 if c.get("scoreboards_fetched", 0) > 0 and c.get("scoreboard_failures", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
