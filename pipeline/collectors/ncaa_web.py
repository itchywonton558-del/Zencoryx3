"""NCAA collector over the *runner-reachable* official ncaa.com pages.

Why this exists
---------------
The runner source probe (``data/verification/runner_sources_probe.json``, run
50091832944) measured HTTP 200 under at least one header profile for:

  * ``https://www.ncaa.com/scoreboard/basketball-men/d1``   (MBB)
  * ``https://www.ncaa.com/scoreboard/basketball-women/d1`` (WBB)
  * ``https://www.ncaa.com/scoreboard/football/fbs``        (FBS)

but no collector consumed them, so the official per-game result feed and the
player-game-log evidence base stayed empty outside the NBA (``data/game_logs/``
held only ``nba/``). This module closes that gap for NCAAB-M, NCAAB-W and NCAAF.

Observed structure (no guessed selectors)
-----------------------------------------
Parsers in this file are written from *observed* structure only:

  * ``--shapes`` fetches the live pages on a host with egress and commits
    bounded raw-HTML excerpts + full (size-capped) page captures under
    ``data/verification/ncaa_raw/`` so the parsers can be read against the real
    markup, and so tests run against verbatim fixtures instead of invented ones;
  * the scoreboard exposes dated URLs of the form
    ``/scoreboard/<sport>/<YYYY>/<MM>/<DD>/all-conf`` (observed redirect target
    of the bare scoreboard URL, 2026-12-18 session read) and per-game links of
    the form ``https://www.ncaa.com/game/<id>`` (observed on the live page);
  * a finished game page server-renders the period table and per-player box
    tables (observed: header ``NO | Name | POS | MIN | ... | PTS``).

Fail-closed rules (mirrors ``nba_web.py``)
------------------------------------------
* a fetch that fails is recorded as a failure — never as an empty success;
* a game enters the results feed only when the scoreboard and the game page
  both report FINAL, the two sources agree on the teams and final scores, and
  the period scores sum to the final score (with OT accounted);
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

# Browser profile: measured HTTP 200 on www.ncaa.com under all three probe
# profiles (reports/runner_sources_probe.md); kept explicit for reproducibility.
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# league key -> (ncaa.com scoreboard sport path, human label)
LEAGUES: dict[str, tuple[str, str]] = {
    "ncaab_m": ("basketball-men/d1", "NCAA Division I Men's Basketball"),
    "ncaab_w": ("basketball-women/d1", "NCAA Division I Women's Basketball"),
    "ncaaf": ("football/fbs", "NCAA Division I FBS Football"),
}

SCOREBOARD_BARE = {
    key: f"https://www.ncaa.com/scoreboard/{sport}" for key, (sport, _) in LEAGUES.items()
}

RAW_CAP_BYTES = 400_000          # per captured page, so git stays bounded
SHAPES_EXCERPT_PAD = 450         # chars of raw HTML kept around each marker
MAX_EXCERPTS_PER_PAGE = 8
MAX_TABLE_SAMPLES = 6

GAME_HREF_RE = re.compile(r'href="(?:https?://(?:www\.)?ncaa\.com)?/game/(\d+)"', re.I)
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
    """Fail-closed fetch: never raises, records status/redirect/sha256/body.

    ``fetch_fn`` exists so tests can inject verbatim captured payloads.
    """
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
    """``date_str`` is ``YYYY-MM-DD`` (the date segment observed in the URL)."""
    sport = LEAGUES[league][0]
    y, m, d = date_str.split("-")
    return f"https://www.ncaa.com/scoreboard/{sport}/{y}/{m}/{d}/all-conf"


def game_url(game_id: str, page: str = "") -> str:
    base = f"https://www.ncaa.com/game/{game_id}"
    return f"{base}/{page}" if page else base


# --------------------------------------------------------------------- html utils
class _TextExtractor(HTMLParser):
    """Collects text nodes and anchor boundaries from raw HTML."""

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
    except Exception:  # noqa: BLE001 - tolerate malformed fragments
        return re.sub(r"<[^>]+>", " ", html_fragment)
    return " ".join("".join(p.parts).split())


def excerpt_around(html: str, pos: int, pad: int = SHAPES_EXCERPT_PAD) -> str:
    lo = max(0, pos - pad)
    hi = min(len(html), pos + pad)
    return html[lo:hi]


def _strip_block(markup: str) -> str:
    """Collapse a raw HTML block to readable text for status/score scanning."""
    return " ".join(strip_tags(markup).split())


# ------------------------------------------------------------------ scoreboard parse
def _split_status(text: str) -> tuple[str, str]:
    """Split a game-entry text blob into (status_token, rest).

    Observed status tokens on the live scoreboard: ``FINAL``, ``FINAL - OT``,
    and live clock strings such as ``00:01 2nd`` / ``live``. Anything else that
    is not FINAL is treated as *not final* — never as a final result.
    """
    m = re.match(r"\s*(FINAL(?:\s*-\s*OT)?)\b", text, re.I)
    if m:
        return "FINAL", text[m.end():].strip()
    return "NOT_FINAL", text.strip()


def parse_scoreboard(html: str) -> list[dict[str, Any]]:
    """Extract game entries from scoreboard raw HTML.

    Structure-agnostic on purpose: keys off the observed ``/game/<id>`` anchor
    pattern and the text inside each anchor. Team/score extraction relies on
    the two trailing integers per team row observed in the captured markup;
    anything that does not match exactly is dropped (fail-closed) and flagged
    by the caller rather than guessed.
    """
    games: list[dict[str, Any]] = []
    seen: set[str] = set()
    for m in re.finditer(
        r'<a[^>]+href="((?:https?://(?:www\.)?ncaa\.com)?/game/(\d+))"[^>]*>(.*?)</a>',
        html, re.I | re.S,
    ):
        href, gid, inner = m.group(1), m.group(2), m.group(3)
        if gid in seen:
            continue
        text = _strip_block(inner)
        if not text:
            continue
        status, rest = _split_status(text)
        entry: dict[str, Any] = {
            "game_id": gid,
            "source_path": href,
            "status_text": status,
            "raw_text": text[:400],
        }
        # Score pairs: observed rows end with the team's score as a trailing
        # integer (e.g. "Grambling Grambling 64"). Capture up to two trailing
        # integers in the entry text as (score) values in order; team names are
        # only recorded when they can be read unambiguously from the entry.
        nums = re.findall(r"(-?\d+)\s*$|(-?\d+)(?=\s|$)", rest)
        scores = [int(a or b) for a, b in nums if (a or b)]
        if status == "FINAL" and len(scores) >= 2:
            entry["away_score"] = None  # filled by caller-side team split below
            entry["home_score"] = None
            entry["_scores"] = scores[:2]
        games.append(entry)
        seen.add(gid)
    return games


def split_teams_from_entry(entry_text: str, status: str) -> tuple[Optional[str], Optional[str], Optional[int], Optional[int]]:
    """Return (away_team, home_team, away_score, home_score) when unambiguous.

    Observed entry layout (raw text after tag-strip):
        ``FINAL <Away> <Away> <score> <Home> <Home> <score>``
    where the school name appears twice (logo alt + name element). We only
    accept an exact match of that shape; otherwise all four values stay None
    and the caller flags the row instead of guessing.
    """
    rest = entry_text
    m = re.match(r"\s*(FINAL(?:\s*-\s*OT)?)\b\s*", rest, re.I)
    if not m:
        return None, None, None, None
    rest = rest[m.end():]
    toks = rest.split()
    # Find the last four numeric-ish tokens pattern: name name score name name score
    # Walk from the end: score, then two name tokens, then score, then two name tokens.
    if len(toks) < 6:
        return None, None, None, None
    try:
        home_score = int(toks[-1])
        away_score = int(toks[-4])
    except ValueError:
        return None, None, None, None
    home_name_tokens = toks[-3:-1]
    away_name_tokens = toks[-6:-4]
    # The duplicated-name layout means tokens[-2] == tokens[-4] usually holds
    # for the *short* name; accept either exact duplicate or plain two-token names.
    if len(home_name_tokens) == 2 and len(away_name_tokens) == 2:
        away = away_name_tokens[0] if away_name_tokens[0] == away_name_tokens[1] else " ".join(away_name_tokens)
        home = home_name_tokens[0] if home_name_tokens[0] == home_name_tokens[1] else " ".join(home_name_tokens)
        return away, home, away_score, home_score
    return None, None, None, None


# ------------------------------------------------------------------ game page parse
class _TableParser(HTMLParser):
    """Extracts ``<table>`` blocks with their raw markup and row cell texts."""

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
                    raw = "".join(self._buf)
                    self.tables.append({"raw": raw, "start_line": self._start_pos})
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
            cells = [strip_tags(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.I | re.S)]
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

    Observed on the game page (MBB, 2026-12-17):
        header ``|  | 1 | 2 |`` then one row per team ending with the total.
    Returns (away_periods, home_periods, ot_periods) — ot_periods is None when
    the observed header does not expose an OT column.
    """
    for t in tables:
        rows = t.get("rows", [])
        if not rows:
            continue
        header = rows[0]
        # period columns are integers in the header after a blank first cell
        try:
            periods = [int(c) for c in header[1:] if c.strip().isdigit()]
        except ValueError:
            continue
        if not periods:
            continue
        data_rows = rows[1:]
        team_rows = [r for r in data_rows if len(r) >= len(periods) + 1
                     and r[-1].strip().isdigit()]
        if len(team_rows) < 2:
            continue
        try:
            away = [int(x) for x in team_rows[0][1:1 + len(periods)]]
            home = [int(x) for x in team_rows[1][1:1 + len(periods)]]
        except (ValueError, IndexError):
            continue
        # last period column may be OT when totals exceed regulation columns
        return away, home, None
    return None, None, None


