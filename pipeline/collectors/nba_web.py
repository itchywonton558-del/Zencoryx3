"""NBA collector over the *runner-reachable* official pages.

Why this exists
---------------
The existing `nba_cdn.py` collector reads `cdn.nba.com` JSON, which answers
**HTTP 403 to GitHub runners under every User-Agent profile** (measured in
`data/verification/runner_sources_probe.json`, run 50091807153). So the
verified-results feed never gained a row.

`data/verification/web_source_structure.json` (run 50092312732) and
`data/verification/nba_web_shapes.json` (run 50092549093) measured that
`https://www.nba.com/games` and `https://www.nba.com/game/<slug>/box-score`
answer **HTTP 200 with a browser User-Agent** and embed a `__NEXT_DATA__` JSON
island carrying game state, final scores, period (quarter) scores and per-player
box-score statistics; and that the official injury-report hub
(`https://www.nba.com/players/injury-report`) lists the timestamped official PDFs
on `ak-static.cms.nba.com`, which answers HTTP 200 to every client profile.

This collector parses exactly those payloads. Every rule is fail-closed:

* a game enters the results feed only when **both** the games card and the
  box-score page say Final (`gameState == 3` / `gameStatusText == "Final"`),
  the team tricodes and final scores agree between the two payloads, and the
  period scores sum to the final score;
* each row carries the URL, retrieval time and SHA-256 of both payloads;
* an injury PDF is stored only when its SHA-256 is recorded and its revision
  (date + HH_MM AM/PM) is parsed from the official filename; consecutive
  revisions are diffed to surface status changes;
* a player game log row is written only from a verified-final box score, and
  stores minutes, points, rebounds, assists and opponent;
* nothing is inferred. A parse failure is appended to a flags file, never to a
  data file.

Outputs
-------
``data/results/nba_results_web.json``   verified finals + upcoming slate (one row per game)
``data/game_logs/nba/<date>.jsonl``     per-player game logs for players in final games
``data/injuries/nba/reports.jsonl``     manifest: one row per stored PDF (url, rev, sha256, retrieved_at)
``data/injuries/nba/latest.json``       parsed rows of the newest revision + diff vs previous
``data/injuries/nba/pdfs/<rev>.txt``    extracted text of each stored PDF (no binary PDFs in git)
``data/verification/nba_web_collect.json`` run summary (counts, provenance, failures)

Run on a host with egress (GitHub runner):  python -m pipeline.collectors.nba_web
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
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA = os.path.join(ROOT, "data")
RESULTS_PATH = os.path.join(DATA, "results", "nba_results_web.json")
FLAGS_PATH = os.path.join(DATA, "results", "nba_web_flags.jsonl")
LOGS_DIR = os.path.join(DATA, "game_logs", "nba")
INJ_DIR = os.path.join(DATA, "injuries", "nba")
INJ_MANIFEST = os.path.join(INJ_DIR, "reports.jsonl")
INJ_LATEST = os.path.join(INJ_DIR, "latest.json")
INJ_PDF_TEXT_DIR = os.path.join(INJ_DIR, "pdfs")
STATUS_PATH = os.path.join(DATA, "verification", "nba_web_collect.json")

GAMES_URL = "https://www.nba.com/games"
INJURY_HUB_URL = "https://www.nba.com/players/injury-report"

# Browser profile: measured 200 on www.nba.com; the research UA gets 403.
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

FINAL_STATE = 3
MAX_INJURY_REPORTS_PER_RUN = 4
STATUS_WORDS = ("Out", "Doubtful", "Questionable", "Probable", "Available",
                "Game Time Decision", "NOT YET SUBMITTED")


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# --------------------------------------------------------------------------- fetch

def _merge_jsonl(path: str, rows: list[dict[str, Any]], key: Callable[[dict[str, Any]], Any]) -> None:
    """Insert-or-replace rows in a JSONL file by ``key`` (keeps rows from other games/dates)."""
    existing: dict[Any, dict[str, Any]] = {}
    if os.path.exists(path):
        for r in _load_jsonl(path):
            existing[key(r)] = r
    for r in rows:
        existing[key(r)] = r
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in existing.values():
            fh.write(json.dumps(r, sort_keys=True) + "\n")


def fetch(url: str, *, timeout: float = 25.0, max_bytes: int = 5_000_000) -> dict[str, Any]:
    """GET with provenance. Never raises. Returns {ok,status,body,sha256,retrieved_at,error}."""
    req = urllib.request.Request(url, headers=BROWSER_HEADERS)
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
            body = r.read(max_bytes)
            return {"url": url, "ok": r.status == 200 and len(body) > 0, "status": r.status,
                    "body": body, "sha256": hashlib.sha256(body).hexdigest(),
                    "bytes": len(body), "retrieved_at": now_iso(),
                    "elapsed_ms": int((time.time() - started) * 1000), "error": ""}
    except urllib.error.HTTPError as exc:
        return {"url": url, "ok": False, "status": exc.code, "body": b"", "sha256": None,
                "bytes": 0, "retrieved_at": now_iso(),
                "elapsed_ms": int((time.time() - started) * 1000), "error": f"HTTP {exc.code}"}
    except Exception as exc:  # noqa: BLE001 - a collector records failures
        return {"url": url, "ok": False, "status": None, "body": b"", "sha256": None,
                "bytes": 0, "retrieved_at": now_iso(),
                "elapsed_ms": int((time.time() - started) * 1000),
                "error": f"{type(exc).__name__}: {str(exc)[:160]}"}


# --------------------------------------------------------------------------- parsing

_NEXT_RE = re.compile(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def parse_next_data(html: str) -> Optional[dict[str, Any]]:
    m = _NEXT_RE.search(html)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:  # noqa: BLE001
        return None


def _int_or_none(v: Any) -> Optional[int]:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _period_scores(team: dict[str, Any]) -> list[int]:
    out = []
    for p in team.get("periods") or []:
        s = _int_or_none(p.get("score"))
        if s is not None:
            out.append(s)
    return out


def extract_game_cards(html: str) -> list[dict[str, Any]]:
    """Normalize every game card on www.nba.com/games. Shape verified in nba_web_shapes.json."""
    nd = parse_next_data(html)
    if not nd:
        return []
    pp = (nd.get("props") or {}).get("pageProps") or {}
    feed = pp.get("gameCardFeed") or {}
    modules = feed.get("modules") or []
    cards: list[dict[str, Any]] = []
    for mod in modules:
        if not isinstance(mod, dict):
            continue
        for card in mod.get("cards") or []:
            if not isinstance(card, dict) or card.get("cardType") not in (None, "game"):
                continue
            d = card.get("cardData") or {}
            if not isinstance(d, dict):
                continue
            game_id = d.get("gameId")
            away = d.get("awayTeam") or {}
            home = d.get("homeTeam") or {}
            if not game_id or not away.get("teamTricode") or not home.get("teamTricode"):
                continue
            share = d.get("shareUrl") or ""
            slug = share.rstrip("/").split("/game/")[-1] if "/game/" in share else ""
            cards.append({
                "game_id": str(game_id),
                "slug": slug,
                "share_url": share or None,
                "game_state": _int_or_none(d.get("gameState")),
                "game_status": _int_or_none(d.get("gameStatus")),
                "status_text": (d.get("gameStatusText") or "").strip(),
                "game_time_utc": d.get("gameTimeUtc"),
                "game_time_eastern": d.get("gameTimeEastern"),
                "season_year": d.get("seasonYear"),
                "away_team": away.get("teamTricode"),
                "home_team": home.get("teamTricode"),
                "away_score": _int_or_none(away.get("score")),
                "home_score": _int_or_none(home.get("score")),
                "away_periods": _period_scores(away),
                "home_periods": _period_scores(home),
            })
    # de-duplicate by game_id (same card can appear in more than one module)
    seen: dict[str, dict[str, Any]] = {}
    for c in cards:
        seen.setdefault(c["game_id"], c)
    return list(seen.values())


def verify_card_final(card: dict[str, Any]) -> tuple[bool, str]:
    """A card is a verified final only if it says Final and its periods sum to its score."""
    if card.get("game_state") != FINAL_STATE or str(card.get("status_text", "")).lower() != "final":
        return False, f"not final (gameState={card.get('game_state')}, text={card.get('status_text')!r})"
    if card.get("away_score") is None or card.get("home_score") is None:
        return False, "final score missing"
    if len(card.get("away_periods") or []) < 4 or len(card.get("home_periods") or []) < 4:
        return False, "period scores missing"
    if sum(card["away_periods"]) != card["away_score"] or sum(card["home_periods"]) != card["home_score"]:
        return False, "period scores do not sum to final"
    return True, "ok"


def normalize_minutes(raw: Any) -> Optional[float]:
    """'29:28' -> 29.4667 ; 'PT34M07.00S' -> 34.1167 ; '' / None -> None."""
    if raw in (None, ""):
        return None
    s = str(raw).strip()
    m = re.fullmatch(r"PT(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", s)
    if m:
        return round(int(m.group(1) or 0) + float(m.group(2) or 0) / 60.0, 4)
    m = re.fullmatch(r"(\d+):(\d{2})(?::(\d{2}))?", s)
    if m:
        if m.group(3) is not None:  # H:MM:SS
            return round(int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 60.0, 4)
        return round(int(m.group(1)) + int(m.group(2)) / 60.0, 4)
    return None


def parse_boxscore(html: str) -> Optional[dict[str, Any]]:
    """Parse a /game/<slug>/box-score page. Shape verified in nba_web_shapes.json."""
    nd = parse_next_data(html)
    if not nd:
        return None
    pp = (nd.get("props") or {}).get("pageProps") or {}
    game = pp.get("game")
    if not isinstance(game, dict):
        return None
    out: dict[str, Any] = {
        "game_id": str(game.get("gameId") or ""),
        "game_state": _int_or_none(game.get("gameState")),
        "status_text": (game.get("gameStatusText") or "").strip(),
        "game_time_utc": game.get("gameTimeUTC"),
        "game_code": game.get("gameCode"),
        "period": _int_or_none(game.get("period")),
        "teams": {},
        "players": [],
    }
    for side in ("awayTeam", "homeTeam"):
        t = game.get(side) or {}
        if not isinstance(t, dict):
            continue
        out["teams"][side] = {
            "tricode": t.get("teamTricode"),
            "team_id": t.get("teamId"),
            "name": " ".join(x for x in (t.get("teamCity"), t.get("teamName")) if x) or t.get("teamName"),
            "score": _int_or_none(t.get("score")),
            "periods": _period_scores(t),
        }
    away_tri = (out["teams"].get("awayTeam") or {}).get("tricode")
    home_tri = (out["teams"].get("homeTeam") or {}).get("tricode")
    for side, opponent in (("awayTeam", home_tri), ("homeTeam", away_tri)):
        t = (game.get(side) or {})
        for pl in (t.get("players") or []):
            if not isinstance(pl, dict):
                continue
            st = pl.get("statistics") or {}
            if not isinstance(st, dict):
                continue
            name = pl.get("name") or " ".join(x for x in (pl.get("firstName"), pl.get("familyName")) if x)
            if not name:
                continue
            out["players"].append({
                "name": name,
                "person_id": pl.get("personId"),
                "team": t.get("teamTricode"),
                "opponent": opponent,
                "position": pl.get("position"),
                "started": None,
                "comment": pl.get("comment") or "",
                "minutes": normalize_minutes(st.get("minutes")),
                "points": _int_or_none(st.get("points")),
                "rebounds": _int_or_none(st.get("reboundsTotal")),
                "assists": _int_or_none(st.get("assists")),
                "steals": _int_or_none(st.get("steals")),
                "blocks": _int_or_none(st.get("blocks")),
                "turnovers": _int_or_none(st.get("turnovers")),
                "fg_made": _int_or_none(st.get("fieldGoalsMade")),
                "fg_attempted": _int_or_none(st.get("fieldGoalsAttempted")),
                "fg3_made": _int_or_none(st.get("threePointersMade")),
                "fg3_attempted": _int_or_none(st.get("threePointersAttempted")),
                "ft_made": _int_or_none(st.get("freeThrowsMade")),
                "ft_attempted": _int_or_none(st.get("freeThrowsAttempted")),
            })
    return out


def verify_two_source(card: dict[str, Any], box: dict[str, Any]) -> tuple[bool, str]:
    """Games-page card and box-score page must agree on identity, state, score and period sums."""
    if not box or str(box.get("game_id")) != str(card.get("game_id")):
        return False, "game id mismatch"
    if box.get("game_state") != FINAL_STATE or str(box.get("status_text", "")).lower() != "final":
        return False, f"boxscore not final ({box.get('status_text')!r})"
    away = box["teams"].get("awayTeam") or {}
    home = box["teams"].get("homeTeam") or {}
    if away.get("tricode") != card.get("away_team") or home.get("tricode") != card.get("home_team"):
        return False, "team mismatch between games page and box score"
    if away.get("score") != card.get("away_score") or home.get("score") != card.get("home_score"):
        return False, (f"score mismatch games={card.get('away_score')}-{card.get('home_score')} "
                       f"box={away.get('score')}-{home.get('score')}")
    if not away.get("periods") or not home.get("periods"):
        return False, "boxscore periods missing"
    if sum(away["periods"]) != away.get("score") or sum(home["periods"]) != home.get("score"):
        return False, "boxscore period scores do not sum to final"
    if list(away["periods"]) != list(card.get("away_periods") or []) or \
       list(home["periods"]) != list(card.get("home_periods") or []):
        return False, "period scores differ between games page and box score"
    return True, "ok"


# --------------------------------------------------------------------------- injuries

_PDF_RE = re.compile(r"https://ak-static\.cms\.nba\.com/referee/injury/(Injury-Report_(\d{4})-(\d{2})-(\d{2})_(\d{2})_(\d{2})(AM|PM))\.pdf")


def injury_revision_key(record: dict[str, Any]) -> datetime:
    """Return the official ET revision as a sortable datetime; never guess a missing time."""
    label = record.get("revision_label")
    if not isinstance(label, str) or not label.strip():
        raise ValueError("injury report has no official revision_label")
    try:
        return datetime.strptime(label.strip(), "%Y-%m-%d %I:%M %p ET")
    except ValueError as exc:
        raise ValueError(f"invalid official injury revision_label: {label!r}") from exc


def extract_injury_pdf_links(html: str) -> list[dict[str, Any]]:
    """Official PDF links on the NBA injury-report hub, with their revision parsed from the filename."""
    out: dict[str, dict[str, Any]] = {}
    for m in _PDF_RE.finditer(html):
        url = m.group(0)
        if url in out:
            continue
        y, mo, d, hh, mm, ampm = m.group(2), m.group(3), m.group(4), m.group(5), m.group(6), m.group(7)
        out[url] = {
            "url": url,
            "filename": m.group(1) + ".pdf",
            "revision_label": f"{y}-{mo}-{d} {hh}:{mm} {ampm} ET",
            "game_date": f"{y}-{mo}-{d}",
        }
    # Preserve this helper's legacy filename ordering for callers; collect_injuries applies
    # injury_revision_key because filename lexicography is not chronology (12 AM / PM matters).
    return sorted(out.values(), key=lambda r: r["filename"])


#: Official franchise names as printed on the NBA injury-report PDFs.
#: Source list: https://www.nba.com/teams and the PDFs in data/injuries/nba/pdfs/.
TEAM_NAMES = (
    "Atlanta Hawks", "Boston Celtics", "Brooklyn Nets", "Charlotte Hornets", "Chicago Bulls",
    "Cleveland Cavaliers", "Dallas Mavericks", "Denver Nuggets", "Detroit Pistons",
    "Golden State Warriors", "Houston Rockets", "Indiana Pacers", "LA Clippers",
    "Los Angeles Clippers", "Los Angeles Lakers", "Memphis Grizzlies", "Miami Heat",
    "Milwaukee Bucks", "Minnesota Timberwolves", "New Orleans Pelicans", "New York Knicks",
    "Oklahoma City Thunder", "Orlando Magic", "Philadelphia 76ers", "Phoenix Suns",
    "Portland Trail Blazers", "Sacramento Kings", "San Antonio Spurs", "Toronto Raptors",
    "Utah Jazz", "Washington Wizards",
)

STATUS_RE = re.compile(
    r"(NOT YET SUBMITTED|Game Time Decision|Questionable|Doubtful|Probable|Available|Out)"
)
_DATE_RE = re.compile(r"\b(\d{1,2}/\d{1,2}/\d{4})\b")
_TIME_RE = re.compile(r"\b(\d{1,2}:\d{2})\s*\(ET\)")
_MATCHUP_RE = re.compile(r"\b([A-Z]{2,4}@[A-Z]{2,4})\b")
_HEADER_RE = re.compile(
    r"Injury\s+Report:.*?Page\s+\d+\s+of\s+\d+", re.S,
)
_PAGE_HEADER_ONLY = re.compile(r"Injury\s+Report:\s*\d{1,2}/\d{1,2}/\d{2}\s+\d{1,2}:\d{2}\s*(?:AM|PM)",
                               re.I)


_CTX_RE = re.compile(
    r"(\d{1,2}/\d{1,2}/\d{4})\s+(\d{1,2}:\d{2})\s*\(ET\)\s+([A-Z]{2,4}@[A-Z]{2,4})"
)
_PLAYER_AT_END = re.compile(
    r"([A-Z][A-Za-z'.\-]*(?:\s+(?:Jr\.|Sr\.|II|III|IV))?,\s*[A-Z][A-Za-z'.\-]*(?:\s+[A-Z][A-Za-z'.\-]*)*)\s*$"
)
_DATE_AT_END = re.compile(r"(\d{1,2}/\d{1,2}/\d{4})\s*$")
_TIME_AT_END = re.compile(r"(\d{1,2}:\d{2})\s*\(ET\)\s*$")
_MATCHUP_AT_END = re.compile(r"([A-Z]{2,4}@[A-Z]{2,4})\s*$")


def _flatten_pdf_text(text: str) -> str:
    """pypdf emits the table one token per line. Flatten so multi-word cells rejoin,
    and replace the repeated page header / column header with a space."""
    flat = re.sub(r"\s+", " ", text)
    flat = re.sub(
        r"Injury\s+Report:\s*\d{1,2}/\d{1,2}/\d{2}\s+\d{1,2}:\d{2}\s*(?:AM|PM)\s*"
        r"Page\s+\d+\s+of\s+\d+", " ", flat, flags=re.I)
    flat = re.sub(
        r"Game\s+Date\s+Game\s+Time\s+Matchup\s+Team\s+Player\s+Name\s+Current\s+Status\s+Reason",
        " ", flat)
    return flat


def _team_at_end(seg: str) -> str | None:
    s = seg.rstrip()
    for name in sorted(TEAM_NAMES, key=len, reverse=True):
        if s.endswith(name):
            return name
    return None


def _parse_segment(seg: str) -> dict[str, Any]:
    """Split the text between two status tokens into {player, team, matchup, time, date, reason}.

    Right-to-left: the next row's player is the trailing 'Last, First' cell; then its team
    (printed only when the team changes), then its matchup / time / date (printed only when
    the game block changes). Whatever remains at the left is the previous row's reason.
    """
    out: dict[str, Any] = {"player": None, "team": None, "matchup": None, "time": None,
                           "date": None, "reason": None}
    s = seg.strip()
    m = _PLAYER_AT_END.search(s)
    if m:
        out["player"] = re.sub(r"\s+", " ", m.group(1)).strip()
        s = s[:m.start()].rstrip()
    team = _team_at_end(s)
    if team:
        out["team"] = team
        s = s[: len(s) - len(team)].rstrip()
    m = _MATCHUP_AT_END.search(s)
    if m:
        out["matchup"] = m.group(1)
        s = s[:m.start()].rstrip()
    m = _TIME_AT_END.search(s)
    if m:
        out["time"] = m.group(1) + "(ET)"
        s = s[:m.start()].rstrip()
    m = _DATE_AT_END.search(s)
    if m:
        out["date"] = m.group(1)
        s = s[:m.start()].rstrip()
    left = re.sub(r"\s+", " ", s).strip(" |")
    out["reason"] = left or None
    return out


def parse_injury_text(text: str) -> list[dict[str, Any]]:
    """Parse extracted NBA injury-report PDF text into rows.

    Official table: Game Date | Game Time | Matchup | Team | Player Name | Current Status | Reason.
    pypdf emits one token per line, so the flattened stream is a sequence of rows:

        [date time (ET) A@B] [Team] [Last, First] <Status> <Reason>

    where the bracketed cells are printed only when they change (date/time/matchup once per
    game block, team once per team block). The parser splits the text between two status
    tokens right-to-left: the trailing player / team / context belong to the *next* row and
    whatever remains at the left is the *current* row's reason. Context carries forward when
    not repeated. A section with no status token is skipped; nothing is guessed.
    """
    flat = _flatten_pdf_text(text)
    rows: list[dict[str, Any]] = []
    tokens = list(STATUS_RE.finditer(flat))
    if not tokens:
        return rows
    cur = {"date": None, "time": None, "matchup": None, "team": None}

    lead = _parse_segment(flat[:tokens[0].start()])
    for k in ("date", "time", "matchup", "team"):
        if lead[k]:
            cur[k] = lead[k]
    pending_player = lead["player"]
    lead_leftover = lead["reason"]

    for i, st in enumerate(tokens):
        status = st.group(1).strip()
        player = None if status == "NOT YET SUBMITTED" else pending_player
        row: dict[str, Any] = {
            "game_date": cur["date"], "game_time": cur["time"], "matchup": cur["matchup"],
            "team": cur["team"], "player": player, "status": status, "reason": None,
        }
        if i == 0 and lead_leftover:
            row["unparsed_leftover"] = lead_leftover
        rows.append(row)
        seg_end = tokens[i + 1].start() if i + 1 < len(tokens) else len(flat)
        seg = _parse_segment(flat[st.end():seg_end])
        leftover = seg["reason"]
        if status == "NOT YET SUBMITTED":
            # this row has no reason cell; any leftover is text the parser could not place
            if leftover:
                row["unparsed_leftover"] = leftover
        else:
            row["reason"] = leftover
        for k in ("date", "time", "matchup", "team"):
            if seg[k]:
                cur[k] = seg[k]
        pending_player = seg["player"]
    return rows


def _clean_reason(raw: str) -> str | None:
    s = re.sub(r"\s+", " ", raw).strip(" |")
    return s or None


def diff_injury_rows(prev_rows: list[dict[str, Any]], new_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Status changes between two consecutive revisions, keyed on (matchup, team, player)."""
    def key(r: dict[str, Any]) -> tuple:
        return (r.get("matchup"), r.get("team"), (r.get("player") or "").strip())

    prev = {key(r): r for r in prev_rows if r.get("player")}
    curr = {key(r): r for r in new_rows if r.get("player")}
    changes = []
    for k, r in curr.items():
        old = prev.get(k)
        if old is None:
            changes.append({"matchup": k[0], "team": k[1], "player": k[2],
                            "prev_status": None, "new_status": r.get("status"), "change": "added"})
        elif old.get("status") != r.get("status"):
            changes.append({"matchup": k[0], "team": k[1], "player": k[2],
                            "prev_status": old.get("status"), "new_status": r.get("status"),
                            "change": "status_change"})
    for k, r in prev.items():
        if k not in curr:
            changes.append({"matchup": k[0], "team": k[1], "player": k[2],
                            "prev_status": r.get("status"), "new_status": None, "change": "removed"})
    return sorted(changes, key=lambda c: (c["matchup"] or "", c["team"] or "", c["player"] or ""))


