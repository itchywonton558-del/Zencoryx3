"""NBA official per-game results feed (one row per game).

Sources (official NBA CDN, public, no key):
  schedule: https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json
  boxscore: https://cdn.nba.com/static/json/liveData/boxscore/boxscore_{gameId}.json

Rules (fail closed):
  * A game is written only when gameStatus == 3 ("Final") in BOTH feeds.
  * Final score must match between schedule and boxscore (two-source agreement).
  * Quarter/period scores must sum to the final score.
  * Freshness gate: schedule meta.time must be <= 36h old, else nothing new is written.
  * Anything that fails is written to data/results/nba_flags.jsonl, never to the CSV.
  * Previously verified rows are kept as-is (cache). Nothing is ever inferred.

Output: data/results/nba_games.csv  (+ data/site/results.json for the site)
Run:    python python/nba_official.py     (needs internet; run on GitHub Actions)
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

SCHEDULE_URL = "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json"
BOX_URL = "https://cdn.nba.com/static/json/liveData/boxscore/boxscore_{gid}.json"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
RESULTS_DIR = os.path.join(ROOT, "data", "results")
SITE_DIR = os.path.join(ROOT, "data", "site")
CSV_PATH = os.path.join(RESULTS_DIR, "nba_games.csv")
FLAGS_PATH = os.path.join(RESULTS_DIR, "nba_flags.jsonl")
FETCH_LOG = os.path.join(RESULTS_DIR, "nba_fetch_log.jsonl")
MAX_SCHEDULE_AGE_H = 36
FINAL_STATUS = 3
COLUMNS = [
    "game_id", "date_et", "season", "label", "away_team", "home_team",
    "away_score", "home_score", "away_periods", "home_periods", "ot_periods",
    "status", "verification", "schedule_source", "boxscore_source",
    "schedule_meta_time", "retrieved_at", "schedule_sha256", "boxscore_sha256",
]
UA = "Zencoryx3-research/1.0 (verification bot; contact via GitHub repo issues)"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def fetch_json(url: str, session) -> tuple[dict, bytes]:
    last = None
    for attempt in range(3):
        try:
            r = session.get(url, timeout=30, headers={"User-Agent": UA})
            if r.status_code == 200:
                return r.json(), r.content
            last = f"HTTP {r.status_code}"
        except Exception as e:  # noqa: BLE001
            last = str(e)
        time.sleep(1 + attempt * 2)
    raise RuntimeError(f"fetch failed {url}: {last}")


def parse_final_games(schedule: dict) -> list[dict]:
    out = []
    ls = schedule.get("leagueSchedule", {})
    season = ls.get("seasonYear", "")
    for gd in ls.get("gameDates", []):
        for g in gd.get("games", []):
            if g.get("gameStatus") != FINAL_STATUS:
                continue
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
        return False, {}, f"score mismatch schedule={game['away_score']}-{game['home_score']} box={a.get('score')}-{h.get('score')}"
    hp = [p["score"] for p in h.get("periods", [])]
    ap = [p["score"] for p in a.get("periods", [])]
    if sum(hp) != h.get("score") or sum(ap) != a.get("score"):
        return False, {}, "period scores do not sum to final"
    ot = [p for p in h.get("periods", []) if p.get("periodType") == "OVERTIME"]
    return True, {
        "away_periods": "-".join(str(x) for x in ap),
        "home_periods": "-".join(str(x) for x in hp),
        "ot_periods": str(len(ot)),
    }, "ok"


def load_csv() -> list[dict]:
    if not os.path.exists(CSV_PATH):
        return []
    with open(CSV_PATH, newline="") as f:
        return list(csv.DictReader(f))


def write_csv(rows: list[dict]) -> None:
    os.makedirs(RESULTS_DIR, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r["date_et"], r["game_id"]))
    with open(CSV_PATH, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in COLUMNS})


def append_jsonl(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(obj) + "\n")


def write_site_json(rows: list[dict], generated: str) -> None:
    os.makedirs(SITE_DIR, exist_ok=True)
    with open(os.path.join(SITE_DIR, "results.json"), "w") as f:
        json.dump({"generated_at": generated, "league": "NBA", "source": SCHEDULE_URL,
                   "rows": sorted(rows, key=lambda r: (r["date_et"], r["game_id"]), reverse=True)}, f, indent=1)


def run(session=None) -> dict:
    if session is None:
        if requests is None:
            raise SystemExit("requests not installed")
        session = requests.Session()
    generated = now_iso()
    rows = load_csv()
    known = {r["game_id"] for r in rows}
    schedule, sched_bytes = fetch_json(SCHEDULE_URL, session)
    meta_time = schedule.get("meta", {}).get("time", "")
    # Freshness gate
    fresh = False
    try:
        mt = datetime.fromisoformat(meta_time.replace("Z", "+00:00"))
        age_h = (datetime.now(timezone.utc) - mt).total_seconds() / 3600
        fresh = age_h <= MAX_SCHEDULE_AGE_H
    except ValueError:
        age_h = None
    summary = {"generated_at": generated, "schedule_meta_time": meta_time,
               "schedule_fresh": fresh, "new_verified": 0, "flagged": 0, "cached": len(rows)}
    if not fresh:
        append_jsonl(FLAGS_PATH, {"at": generated, "game_id": "*", "reason": f"schedule stale or unparsable meta.time={meta_time}"})
        write_site_json(rows, generated)
        append_jsonl(FETCH_LOG, summary)
        return summary

    finals = parse_final_games(schedule)
    sched_sha = sha(sched_bytes)
    new_rows = []
    for g in finals:
        if g["game_id"] in known:
            continue
        try:
            box, box_bytes = fetch_json(BOX_URL.format(gid=g["game_id"]), session)
        except RuntimeError as e:
            append_jsonl(FLAGS_PATH, {"at": generated, "game_id": g["game_id"], "reason": str(e)})
            summary["flagged"] += 1
            continue
        ok, extra, reason = verify_box(g, box)
        if not ok:
            append_jsonl(FLAGS_PATH, {"at": generated, "game_id": g["game_id"], "reason": reason})
            summary["flagged"] += 1
            continue
        new_rows.append({**g, **extra, "status": "Final", "verification": "two-source verified",
                         "schedule_source": SCHEDULE_URL,
                         "boxscore_source": BOX_URL.format(gid=g["game_id"]),
                         "schedule_meta_time": meta_time, "retrieved_at": generated,
                         "schedule_sha256": sched_sha, "boxscore_sha256": sha(box_bytes)})
        time.sleep(0.15)  # be polite to the public CDN

    rows = rows + new_rows
    summary["new_verified"] = len(new_rows)
    summary["total_rows"] = len(rows)
    if new_rows or not os.path.exists(CSV_PATH):
        write_csv(rows)
    write_site_json(rows, generated)
    append_jsonl(FETCH_LOG, summary)
    return summary


if __name__ == "__main__":
    try:
        s = run()
    except Exception as e:  # noqa: BLE001 - fail closed: keep previous data, record the flag
        os.makedirs(RESULTS_DIR, exist_ok=True)
        append_jsonl(FLAGS_PATH, {"at": now_iso(), "game_id": "*", "reason": f"run failed: {e}"})
        write_site_json(load_csv(), now_iso())  # site shows the previous rows + the failure note
        s = {"error": str(e)}
    print(json.dumps(s))
    sys.exit(0)
