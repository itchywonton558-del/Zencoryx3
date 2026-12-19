#!/usr/bin/env python3
"""Build docs/data/players.json — the player-level receipts document (suggestion S14).

One record per player, joining only committed, source-stamped observations:

  * data/game_logs/<league>/*.jsonl          OBSERVED official box scores, every row with
                                             its own box-score URL + payload sha256
  * data/injuries/nba/reports.jsonl (+ the
    stored official PDF text revisions)      OBSERVED NBA injury-report revisions, each
                                             entry linked to the official PDF it came from
  * docs/data/props_9of10.json               the live prop markets on the slate and the
                                             published PROJECTION columns for them
  * docs/data/kalshi_sports.json             the LIVE demo capture: recorded price×time
                                             history, order-book depth and >= $0.10 jumps

Hard rules, all enforced here and re-checked by --check:

  * Nothing is inferred.  A player the official logs cannot resolve unambiguously is
    published with a reason and no rows; a missing cell stays null.
  * Every game-log row and every injury-timeline entry carries the official URL it was
    taken from; the URL host is validated against that league's official host.
  * No DraftKings price exists anywhere in this document (F-02 / IRR-DK-ODDS stays open).
    The page is a reference/receipts surface: it publishes no pick and no bet, and the
    projection and bet surfaces are left untouched.
  * A capture that is not data_class LIVE contributes no prices.

Run:  python3 scripts/build_player_pages.py                   # write the document
      python3 scripts/build_player_pages.py --check           # validate in memory
      python3 scripts/build_player_pages.py --check-committed # verify committed hashes
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import importlib.util
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from pipeline.collectors.nba_web import parse_injury_text  # noqa: E402

OUT = os.path.join(ROOT, "docs", "data", "players.json")
PROPS_PATH = os.path.join(ROOT, "docs", "data", "props_9of10.json")
CAPTURE_PATH = os.path.join(ROOT, "docs", "data", "kalshi_sports.json")
LOGS_DIR = os.path.join(ROOT, "data", "game_logs")
INJURY_INDEX = os.path.join(ROOT, "data", "injuries", "nba", "reports.jsonl")
MORNING_CHECK = os.path.join(ROOT, "scripts", "morning_props_check.py")

KALSHI_DEMO_BASE = "https://external-api.demo.kalshi.co/trade-api/v2"

# Official hosts a published source link may point at, per league directory.
OFFICIAL_HOSTS = {
    "nba": ("www.nba.com",),
    "nfl": ("static.www.nfl.com",),
    "ncaaf": ("sdataprod.ncaa.com",),
    "ncaab_m": ("sdataprod.ncaa.com",),
    "ncaab_w": ("sdataprod.ncaa.com",),
}
INJURY_PDF_HOSTS = ("ak-static.cms.nba.com",)

LEAGUE_LABEL = {
    "nba": "NBA",
    "nfl": "NFL",
    "ncaaf": "NCAAF",
    "ncaab_m": "NCAAB-M",
    "ncaab_w": "NCAAB-W",
}
LEAGUE_SITE = {"nba": "nba", "nfl": "nfl", "ncaaf": "ncaaf", "ncaab_m": "ncaab", "ncaab_w": "ncaawb"}

# Observed box-score fields kept per league.  Only fields actually present on the row
# are emitted — a field the league's box score does not carry stays absent, never zero.
NBA_FIELDS = (
    "minutes", "points", "rebounds", "assists", "steals", "blocks",
    "fg3_made", "fg3_attempted", "fg_made", "fg_attempted", "ft_made", "ft_attempted",
    "turnovers",
)
NFL_FIELDS = (
    "stat_category", "rec", "rec_tar", "rec_yds", "rec_td", "rec_long",
    "rush_att", "rush_yds", "rush_td", "rush_long",
    "pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int",
)
NCAAF_FIELDS = (
    "stat_category", "receptions", "receiving_yards", "receiving_tds",
    "rushing_attempts", "rushing_yards", "rushing_tds",
    "passing_completions", "passing_attempts", "passing_yards", "passing_tds", "passing_ints",
)
NCAAB_FIELDS = (
    "minutes", "points", "rebounds", "assists", "steals", "blocks",
    "three_made", "three_attempted", "fg_made", "fg_attempted", "ft_made", "ft_attempted",
    "turnovers", "starter", "position",
)
LEAGUE_FIELDS = {
    "nba": NBA_FIELDS, "nfl": NFL_FIELDS, "ncaaf": NCAAF_FIELDS,
    "ncaab_m": NCAAB_FIELDS, "ncaab_w": NCAAB_FIELDS,
}
# Leagues whose box scores carry minutes (a minutes trend is computed only there).
MINUTES_LEAGUES = ("nba", "ncaab_m", "ncaab_w")

PROP_ROW_FIELDS = (
    "ticker", "series_ticker", "title", "event_ticker", "close_time",
    "yes_bid", "yes_ask", "spread", "yes_bid_size", "yes_ask_size",
    "volume", "open_interest", "source_url", "strike_source_url",
    "stat", "stat_phrase", "threshold", "line_definition",
    "games_logged", "games_season", "clears_last_n", "clear_rate_last10", "nine_of_ten",
    "model_e1", "model_e1_wilson_low", "model_e2", "estimator_disagreement",
    "price_context", "conservative_p", "edge_vs_ask", "edge_vs_mid",
    "breakeven_p_with_fee", "verdict", "reasons", "availability",
)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_morning_check():
    spec = importlib.util.spec_from_file_location("morning_props_check", MORNING_CHECK)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def input_fingerprints(
    props_path: str = PROPS_PATH,
    capture_path: str = CAPTURE_PATH,
    logs_dir: str = LOGS_DIR,
    injury_index: str = INJURY_INDEX,
) -> dict[str, Any]:
    """Content hashes of every recorded input, so the committed document can prove
    which snapshot of the data it describes (same idea as scripts/build_time_price.py)."""
    fp: dict[str, Any] = {
        "props_9of10": None, "kalshi_sports": None, "injury_index": None,
        "injury_texts": None, "game_logs": None, "game_log_files": 0,
    }
    if os.path.exists(props_path):
        fp["props_9of10"] = _sha256_file(props_path)
    if os.path.exists(capture_path):
        fp["kalshi_sports"] = _sha256_file(capture_path)
    if os.path.exists(injury_index):
        fp["injury_index"] = _sha256_file(injury_index)
        h = hashlib.sha256()
        for line in open(injury_index, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            text_path = rec.get("text_path")
            if not text_path:
                continue
            full = os.path.join(ROOT, text_path)
            if os.path.exists(full):
                h.update(rec.get("filename", text_path).encode("utf-8"))
                h.update(_sha256_file(full).encode("utf-8"))
        fp["injury_texts"] = h.hexdigest()
    if os.path.isdir(logs_dir):
        h = hashlib.sha256()
        files = sorted(glob.glob(os.path.join(logs_dir, "*", "*.jsonl")))
        for path in files:
            rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
            h.update(rel.encode("utf-8"))
            h.update(_sha256_file(path).encode("utf-8"))
        fp["game_logs"] = h.hexdigest()
        fp["game_log_files"] = len(files)
    return fp


def load_game_logs(logs_dir: str = LOGS_DIR) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not os.path.isdir(logs_dir):
        return rows
    for league in sorted(os.listdir(logs_dir)):
        d = os.path.join(logs_dir, league)
        if not os.path.isdir(d):
            continue
        for path in sorted(glob.glob(os.path.join(d, "*.jsonl"))):
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    row = json.loads(line)
                    row["_league_dir"] = league
                    rows.append(row)
    return rows


def flip_name(name: str) -> str:
    """Injury PDFs print 'Last, First'; game logs print 'First Last'."""
    if "," in name:
        last, first = [x.strip() for x in name.split(",", 1)]
        return f"{first} {last}".strip()
    return name.strip()


def slug_for(league_dir: str, name: str) -> str:
    base = "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-")
    while "--" in base:
        base = base.replace("--", "-")
    return f"{league_dir}-{base}"


def build_injury_timelines(injury_index: str = INJURY_INDEX):
    """Per-player runs of identical status across the stored official report revisions.

    Each revision's parsed rows are recomputed from the stored PDF text (deterministic,
    offline).  Returns ``(runs, latest_names, n_revisions)`` where:

    * ``runs`` maps display name -> list of runs; a run is a maximal span of one
      (status, team, matchup, reason) across consecutive revisions, each end linked to
      the official PDF revision URL it was parsed from;
    * ``latest_names`` is the set of display names on the most recent stored revision
      (the one the current on/off-injury-report flag is about);
    * ``n_revisions`` is the number of stored revisions read.
    """
    runs: dict[str, list[dict[str, Any]]] = {}
    latest_names: set[str] = set()
    if not os.path.exists(injury_index):
        return runs, latest_names, 0
    with open(injury_index, encoding="utf-8") as fh:
        reports = [json.loads(line) for line in fh if line.strip()]
    latest_idx = len(reports) - 1
    for i, rep in enumerate(reports):
        text_path = rep.get("text_path")
        if not text_path:
            continue
        full = os.path.join(ROOT, text_path)
        if not os.path.exists(full):
            continue
        parsed = parse_injury_text(open(full, encoding="utf-8", errors="ignore").read())
        seen: set[str] = set()
        for item in parsed:
            player = item.get("player")
            if not player or player in seen:
                continue
            seen.add(player)
            display = flip_name(player)
            if i == latest_idx:
                latest_names.add(display)
            key = (item.get("status"), item.get("team"), item.get("matchup"), item.get("reason"))
            lst = runs.setdefault(display, [])
            if lst and lst[-1]["_key"] == key:
                run = lst[-1]
                run["revisions"] += 1
                run["last_revision"] = rep.get("revision_label")
                run["last_source_url"] = rep.get("url")
                run["last_retrieved_at"] = rep.get("retrieved_at")
                run["last_sha256"] = rep.get("sha256")
            else:
                lst.append({
                    "_key": key,
                    "status": item.get("status"),
                    "team": item.get("team"),
                    "matchup": item.get("matchup"),
                    "reason": item.get("reason"),
                    "first_revision": rep.get("revision_label"),
                    "last_revision": rep.get("revision_label"),
                    "first_source_url": rep.get("url"),
                    "last_source_url": rep.get("url"),
                    "first_retrieved_at": rep.get("retrieved_at"),
                    "last_retrieved_at": rep.get("retrieved_at"),
                    "first_sha256": rep.get("sha256"),
                    "last_sha256": rep.get("sha256"),
                    "revisions": 1,
                })
    for lst in runs.values():
        for run in lst:
            run.pop("_key", None)
    return runs, latest_names, len(reports)


def compact_game_row(row: dict[str, Any], league_dir: str) -> dict[str, Any]:
    """The observed fields this league's box score actually carries, plus its ids."""
    out: dict[str, Any] = {
        "date": row.get("date"),
        "opponent": row.get("opponent"),
        "game_id": row.get("game_id"),
    }
    if row.get("team"):
        out["team"] = row.get("team")
    if league_dir == "nba":
        out["did_not_play"] = bool(row.get("did_not_play"))
        out["played"] = (not row.get("did_not_play")) and row.get("minutes") is not None
    elif league_dir in ("nfl", "ncaaf"):
        out["stat_category"] = row.get("stat_category")
        out["played"] = True
    else:
        out["played"] = (not row.get("did_not_play")) and row.get("minutes") is not None
        if row.get("did_not_play"):
            out["did_not_play"] = True
    for field in LEAGUE_FIELDS.get(league_dir, ()):
        if field in row and row.get(field) is not None:
            out[field] = row.get(field)
    return out