def _stored_injury_rows(entry: dict[str, Any],
                        rows_by_url: Optional[dict[str, list[dict[str, Any]]]] = None
                        ) -> list[dict[str, Any]]:
    """Read parse output from the stored official text, never from an inferred value."""
    url = entry.get("url") or ""
    if rows_by_url is not None and url in rows_by_url:
        return rows_by_url[url]
    text_path = entry.get("text_path")
    if not isinstance(text_path, str) or not text_path:
        raise ValueError(f"injury report {url or '<unknown>'} has no stored text_path")
    path = text_path if os.path.isabs(text_path) else os.path.join(ROOT, text_path)
    with open(path, encoding="utf-8") as fh:
        return parse_injury_text(fh.read())


def _latest_injury_document(entries: list[dict[str, Any]], generated: str,
                            hub_sha256: Optional[str] = None,
                            rows_by_url: Optional[dict[str, list[dict[str, Any]]]] = None
                            ) -> dict[str, Any]:
    """Build latest + diff from the chronologically adjacent stored official reports.

    Manifest append order is deliberately irrelevant: a late-arriving older PDF must not
    replace a newer latest report or cause a batch to skip its immediate predecessor.
    """
    if not entries:
        raise ValueError("cannot build latest injury document without a stored report")
    ordered = sorted(entries, key=injury_revision_key)
    last = ordered[-1]
    prev = ordered[-2] if len(ordered) > 1 else None
    last_rows = _stored_injury_rows(last, rows_by_url)
    prev_rows = _stored_injury_rows(prev, rows_by_url) if prev else []
    changes = diff_injury_rows(prev_rows, last_rows) if prev else []
    return {
        "generated_at": generated,
        "league": "NBA",
        "revision_label": last.get("revision_label"),
        "pdf_url": last.get("url"),
        "pdf_sha256": last.get("sha256"),
        "retrieved_at": last.get("retrieved_at"),
        "hub_url": INJURY_HUB_URL,
        "hub_sha256": hub_sha256,
        "previous_revision_label": prev.get("revision_label") if prev else None,
        "previous_pdf_url": prev.get("url") if prev else None,
        "previous_pdf_sha256": prev.get("sha256") if prev else None,
        "previous_retrieved_at": prev.get("retrieved_at") if prev else None,
        "rows": last_rows,
        "changes_vs_previous": changes,
    }


def extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract text from a PDF with pypdf. Returns '' when pypdf is unavailable."""
    try:
        import io
        from pypdf import PdfReader  # type: ignore
    except Exception:  # noqa: BLE001
        return ""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception:  # noqa: BLE001
        return ""


# --------------------------------------------------------------------------- io helpers

def _load_jsonl(path: str) -> list[dict[str, Any]]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def _write_jsonl(path: str, rows: list[dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, sort_keys=True) + "\n")


def _append_jsonl(path: str, obj: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, sort_keys=True) + "\n")


def _write_json(path: str, obj: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, sort_keys=True)
        fh.write("\n")


# --------------------------------------------------------------------------- run

def collect_results(fetch_fn: Callable[..., dict[str, Any]] = fetch,
                    dates: Optional[list[str]] = None,
                    sleep_fn: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Fetch the games page(s), verify finals against box scores, and store them."""
    generated = now_iso()
    urls = [GAMES_URL] + [f"{GAMES_URL}?date={d}" for d in (dates or [])]
    fetched_pages: dict[str, dict[str, Any]] = {}
    cards: dict[str, dict[str, Any]] = {}
    flags: list[dict[str, Any]] = []
    for u in urls:
        f = fetch_fn(u)
        fetched_pages[u] = {"ok": f["ok"], "status": f["status"], "sha256": f["sha256"],
                            "retrieved_at": f["retrieved_at"], "bytes": f["bytes"], "error": f["error"]}
        if not f["ok"] or not f["body"]:
            flags.append({"at": generated, "stage": "games_page", "url": u, "reason": f["error"]})
            continue
        for c in extract_game_cards(f["body"].decode("utf-8", "ignore")):
            c.setdefault("_source_url", u)
            c["_page_sha256"] = f["sha256"]
            cards[c["game_id"]] = c

    existing = {}
    prev_upcoming: list[dict[str, Any]] = []
    if os.path.exists(RESULTS_PATH):
        try:
            old = json.load(open(RESULTS_PATH, encoding="utf-8"))
            for r in old.get("rows", []):
                existing[r["game_id"]] = r
            prev_upcoming = old.get("upcoming", []) or []
        except Exception:  # noqa: BLE001
            existing = {}

    rows = dict(existing)
    new_verified = 0
    finals_seen = 0
    upcoming: list[dict[str, Any]] = []
    for gid, card in cards.items():
        ok, reason = verify_card_final(card)
        if not ok:
            if card.get("game_state") in (1, 2):
                upcoming.append({
                    "game_id": card["game_id"], "date": (card.get("game_time_utc") or "")[:10],
                    "game_time_utc": card.get("game_time_utc"),
                    "status_text": card.get("status_text"),
                    "away_team": card.get("away_team"), "home_team": card.get("home_team"),
                    "source_url": card.get("_source_url"),
                })
            continue
        if gid in rows:
            continue
        finals_seen += 1
        box_url = None
        if card.get("share_url"):
            box_url = card["share_url"].rstrip("/") + "/box-score"
        elif card.get("slug"):
            box_url = f"https://www.nba.com/game/{card['slug']}/box-score"
        if not box_url:
            flags.append({"at": generated, "stage": "boxscore", "game_id": gid,
                          "reason": "no box-score URL on the card"})
            continue
        bf = fetch_fn(box_url)
        if not bf["ok"] or not bf["body"]:
            flags.append({"at": generated, "stage": "boxscore", "game_id": gid, "url": box_url,
                          "reason": bf["error"]})
            continue
        box = parse_boxscore(bf["body"].decode("utf-8", "ignore"))
        if not box:
            flags.append({"at": generated, "stage": "boxscore_parse", "game_id": gid, "url": box_url,
                          "reason": "no __NEXT_DATA__.props.pageProps.game"})
            continue
        ok2, reason2 = verify_two_source(card, box)
        if not ok2:
            flags.append({"at": generated, "stage": "two_source", "game_id": gid, "reason": reason2})
            continue
        away = box["teams"]["awayTeam"]
        home = box["teams"]["homeTeam"]
        ap, hp = away["periods"], home["periods"]
        row = {
            "game_id": gid,
            "date": (card.get("game_time_eastern") or card.get("game_time_utc") or "")[:10],
            "game_time_utc": card.get("game_time_utc"),
            "league": "NBA",
            "away_team": card["away_team"],
            "home_team": card["home_team"],
            "away_final": card["away_score"],
            "home_final": card["home_score"],
            "q1": ap[0] if len(ap) > 0 else None,
            "q2": ap[1] if len(ap) > 1 else None,
            "q3": ap[2] if len(ap) > 2 else None,
            "q4": ap[3] if len(ap) > 3 else None,
            "ot": max(0, len(ap) - 4),
            "away_periods": ap,
            "home_periods": hp,
            "away_periods_of_home": None,
            "verification": "two-source verified (games card + box score agree; periods sum to final)",
            "verified_source": box_url,
            "schedule_source": card.get("_source_url"),
            "games_page_sha256": card.get("_page_sha256"),
            "boxscore_sha256": bf["sha256"],
            "retrieved_at": generated,
            "boxscore_retrieved_at": bf["retrieved_at"],
        }
        rows[gid] = row
        new_verified += 1
        # per-player game logs from the same verified box score
        log_rows = [{
            "date": row["date"],
            "game_id": gid,
            "league": "NBA",
            "player": p["name"],
            "person_id": p["person_id"],
            "team": p["team"],
            "opponent": p["opponent"],
            "minutes": p["minutes"],
            "points": p["points"],
            "rebounds": p["rebounds"],
            "assists": p["assists"],
            "steals": p["steals"],
            "blocks": p["blocks"],
            "turnovers": p["turnovers"],
            "fg_made": p["fg_made"], "fg_attempted": p["fg_attempted"],
            "fg3_made": p["fg3_made"], "fg3_attempted": p["fg3_attempted"],
            "ft_made": p["ft_made"], "ft_attempted": p["ft_attempted"],
            "did_not_play": bool(p.get("comment")) or p.get("minutes") is None,
            "source_url": box_url,
            "source_sha256": bf["sha256"],
            "retrieved_at": generated,
        } for p in box["players"] if p["team"]]
        if log_rows:
            _merge_jsonl(os.path.join(LOGS_DIR, f"{row['date']}.jsonl"), log_rows,
                         key=lambda r: (r.get("game_id"), r.get("person_id")))
        sleep_fn(0.4)

    # Keep upcoming games from earlier runs for pages this run did not fetch (e.g. a
    # backfill over past dates must not blank today's upcoming list).
    seen_ids = {u["game_id"] for u in upcoming}
    fetched = set(urls)
    for u in prev_upcoming:
        if u.get("game_id") not in seen_ids and u.get("source_url") not in fetched:
            upcoming.append(u)
            seen_ids.add(u.get("game_id"))
    ordered = sorted(rows.values(), key=lambda r: (r.get("date") or "", r.get("game_id") or ""), reverse=True)
    doc = {
        "schema": "nba_results_web/v1",
        "generated_at": generated,
        "league": "NBA",
        "collector": "pipeline/collectors/nba_web.py",
        "rule": ("A game is stored only when the NBA games page and its box-score page both report "
                 "Final, agree on teams and score, and the period scores sum to the final score."),
        "source_urls": urls,
        "pages": fetched_pages,
        "rows": ordered,
        "upcoming": sorted(upcoming, key=lambda r: (r.get("game_time_utc") or "")),
        "counts": {"rows_total": len(ordered), "new_verified_this_run": new_verified,
                   "finals_checked_this_run": finals_seen, "upcoming": len(upcoming),
                   "flags_this_run": len(flags)},
    }
    _write_json(RESULTS_PATH, doc)
    for fl in flags:
        _append_jsonl(FLAGS_PATH, fl)
    return {"generated_at": generated, **doc["counts"], "pages": fetched_pages}


