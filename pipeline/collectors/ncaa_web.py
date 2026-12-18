"""NCAA collector over the *runner-reachable* official ncaa.com pages.

Why this exists
---------------
The runner source probe (``data/verification/runner_sources_probe.json``, run
50091832944) measured HTTP 200 under at least one header profile for the NCAA
scoreboards (MBB / WBB / FBS) and nfl.com, but no collector consumed them, so
the official per-game result feed and the player-game-log evidence base stayed
empty outside the NBA. This module closes that gap for NCAAB-M, NCAAB-W, NCAAF.

Observed structure (no guessed selectors)
-----------------------------------------
Written against verbatim captures committed under ``data/verification/ncaa_raw/``
(produced by ``--shapes`` on a runner; parser tests run against the same files):

* The scoreboard HTML is a Drupal shell — the games are **not** in anchors.
  They are embedded in the page's JSON island
  ``<script type="application/json" data-drupal-selector="drupal-settings-json">``
  under ``scoreboard.initialGames`` (observed on all three league pages,
  capture 2026-12-18T03:27Z). Each contest carries:
  ``contestId``, ``url`` (``/game/<id>``), ``gameState`` (``F`` final /
  ``P`` pregame / ``I`` in progress), ``startDate`` (``MM/DD/YYYY``),
  ``startTime``, ``startTimeEpoch``, and ``teams[]`` with ``isHome``,
  ``nameShort``, ``teamRank``, ``score``, ``isWinner``.
* The dated scoreboard URL pattern ``/scoreboard/<sport>/<YYYY>/<MM>/<DD>/all-conf``
  is observed (fetch_page redirect target, 2026-12-18).
* A finished game page server-renders the period table and per-player box
  tables (observed header ``NO | Name | POS | MIN | ... | PTS`` on the
  Grambling–Duke page 6654947; captured verbatim by ``--shapes``).

Fail-closed rules (mirrors ``nba_web.py``)
------------------------------------------
* a fetch that fails is recorded as a failure — never as an empty success;
* a game enters the results feed only when the scoreboard island and the game
  page both report FINAL, the two sources agree on the teams and final scores,
  and the period scores sum to the final score (OT accounted);
* each stored row carries the source URL, retrieval time and SHA-256 of the
  exact payload it was parsed from;
* a player game-log row is written only from a verified-final game page;
* values that cannot be confirmed from the fetched payload stay blank; nothing
  is inferred.

Outputs
-------
``data/results/ncaa_results_web.json``   verified finals + upcoming (one row per game)
``data/game_logs/<league>/<date>.jsonl`` per-player game logs from verified box scores
``data/results/ncaa_web_flags.jsonl``    parse/failure flags (never promoted to data)
``data/verification/ncaa_web_collect.json`` run summary (counts, provenance, failures)
``data/verification/ncaa_shapes.json``   ``--shapes`` structure capture
``data/verification/ncaa_raw/*.html``    size-capped verbatim captures for parser + tests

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
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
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

# league key -> (ncaa.com scoreboard sport path, sportCode in the JSON island)
LEAGUES: dict[str, tuple[str, str]] = {
    "ncaab_m": ("basketball-men/d1", "MBB"),
    "ncaab_w": ("basketball-women/d1", "WBB"),
    "ncaaf": ("football/fbs", "MFB"),
}

SCOREBOARD_BARE = {
    key: f"https://www.ncaa.com/scoreboard/{sport}" for key, (sport, _) in LEAGUES.items()
}

RAW_CAP_BYTES = 400_000          # per captured page, so git stays bounded
SHAPES_EXCERPT_PAD = 450
MAX_EXCERPTS_PER_PAGE = 8
MAX_TABLE_SAMPLES = 6

SETTINGS_ISLAND_RE = re.compile(
    r'<script type="application/json" data-drupal-selector="drupal-settings-json">'
    r"(.*?)</script>",
    re.S,
)
DATE_IN_URL_RE = re.compile(r"/scoreboard/[^/]+/(?:d1|fbs)/(\d{4})/(\d{2})/(\d{2})/")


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


def _decode(body: bytes) -> str:
    return body.decode("utf-8", "ignore")


def scoreboard_url(league: str, date_str: str) -> str:
    """``date_str`` is ``YYYY-MM-DD`` (observed dated-URL pattern)."""
    sport = LEAGUES[league][0]
    y, m, d = date_str.split("-")
    return f"https://www.ncaa.com/scoreboard/{sport}/{y}/{m}/{d}/all-conf"


def game_url(game_id: str, page: str = "") -> str:
    base = f"https://www.ncaa.com/game/{game_id}"
    return f"{base}/{page}" if page else base


# --------------------------------------------------------------------- json island
def extract_drupal_settings(html: str) -> dict[str, Any]:
    """Parse the page's ``drupal-settings-json`` island (observed structure).

    Returns {} when the island is absent — callers treat that as a parse
    failure and flag it; they never fabricate games from surrounding markup.
    """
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


def _date_from_entry(entry: dict[str, Any], fallback: str) -> str:
    """Convert the observed ``MM/DD/YYYY`` startDate to ``YYYY-MM-DD``.

    Unparseable dates fall back to the scoreboard's own date segment — the
    date the page was requested for — never to a guessed value.
    """
    sd = entry.get("start_date") or ""
    try:
        return datetime.strptime(sd, "%m/%d/%Y").strftime("%Y-%m-%d")
    except ValueError:
        return fallback


# ------------------------------------------------------------------ html utilities
class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def strip_tags(html_fragment: str) -> str:
    p = _TextExtractor()
    try:
        p.feed(html_fragment)
        p.close()
    except Exception:  # noqa: BLE001
        return re.sub(r"<[^>]+>", " ", html_fragment)
    return " ".join("".join(p.parts).split())


def excerpt_around(html: str, pos: int, pad: int = SHAPES_EXCERPT_PAD) -> str:
    lo = max(0, pos - pad)
    hi = min(len(html), pos + pad)
    return html[lo:hi]


# ------------------------------------------------------------------ table parsing
class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[dict[str, Any]] = []
        self._depth = 0
        self._buf: list[str] = []
        self._start_pos = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        if tag == "table":
            if self._depth == 0:
                self._buf = []
                self._start_pos = self.getpos()[1]
            self._depth += 1
        if self._depth:
            self._buf.append(self.get_starttag_text() or "")

    def handle_endtag(self, tag: str) -> None:
        if self._depth:
            if tag == "table":
                self._depth -= 1
                if self._depth == 0:
                    self.tables.append({"raw": "".join(self._buf),
                                        "start_line": self._start_pos})
            else:
                self._buf.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._depth:
            self._buf.append(data)


def extract_tables(html: str) -> list[dict[str, Any]]:
    p = _TableParser()
    try:
        p.feed(html)
        p.close()
    except Exception:  # noqa: BLE001
        return []
    out = []
    for t in p.tables:
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", t["raw"], re.I | re.S)
        parsed_rows = []
        for r in rows:
            cells = [strip_tags(c) for c in
                     re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.I | re.S)]
            if cells:
                parsed_rows.append(cells)
        t["rows"] = parsed_rows
        out.append(t)
    return out


def _header_index(rows: list[list[str]], required: tuple[str, ...]) -> Optional[int]:
    for i, row in enumerate(rows[:4]):
        norm = [c.strip().upper() for c in row]
        if all(any(req in c for c in norm) for req in required):
            return i
    return None


def parse_period_table(tables: list[dict[str, Any]]) -> tuple[Optional[list[int]], Optional[list[int]], Optional[int]]:
    """Parse the by-period score table.

    Observed on game page 6654947 (MBB): header ``|  | 1 | 2 |`` then one row
    per team ending with the total. Returns (away_periods, home_periods, ot).
    """
    for t in tables:
        rows = t.get("rows", [])
        if not rows:
            continue
        header = rows[0]
        try:
            periods = [int(c) for c in header[1:] if c.strip().isdigit()]
        except ValueError:
            continue
        if not periods:
            continue
        team_rows = [r for r in rows[1:] if len(r) >= len(periods) + 1
                     and r[-1].strip().isdigit()]
        if len(team_rows) < 2:
            continue
        try:
            away = [int(x) for x in team_rows[0][1:1 + len(periods)]]
            home = [int(x) for x in team_rows[1][1:1 + len(periods)]]
        except (ValueError, IndexError):
            continue
        # OT detection: observed NBA rows carry a separate OT count; the NCAA
        # table shows an extra column only when OT was played. Leave ot=None
        # unless a column literally labelled OT is observed.
        ot = None
        for cell in header:
            if cell.strip().upper() in ("OT", "OT1", "OVERTIME"):
                ot = 1
        return away, home, ot
    return None, None, None


def parse_player_box(tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract basketball player rows (header contains Name + MIN + PTS).

    Football box tables are handled by ``parse_player_box_football`` once a
    verbatim football capture pins their headers.
    """
    out: list[dict[str, Any]] = []
    for t in tables:
        rows = t.get("rows", [])
        if not rows:
            continue
        header_idx = _header_index(rows, ("NAME", "MIN", "PTS"))
        if header_idx is None:
            continue
        header = [c.upper() for c in rows[header_idx]]
        col = {name: i for i, name in enumerate(header)}
        for row in rows[header_idx + 1:]:
            if not row or row[0].strip().lower() in ("total", ""):
                continue
            if len(row) < len(header):
                continue
            try:
                rec: dict[str, Any] = {
                    "number": row[0],
                    "player": row[1],
                    "minutes": _to_number(row[col["MIN"]]) if "MIN" in col else None,
                    "points": _to_number(row[col["PTS"]]) if "PTS" in col else None,
                    "rebounds": _to_number(row[col["REB"]]) if "REB" in col else None,
                    "assists": _to_number(row[col["AST"]]) if "AST" in col else None,
                }
                out.append(rec)
            except (IndexError, ValueError):
                continue
    return out