def _minutes_summary(played_rows: list[dict[str, Any]], league_dir: str) -> dict[str, Any]:
    """Arithmetic on observed minutes only.  Every cell is blank until it is computable."""
    if league_dir not in MINUTES_LEAGUES:
        return {
            "supported": False,
            "reason": "football box scores carry no minutes — a minutes trend is not computed",
            "recent": None, "last5": None, "prev5": None, "delta": None, "n": 0,
        }
    mins = [float(r["minutes"]) for r in played_rows if r.get("minutes") is not None]
    out: dict[str, Any] = {
        "supported": True,
        "reason": None,
        "n": len(mins),
        "recent10": round(sum(mins[-10:]) / len(mins[-10:]), 2) if mins else None,
        "last5": round(sum(mins[-5:]) / len(mins[-5:]), 2) if len(mins) >= 5 else None,
        "prev5": round(sum(mins[-10:-5]) / len(mins[-10:-5]), 2) if len(mins) >= 10 else None,
        "delta": None,
        "definition": (
            "like-for-like: mean observed minutes over the most recent 5 played games minus "
            "the mean over the 5 played games before them. Both windows need a full 5 games "
            "(the change needs 10 played games), so a shorter window is left blank rather "
            "than compared against a partial one. Did-not-play rows carry no minutes, are "
            "counted separately, and are never treated as zero."
        ),
    }
    if out["last5"] is not None and out["prev5"] is not None:
        out["delta"] = round(out["last5"] - out["prev5"], 2)
    return out