def collect_injuries(fetch_fn: Callable[..., dict[str, Any]] = fetch,
                     text_fn: Callable[[bytes], str] = extract_pdf_text,
                     max_new: int = MAX_INJURY_REPORTS_PER_RUN) -> dict[str, Any]:
    """Store new official injury-report revisions, extract text, and diff consecutive revisions."""
    generated = now_iso()
    summary: dict[str, Any] = {"generated_at": generated, "hub_ok": False, "pdfs_seen": 0,
                               "stored_this_run": 0, "rows_latest": 0, "changes_vs_prev": 0,
                               "errors": []}
    hub = fetch_fn(INJURY_HUB_URL)
    if not hub["ok"] or not hub["body"]:
        summary["errors"].append(f"hub fetch failed: {hub['error']}")
        _write_json(STATUS_PATH, summary)
        return summary
    summary["hub_ok"] = True
    summary["hub_sha256"] = hub["sha256"]
    links = sorted(extract_injury_pdf_links(hub["body"].decode("utf-8", "ignore")),
                   key=injury_revision_key)
    summary["pdfs_seen"] = len(links)
    manifest = _load_jsonl(INJ_MANIFEST)
    known = {m["url"] for m in manifest}
    new_links = [l for l in links if l["url"] not in known][-max_new:]
    os.makedirs(INJ_PDF_TEXT_DIR, exist_ok=True)

    for link in new_links:
        f = fetch_fn(link["url"], max_bytes=1_500_000)
        if not f["ok"] or not f["body"]:
            summary["errors"].append(f"{link['url']}: {f['error']}")
            continue
        text = text_fn(f["body"])
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", link["filename"].replace(".pdf", ""))
        text_path = os.path.join(INJ_PDF_TEXT_DIR, safe + ".txt")
        with open(text_path, "w", encoding="utf-8") as fh:
            fh.write(text)
        rows = parse_injury_text(text)
        entry = {
            "url": link["url"],
            "filename": link["filename"],
            "revision_label": link["revision_label"],
            "game_date": link["game_date"],
            "retrieved_at": f["retrieved_at"],
            "sha256": f["sha256"],
            "bytes": f["bytes"],
            "text_path": os.path.relpath(text_path, ROOT),
            "text_chars": len(text),
            "rows_parsed": len(rows),
        }
        _append_jsonl(INJ_MANIFEST, entry)
        manifest.append(entry)
        summary["stored_this_run"] += 1

    existing = None
    if os.path.exists(INJ_LATEST):
        try:
            with open(INJ_LATEST, encoding="utf-8") as fh:
                existing = json.load(fh)
        except Exception:  # noqa: BLE001
            existing = None

    if not manifest:
        if existing:
            summary["rows_latest"] = len(existing.get("rows", []))
            summary["latest_revision"] = existing.get("revision_label")
        _write_json(STATUS_PATH, summary)
        return summary

    try:
        # A no-new-PDF run must not rewrite latest.json just because the hub HTML changed.
        hub_sha256 = (hub["sha256"] if summary["stored_this_run"] or not existing
                      else existing.get("hub_sha256"))
        candidate = _latest_injury_document(manifest, generated, hub_sha256)
    except (OSError, ValueError) as exc:
        summary["errors"].append(f"consecutive-revision rebuild failed: {exc}")
        if existing:
            summary["rows_latest"] = len(existing.get("rows", []))
            summary["latest_revision"] = existing.get("revision_label")
        _write_json(STATUS_PATH, summary)
        return summary

    unchanged = False
    if existing and not summary["stored_this_run"]:
        def without_generated(doc: dict[str, Any]) -> dict[str, Any]:
            return {k: v for k, v in doc.items() if k != "generated_at"}
        unchanged = without_generated(existing) == without_generated(candidate)

    doc = existing if unchanged else candidate
    if not unchanged:
        _write_json(INJ_LATEST, doc)
    summary.update({"rows_latest": len(doc.get("rows", [])),
                    "changes_vs_prev": len(doc.get("changes_vs_previous", [])),
                    "latest_revision": doc.get("revision_label"),
                    "previous_revision": doc.get("previous_revision_label")})
    _write_json(STATUS_PATH, summary)
    return summary


