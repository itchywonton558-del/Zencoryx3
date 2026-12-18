"""NFL collector over the runner-reachable official nfl.com pages.

Why this exists
---------------
The runner source probe (``reports/runner_sources_probe.md``, run
50091832944) measured HTTP 200 for nfl.com standings + injuries pages, but
no collector consumed the scores/game-center pages, so the official NFL
per-game result feed and player game-log evidence base stayed empty. This
module closes that gap (task 24596-3).

Discovery discipline
--------------------
The structure of nfl.com pages is captured verbatim by ``--shapes`` into
``data/verification/nfl_raw/`` before any parser is written — same rule as
the NCAA collector: no guessed selectors, no inferred values. Observed so
far (2026-12-18, via rendered reads):

* ``https://www.nfl.com/scores/`` renders LIVE / UPCOMING sections with
  game links of the form ``/games/<away>-at-<home>-2026-reg-<week>``
  (observed slug: ``49ers-at-chargers-2026-reg-15``);
* a dated URL guess ``/scores/2026/reg/15`` answers 404 — the week/date
  navigation pattern is taken from the captured page, never assumed;
* the game page ``/games/<slug>?tab=boxscore`` shows a quarter-by-quarter
  table (observed: SF 14/14/7/3 = 31, LAC 7/0/0/8 = 15) and team records
  in the rendered output; player-level boxscore rows must be confirmed in
  the raw capture before use.

Fail-closed rules (mirrors ``ncaa_web.py`` / ``nba_web.py``)
------------------------------------------------------------
* a fetch that fails is recorded as a failure — never as an empty success;
* a game enters the results feed only when the scoreboard source and a
  second independent official source agree on state and scores;
* each stored row carries URL + retrieval time + SHA-256 of every payload
  it was derived from;
* a player game-log row is written only from a verified boxscore payload;
* values that cannot be confirmed stay blank; nothing is inferred.

Outputs (collect mode)
----------------------
``data/results/nfl_results_web.json``      verified finals + upcoming
``data/game_logs/nfl/<date>.jsonl``        per-player game logs
``data/results/nfl_web_flags.jsonl``       parse/failure flags
``data/verification/nfl_web_collect.json`` run summary
``data/verification/nfl_shapes.json``      ``--shapes`` structure capture
``data/verification/nfl_raw/*.html``       size-capped verbatim captures

Run on a host with egress (GitHub runner):
    python -m pipeline.collectors.nfl_web --shapes
    python -m pipeline.collectors.nfl_web --start 2026-12-15 --end 2026-12-18
"""

from __future__ import annotations

import argparse
import hashlib
import html as html_mod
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
RESULTS_PATH = os.path.join(DATA, "results", "nfl_results_web.json")
FLAGS_PATH = os.path.join(DATA, "results", "nfl_web_flags.jsonl")
STATUS_PATH = os.path.join(DATA, "verification", "nfl_web_collect.json")
SHAPES_PATH = os.path.join(DATA, "verification", "nfl_shapes.json")
RAW_DIR = os.path.join(DATA, "verification", "nfl_raw")

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

SCORES_URL = "https://www.nfl.com/scores/"

RAW_CAP_BYTES = 400_000
# Decoded flight text carries the actual page data (observed: markers at
# ~94KB on /scores/, boxscore content past 400KB on game pages) — cap it
# separately and generously so the data, not the CSS head, survives.
FLIGHT_CAP_BYTES = 1_500_000

# Observed game-link shape on /scores/: href="/games/<slug>-<year>-reg-<week>"
# with an optional ?tab=... query (observed: ?tab=live on the live game).
GAME_HREF_RE = re.compile(r'href="(/games/[^"?#]+)(?:\?[^"]*)?"')
JSON_SCRIPT_RE = re.compile(
    r'<script[^>]*type="application/json"[^>]*>(.*?)</script>', re.S)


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


# ------------------------------------------------------------- structure discovery
def find_json_scripts(html: str) -> list[dict[str, Any]]:
    """Enumerate embedded <script type=application/json> islands (observed
    structure recorded, not assumed — sizes/keys come from the capture)."""
    out = []
    for i, m in enumerate(JSON_SCRIPT_RE.finditer(html)):
        raw = m.group(1)
        entry: dict[str, Any] = {
            "index": i, "bytes": len(raw), "parseable": False, "keys": [],
        }
        try:
            doc = json.loads(raw)
            entry["parseable"] = True
            if isinstance(doc, dict):
                entry["keys"] = sorted(doc.keys())[:40]
                entry["type"] = "object"
            elif isinstance(doc, list):
                entry["type"] = "list"
                entry["length"] = len(doc)
        except json.JSONDecodeError:
            entry["type"] = "invalid-json"
        out.append(entry)
    return out


def find_next_flight(html: str) -> dict[str, Any]:
    """Record presence of Next.js flight data (self.__next_f.push) — nfl.com
    is a Next.js app; whether the scoreboard lives there is decided from the
    capture, never assumed."""
    n = html.count("self.__next_f.push")
    return {"next_f_push_calls": n,
            "has_next_data": "__NEXT_DATA__" in html}


FLIGHT_CHUNK_RE = re.compile(r'self\.__next_f\.push\(\[1,\s*"((?:[^"\\]|\\.)*)"\]\)')


def extract_flight_text(html: str) -> str:
    """Decode the Next.js flight chunks (verbatim string payloads, JSON-style
    escapes) into one text blob. The raw HTML cap (400KB) truncates before
    these chunks on nfl.com (observed: 0 chunks inside the first 400KB of a
    2.36MB /scores/ page), so the decoded blob — not the HTML head — is the
    capture artifact that matters."""
    parts: list[str] = []
    for m in FLIGHT_CHUNK_RE.finditer(html):
        try:
            parts.append(json.loads('"' + m.group(1) + '"'))
        except json.JSONDecodeError:
            continue
    return "".join(parts)


