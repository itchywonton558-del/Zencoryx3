"""NBA official results collector (CDN schedule + boxscore, two-source verified).

Sources (official NBA CDN, public, no key):
  schedule: https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json
  boxscore: https://cdn.nba.com/static/json/liveData/boxscore/boxscore_{gameId}.json

Rules (fail closed, mirrors python/nba_official.py but writes pipeline artifacts):
  * A game is written only when gameStatus == 3 ("Final") in BOTH feeds.
  * Final score must match between schedule and boxscore (two-source agreement).
  * Quarter/period scores must sum to the final score.
  * Freshness gate: schedule meta.time must be 0–36h old at the schedule fetch's
    own retrieved_at timestamp (never at a later processing time); future or
    timezone-less timestamps fail closed, so nothing new is written.
  * Anything that fails is written to artifacts/nba_flags.jsonl, never to the results file.
  * Previously verified rows are kept as-is (cache in artifacts/nba_results.json).
  * Nothing is ever inferred. Every row carries schedule_sha256, boxscore_sha256,
    retrieved_at, and both source URLs.

Output: artifacts/nba_results.json  (+ artifacts/nba_flags.jsonl, artifacts/nba_fetch_log.jsonl)
Run:    python -m pipeline.cli collect-nba   (needs internet; run on GitHub Actions)
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from typing import Any

from .base import Fetch, fetch, write_json

SCHEDULE_URL = "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json"
BOX_URL = "https://cdn.nba.com/static/json/liveData/boxscore/boxscore_{gid}.json"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ART_DIR = os.path.join(ROOT, "artifacts")
RESULTS_PATH = os.path.join(ART_DIR, "nba_results.json")
FLAGS_PATH = os.path.join(ART_DIR, "nba_flags.jsonl")
FETCH_LOG = os.path.join(ART_DIR, "nba_fetch_log.jsonl")
MAX_SCHEDULE_AGE_H = 36
FINAL_STATUS = 3


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_timestamp(value: Any, field: str) -> datetime:
    """Parse an ISO-8601 timestamp with an explicit timezone or fail closed."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        # Preserve the collector's established meta.time error for existing
        # callers while giving other evidence fields their own explicit name.
        if field == "meta.time":
            raise ValueError("meta.time must include a timezone")
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def parse_final_games(schedule: dict) -> list[dict]:
    out = []
    ls = schedule.get("leagueSchedule", {})
    season = ls.get("seasonYear", "")
    for gd in ls.get("gameDates", []):
        for g in gd.get("games", []):
            if g.get("gameStatus") != FINAL_STATUS:
                continue
            try:
                out.append({
                    "game_id": g["gameId"],
                    "date_et": (g.get("gameDateEst") or "")[:10],
                    "season": season,
                    "label": g.get("gameLabel", ""),
                    "away_team": g["awayTeam"]["teamTricode"],
                    "home_team": g["homeTeam"]["teamTricode"],
                    "away_score": g["awayTeam"]["score"],
                    "home_score": g["homeTeam"]["score"],
                })
            except (KeyError, TypeError):
                continue
    return out


def verify_box(game: dict, box: dict) -> tuple[bool, dict, str]:
    """Return (ok, extra_fields, reason). Two-source agreement + period sums."""
    b = box.get("game", {})
    if b.get("gameStatus") != FINAL_STATUS:
        return False, {}, "boxscore not Final"
    h, a = b.get("homeTeam", {}), b.get("awayTeam", {})
    if h.get("teamTricode") != game["home_team"] or a.get("teamTricode") != game["away_team"]:
        return False, {}, "team mismatch"
    if h.get("score") != game["home_score"] or a.get("score") != game["away_score"]:
        return False, {}, (
            f"score mismatch schedule={game['away_score']}-{game['home_score']} "
            f"box={a.get('score')}-{h.get('score')}"
        )
    try:
        hp = [p["score"] for p in h.get("periods", [])]
        ap = [p["score"] for p in a.get("periods", [])]
    except (KeyError, TypeError):
        return False, {}, "periods missing"
    if sum(hp) != h.get("score") or sum(ap) != a.get("score"):
        return False, {}, "period scores do not sum to final"
    ot = [p for p in h.get("periods", []) if p.get("periodType") == "OVERTIME"]
    return True, {
        "away_periods": "-".join(str(x) for x in ap),
        "home_periods": "-".join(str(x) for x in hp),
        "ot_periods": str(len(ot)),
    }, "ok"


def load_results() -> list[dict]:
    if not os.path.exists(RESULTS_PATH):
        return []
    try:
        raw = json.load(open(RESULTS_PATH, encoding="utf-8"))
        return raw.get("rows", []) if isinstance(raw, dict) else []
    except Exception:
        return []


def append_jsonl(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj) + "\n")


