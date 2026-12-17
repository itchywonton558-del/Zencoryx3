#!/usr/bin/env python3
"""Propose DK_EVENT_MAP rows from committed captures (both sides observed).

The map only ever gains rows where BOTH sides appear in raw captures committed
to data/demo_exec/:
  * Kalshi side  — GET /events (capture_kxnbagame|kxnflgame|kxncaafgame_*.json):
    event_ticker, title, market suffix team codes.
  * DK side      — r.jina.ai render of a league/week page (capture_dk_*.md):
    /event/<slug>/<id> URLs and the two team-anchor lines around each game.

Matching is fail-closed:
  * team code must equal the anchor's first word or extend it (GSW ~ "GS");
  * exactly one DK event may match a Kalshi event (0 or >1 -> skipped);
  * events already present in relay/api/dk_event_map.json are skipped;
  * nothing is written to the map — output is a proposal file for review.

Usage:
  python scripts/dk_map_pair.py [--kalshi FILE] [--dk FILE] [--out FILE]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime, timezone

EXEC_DIR = os.path.join("data", "demo_exec")
MAP_PATH = os.path.join("relay", "api", "dk_event_map.json")

EVENT_LINK_RE = re.compile(
    r"^(?P<head>.*?)\]\(https://sportsbook\.draftkings\.com/event/"
    r"(?P<slug>[^/]+)/(?P<eid>\d+)\)\s*$"
)


def newest(pattern: str) -> str | None:
    hits = sorted(glob.glob(os.path.join(EXEC_DIR, pattern)))
    return hits[-1] if hits else None


def dk_events(md_path: str) -> list[dict]:
    """Extract (slug, id, away_anchor, home_anchor) per DK event on a page."""
    lines = open(md_path, encoding="utf-8").read().splitlines()
    seen: dict[tuple[str, str], dict] = {}
    order: list[tuple[str, str]] = []
    for line in lines:
        m = EVENT_LINK_RE.match(line.strip())
        if not m:
            continue
        key = (m.group("slug"), m.group("eid"))
        head = m.group("head")
        # anchor = text after the last ')' of the image markdown, else raw head
        anchor = head.rsplit(")", 1)[-1].strip() if ")" in head else head.strip()
        anchor = re.sub(r"^\[!\[Image \d+: .*?\]\([^)]*\)", "", head).strip()
        anchor = anchor.lstrip("[")
        if key not in seen:
            seen[key] = {"slug": key[0], "event_id": key[1], "anchors": []}
            order.append(key)
        if anchor and anchor not in seen[key]["anchors"]:
            seen[key]["anchors"].append(anchor)
    out = []
    for key in order:
        rec = seen[key]
        if len(rec["anchors"]) >= 2:
            rec["away_anchor"], rec["home_anchor"] = rec["anchors"][0], rec["anchors"][1]
            out.append(rec)
    return out


def kalshi_events(path: str) -> list[dict]:
    data = json.load(open(path, encoding="utf-8"))
    out = []
    for e in data.get("events", []):
        codes = []
        for m in e.get("markets") or []:
            suffix = m.get("ticker", "").rsplit("-", 1)
            if len(suffix) == 2 and suffix[1] and suffix[1] not in codes:
                codes.append(suffix[1])
        if len(codes) != 2:
            continue
        # Ticker carries YY<MON><DD><AWAY><HOME> (observed: 26DEC18 = 7 chars,
        # zero-padded day); split with the observed market-suffix codes.
        body = e["event_ticker"].split("-", 1)[1]  # e.g. 26DEC18GSWTOR
        m = re.match(r"^(\d{2})(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)(\d{2})(.+)$", body)
        if not m:
            continue
        date_part = body[:7]
        teams = m.group(4)
        away = home = None
        for c in codes:
            if teams.startswith(c) and teams[len(c):] in codes:
                away, home = c, teams[len(c):]
                break
        if not away:
            continue
        title = e.get("title") or ""
        out.append({
            "kalshi_event": e["event_ticker"],
            "date": _iso_date(date_part),
            "title": title,
            "away": away,
            "home": home,
        })
    return out


def _iso_date(date_part: str) -> str:
    # date_part like "26DEC18"
    yy, mon, dd = date_part[:2], date_part[2:5], date_part[5:7]
    months = {m: i + 1 for i, m in enumerate(
        ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"])}
    return f"20{yy}-{months[mon]:02d}-{int(dd):02d}"


def code_matches(code: str, anchor_first_word: str) -> bool:
    """GSW ~ 'GS' (anchor extends the code's prefix), exact otherwise."""
    if not anchor_first_word:
        return False
    return code == anchor_first_word or code.startswith(anchor_first_word)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kalshi", default=None)
    ap.add_argument("--dk", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    kalshi_paths = [args.kalshi] if args.kalshi else sorted(
        p for p in (
            newest("capture_kxnbagame_*.json"),
            newest("capture_kxnflgame_*.json"),
            newest("capture_kxncaafgame_*.json"),
        ) if p
    )
    nfl_path = args.dk or newest("capture_dk_nfl_*.md")
    nba_path = newest("capture_dk_nba_*.md")
    if not kalshi_paths:
        print("no Kalshi capture found", file=sys.stderr)
        return 1

    existing = set()
    if os.path.exists(MAP_PATH):
        existing = {r["kalshi_event"] for r in json.load(open(MAP_PATH))["rows"]}

    dk_pages = []
    for p in (nfl_path, nba_path):
        if p and os.path.exists(p):
            dk_pages.append((p, dk_events(p)))

    k_events = []
    for kp in kalshi_paths:
        for ke in kalshi_events(kp):
            ke["_src"] = kp
            k_events.append(ke)
    proposals = []
    skipped = []
    for ke in k_events:
        if ke["kalshi_event"] in existing:
            continue
        matches = []
        for page, events in dk_pages:
            for de in events:
                if len(de.get("anchors", [])) < 2:
                    continue
                dk_c1 = de["away_anchor"].split()[0]
                dk_c2 = de["home_anchor"].split()[0]
                if (code_matches(ke["away"], dk_c1)
                        and code_matches(ke["home"], dk_c2)):
                    matches.append((page, de))
        if len(matches) == 1:
            page, de = matches[0]
            league = "NBA" if ke["kalshi_event"].startswith("KXNBAGAME") else (
                "NFL" if ke["kalshi_event"].startswith("KXNFLGAME") else "OTHER")
            proposals.append({
                "league": league,
                "date": ke["date"],
                "kalshi_event": ke["kalshi_event"],
                "dk_event_id": de["event_id"],
                "dk_slug": de["slug"],
                "away": ke["away"],
                "home": ke["home"],
                "dk_away_anchor": de["away_anchor"],
                "dk_home_anchor": de["home_anchor"],
                "kalshi_source": f"events?series_ticker=KX{league}GAME",
                "dk_source": os.path.basename(page),
                "observed_in": [ke["_src"], page],
                "proposed_by": "scripts/dk_map_pair.py",
            })
        else:
            skipped.append((ke["kalshi_event"],
                            "no_dk_match" if not matches else f"ambiguous:{len(matches)}"))

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%MZ")
    out_path = args.out or os.path.join(EXEC_DIR, f"map_proposal_{stamp}.json")
    payload = {
        "generated_at": stamp,
        "kalshi_captures": kalshi_paths,
        "dk_captures": [p for p, _ in dk_pages],
        "existing_map_rows": len(existing),
        "proposals": proposals,
        "skipped": skipped,
        "_comment": "PROPOSAL ONLY — add rows to relay/api/dk_event_map.json + "
                    "supabase/functions/zencoryx3-demo/map.ts only after review; "
                    "both sides above were observed in the listed captures.",
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    json.dump(payload, open(out_path, "w"), indent=1)
    for r in proposals:
        print(f"PROPOSE {r['kalshi_event']:32s} -> {r['dk_slug']}/{r['dk_event_id']} "
              f"({r['dk_away_anchor']} vs {r['dk_home_anchor']})")
    print(f"proposals={len(proposals)} skipped={len(skipped)} -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