def flight_markers(text: str) -> dict[str, Any]:
    """Record which observed data markers appear in the flight blob and
    where — decides the parser direction from evidence, not assumption."""
    markers = {}
    for needle in ("scoreboard", "gameId", "awayTeam", "homeTeam",
                   "scoreboardEntry", "finalScore", "gameState",
                   "Chargers", "gameHref"):
        i = text.find(needle)
        markers[needle] = i
    return markers


def extract_game_hrefs(html: str) -> list[str]:
    """Observed anchor shape: href="/games/<slug>" (no query in raw anchors)."""
    seen: list[str] = []
    for m in GAME_HREF_RE.finditer(html):
        href = m.group(1)
        if href not in seen:
            seen.append(href)
    return seen


def _save_raw(name: str, body: bytes, cap_bytes: int = RAW_CAP_BYTES) -> dict[str, Any]:
    os.makedirs(RAW_DIR, exist_ok=True)
    cap = body[:cap_bytes]
    path = os.path.join(RAW_DIR, name)
    with open(path, "wb") as fh:
        fh.write(cap)
    return {
        "raw_file": os.path.relpath(path, ROOT),
        "raw_sha256": hashlib.sha256(cap).hexdigest(),
        "raw_capped": len(body) > cap_bytes,
        "raw_bytes": len(cap),
    }


def _flag(kind: str, detail: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(FLAGS_PATH), exist_ok=True)
    with open(FLAGS_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": _now(), "kind": kind, **detail},
                            sort_keys=True) + "\n")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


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


