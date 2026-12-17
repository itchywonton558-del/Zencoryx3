"""Data pipeline: refresh official schedule, standings, team stats (traditional /
opponent / advanced), injury PDFs (timestamped + diffed), per-player game logs,
and per-game results. Rebuild ONLY after freshness + provenance gates pass.

Every fetched item is stored with {source_url, retrieved_at, content_hash}.
If any gate fails, the previous output stays and a flag is written — the site
never shows stale data as fresh.
"""
from __future__ import annotations
import hashlib, json, os, time
from datetime import datetime, timezone
from typing import Optional

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
MAX_AGE_HOURS = {"schedule": 24, "standings": 24, "stats": 24, "injuries": 12, "results": 6}


def _hash(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def store_artifact(kind: str, name: str, content: bytes, source_url: str) -> dict:
    """Store a fetched artifact with provenance. Returns manifest entry."""
    d = os.path.join(DATA_DIR, kind)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, name)
    with open(path, "wb") as f:
        f.write(content)
    entry = {"kind": kind, "name": name, "source_url": source_url,
             "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             "sha256": _hash(content), "bytes": len(content)}
    with open(os.path.join(d, "manifest.jsonl"), "a") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def diff_injury_reports(prev: bytes, curr: bytes) -> list:
    """Diff consecutive injury PDFs (text-extracted upstream) to detect status changes."""
    import difflib
    a = prev.decode(errors="ignore").splitlines()
    b = curr.decode(errors="ignore").splitlines()
    return [l for l in difflib.unified_diff(a, b, lineterm="") if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))]


def check_gates(manifest_entries: list) -> dict:
    """Freshness + provenance gates. Returns {pass: bool, failures: [...]}."""
    failures = []
    required = set(MAX_AGE_HOURS)
    present = {e.get("kind") for e in manifest_entries}
    failures.extend("missing required artifact: " + kind for kind in sorted(required - present))
    now = time.time()
    for e in manifest_entries:
        if not e.get("source_url"):
            failures.append(f"{e['kind']}/{e['name']}: missing source_url")
        try:
            ts = datetime.strptime(e["retrieved_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        except (KeyError, ValueError, TypeError):
            failures.append("invalid retrieval timestamp")
            continue
        if ts > now:
            failures.append("future retrieval timestamp")
        # Source URL presence alone is not verification of official provenance.
        failures.append("official provenance and content integrity verification not implemented")
        age_h = (now - ts) / 3600
        if age_h > MAX_AGE_HOURS.get(e["kind"], 24):
            failures.append(f"{e['kind']}/{e['name']}: stale ({age_h:.1f}h)")
    return {"pass": not failures, "failures": failures}


def record_result(game: dict) -> dict:
    """One row per game: date, teams, final score, quarter scores. Only stored
    after final scores are verified (two-source agreement upstream).

    Upsert by (date, home_team, away_team): re-running a refresh replaces the
    row instead of appending a duplicate, so the feed keeps exactly one row
    per game as required. A later retrieval timestamp wins."""
    required = ["date", "home_team", "away_team", "home_score", "away_score", "quarters", "source_url"]
    missing = [k for k in required if k not in game]
    if missing:
        raise ValueError(f"result missing fields: {missing}")
    d = os.path.join(DATA_DIR, "results")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "results.jsonl")
    rows = []
    if os.path.exists(path):
        with open(path) as f:
            rows = [json.loads(l) for l in f if l.strip()]
    key = (game["date"], game["home_team"], game["away_team"])
    out, replaced = [], False
    for r in rows:
        if (r.get("date"), r.get("home_team"), r.get("away_team")) == key:
            if not replaced:
                out.append(game)  # latest verified retrieval replaces the old row
                replaced = True
        else:
            out.append(r)
    if not replaced:
        out.append(game)
    with open(path, "w") as f:
        for r in out:
            f.write(json.dumps(r) + "\n")
    return game


def record_game_log(player: str, league: str, games: list, source_url: str) -> None:
    """Per-player game logs: minutes, points, rebounds, assists, opponent.

    Games carrying a date are upserted by (date, opponent) so a re-fetched
    log never duplicates a game; undated entries append as before."""
    d = os.path.join(DATA_DIR, "game_logs")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{league}_{player}.jsonl")
    rows = []
    if os.path.exists(path):
        with open(path) as f:
            rows = [json.loads(l) for l in f if l.strip()]
    seen = set()
    for g in games:
        entry = {"player": player, "league": league, "source_url": source_url,
                 "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **g}
        if "date" in g:
            k = (g.get("date"), g.get("opponent"))
            if k in seen:
                continue  # same game already staged in this batch
            seen.add(k)
            rows = [r for r in rows if not (r.get("date"), r.get("opponent")) == k]
        rows.append(entry)
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