def run(fetch_fn=fetch, sleep_fn=time.sleep, now_fn=None) -> dict:
    """Run the collector. Returns a summary dict. Never raises on fetch failure.

    ``now_fn`` is an optional timezone-aware clock for deterministic verification;
    production callers retain the real UTC clock.
    """
    current = now_fn() if now_fn is not None else datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now_fn must return a timezone-aware datetime")
    current = current.astimezone(timezone.utc)
    generated = current.strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = load_results()
    known = {r["game_id"] for r in rows}
    summary: dict[str, Any] = {
        "generated_at": generated,
        "schedule_url": SCHEDULE_URL,
        "schedule_meta_time": None,
        "schedule_fresh": False,
        "new_verified": 0,
        "flagged": 0,
        "cached": len(rows),
        "total_rows": len(rows),
        "error": "",
    }

    sched_fetch: Fetch = fetch_fn(SCHEDULE_URL)
    if not sched_fetch.ok or not sched_fetch.body:
        summary["error"] = f"schedule fetch failed: {sched_fetch.error} ({sched_fetch.error_kind})"
        append_jsonl(FLAGS_PATH, {"at": generated, "game_id": "*", "reason": summary["error"]})
        append_jsonl(FETCH_LOG, summary)
        # Still write the cache back so build has a stable file
        write_json(RESULTS_PATH, {
            "generated_at": generated, "league": "NBA", "source": SCHEDULE_URL,
            "rows": rows, "schedule_sha256": sched_fetch.sha256,
            "schedule_retrieved_at": sched_fetch.retrieved_at,
            "schedule_http_status": sched_fetch.status,
            "error": summary["error"],
        })
        return summary

    try:
        schedule = json.loads(sched_fetch.body.decode("utf-8"))
    except Exception as exc:
        summary["error"] = f"schedule JSON decode failed: {exc}"
        append_jsonl(FLAGS_PATH, {"at": generated, "game_id": "*", "reason": summary["error"]})
        append_jsonl(FETCH_LOG, summary)
        write_json(RESULTS_PATH, {
            "generated_at": generated, "league": "NBA", "source": SCHEDULE_URL,
            "rows": rows, "schedule_sha256": sched_fetch.sha256,
            "schedule_retrieved_at": sched_fetch.retrieved_at,
            "schedule_http_status": sched_fetch.status,
            "error": summary["error"],
        })
        return summary

    meta_time = schedule.get("meta", {}).get("time", "")
    summary["schedule_meta_time"] = meta_time
    fresh = False
    try:
        mt = parse_timestamp(meta_time, "meta.time")
        retrieved = parse_timestamp(sched_fetch.retrieved_at, "schedule retrieved_at")
        age_h = (retrieved - mt).total_seconds() / 3600
        # A future official timestamp is not fresh evidence. Comparing with the
        # fetch timestamp also makes the gate deterministic and measures age when
        # the bytes were obtained, not whenever a delayed worker happens to run.
        # now_fn controls generated_at only; it never substitutes for retrieval.
        fresh = 0 <= age_h <= MAX_SCHEDULE_AGE_H
        summary["schedule_age_hours"] = round(age_h, 3)
        summary["freshness_reference"] = "schedule_fetch.retrieved_at"
    except (ValueError, TypeError):
        summary["schedule_age_hours"] = None
        summary["freshness_reference"] = "schedule_fetch.retrieved_at"
    summary["schedule_fresh"] = fresh

    if not fresh:
        summary["error"] = f"schedule stale, future, or unparsable meta.time={meta_time}"
        append_jsonl(FLAGS_PATH, {"at": generated, "game_id": "*", "reason": summary["error"]})
        append_jsonl(FETCH_LOG, summary)
        write_json(RESULTS_PATH, {
            "generated_at": generated, "league": "NBA", "source": SCHEDULE_URL,
            "rows": rows, "schedule_sha256": sched_fetch.sha256,
            "schedule_retrieved_at": sched_fetch.retrieved_at,
            "schedule_http_status": sched_fetch.status,
            "schedule_meta_time": meta_time,
            "error": summary["error"],
        })
        return summary

    finals = parse_final_games(schedule)
    sched_sha = sched_fetch.sha256
    new_rows: list[dict] = []
    for g in finals:
        if g["game_id"] in known:
            continue
        box_url = BOX_URL.format(gid=g["game_id"])
        box_fetch: Fetch = fetch_fn(box_url)
        if not box_fetch.ok or not box_fetch.body:
            append_jsonl(FLAGS_PATH, {
                "at": generated, "game_id": g["game_id"],
                "reason": f"boxscore fetch failed: {box_fetch.error}",
            })
            summary["flagged"] += 1
            continue
        try:
            box = json.loads(box_fetch.body.decode("utf-8"))
        except Exception as exc:
            append_jsonl(FLAGS_PATH, {"at": generated, "game_id": g["game_id"],
                                      "reason": f"boxscore JSON decode failed: {exc}"})
            summary["flagged"] += 1
            continue
        ok, extra, reason = verify_box(g, box)
        if not ok:
            append_jsonl(FLAGS_PATH, {"at": generated, "game_id": g["game_id"], "reason": reason})
            summary["flagged"] += 1
            continue
        new_rows.append({
            **g, **extra,
            "status": "Final",
            "verification": "two-source verified",
            "schedule_source": SCHEDULE_URL,
            "boxscore_source": box_url,
            "schedule_meta_time": meta_time,
            "retrieved_at": generated,
            "schedule_sha256": sched_sha,
            "boxscore_sha256": box_fetch.sha256,
        })
        sleep_fn(0.15)  # be polite to the public CDN

    rows = rows + new_rows
    summary["new_verified"] = len(new_rows)
    summary["total_rows"] = len(rows)
    write_json(RESULTS_PATH, {
        "generated_at": generated,
        "league": "NBA",
        "source": SCHEDULE_URL,
        "rows": sorted(rows, key=lambda r: (r["date_et"], r["game_id"])),
        "schedule_sha256": sched_sha,
        "schedule_retrieved_at": sched_fetch.retrieved_at,
        "schedule_http_status": sched_fetch.status,
        "schedule_meta_time": meta_time,
        "error": "",
    })
    append_jsonl(FETCH_LOG, summary)
    return summary