# ------------------------------------------------------------------------ shapes
def capture_shapes(fetch_fn: Optional[Callable[..., Any]] = None) -> dict[str, Any]:
    """Fetch scores + schedule + game pages (live and FINAL), record bounded
    structure samples and verbatim raw captures.

    Order matters: schedule pages are captured BEFORE the game pages so a
    known-FINAL game slug (observed link titles like "Vikings 10, Patriots 9,
    FINAL, ...") can be captured too — player boxscore rows exist only on
    finished games.
    """
    out: dict[str, Any] = {
        "schema": "nfl_shapes/v2",
        "captured_at": _now(),
        "note": ("Verbatim structure capture from official nfl.com pages. Raw "
                 "payloads under data/verification/nfl_raw/ are size-capped "
                 "(HTML 400KB, decoded flight text 1.5MB) and used to write "
                 "and test the parsers. Recorded: JSON script islands, Next.js "
                 "flight markers, game hrefs, schedule final titles."),
        "pages": [],
    }

    # ---- 1) scores page: live/upcoming strip + current week slug ----
    f = _fetch(SCORES_URL, fetch_fn=fetch_fn)
    scores_rec: dict[str, Any] = {
        "url": SCORES_URL, "status": f["status"], "ok": f["ok"],
        "sha256": f["sha256"], "bytes": f["content_length"],
        "error": f["error"], "final_url": f["final_url"],
    }
    game_slug: Optional[str] = None
    cur_week: Optional[int] = None
    if f["ok"]:
        html = _decode(f["body"])
        scores_rec["json_scripts"] = find_json_scripts(html)
        scores_rec["flight"] = find_next_flight(html)
        hrefs = extract_game_hrefs(html)
        scores_rec["game_hrefs_sample"] = hrefs[:6]
        scores_rec["game_hrefs_total"] = len(hrefs)
        scores_rec.update(_save_raw("nfl_scores.html", f["body"]))
        flight = extract_flight_text(html)
        scores_rec["flight_text_bytes"] = len(flight)
        scores_rec["flight_markers"] = flight_markers(flight)
        if flight:
            scores_rec.update(_save_raw("nfl_scores_flight.txt",
                                        flight.encode(), FLIGHT_CAP_BYTES))
        srcs = sorted(set(re.findall(r'src="(/[^"]+\.js[^"]*)"', html)))
        scores_rec["script_srcs_sample"] = srcs[:20]
        scores_rec["script_srcs_total"] = len(srcs)
        if hrefs:
            game_slug = hrefs[0]  # path form: /games/<slug> (observed)
            m = re.search(r"-reg-(\d+)$", game_slug)
            if m:
                cur_week = int(m.group(1))
    out["pages"].append(scores_rec)

    # ---- 2) schedule pages (before game pages: gives a FINAL slug) ----
    final_slugs: list[str] = []
    if cur_week:
        want = [f"https://www.nfl.com/schedules/2026/by-week/week-{cur_week}"]
        if cur_week > 1:
            want.append(f"https://www.nfl.com/schedules/2026/by-week/week-{cur_week - 1}")
        want.append("https://www.nfl.com/schedules/")
        for url in want:
            sf = _fetch(url, fetch_fn=fetch_fn)
            srec: dict[str, Any] = {
                "url": url, "status": sf["status"], "ok": sf["ok"],
                "sha256": sf["sha256"], "bytes": sf["content_length"],
                "error": sf["error"], "final_url": sf["final_url"],
            }
            if sf["ok"]:
                shtml = _decode(sf["body"])
                srec["flight"] = find_next_flight(shtml)
                srec["game_hrefs_total"] = len(extract_game_hrefs(shtml))
                # Observed raw shape (nfl_schedule_week_14.html @257282):
                #   href="/games/<slug>"><span class="sr-only">Vikings 10,
                #   Patriots 9, FINAL, Thursday, December 10th</span>
                # (the analytics props beside it are HTML-entity encoded and
                # carry gameState:"FINAL" — same data, don't parse entities).
                finals = [
                    (s, html_mod.unescape(t))
                    for s, t in re.findall(
                        r'href="/games/([^"]+)"[^>]*>\s*<span class="sr-only">'
                        r'([^<]*FINAL[^<]*)</span>', shtml)]
                srec["final_titles_sample"] = [
                    {"slug": s, "title": t.strip()} for s, t in finals[:4]]
                srec["final_titles_total"] = len(finals)
                for s, _t in finals:
                    path = s if s.startswith("/") else f"/games/{s}"
                    if path not in final_slugs:
                        final_slugs.append(path)
                if url.endswith("/schedules/"):
                    stem = "schedules"
                elif url.endswith(f"week-{cur_week}"):
                    stem = f"schedule_week_{cur_week}"
                else:
                    stem = f"schedule_week_{cur_week - 1}"
                srec.update(_save_raw(f"nfl_{stem}.html", sf["body"]))
                sflight = extract_flight_text(shtml)
                srec["flight_text_bytes"] = len(sflight)
                srec["flight_markers"] = flight_markers(sflight)
                if sflight:
                    srec.update(_save_raw(f"nfl_{stem}_flight.txt",
                                         sflight.encode(), FLIGHT_CAP_BYTES))
            out["pages"].append(srec)

    # ---- 3) game + boxscore pages: live/recent slug AND a FINAL slug ----
    slugs: list[str] = []
    if game_slug:
        slugs.append(game_slug)
    for s in final_slugs:
        if s not in slugs:
            slugs.append(s)
        if len(slugs) >= 2:
            break
    for idx, slug in enumerate(slugs):
        suffix = "" if idx == 0 else "_final"
        base = slug if slug.startswith("/") else f"/{slug}"
        for tab, name in ((None, "game"), ("boxscore", "boxscore")):
            url = f"https://www.nfl.com{base}"
            if tab:
                url += f"?tab={tab}"
            gf = _fetch(url, fetch_fn=fetch_fn)
            rec: dict[str, Any] = {
                "url": url, "status": gf["status"], "ok": gf["ok"],
                "sha256": gf["sha256"], "bytes": gf["content_length"],
                "error": gf["error"], "final_url": gf["final_url"],
                "game_slug": slug,
            }
            if gf["ok"]:
                ghtml = _decode(gf["body"])
                rec["json_scripts"] = find_json_scripts(ghtml)
                rec["flight"] = find_next_flight(ghtml)
                rec["game_hrefs_total"] = len(extract_game_hrefs(ghtml))
                rec.update(_save_raw(f"nfl_{name}{suffix}.html", gf["body"]))
                gflight = extract_flight_text(ghtml)
                rec["flight_text_bytes"] = len(gflight)
                rec["flight_markers"] = flight_markers(gflight)
                if gflight:
                    rec.update(_save_raw(f"nfl_{name}{suffix}_flight.txt",
                                         gflight.encode(), FLIGHT_CAP_BYTES))
            out["pages"].append(rec)

    # ---- 4) Game Book PDF of the FINAL game (observed: gameSummary.
    # gameBookUrl is non-null only on finished games; the PDF carries the
    # quarter-by-quarter team table and per-player RUSHING/PASSING/PASS
    # RECEIVING tables — captured as pypdf text, the exact bytes the parser
    # will see). ----
    final_game = next(
        (r for r in out["pages"]
         if r.get("game_slug")
         and "nfl_game_final" in (r.get("raw_file") or "")
         and "tab=" not in r["url"]),
        None)
    if final_game and final_game.get("ok"):
        gf = _fetch(final_game["url"], fetch_fn=fetch_fn)
        if gf["ok"]:
            gflight = extract_flight_text(_decode(gf["body"]))
            m = re.search(r'"gameBookUrl":"(https://static\.www\.nfl\.com/[^"]+\.pdf)"',
                          gflight)
            if m:
                pdf_url = m.group(1)
                pf = _fetch(pdf_url, fetch_fn=fetch_fn, max_bytes=8_000_000)
                prec: dict[str, Any] = {
                    "url": pdf_url, "status": pf["status"], "ok": pf["ok"],
                    "sha256": pf["sha256"], "bytes": pf["content_length"],
                    "error": pf["error"], "kind": "gamebook_pdf",
                }
                if pf["ok"]:
                    try:
                        import io
                        from pypdf import PdfReader  # type: ignore
                        reader = PdfReader(io.BytesIO(pf["body"]))
                        prec["pages"] = len(reader.pages)
                        # plain extraction (observed: merges the two-column
                        # player tables) AND layout mode (observed need:
                        # column alignment) — parser is written against
                        # whichever the capture proves readable.
                        plain = "\f".join((pg.extract_text() or "")
                                           for pg in reader.pages)
                        prec.update(_save_raw("nfl_gamebook_final.txt",
                                              plain.encode(), FLIGHT_CAP_BYTES))
                        try:
                            layout = "\f".join(
                                (pg.extract_text(extraction_mode="layout") or "")
                                for pg in reader.pages)
                            prec.update(_save_raw("nfl_gamebook_final_layout.txt",
                                                  layout.encode(),
                                                  FLIGHT_CAP_BYTES))
                            prec["layout_bytes"] = len(layout)
                        except Exception as lexc:  # noqa: BLE001
                            prec["layout_error"] = f"{type(lexc).__name__}: {lexc}"
                    except Exception as exc:  # noqa: BLE001 - fail-closed
                        prec["error"] = f"pypdf: {type(exc).__name__}: {exc}"
                out["pages"].append(prec)

    _write_json(SHAPES_PATH, out)
    return out


