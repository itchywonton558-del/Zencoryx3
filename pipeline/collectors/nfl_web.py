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


# ------------------------------------------------------------------- collect (skeleton)
def collect(
    start: str,
    end: str,
    fetch_fn: Optional[Callable[..., Any]] = None,
) -> dict[str, Any]:
    """Collect verified NFL finals + upcoming rows for ``start..end``.

    The scoreboard parser is written from the committed shapes capture; until
    it is confirmed against raw markup this function fails closed: any missing
    structure is flagged and no row is written.
    """
    f = _fetch(SCORES_URL, fetch_fn=fetch_fn)
    counts = {
        "scoreboards_fetched": 0, "scoreboard_failures": 0,
        "games_seen": 0, "final_candidates": 0, "new_verified_this_run": 0,
        "agreement_failures": 0, "upcoming": 0, "flags_this_run": 0,
        "player_log_rows": 0,
    }
    doc = _load_json(RESULTS_PATH)
    if not doc:
        doc = {
            "schema": "nfl_results_web/v1",
            "collector": "pipeline/collectors/nfl_web.py",
            "league": "NFL",
            "rule": ("Two-source verified: the /scores/ page and an independent "
                     "official nfl.com payload agree on state and scores."),
            "rows": [], "upcoming": [], "source_urls": [],
            "counts": {}, "generated_at": _now(),
        }
    counts["scoreboards_fetched"] += 1
    if not f["ok"]:
        counts["scoreboard_failures"] += 1
        _flag("scoreboard_fetch_failed", {"url": SCORES_URL, "error": f["error"]})
        counts["flags_this_run"] += 1
    else:
        html = _decode(f["body"])
        hrefs = extract_game_hrefs(html)
        counts["games_seen"] = len(hrefs)
        if not hrefs:
            _flag("scoreboard_no_game_hrefs", {"url": SCORES_URL,
                                               "sha256": f["sha256"]})
            counts["flags_this_run"] += 1

    doc["counts"] = counts
    doc["generated_at"] = _now()
    _write_json(RESULTS_PATH, doc)
    _write_json(STATUS_PATH, {
        "collector": "pipeline/collectors/nfl_web.py",
        "mode": "collect", "window": {"start": start, "end": end},
        "generated_at": _now(), "counts": counts,
    })
    return doc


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