def _prop_history(capture: dict[str, Any], ticker: str) -> dict[str, Any]:
    """Recorded price×time points, depth and >= $0.10 jumps for one market ticker."""
    history = ((capture.get("history") or {}).get(ticker)) or []
    liquidity = (capture.get("liquidity") or {}).get(ticker)
    jumps = [j for j in (capture.get("jumps") or []) if j.get("ticker") == ticker]
    market = next((m for m in (capture.get("markets") or []) if m.get("ticker") == ticker), None)
    return {
        "capture_generated_at": capture.get("generated_at"),
        "api_market_url": (market or {}).get("api_market_url") or (
            f"{KALSHI_DEMO_BASE}/markets/{ticker}"),
        "occurrence_datetime": (market or {}).get("occurrence_datetime"),
        "close_time": (market or {}).get("close_time"),
        "status": (market or {}).get("status"),
        "result": (market or {}).get("result"),
        # [t, px, px_src, bid, ask, volume, open_interest] — exactly the recorded point
        "points": [
            [p.get("t"), p.get("px"), p.get("px_src"), p.get("bid"), p.get("ask"),
             p.get("v"), p.get("oi")]
            for p in history
        ],
        "liquidity": liquidity,
        "jumps": [
            {
                "t": j.get("t"), "from": j.get("from"), "to": j.get("to"),
                "delta": j.get("delta"), "direction": j.get("direction"),
                "px_src": j.get("px_src"), "api_market_url": j.get("api_market_url"),
                "cause": "unverified",  # a jump is a fact about the feed; its cause is not
            }
            for j in jumps
        ],
    }