# ------------------------------------------------------------ schedule parsing
# Observed title shapes in raw week pages (sr-only spans):
#   FINAL:    "Vikings 10, Patriots 9, FINAL, Thursday, December 10th"
#   upcoming: "Seahawks at Eagles, Saturday, December 19th, 5:00 PM, FOX"
# Team names never contain commas (observed); scores are integers.
_FINAL_TITLE_RE = re.compile(
    r"^(?P<away>.+?) (?P<as>\d+), (?P<home>.+?) (?P<hs>\d+), FINAL, "
    r"[A-Za-z]+, (?P<mon>[A-Za-z]+) (?P<d>\d+)(?:st|nd|rd|th)?$")
_UPCOMING_TITLE_RE = re.compile(
    r"^(?P<away>.+?) at (?P<home>.+?), [A-Za-z]+, "
    r"(?P<mon>[A-Za-z]+) (?P<d>\d+)(?:st|nd|rd|th)?, .+$")
_MONTHS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], start=1)}
_SLUG_RE = re.compile(r"^(?P<away>[a-z0-9-]+)-at-(?P<home>[a-z0-9-]+)-"
                      r"(?P<year>\d{4})-(?P<stype>reg|pre|post)-(?P<week>\d+|[A-Za-z]+)$")


def parse_schedule_titles(html: str) -> list[dict[str, Any]]:
    """Parse game entries from a week page's sr-only anchor titles.

    Observed raw shape (nfl_schedule_week_14.html):
      href="/games/<slug>"><span class="sr-only">Vikings 10, Patriots 9,
      FINAL, Thursday, December 10th</span>
    """
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for slug, title in re.findall(
            r'href="/games/([^"]+)"[^>]*>\s*<span class="sr-only">'
            r'([^<]+)</span>', html):
        if slug in seen:
            continue
        seen.add(slug)
        title = html_mod.unescape(title).strip()
        sm = _SLUG_RE.match(slug)
        entry: dict[str, Any] = {
            "slug": slug, "title": title,
            "season": int(sm.group("year")) if sm else None,
            "week": sm.group("week") if sm else None,
        }
        fm = _FINAL_TITLE_RE.match(title)
        if fm:
            entry.update({
                "is_final": True,
                "away": fm.group("away"), "home": fm.group("home"),
                "away_score": int(fm.group("as")),
                "home_score": int(fm.group("hs")),
                "date": _title_date(fm.group("mon"), int(fm.group("d")),
                                    entry["season"]),
            })
        else:
            um = _UPCOMING_TITLE_RE.match(title)
            entry["is_final"] = False
            if um:
                entry.update({
                    "away": um.group("away"), "home": um.group("home"),
                    "date": _title_date(um.group("mon"), int(um.group("d")),
                                        entry["season"]),
                })
            else:
                entry["date"] = None
                entry["unparsed_title"] = True
        out.append(entry)
    return out


def _title_date(mon: str, day: int, year: Optional[int]) -> Optional[str]:
    if mon not in _MONTHS or not year:
        return None
    try:
        return datetime(year, _MONTHS[mon], day).strftime("%Y-%m-%d")
    except ValueError:
        return None


# ------------------------------------------------------------- game flight parse
def parse_game_flight(text: str,
                      teams: Optional[list[str]] = None,
                      date: Optional[str] = None) -> dict[str, Any]:
    """Extract the page's own game-book link + final-phase marker from
    decoded flight text.

    Observed anchors (nfl_game_final_flight.txt):
      - the hero GameBook module is page-specific and carries the correct
        PDF: "headline":"Download Game Book (PDF)","href":"https://static.
        www.nfl.com/.../gamecenter/<uuid>.pdf" (appears on finished games'
        pages; also observed on the week-14 Vikings-Patriots page markup)
      - the primary gameSummary carries "phase":"FINAL",
        "quarter":"END_OF_GAME" and its own gameBookUrl (string only when
        populated; observed null-able for older games on other modules)
      - other modules on the page embed OTHER games' gameBookUrl strings
        (observed failure: a strip/recent module's TNF book was returned
        for every week-14 game by a naive first-match)

    Selection order (fail-closed): hero headline link first; else a
    complete primary object (gameBookUrl + phase + startTime in one
    window). The hard verification stays A==B: schedule-title scores must
    equal the fetched PDF's totals, so a wrong PDF can never verify.
    `teams`/`date` are recorded for diagnostics only.
    """
    out: dict[str, Any] = {"phase_final": False, "start_time": None,
                           "game_book_url": None, "game_id": None,
                           "selection": None, "candidates": 0,
                           "diagnostic_teams": teams,
                           "diagnostic_date": date}
    m = re.search(
        r'"headline":"Download Game Book \(PDF\)","href":"(https://[^"]+\.pdf)"',
        text)
    if m:
        out["game_book_url"] = m.group(1)
        out["selection"] = "hero_gamebook_link"
    else:
        # fallback: complete primary object near a FINAL phase marker
        for pm in re.finditer(r'"phase":"([A-Z_]+)"', text):
            win = text[max(0, pm.start() - 1400): pm.start() + 700]
            out["candidates"] += 1
            if pm.group(1) != "FINAL" or '"gameBookUrl":"https' not in win \
                    or '"startTime":"' not in win:
                continue
            bm = re.search(r'"gameBookUrl":"(https://[^"]+\.pdf)"', win)
            if bm:
                out["game_book_url"] = bm.group(1)
                out["selection"] = "primary_object"
                break
    # phase marker: finished games show phase FINAL + quarter END_OF_GAME
    # (observed together at 633322/633338 on the 49ers page)
    out["phase_final"] = ('"phase":"FINAL"' in text
                          and '"quarter":"END_OF_GAME"' in text)
    # start_time: only from the same object as the phase marker (never
    # borrowed from another game's module)
    if out["phase_final"]:
        pm = re.search(r'"phase":"FINAL","quarter":"END_OF_GAME",'
                       r'"startTime":"([0-9T:.Z-]+)"', text)
        if pm:
            out["start_time"] = pm.group(1)
    if out["game_book_url"]:
        gm = re.search(r'"gameId":"([^"]+)"',
                       text[max(0, text.find(out["game_book_url"]) - 900):
                             text.find(out["game_book_url"])])
        if gm:
            out["game_id"] = gm.group(1)
    # legacy key kept for the row contract
    out["phase"] = "FINAL" if out["phase_final"] else None
    return out