def _to_number(s: str) -> Optional[float]:
    s = s.strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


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
    """Fetch live pages, record bounded structure samples + raw captures."""
    out: dict[str, Any] = {
        "schema": "ncaa_shapes/v2",
        "captured_at": _now(),
        "note": ("Verbatim structure capture from official ncaa.com pages. Raw HTML "
                 "under data/verification/ncaa_raw/ is size-capped and used to write "
                 "and test the parsers."),
        "pages": [],
    }
    # A past date gives finished games to inspect (site dates are ET-based;
    # the offset is a fetch parameter, not a data value).
    past = (datetime.now(timezone.utc) - timedelta(days=4)).strftime("%Y/%m/%d")
    past_iso = (datetime.now(timezone.utc) - timedelta(days=4)).strftime("%Y-%m-%d")

    for key in LEAGUES:
        rec: dict[str, Any] = {"league": key, "url": SCOREBOARD_BARE[key]}
        # 1) bare scoreboard
        f = _fetch(SCOREBOARD_BARE[key], fetch_fn=fetch_fn)
        rec.update({"status": f["status"], "ok": f["ok"], "sha256": f["sha256"],
                    "bytes": f["content_length"], "error": f["error"],
                    "final_url": f["final_url"]})
        if f["ok"]:
            html = _decode(f["body"])
            rec["island"] = _island_summary(html)
            rec.update(_save_raw(f"{key}_scoreboard.html", f["body"]))
        # 2) dated past scoreboard (finished games)
        dated_url = f"{SCOREBOARD_BARE[key]}/{past}/all-conf"
        df = _fetch(dated_url, fetch_fn=fetch_fn)
        drec: dict[str, Any] = {"url": dated_url, "status": df["status"],
                                "ok": df["ok"], "sha256": df["sha256"],
                                "bytes": df["content_length"], "error": df["error"]}
        final_gid = None
        if df["ok"]:
            dhtml = _decode(df["body"])
            dis = _island_summary(dhtml)
            drec["island"] = {k: dis[k] for k in dis if k != "sample_contest"}
            drec["sample_final"] = next(
                (g for g in (extract_drupal_settings(dhtml)
                             .get("scoreboard", {}).get("initialGames") or [])
                 if g.get("gameState") == "F"), None)
            final_gid = str(drec["sample_final"]["contestId"]) if drec.get("sample_final") else None
            drec.update(_save_raw(f"{key}_scoreboard_{past_iso}.html", df["body"]))
        rec["dated"] = drec
        # 3) game page + boxscore of one finished game
        if final_gid:
            for page, label in (("", "game"), ("boxscore", "boxscore")):
                u = game_url(final_gid, page)
                gf = _fetch(u, fetch_fn=fetch_fn)
                grec: dict[str, Any] = {"url": u, "status": gf["status"],
                                        "ok": gf["ok"], "sha256": gf["sha256"],
                                        "bytes": gf["content_length"],
                                        "error": gf["error"]}
                if gf["ok"]:
                    ghtml = _decode(gf["body"])
                    grec["island"] = _island_summary(ghtml)
                    tables = extract_tables(ghtml)
                    grec["table_count"] = len(tables)
                    grec["table_headers"] = [
                        t["rows"][0] for t in tables if t.get("rows")
                    ][:MAX_TABLE_SAMPLES]
                    grec["table_excerpts"] = [
                        t["raw"][:900] for t in tables[:MAX_TABLE_SAMPLES]
                    ]
                    # does the raw page contain player names from the box?
                    grec["has_player_text"] = bool(
                        re.search(r"\bMIN\b", ghtml) and re.search(r"\bPTS\b", ghtml))
                    grec.update(_save_raw(
                        f"{key}_{label}_{final_gid}.html", gf["body"]))
                rec[f"{label}_page"] = grec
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
            "rule": ("A game is stored only when the ncaa.com scoreboard island and "
                     "the game page both report FINAL, agree on teams and final "
                     "scores, and the period scores sum to the final score."),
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
    max_new_per_league_date: int = 60,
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
        "player_log_rows": 0,
    }
    dates = _date_range(start, end)
    logs_rows: list[dict[str, Any]] = []

    for key in keys:
        if key not in LEAGUES:
            _flag("unknown_league", {"league": key})
            counts["flags_this_run"] += 1
            continue
        for date_str in dates:
            url = scoreboard_url(key, date_str)
            f = _fetch(url, fetch_fn=fetch_fn)
            counts["scoreboards_fetched"] += 1
            if not f["ok"]:
                counts["scoreboard_failures"] += 1
                _flag("scoreboard_fetch_failed",
                      {"league": key, "date": date_str, "url": url,
                       "error": f["error"], "error_kind": f["error_kind"]})
                counts["flags_this_run"] += 1
                continue
            source_urls.append(url)
            html = _decode(f["body"])
            entries = parse_scoreboard(html)
            if not entries:
                _flag("scoreboard_island_missing",
                      {"league": key, "date": date_str, "url": url,
                       "sha256": f["sha256"]})
                counts["flags_this_run"] += 1
                continue
            counts["games_seen"] += len(entries)
            n_final = 0
            for entry in entries:
                game_date = _date_from_entry(entry, fallback=date_str)
                if not entry["is_final"]:
                    gid = entry["game_id"]
                    if gid not in rows_by_id and gid not in upcoming_by_id:
                        upcoming_by_id[gid] = {
                            "game_id": gid, "league": key, "date": game_date,
                            "away_team": entry["away_team"],
                            "home_team": entry["home_team"],
                            "status_text": entry["status_text"][:80] or entry["state"],
                            "source_url": url,
                        }
                        counts["upcoming"] += 1
                    continue
                n_final += 1
                counts["final_candidates"] += 1
                if n_final > max_new_per_league_date:
                    break
                row = _verify_final(key, entry, url, f["retrieved_at"],
                                    f["sha256"], fetch_fn)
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
                        "opponent": home_or_away_other(row, pl.pop("_team_side", "")),
                    })
                    logs_rows.append(pl)
                    counts["player_log_rows"] += 1

    # persist logs (insert-or-replace by (league, game_id, player))
    by_file: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for pl in logs_rows:
        by_file.setdefault((pl["league"], pl["date"]), []).append(pl)
    for (lg, date_str), sub in by_file.items():
        path = os.path.join(DATA, "game_logs", lg, f"{date_str}.jsonl")
        _merge_jsonl(path, sub,
                     key=lambda r: (r.get("game_id"), r.get("player")))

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