def build(
    props_path: str = PROPS_PATH,
    capture_path: str = CAPTURE_PATH,
    logs_dir: str = LOGS_DIR,
    injury_index: str = INJURY_INDEX,
) -> dict[str, Any]:
    M = _load_morning_check()
    rows = load_game_logs(logs_dir)

    # League-scoped identity resolution identical to the published 9-of-10 board, so
    # the player page shows the same rows the board counted (ambiguity stays blank).
    index, identities, aliases = M.build_index(rows)

    by_league_dir: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        ldir = M.row_league_dir(r) or r.get("_league_dir")
        if ldir:
            by_league_dir[ldir].append(r)

    props_doc: dict[str, Any] = {}
    if os.path.exists(props_path):
        with open(props_path, encoding="utf-8") as fh:
            props_doc = json.load(fh)
    capture: dict[str, Any] = {}
    if os.path.exists(capture_path):
        with open(capture_path, encoding="utf-8") as fh:
            capture = json.load(fh)
    capture_is_live = capture.get("data_class") == "LIVE"

    injury_runs, latest_injury_names, n_report_revisions = build_injury_timelines(injury_index)
    last_report_revision = None
    if os.path.exists(injury_index):
        _last = [l for l in open(injury_index, encoding="utf-8") if l.strip()]
        if _last:
            last_report_revision = json.loads(_last[-1]).get("revision_label")
    injury_key_to_display: dict[str, str] = {
        M.norm_name(name): name for name in injury_runs
    }

    players: dict[str, dict[str, Any]] = {}
    games: dict[str, dict[str, Any]] = {}

    def ensure_player(league_dir: str, display: str, norm_key: str,
                      resolved_rows: list[dict[str, Any]], unresolved_reason: str | None) -> dict[str, Any]:
        pid = slug_for(league_dir, display)
        if pid in players:
            return players[pid]
        played_rows = [r for r in resolved_rows if M.played(r)]
        dnp = [r for r in resolved_rows if not M.played(r)]
        # verify the per-game source URL + payload hash, keyed once per game
        recent_team = None
        ordered = sorted(resolved_rows, key=lambda r: (r.get("date") or "", r.get("game_id") or ""))
        for r in ordered:
            gid = r.get("game_id")
            if gid and gid not in games:
                games[gid] = {
                    "source_url": r.get("source_url"),
                    "source_sha256": r.get("source_sha256"),
                    "date": r.get("date"),
                    "league": league_dir,
                }
            if r.get("team"):
                recent_team = r.get("team")
        norm = M.norm_name(display)
        injury_name = injury_key_to_display.get(norm, "")
        injury_timeline = injury_runs.get(injury_name) or []
        if not injury_timeline:
            # injury display names are 'First Last' once flipped, so a direct lookup on the
            # display name covers the case where the flipped name differs only by accents
            injury_name = display
            injury_timeline = injury_runs.get(display) or []
        # "currently on the report" = named on the most recent stored revision; a player
        # whose only entries are on older revisions keeps the timeline but is not flagged.
        on_report_now = bool(injury_timeline) and (
            injury_name in latest_injury_names
            or any(r.get("last_revision") == last_report_revision for r in injury_timeline)
        )
        rec = {
            "id": pid,
            "name": display,
            "league": league_dir,
            "league_label": LEAGUE_LABEL.get(league_dir, league_dir),
            "league_site": LEAGUE_SITE.get(league_dir, league_dir),
            "team": recent_team,
            "on_slate": False,
            "on_injury_report": on_report_now,
            "resolved": not unresolved_reason,
            "unresolved_reason": unresolved_reason,
            "games_logged": len(resolved_rows),
            "games_played": len(played_rows),
            "dnp_rows": len(dnp),
            "first_game_date": ordered[0].get("date") if ordered else None,
            "last_game_date": ordered[-1].get("date") if ordered else None,
            "minutes": _minutes_summary(played_rows, league_dir),
            "injury_timeline": injury_timeline,
            "game_log": [compact_game_row(r, league_dir) for r in ordered],
            "prop_markets": [],
            "props_unresolved_reason": unresolved_reason,
        }
        players[pid] = rec
        return rec

    # ---- 1. players with a live prop market on the slate (published board semantics)
    slate_meta: dict[str, dict[str, Any]] = {}
    for prow in props_doc.get("rows", []):
        league_dir = prow.get("league_key")
        if not league_dir:
            continue
        player = prow.get("player") or ""
        pkey, prows, reason = M.resolve_player(index, identities, aliases, league_dir, player)
        pid = slug_for(league_dir, player)
        slate_meta[pid] = {"league_dir": league_dir, "player": player, "resolved": prows, "reason": reason}
        rec = players.get(pid)
        if rec is None:
            rec = ensure_player(league_dir, player, M.norm_name(player), prows, reason)
        rec["on_slate"] = True
        prop = {k: prow.get(k) for k in PROP_ROW_FIELDS if k in prow}
        prop["history"] = _prop_history(capture, prow["ticker"]) if capture_is_live and prow.get("ticker") else None
        rec["prop_markets"].append(prop)

    # ---- 2. players named on the latest official NBA injury report with verified logs
    nba_index = {key: v for (ldir, key), v in index.items() if ldir == "nba"}
    nba_identities = {key: v for (ldir, key), v in identities.items() if ldir == "nba"}
    matched_injury = 0
    for display in sorted(latest_injury_names):
        key = M.norm_name(display)
        if key not in nba_index:
            continue
        ids = nba_identities.get(key) or set()
        if len(ids) > 1:
            continue  # ambiguous name: left out rather than guessed
        matched_injury += 1
        ensure_player("nba", display, key, nba_index[key], None)

    # ---- assemble
    player_list = sorted(
        players.values(),
        key=lambda p: (not p["on_slate"], p["league"], p["name"].lower()),
    )
    for p in player_list:
        p["prop_markets"].sort(key=lambda m: (m.get("stat") or "", m.get("threshold") or 0))

    index_rows = [
        {
            "id": p["id"], "name": p["name"], "league": p["league"],
            "league_label": p["league_label"], "team": p["team"],
            "on_slate": p["on_slate"], "on_injury_report": p["on_injury_report"],
            "games_logged": p["games_logged"], "games_played": p["games_played"],
            "prop_markets": len(p["prop_markets"]),
        }
        for p in player_list
    ]

    counts = {
        "players": len(player_list),
        "players_on_slate": sum(1 for p in player_list if p["on_slate"]),
        "players_on_injury_report": sum(1 for p in player_list if p["on_injury_report"]),
        "players_with_game_log": sum(1 for p in player_list if p["games_logged"]),
        "players_unresolved": sum(1 for p in player_list if not p["resolved"]),
        "game_rows": sum(p["games_logged"] for p in player_list),
        "game_rows_played": sum(p["games_played"] for p in player_list),
        "dnp_rows": sum(p["dnp_rows"] for p in player_list),
        "games_referenced": len(games),
        "prop_markets": sum(len(p["prop_markets"]) for p in player_list),
        "prop_price_points": sum(
            len(m["history"]["points"]) for p in player_list for m in p["prop_markets"]
            if m.get("history")
        ),
        "prop_jumps": sum(
            len(m["history"]["jumps"]) for p in player_list for m in p["prop_markets"]
            if m.get("history")
        ),
        "injury_timeline_entries": sum(len(p["injury_timeline"]) for p in player_list),
        "nba_injury_report_revisions": n_report_revisions,
        "injury_names_matched_to_logs": matched_injury,
    }

    doc: dict[str, Any] = {
        "schema": "player_pages/1",
        "generated_at": _now(),
        "title": "Player receipts — game log, minutes trend, injury timeline, prop history",
        "surface": "reference",
        "publishable_as_bet": False,
        "data_class": "MIXED",
        "block_data_classes": {
            "game_log": "OBSERVED (official league box scores; per-game source_url + sha256)",
            "injury_timeline": "OBSERVED (official NBA injury-report PDF revisions; per-entry source_url)",
            "prop_markets": "LIVE quotes + PROJECTION model columns (docs/data/props_9of10.json)",
            "price_history": "LIVE (recorded Kalshi demo capture observations)",
        },
        "inputs": input_fingerprints(props_path, capture_path, logs_dir, injury_index),
        "capture": {
            "generated_at": capture.get("generated_at"),
            "data_class": capture.get("data_class"),
            "live": capture_is_live,
            "base_url": capture.get("base_url"),
        },
        "counts": counts,
        "universe_rule": (
            "A player is listed when (a) a live prop market on the current Kalshi demo capture "
            "names them, or (b) they appear on the latest official NBA injury report and "
            "resolve unambiguously to verified NBA game logs. A name that resolves to more "
            "than one identity, or to none, is published with its reason and no rows."
        ),
        "notes": [
            "This is a reference/receipts surface. It publishes no pick and no bet; the "
            "projection and bet surfaces are separate pages and are not mixed here.",
            "No DraftKings price exists in this document (flag F-02 / IRR-DK-ODDS stays open): "
            "the price columns are the recorded Kalshi demo capture and are labelled as such.",
            "Every game-log row links the official box score it came from (nba.com box score "
            "or the nfl.com gamebook PDF); every injury-timeline entry links the official NBA "
            "injury-report PDF revision it was parsed from.",
            "DNP rows carry no minutes and are counted separately; they are never treated as 0.",
            "A jump of >= $0.10 is a fact about the recorded feed. Its cause is not guessed "
            "(suggestion S10 stays open); each jump links the exchange's market record.",
        ],
        "games": games,
        "players_index": index_rows,
        "players": player_list,
    }
    return doc