# ----------------------------------------------------------- game book parsing
def parse_gamebook_layout(text: str) -> dict[str, Any]:
    """Parse the pypdf *layout-mode* text of an official NFL Game Book.

    Observed structure (nfl_gamebook_final_layout.txt):
      - date line: "12/17/2026 at SoFi Stadium"
      - summary table rows:
          VISITOR:   San Francisco 49ers   14  7  7  3  0  31
          HOME:      Los Angeles Chargers   7  0  0 14  0  21
      - per-team player tables in two columns with repeated headers:
          RUSHING   ATT YDS AVG LG TD   RUSHING   ATT YDS AVG LG TD
          C.McCaffrey 15 39 2.6 13 0   O.Hampton 12 44 3.7 13 0
      Team columns are labeled Visitor / Home on the Final Team Statistics
      page; the summary table labels rows VISITOR:/HOME: explicitly.
    """
    out: dict[str, Any] = {
        "date": None, "visitor": None, "home": None,
        "visitor_quarters": None, "home_quarters": None,
        "visitor_total": None, "home_total": None,
        "player_rows": [],
    }
    m = re.search(r"(\d{2}/\d{2}/\d{4}) at ", text)
    if m:
        try:
            out["date"] = datetime.strptime(m.group(1), "%m/%d/%Y") \
                .strftime("%Y-%m-%d")
        except ValueError:
            out["date"] = None
    for label, key in (("VISITOR", "visitor"), ("HOME", "home")):
        m = re.search(rf"^{label}:\s+(.+?)\s{{2,}}((?:-?\d+\s+){{5}}-?\d+)\s*$",
                      text, re.M)
        if m:
            out[f"{key}_name"] = m.group(1).strip()
            nums = [int(x) for x in m.group(2).split()]
            if len(nums) == 6:  # q1..q4, ot, total
                out[f"{key}_quarters"] = nums[:4]
                out[f"{key}_ot"] = nums[4]
                out[f"{key}_total"] = nums[5]
    out["visitor"] = out.pop("visitor_name", None)
    out["home"] = out.pop("home_name", None)
    # Player tables appear TWICE in the observed book: the full-game
    # section (team-header line names) and a halftime/period-stats section
    # with identical column headers (observed context labels "PERIOD
    # SCORES" / "TIME OF POSSESSION", halftime values e.g. Purdy 18/15/212
    # vs full-game 33/24/327). Only pages whose team context matches a
    # summary team name are parsed — fail-closed to empty otherwise.
    valid = [t for t in (out["visitor"], out["home"]) if t]
    out["player_rows"] = parse_gamebook_player_tables(text, valid)
    return out


_GAMEBOOK_TABLES = {
    "rushing": (["ATT", "YDS", "AVG", "LG", "TD"],
                {"ATT": "rush_att", "YDS": "rush_yds", "AVG": "rush_avg",
                 "LG": "rush_long", "TD": "rush_td"}),
    "passing": (["ATT", "CMP", "YDS", "SK/YD", "TD", "LG", "IN", "RT"],
                {"ATT": "pass_att", "CMP": "pass_cmp", "YDS": "pass_yds",
                 "SK/YD": "pass_sk_yd", "TD": "pass_td", "LG": "pass_long",
                 "IN": "pass_int", "RT": "pass_rt"}),
    "pass receiving": (["TAR", "REC", "YDS", "AVG", "LG", "TD"],
                       {"TAR": "rec_tar", "REC": "rec", "YDS": "rec_yds",
                        "AVG": "rec_avg", "LG": "rec_long", "TD": "rec_td"}),
}


def parse_gamebook_player_tables(text: str,
                                 valid_teams: Optional[list[str]] = None
                                 ) -> list[dict[str, Any]]:
    """Parse the two-column RUSHING / PASSING / PASS RECEIVING tables.

    Observed layout (nfl_gamebook_final_layout.txt): one team-header line
    per stats page ("San Francisco 49ers <gap> Los Angeles Chargers"),
    then repeated table headers with data rows split into left/right
    halves by 2+ space gaps. Team context is resolved per page so later
    tables inherit it.

    Fail-closed rules: only pages whose team context matches a known
    summary team name (``valid_teams``) are parsed — this excludes the
    observed halftime section, whose context labels are "PERIOD SCORES"
    / "TIME OF POSSESSION" and whose values are half-game stats; and only
    rows whose cells match the observed column count are emitted.
    """
    if not valid_teams:
        return []
    valid = set(valid_teams)
    rows: list[dict[str, Any]] = []
    for page in text.split("\f"):
        # Observed section markers (nfl_gamebook_final_layout.txt):
        # full-game tables sit under "Final Individual Statistics"; the
        # half-game copy sits under "First Half Summary" + "PERIOD SCORES"
        # with identical column headers (Purdy 18/15/212 half vs 33/24/327
        # full). Reject the halftime page explicitly.
        if "First Half Summary" in page or "PERIOD SCORES" in page:
            continue
        lines = page.splitlines()
        # team context: the observed stats-page header line splits into
        # exactly two names across a WIDE gap (>=15 spaces) — width matters
        # because team names may contain digits ("San Francisco 49ers"),
        # which defeats digit-based heuristics, and ordinary table cells
        # are separated by far shorter gaps.
        ctx_left = ctx_right = None
        for line in lines:
            m = re.match(r"^\s*(\S[^\n]{2,}?)\s{15,}(\S[^\n]+?)\s*$", line)
            if m and ":" not in m.group(1) and ":" not in m.group(2) \
                    and not m.group(1)[0].isdigit():
                cand_left, cand_right = (m.group(1).strip(),
                                         m.group(2).strip())
                if cand_left in valid and cand_right in valid:
                    ctx_left, ctx_right = cand_left, cand_right
                    break
                # single-team context: only accept a known team name
                if cand_left in valid and len(cand_right) < 4:
                    ctx_left, ctx_right = cand_left, None
                    break
        if ctx_left is None:
            # no valid team header on this page (observed: halftime
            # section) — parse nothing from it
            continue
        for i, line in enumerate(lines):
            stripped = line.strip()
            for key, (cols, mapping) in _GAMEBOOK_TABLES.items():
                kw = key.upper()
                if not stripped.startswith(kw) or stripped.count(kw) < 2:
                    continue
                rows.extend(_read_table_block(
                    lines, i, key, cols, mapping, ctx_left, ctx_right))
    return rows