def reparse_stored_injuries() -> dict[str, Any]:
    """Re-parse every stored injury-report text file with the current parser (no network).

    Used once to repair a manifest whose rows were produced by an earlier parser. Existing
    manifest fields (url, sha256, retrieved_at, revision_label) are preserved; only
    ``rows_parsed`` and ``text_chars`` are refreshed. Rebuilds ``latest.json`` from the most
    recent revision and recomputes the diff against the revision before it.
    """
    entries = _load_jsonl(INJ_MANIFEST)
    out: list[dict[str, Any]] = []
    rows_by_url: dict[str, list[dict[str, Any]]] = {}
    for original in entries:
        e = dict(original)
        text_path = e.get("text_path")
        path = (text_path if isinstance(text_path, str) and os.path.isabs(text_path)
                else os.path.join(ROOT, text_path or ""))
        if not text_path or not os.path.exists(path):
            out.append(e)
            continue
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        rows = parse_injury_text(text)
        rows_by_url[e.get("url") or ""] = rows
        e["text_chars"] = len(text)
        e["rows_parsed"] = len(rows)
        out.append(e)
    if out != entries:
        _write_jsonl(INJ_MANIFEST, out)
    if not out:
        return {"reparsed": 0}

    hub_sha256 = None
    if os.path.exists(INJ_LATEST):
        try:
            with open(INJ_LATEST, encoding="utf-8") as fh:
                hub_sha256 = json.load(fh).get("hub_sha256")
        except Exception:  # noqa: BLE001
            hub_sha256 = None
    doc = _latest_injury_document(out, now_iso(), hub_sha256, rows_by_url)
    _write_json(INJ_LATEST, doc)
    return {"reparsed": len(out), "rows_latest": len(doc["rows"]),
            "revision_label": doc["revision_label"],
            "previous_revision": doc["previous_revision_label"],
            "changes_vs_prev": len(doc["changes_vs_previous"]),
            "rows_by_revision": {e.get("revision_label"): e.get("rows_parsed") for e in out}}