# ------------------------------------------------------------------------- validation

def _host(url: str) -> str:
    if not isinstance(url, str) or "://" not in url:
        return ""
    return url.split("://", 1)[1].split("/", 1)[0].lower()


def validate(doc: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    if doc.get("publishable_as_bet") is not False:
        problems.append("publishable_as_bet must be false — this is a reference surface")
    if doc.get("surface") != "reference":
        problems.append("surface must be 'reference'")
    if doc.get("data_class") != "MIXED":
        problems.append("data_class must be MIXED")
    # No DraftKings price cell anywhere (F-02 / IRR-DK-ODDS stays open).  This is a
    # structural check on keys, not a text scan: the notes explain the absence in words.
    def _scan_keys(obj: Any, path: str) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if "dk_price" in str(k).lower() or str(k).lower().startswith("draftkings"):
                    problems.append(f"document carries a DraftKings cell at {path}.{k}")
                _scan_keys(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                _scan_keys(v, f"{path}[{i}]")

    for p in doc.get("players", []):
        _scan_keys(p.get("prop_markets", []), f"players[{p.get('id')}].prop_markets")

    games = doc.get("games") or {}
    base_url = ((doc.get("capture") or {}).get("base_url") or KALSHI_DEMO_BASE).rstrip("/")
    for pid, p in ((p["id"], p) for p in doc.get("players", [])):
        league = p.get("league")
        allowed = OFFICIAL_HOSTS.get(league, ())
        if not p.get("resolved"):
            if p.get("games_logged"):
                problems.append(f"{pid}: unresolved player must carry no rows")
            if not p.get("unresolved_reason"):
                problems.append(f"{pid}: unresolved player must state its reason")
        for row in p.get("game_log", []):
            gid = row.get("game_id")
            game = games.get(gid)
            if not game:
                problems.append(f"{pid}: game_id {gid} missing from the shared games map")
                continue
            url = game.get("source_url") or ""
            if not url.startswith("https://"):
                problems.append(f"{pid}: game {gid} has no https source_url")
            elif _host(url) not in allowed:
                problems.append(f"{pid}: game {gid} source host {_host(url)} not official for {league}")
            if not (game.get("source_sha256") or ""):
                problems.append(f"{pid}: game {gid} has no recorded payload sha256")
        for entry in p.get("injury_timeline", []):
            for field in ("first_source_url", "last_source_url"):
                url = entry.get(field) or ""
                if not url.startswith("https://"):
                    problems.append(f"{pid}: injury entry {field} missing an https URL")
                elif _host(url) not in INJURY_PDF_HOSTS:
                    problems.append(f"{pid}: injury entry {field} host {_host(url)} is not the official report host")
            if not entry.get("status"):
                problems.append(f"{pid}: injury entry without a status")
            if not (entry.get("revisions") or 0) >= 1:
                problems.append(f"{pid}: injury entry with revisions < 1")
        for m in p.get("prop_markets", []):
            if not (m.get("source_url") or "").startswith("https://"):
                problems.append(f"{pid}: prop market without an https source_url")
            hist = m.get("history")
            if hist is None:
                continue
            if not hist.get("api_market_url", "").startswith(base_url):
                problems.append(f"{pid}: price history must link the exchange market record")
            for jump in hist.get("jumps", []):
                if jump.get("cause") != "unverified":
                    problems.append(f"{pid}: jump cause must stay 'unverified'")
                if not (jump.get("api_market_url") or "").startswith(base_url):
                    problems.append(f"{pid}: jump without an exchange market link")

    c = doc.get("counts") or {}
    plist = doc.get("players") or []
    checks = [
        ("players", len(plist)),
        ("players_on_slate", sum(1 for p in plist if p.get("on_slate"))),
        ("players_on_injury_report", sum(1 for p in plist if p.get("on_injury_report"))),
        ("game_rows", sum(p.get("games_logged", 0) for p in plist)),
        ("game_rows_played", sum(p.get("games_played", 0) for p in plist)),
        ("dnp_rows", sum(p.get("dnp_rows", 0) for p in plist)),
        ("games_referenced", len(games)),
        ("prop_markets", sum(len(p.get("prop_markets", [])) for p in plist)),
    ]
    for key, expected in checks:
        if c.get(key) != expected:
            problems.append(f"counts.{key}={c.get(key)} does not reconcile with the document ({expected})")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="build in memory and validate; do not write")
    mode.add_argument("--check-committed", action="store_true",
                      help="verify the committed document was built from the current inputs")
    args = ap.parse_args()

    if args.check_committed:
        if not os.path.exists(OUT):
            print("docs/data/players.json is missing")
            return 1
        committed = json.load(open(OUT, encoding="utf-8"))
        current = input_fingerprints()
        if committed.get("inputs") != current:
            print("docs/data/players.json is stale against its inputs — re-run: "
                  "python3 scripts/build_player_pages.py")
            return 1
        fresh = build()
        a = {k: v for k, v in committed.items() if k != "generated_at"}
        b = {k: v for k, v in fresh.items() if k != "generated_at"}
        if a != b:
            print("docs/data/players.json differs from a fresh build of the same inputs")
            return 1
        problems = validate(committed)
        if problems:
            print("\n".join(problems))
            return 1
        print("committed players.json matches a fresh build of its recorded inputs")
        return 0

    doc = build()
    problems = validate(doc)
    if problems:
        print(f"{len(problems)} validation problem(s):")
        for p in problems[:40]:
            print(" - " + p)
        return 1
    if args.check:
        print(f"check ok: players={doc['counts']['players']} rows={doc['counts']['game_rows']} "
              f"prop_markets={doc['counts']['prop_markets']}")
        return 0
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
        fh.write("\n")
    print(f"wrote {os.path.relpath(OUT, ROOT)} ({os.path.getsize(OUT):,} bytes) — "
          f"players={doc['counts']['players']} rows={doc['counts']['game_rows']} "
          f"prop_markets={doc['counts']['prop_markets']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