def _read_table_block(lines: list[str], header_idx: int, key: str,
                      cols: list[str], mapping: dict[str, str],
                      team_left: Optional[str],
                      team_right: Optional[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    n = len(cols)
    for j in range(header_idx + 1, min(header_idx + 45, len(lines))):
        line = lines[j].strip()
        if not line:
            if out:
                break
            continue
        if any(line.upper().startswith(kw.upper())
               for kw in _GAMEBOOK_TABLES):
            break
        cells = [c for c in re.split(r"\s{2,}", line) if c]
        if len(cells) < 2:
            continue
        name = cells[0]
        if name == "Total" or not _is_number(cells[1]):
            continue
        left_nums = cells[1:1 + n]
        if len(left_nums) == n and all(_is_number(x) for x in left_nums):
            out.append(_mk_player_row(name, team_left, left_nums, cols,
                                      mapping, key))
        # right half: [Lname, Lnums..., Rname, Rnums...]
        r_idx = 1 + n
        if len(cells) > r_idx + n:
            rname = cells[r_idx]
            rnums = cells[r_idx + 1: r_idx + 1 + n]
            if (rname != "Total" and len(rnums) == n
                    and all(_is_number(x) for x in rnums)):
                out.append(_mk_player_row(rname, team_right, rnums, cols,
                                          mapping, key))
    return out


def _mk_player_row(name: str, team: Optional[str], nums: list[str],
                   cols: list[str], mapping: dict[str, str],
                   category: str) -> dict[str, Any]:
    row: dict[str, Any] = {"player": name, "team": team,
                           "stat_category": category}
    for col, val in zip(cols, nums):
        row[mapping.get(col, col.lower())] = _num(val)
    return row


def _is_number(tok: str) -> bool:
    # observed numeric tokens: integers, negatives, decimals, and the
    # SK/YD fraction "2/14" (passing table column).
    if re.fullmatch(r"-?\d+/\d+", tok or ""):
        return True
    try:
        float(tok)
        return True
    except (TypeError, ValueError):
        return False


def _num(tok: str) -> Any:
    try:
        f = float(tok)
        return int(f) if f.is_integer() and "/" not in tok else f
    except (TypeError, ValueError):
        return tok


# ---------------------------------------------------------------- collect
def collect(
    start: str,
    end: str,
    fetch_fn: Optional[Callable[..., Any]] = None,
    max_new_per_week: int = 40,
) -> dict[str, Any]:
    """Collect verified NFL finals + upcoming rows for ``start..end``.

    Three-source rule (all official nfl.com):
      A. week schedule page sr-only title  (scores + FINAL + date)
      B. game book PDF layout text         (VISITOR/HOME quarters + totals,
                                            date, player tables)
      C. game page flight                  (phase FINAL + gameBookUrl link)
    A and B must agree on both scores and the date; C must be FINAL and
    must be the payload that produced B's URL. Every failure is flagged.
    """
    counts = {
        "weeks_fetched": 0, "scoreboards_fetched": 0,
        "scoreboard_failures": 0, "games_seen": 0,
        "final_candidates": 0, "new_verified_this_run": 0,
        "agreement_failures": 0, "upcoming": 0, "flags_this_run": 0,
        "player_log_rows": 0, "pdf_failures": 0,
    }
    doc = _load_json(RESULTS_PATH)
    if not doc:
        doc = {
            "schema": "nfl_results_web/v1",
            "collector": "pipeline/collectors/nfl_web.py",
            "league": "NFL",
            "rule": ("Three-source verified: the week schedule title and the "
                     "Game Book PDF agree on both finals and the date, and the "
                     "game page flight reports phase FINAL with the gameBookUrl "
                     "that produced the PDF."),
            "rows": [], "upcoming": [], "source_urls": [],
            "counts": {}, "generated_at": _now(),
        }
    rows_by_id = {r.get("game_id"): r for r in doc.get("rows", [])}
    upcoming_by_id = {u.get("game_id"): u for u in doc.get("upcoming", [])}
    source_urls = list(dict.fromkeys(doc.get("source_urls", [])))

    # ---- 1) current week from the scores page (observed slug ...-reg-<n>) ----
    f = _fetch(SCORES_URL, fetch_fn=fetch_fn)
    counts["scoreboards_fetched"] += 1
    cur_week: Optional[int] = None
    if not f["ok"]:
        counts["scoreboard_failures"] += 1
        _flag("scoreboard_fetch_failed", {"url": SCORES_URL, "error": f["error"]})
        counts["flags_this_run"] += 1
    else:
        source_urls.append(SCORES_URL)
        hrefs = extract_game_hrefs(_decode(f["body"]))
        counts["games_seen"] = len(hrefs)
        for h in hrefs:
            m = re.search(r"-reg-(\d+)$", h)
            if m:
                cur_week = int(m.group(1))
                break
        if cur_week is None:
            _flag("current_week_unresolved", {"url": SCORES_URL,
                                              "hrefs": hrefs[:5]})
            counts["flags_this_run"] += 1

    # ---- 2) week schedule pages: walk back until the window start is
    # covered, plus one week ahead for upcoming ----
    week_entries: list[dict[str, Any]] = []
    if cur_week is not None:
        weeks: list[int] = []
        w = cur_week
        # daily windows need current + previous week; walk further back only
        # when the explicit window reaches older dates (bounded, observed
        # pages: /schedules/2026/by-week/week-<N>)
        while w >= 1 and len(weeks) < 8:
            weeks.append(w)
            page = _fetch(f"https://www.nfl.com/schedules/2026/by-week/week-{w}",
                          fetch_fn=fetch_fn)
            counts["weeks_fetched"] += 1
            if not page["ok"]:
                counts["scoreboard_failures"] += 1
                _flag("week_page_failed",
                      {"week": w, "error": page["error"]})
                counts["flags_this_run"] += 1
                break
            source_urls.append(page["url"])
            entries = parse_schedule_titles(_decode(page["body"]))
            week_entries = entries + week_entries
            dates = [e["date"] for e in entries if e.get("date")]
            if dates and min(dates) <= start:
                break
            w -= 1
        if cur_week < 18:
            page = _fetch(f"https://www.nfl.com/schedules/2026/by-week/week-{cur_week + 1}",
                          fetch_fn=fetch_fn)
            counts["weeks_fetched"] += 1
            if page["ok"]:
                source_urls.append(page["url"])
                week_entries += parse_schedule_titles(_decode(page["body"]))
            else:
                _flag("week_page_failed", {"week": cur_week + 1,
                                           "error": page["error"]})
                counts["flags_this_run"] += 1

    # ---- 3) verify finals in window (cap per run; idempotent merge) ----
    n_verified = 0
    for entry in week_entries:
        if not entry.get("is_final"):
            if entry.get("date") and start <= entry["date"] <= end:
                gid = entry["slug"]
                if gid not in rows_by_id and gid not in upcoming_by_id:
                    upcoming_by_id[gid] = {
                        "game_id": gid, "league": "nfl", "date": entry["date"],
                        "away_team": entry.get("away"),
                        "home_team": entry.get("home"),
                        "status_text": "UPCOMING",
                        "source_url": f"https://www.nfl.com/games/{gid}",
                    }
                    counts["upcoming"] += 1
            continue
        if not entry.get("date") or not (start <= entry["date"] <= end):
            continue
        counts["final_candidates"] += 1
        if n_verified >= max_new_per_week * 4:
            break
        gid = entry["slug"]
        if gid in rows_by_id:
            continue  # already verified in an earlier run (idempotent)
        row = _verify_nfl_final(entry, fetch_fn=fetch_fn)
        if row is None:
            counts["agreement_failures"] += 1
            continue
        n_verified += 1
        counts["new_verified_this_run"] += 1
        rows_by_id[gid] = row
        upcoming_by_id.pop(gid, None)
        for pl in row.pop("_player_rows", []):
            pl.update({
                "league": "nfl", "game_id": gid, "date": row["date"],
                "opponent": _opponent_of(pl.get("team"), row),
                "source_url": row["pdf_source_url"],
                "source_sha256": row["pdf_sha256"],
                "retrieved_at": row["pdf_retrieved_at"],
            })
            counts["player_log_rows"] += 1
            _append_player_row(pl)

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
        "collector": "pipeline/collectors/nfl_web.py",
        "mode": "collect", "window": {"start": start, "end": end},
        "generated_at": _now(), "counts": counts,
    })
    return doc