def backfill_results(start: str, end: str,
                     fetch_fn: Callable[..., dict[str, Any]] = fetch,
                     sleep_fn: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Walk an inclusive UTC date range and verify every final not already stored.

    One games page per date (``?date=YYYY-MM-DD``); a game already in
    ``data/results/nba_results_web.json`` is skipped (no box-score refetch). Returns a
    per-date summary; the merged results file is rewritten once at the end.
    """
    from datetime import date as _date, timedelta as _td
    d0, d1 = _date.fromisoformat(start), _date.fromisoformat(end)
    dates = []
    d = d0
    while d <= d1:
        dates.append(d.isoformat())
        d += _td(days=1)
    summary = collect_results(fetch_fn=fetch_fn, dates=dates, sleep_fn=sleep_fn)
    logs: dict[str, int] = {}
    logs_dir = os.path.join(ROOT, LOGS_DIR)
    if os.path.isdir(logs_dir):
        for fn in sorted(os.listdir(logs_dir)):
            if fn.endswith(".jsonl"):
                logs[fn] = len(_load_jsonl(os.path.join(logs_dir, fn)))
    return {"window": [start, end], "dates": len(dates), "results": summary, "game_log_rows": logs}


def run(fetch_fn: Callable[..., dict[str, Any]] = fetch,
        text_fn: Callable[[bytes], str] = extract_pdf_text) -> dict[str, Any]:
    """Full pass: results feed, player game logs, injury reports. Never raises on fetch failure."""
    et_now = datetime.now(timezone.utc) - timedelta(hours=5)
    dates = [et_now.strftime("%Y-%m-%d"), (et_now - timedelta(days=1)).strftime("%Y-%m-%d")]
    res = collect_results(fetch_fn=fetch_fn, dates=dates)
    inj = collect_injuries(fetch_fn=fetch_fn, text_fn=text_fn)
    out = {"generated_at": now_iso(), "results": res, "injuries": inj}
    _write_json(STATUS_PATH, out)
    print(json.dumps({"results": {k: res[k] for k in ("rows_total", "new_verified_this_run",
                                                       "upcoming", "flags_this_run")},
                      "injuries": {k: inj.get(k) for k in ("hub_ok", "pdfs_seen",
                                                           "stored_this_run", "rows_latest",
                                                           "changes_vs_prev")}}))
    return out


if __name__ == "__main__":
    import sys
    if "--reparse-injuries" in sys.argv:
        print(json.dumps(reparse_stored_injuries()))
    elif "--backfill" in sys.argv:
        i = sys.argv.index("--backfill")
        print(json.dumps(backfill_results(sys.argv[i + 1], sys.argv[i + 2])))
    else:
        run()