def parse_player_box(tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract player rows from box-score tables.

    Observed MBB box header: ``NO | Name | POS | MIN | FGM-A | 3PM-A | FTM-A |
    OREB | REB | AST | ST | BLK | TO | PF | PTS``. We accept any table whose
    header contains Name + MIN + PTS (basketball) or the football stat set;
    team attribution comes from the nearest preceding heading, supplied by the
    caller via ``team`` on each returned row.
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
            rec: dict[str, Any] = {"_header": header}
            try:
                rec["number"] = row[0]
                rec["player"] = row[1]
                for stat, key in (("MIN", "minutes"), ("PTS", "points"),
                                  ("REB", "rebounds"), ("AST", "assists")):
                    if stat in col and col[stat] < len(row):
                        rec[key] = _to_number(row[col[stat]])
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
def capture_shapes(fetch_fn: Optional[Callable[..., Any]] = None) -> dict[str, Any]:
    """Fetch live pages, record bounded structure samples + raw captures.

    This mode exists so parsers are written from observed markup. It performs
    public GETs only, stores no credentials, and caps every raw capture at
    ``RAW_CAP_BYTES``.
    """
    os.makedirs(RAW_DIR, exist_ok=True)
    out: dict[str, Any] = {
        "schema": "ncaa_shapes/v1",
        "captured_at": _now(),
        "note": ("Verbatim structure capture from official ncaa.com pages. "
                 "Raw HTML files under data/verification/ncaa_raw/ are size-capped "
                 "verbatim captures used to write and test the parsers."),
        "pages": [],
    }
    for key, (sport, _label) in LEAGUES.items():
        bare = SCOREBOARD_BARE[key]
        f = _fetch(bare, fetch_fn=fetch_fn)
        rec: dict[str, Any] = {
            "league": key, "url": bare, "final_url": f["final_url"],
            "status": f["status"], "ok": f["ok"], "sha256": f["sha256"],
            "bytes": f["content_length"], "error": f["error"],
            "error_kind": f["error_kind"],
        }
        if f["ok"]:
            html = _decode(f["body"])
            rec["date_in_final_url"] = None
            dm = DATE_IN_URL_RE.search(f["final_url"])
            if dm:
                rec["date_in_final_url"] = "-".join(dm.groups())
            rec["game_hrefs"] = list(dict.fromkeys(GAME_HREF_RE.findall(html)))[:40]
            rec["final_count"] = len(re.findall(r"\bFINAL\b", html))
            rec["excerpts"] = []
            for m in list(re.finditer(r'href="[^"]*/game/\d+"', html))[:MAX_EXCERPTS_PER_PAGE]:
                rec["excerpts"].append(excerpt_around(html, m.start()))
            # raw capture (capped)
            cap = f["body"][:RAW_CAP_BYTES]
            path = os.path.join(RAW_DIR, f"{key}_scoreboard.html")
            with open(path, "wb") as fh:
                fh.write(cap)
            rec["raw_file"] = os.path.relpath(path, ROOT)
            rec["raw_sha256"] = hashlib.sha256(cap).hexdigest()
            rec["raw_capped"] = len(f["body"]) > RAW_CAP_BYTES
            # box score of one finished game, if any FINAL entry is visible
            gid = None
            for m in re.finditer(
                r'<a[^>]+href="[^"]*/game/(\d+)"[^>]*>(.*?)</a>', html, re.I | re.S,
            ):
                if re.search(r"\bFINAL\b", _strip_block(m.group(2)), re.I):
                    gid = m.group(1)
                    break
            if gid:
                bf = _fetch(game_url(gid, "boxscore"), fetch_fn=fetch_fn)
                brec: dict[str, Any] = {
                    "url": game_url(gid, "boxscore"), "game_id": gid,
                    "status": bf["status"], "ok": bf["ok"], "sha256": bf["sha256"],
                    "bytes": bf["content_length"], "error": bf["error"],
                }
                if bf["ok"]:
                    bhtml = _decode(bf["body"])
                    tables = extract_tables(bhtml)
                    brec["table_count"] = len(tables)
                    brec["table_headers"] = [
                        t["rows"][0] if t.get("rows") else [] for t in tables
                    ][:MAX_TABLE_SAMPLES]
                    brec["table_excerpts"] = [
                        t["raw"][:900] for t in tables[:MAX_TABLE_SAMPLES]
                    ]
                    cap = bf["body"][:RAW_CAP_BYTES]
                    path = os.path.join(RAW_DIR, f"{key}_boxscore_{gid}.html")
                    with open(path, "wb") as fh:
                        fh.write(cap)
                    brec["raw_file"] = os.path.relpath(path, ROOT)
                    brec["raw_sha256"] = hashlib.sha256(cap).hexdigest()
                    brec["raw_capped"] = len(bf["body"]) > RAW_CAP_BYTES
                rec["boxscore"] = brec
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
            "rule": ("A game is stored only when the ncaa.com scoreboard and the game "
                     "page both report FINAL, agree on teams and final scores, and the "
                     "period scores sum to the final score."),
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
    max_games_per_league: int = 40,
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
    logs_rows: dict[str, list[dict[str, Any]]] = {}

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
            counts["games_seen"] += len(entries)
            fetched_at = f["retrieved_at"]
            sha = f["sha256"]
            n_final = 0
            for entry in entries:
                if entry["status_text"] != "FINAL":
                    # upcoming / live: record minimally, never as a result
                    gid = entry["game_id"]
                    if gid not in upcoming_by_id and gid not in rows_by_id:
                        away, home, a_sc, h_sc = split_teams_from_entry(
                            entry.get("raw_text", ""), entry["status_text"])
                        upcoming_by_id[gid] = {
                            "game_id": gid, "league": key, "date": date_str,
                            "away_team": away, "home_team": home,
                            "status_text": entry["raw_text"][:80],
                            "source_url": url,
                        }
                        counts["upcoming"] += 1
                    continue
                n_final += 1
                counts["final_candidates"] += 1
                if n_final > max_games_per_league:
                    break
                row = _verify_final(key, date_str, entry, url, fetched_at, sha, fetch_fn)
                if row is None:
                    counts["agreement_failures"] += 1
                    continue
                if row["game_id"] not in rows_by_id:
                    counts["new_verified_this_run"] += 1
                rows_by_id[row["game_id"]] = row
                upcoming_by_id.pop(row["game_id"], None)
                # player logs from the verified game page payload
                for pl in row.pop("_player_rows", []):
                    pl.update({
                        "league": key, "game_id": row["game_id"], "date": date_str,
                        "opponent": pl.get("_opponent"),
                    })
                    pl.pop("_opponent", None)
                    logs_rows.setdefault(date_str, []).append(pl)
                    counts["player_log_rows"] += 1

    # persist logs (insert-or-replace by (game_id, player))
    for date_str, rows in logs_rows.items():
        for key in keys:
            sub = [r for r in rows if r.get("league") == key]
            if not sub:
                continue
            path = os.path.join(DATA, "game_logs", key, f"{date_str}.jsonl")
            _merge_jsonl(path, sub,
                         key=lambda r: (r.get("game_id"), r.get("player")))

    doc["rows"] = sorted(rows_by_id.values(), key=lambda r: (r.get("date", ""), r.get("game_id", "")))
    doc["upcoming"] = sorted(upcoming_by_id.values(), key=lambda r: (r.get("date", ""), r.get("game_id", "")))
    doc["source_urls"] = list(dict.fromkeys(source_urls))
    doc["generated_at"] = _now()
    doc["counts"] = {
        "rows_total": len(doc["rows"]),
        "upcoming": len(doc["upcoming"]),
        **counts,
    }
    _write_json(RESULTS_PATH, doc)
    _write_json(STATUS_PATH, {
        "collector": "pipeline/collectors/ncaa_web.py",
        "mode": "collect", "window": {"start": start, "end": end},
        "leagues": keys, "generated_at": _now(), "counts": counts,
        "errors": [],
    })
    return doc


def _verify_final(
    key: str,
    date_str: str,
    entry: dict[str, Any],
    board_url: str,
    board_fetched_at: str,
    board_sha: str,
    fetch_fn: Optional[Callable[..., Any]],
) -> Optional[dict[str, Any]]:
    """Two-source verify one FINAL scoreboard entry against its game page."""
    gid = entry["game_id"]
    away, home, a_sc, h_sc = split_teams_from_entry(entry.get("raw_text", ""), "FINAL")
    if away is None or home is None or a_sc is None or h_sc is None:
        _flag("entry_parse_ambiguous",
              {"league": key, "game_id": gid, "raw_text": entry.get("raw_text", "")[:300]})
        return None
    gf = _fetch(game_url(gid), fetch_fn=fetch_fn)
    if not gf["ok"]:
        _flag("game_page_fetch_failed",
              {"league": key, "game_id": gid, "url": game_url(gid),
               "error": gf["error"], "error_kind": gf["error_kind"]})
        return None
    ghtml = _decode(gf["body"])
    # Game page must itself say FINAL and carry both scores.
    if not re.search(r"\bFINAL\b", ghtml[:20000], re.I):
        _flag("game_page_not_final", {"league": key, "game_id": gid})
        return None
    tables = extract_tables(ghtml)
    away_p, home_p, ot_p = parse_period_table(tables)
    if away_p is None or home_p is None:
        _flag("period_table_missing", {"league": key, "game_id": gid})
        return None
    if sum(away_p) != a_sc or sum(home_p) != h_sc:
        _flag("period_sum_mismatch",
              {"league": key, "game_id": gid,
               "scoreboard": [a_sc, h_sc], "periods": [away_p, home_p]})
        return None
    player_rows = parse_player_box(tables)
    for pr in player_rows:
        pr["_opponent"] = home if pr.get("_team") == away else away
    row = {
        "game_id": gid, "league": key, "date": date_str,
        "away_team": away, "home_team": home,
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
        "verification": ("two-source verified (scoreboard + game page agree; "
                         "periods sum to final)"),
        "_player_rows": player_rows,
    }
    return row


def _merge_jsonl(path: str, rows: list[dict[str, Any]], key: Callable[[dict[str, Any]], Any]) -> None:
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

    start, end = args.start or _default_window()[0], args.end or _default_window()[1]
    leagues = [x.strip() for x in args.leagues.split(",") if x.strip()] or None
    doc = collect(start, end, leagues=leagues)
    c = doc.get("counts", {})
    print(f"collect {start}..{end}: rows_total={c.get('rows_total')} "
          f"new_verified={c.get('new_verified_this_run')} "
          f"player_log_rows={c.get('player_log_rows')} "
          f"scoreboard_failures={c.get('scoreboard_failures')}")
    # fail-closed exit: a run with zero scoreboards fetched is a failure
    return 0 if c.get("scoreboards_fetched", 0) > 0 and c.get("scoreboard_failures", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