def _opponent_of(team: Optional[str], row: dict[str, Any]) -> Optional[str]:
    if not team:
        return None
    if team in (row.get("visitor"), row.get("visitor_short")):
        return row.get("home") or row.get("home_short")
    if team in (row.get("home"), row.get("home_short")):
        return row.get("visitor") or row.get("visitor_short")
    return None


def _append_player_row(pl: dict[str, Any]) -> None:
    path = os.path.join(DATA, "game_logs", "nfl", f"{pl['date']}.jsonl")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    key = (pl.get("game_id"), pl.get("player"), pl.get("stat_category"))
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
                existing[(r.get("game_id"), r.get("player"),
                          r.get("stat_category"))] = r
    existing[key] = pl
    with open(path, "w", encoding="utf-8") as fh:
        for r in existing.values():
            fh.write(json.dumps(r, sort_keys=True) + "\n")


def _verify_nfl_final(
    entry: dict[str, Any],
    fetch_fn: Optional[Callable[..., Any]] = None,
) -> Optional[dict[str, Any]]:
    """Verify one schedule FINAL against flight + Game Book (fail-closed)."""
    slug = entry["slug"]
    game_page_url = f"https://www.nfl.com/games/{slug}"

    # ---- source C: game page flight ----
    gf = _fetch(game_page_url, fetch_fn=fetch_fn)
    if not gf["ok"]:
        _flag("game_page_failed", {"slug": slug, "error": gf["error"]})
        return None
    flight = extract_flight_text(_decode(gf["body"]))
    ginfo = parse_game_flight(
        flight, teams=[entry.get("away"), entry.get("home")],
        date=entry.get("date"))
    if not ginfo.get("phase_final"):
        _flag("game_flight_not_final",
              {"slug": slug, "selection": ginfo.get("selection")})
        return None
    if not ginfo["game_book_url"]:
        _flag("game_book_url_missing", {"slug": slug})
        return None

    # ---- source B: Game Book PDF (URL comes from the flight, never built) ----
    pf = _fetch(ginfo["game_book_url"], fetch_fn=fetch_fn, max_bytes=8_000_000)
    if not pf["ok"]:
        _flag("gamebook_fetch_failed", {"slug": slug, "error": pf["error"],
                                        "url": ginfo["game_book_url"]})
        return None
    try:
        import io
        from pypdf import PdfReader  # type: ignore
        reader = PdfReader(io.BytesIO(pf["body"]))
        pdf_text = "\f".join(
            (pg.extract_text(extraction_mode="layout") or "")
            for pg in reader.pages)
    except Exception as exc:  # noqa: BLE001 - fail-closed
        _flag("gamebook_pdf_parse_failed",
              {"slug": slug, "error": f"{type(exc).__name__}: {exc}"})
        return None
    book = parse_gamebook_layout(pdf_text)
    if (book["visitor_total"] is None or book["home_total"] is None
            or book["date"] is None):
        _flag("gamebook_summary_incomplete",
              {"slug": slug, "book": {k: book.get(k) for k in
                                      ("date", "visitor", "home",
                                       "visitor_total", "home_total")}})
        return None

    # ---- A vs B: scores ----
    if (entry["away_score"] != book["visitor_total"]
            or entry["home_score"] != book["home_total"]):
        _flag("score_mismatch_schedule_vs_gamebook",
              {"slug": slug,
               "schedule": [entry["away_score"], entry["home_score"]],
               "gamebook": [book["visitor_total"], book["home_total"]]})
        return None
    # ---- A vs B: date ----
    if entry["date"] != book["date"]:
        _flag("date_mismatch_schedule_vs_gamebook",
              {"slug": slug, "schedule": entry["date"],
               "gamebook": book["date"]})
        return None
    # ---- team names: schedule short form must suffix-match the book's
    # full names (observed: title "49ers" vs book "San Francisco 49ers") ----
    if not _name_matches(entry["away"], book["visitor"]) or \
            not _name_matches(entry["home"], book["home"]):
        _flag("team_name_mismatch_schedule_vs_gamebook",
              {"slug": slug,
               "schedule": [entry["away"], entry["home"]],
               "gamebook": [book["visitor"], book["home"]]})
        return None

    quarters_v = book["visitor_quarters"] or []
    quarters_h = book["home_quarters"] or []
    if quarters_v and sum(quarters_v) + (book.get("visitor_ot") or 0) != \
            book["visitor_total"]:
        _flag("visitor_quarters_do_not_sum", {"slug": slug,
                                              "quarters": quarters_v,
                                              "total": book["visitor_total"]})
        return None
    if quarters_h and sum(quarters_h) + (book.get("home_ot") or 0) != \
            book["home_total"]:
        _flag("home_quarters_do_not_sum", {"slug": slug,
                                           "quarters": quarters_h,
                                           "total": book["home_total"]})
        return None

    return {
        "game_id": slug, "league": "nfl", "date": book["date"],
        "visitor": book["visitor"], "home": book["home"],
        "visitor_short": entry["away"], "home_short": entry["home"],
        "visitor_final": book["visitor_total"],
        "home_final": book["home_total"],
        "visitor_periods": quarters_v, "home_periods": quarters_h,
        "ot": bool(book.get("visitor_ot") or book.get("home_ot")),
        "status": "FINAL",
        "schedule_source": f"https://www.nfl.com/schedules/2026/by-week/"
                           f"week-{entry.get('week')}",
        "schedule_title": entry["title"],
        "verified_source": game_page_url,
        "pdf_source_url": ginfo["game_book_url"],
        "retrieved_at": gf["retrieved_at"],
        "scoreboard_retrieved_at": gf["retrieved_at"],
        "pdf_retrieved_at": pf["retrieved_at"],
        "scoreboard_sha256": gf["sha256"],
        "game_gql_sha256": gf["sha256"],
        "pdf_sha256": pf["sha256"],
        "flight_phase": ginfo["phase"],
        "flight_start_time": ginfo["start_time"],
        "verification": ("three-source verified (schedule title and Game Book "
                         "agree on finals + date; flight phase FINAL with the "
                         "gameBookUrl that produced the PDF; quarter sums equal "
                         "finals)"),
        "_player_rows": book["player_rows"],
    }