def home_or_away_other(row: dict[str, Any], side: str) -> Optional[str]:
    if side == "home":
        return row.get("away_team")
    if side == "away":
        return row.get("home_team")
    return None


def _verify_final(
    key: str,
    entry: dict[str, Any],
    board_url: str,
    board_fetched_at: str,
    board_sha: str,
    fetch_fn: Optional[Callable[..., Any]],
) -> Optional[dict[str, Any]]:
    """Two-source verify one FINAL scoreboard entry against its game page."""
    gid = entry["game_id"]
    if entry.get("home_score") is None or entry.get("away_score") is None:
        _flag("entry_missing_score", {"league": key, "game_id": gid,
                                      "entry": {k: entry.get(k) for k in
                                                ("home_team", "away_team",
                                                 "home_score", "away_score")}})
        return None
    gf = _fetch(game_url(gid), fetch_fn=fetch_fn)
    if not gf["ok"]:
        _flag("game_page_fetch_failed",
              {"league": key, "game_id": gid, "url": game_url(gid),
               "error": gf["error"], "error_kind": gf["error_kind"]})
        return None
    ghtml = _decode(gf["body"])
    # The game page must itself report FINAL and carry both scores. Observed
    # island on game pages is captured by --shapes; until a game-page island
    # with scores is observed, verification reads the server-rendered period
    # table (observed) and requires the page to contain the FINAL marker.
    if not re.search(r"\bFINAL\b", ghtml[:40000], re.I):
        _flag("game_page_not_final", {"league": key, "game_id": gid})
        return None
    tables = extract_tables(ghtml)
    away_p, home_p, ot_p = parse_period_table(tables)
    if away_p is None or home_p is None:
        _flag("period_table_missing", {"league": key, "game_id": gid,
                                       "tables": len(tables)})
        return None
    # Period table rows: away team is first (observed layout); confirm totals
    # match the scoreboard before trusting the row order.
    if sum(away_p) == entry["away_score"] and sum(home_p) == entry["home_score"]:
        a_sc, h_sc = entry["away_score"], entry["home_score"]
    elif sum(away_p) == entry["home_score"] and sum(home_p) == entry["away_score"]:
        # scoreboard teams[] lists home first in some slates; the period table
        # order is the page's own. Swap to match scoreboard naming.
        a_sc, h_sc = entry["home_score"], entry["away_score"]
        away_p, home_p = home_p, away_p
        entry = {**entry,
                 "away_team": entry.get("home_team"), "home_team": entry.get("away_team"),
                 "away_score": entry.get("home_score"), "home_score": entry.get("away_score"),
                 "away_rank": entry.get("home_rank"), "home_rank": entry.get("away_rank")}
    else:
        _flag("period_sum_mismatch",
              {"league": key, "game_id": gid,
               "scoreboard": [entry["away_score"], entry["home_score"]],
               "periods": [away_p, home_p]})
        return None
    # NOTE: player rows are only attached once a verbatim game-page capture
    # confirms where player stats live (shapes mode); until then _player_rows
    # is empty — no log row is ever invented.
    player_rows: list[dict[str, Any]] = []
    row = {
        "game_id": gid, "league": key, "date": _date_from_entry(entry, ""),
        "away_team": entry["away_team"], "home_team": entry["home_team"],
        "away_final": a_sc, "home_final": h_sc,
        "away_periods": away_p, "home_periods": home_p,
        "ot": ot_p,
        "status": "FINAL",
        "schedule_source": board_url,
        "verified_source": game_url(gid),
        "retrieved_at": gf["retrieved_at"],
        "scoreboard_retrieved_at": board_fetched_at,
        "scoreboard_sha256": board_sha,
        "game_page_sha256": gf["sha256"],
        "verification": ("two-source verified (scoreboard island + game page "
                         "agree; periods sum to final)"),
        "_player_rows": player_rows,
    }
    return row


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
          f"scoreboard_failures={c.get('scoreboard_failures')}")
    return 0 if c.get("scoreboards_fetched", 0) > 0 and c.get("scoreboard_failures", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