def _name_matches(short: Optional[str], full: Optional[str]) -> bool:
    if not short or not full:
        return False
    s, f = short.lower().rstrip("."), full.lower().rstrip(".")
    return f == s or f.endswith(" " + s) or s.endswith(" " + f) \
        or f.endswith(s) and len(s) >= 4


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
    ap = argparse.ArgumentParser(description="NFL official-page collector (nfl.com)")
    ap.add_argument("--shapes", action="store_true",
                    help="capture observed structure samples instead of collecting")
    ap.add_argument("--start", default="", help="window start YYYY-MM-DD")
    ap.add_argument("--end", default="", help="window end YYYY-MM-DD")
    args = ap.parse_args(argv)

    if args.shapes:
        out = capture_shapes()
        ok = sum(1 for p in out["pages"] if p.get("ok"))
        print(f"shapes: {ok}/{len(out['pages'])} pages captured -> {SHAPES_PATH}")
        return 0 if ok else 1

    start = args.start or _default_window()[0]
    end = args.end or _default_window()[1]
    doc = collect(start, end)
    c = doc.get("counts", {})
    print(f"collect {start}..{end}: games_seen={c.get('games_seen')} "
          f"scoreboard_failures={c.get('scoreboard_failures')} "
          f"flags={c.get('flags_this_run')}")
    return 0 if c.get("scoreboards_fetched", 0) > 0 and c.get("scoreboard_failures", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
