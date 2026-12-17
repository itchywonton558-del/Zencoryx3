"""Data pipeline: refresh official schedule, standings, team stats (traditional /
opponent / advanced), injury PDFs (timestamped + diffed), per-player game logs,
and per-game results. Rebuild ONLY after freshness + provenance gates pass.

Every fetched item is stored with {source_url, retrieved_at, content_hash}.
If any gate fails, the previous output stays and a flag is written — the site
never shows stale data as fresh.
"""
from __future__ import annotations
import datetime as dt
import hashlib, json, os, time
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
    now = time.time()
    for e in manifest_entries:
        label = f"{e.get('kind', 'unknown')}/{e.get('name', 'unknown')}"
        if not e.get("source_url"):
            failures.append(f"{label}: missing source_url")
        try:
            stamp = dt.datetime.fromisoformat(e["retrieved_at"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError("timestamp must include a timezone")
            age_h = (dt.datetime.now(dt.timezone.utc) - stamp.astimezone(dt.timezone.utc)).total_seconds() / 3600
            if age_h < 0:
                failures.append(f"{label}: retrieval timestamp is in the future")
            elif age_h > MAX_AGE_HOURS.get(e.get("kind"), 24):
                failures.append(f"{label}: stale ({age_h:.1f}h)")
        except (KeyError, TypeError, ValueError) as exc:
            failures.append(f"{label}: invalid or missing retrieved_at ({exc})")
    return {"pass": not failures, "failures": failures}


def record_result(game: dict) -> dict:
    """One row per game: date, teams, final score, quarter scores. Only stored
    after final scores are verified (two-source agreement upstream)."""
    required = ["date", "home_team", "away_team", "home_score", "away_score", "quarters", "source_url"]
    missing = [k for k in required if k not in game]
    if missing:
        raise ValueError(f"result missing fields: {missing}")
    d = os.path.join(DATA_DIR, "results")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "results.jsonl"), "a") as f:
        f.write(json.dumps(game) + "\n")
    return game


def record_game_log(player: str, league: str, games: list, source_url: str) -> None:
    """Per-player game logs: minutes, points, rebounds, assists, opponent."""
    d = os.path.join(DATA_DIR, "game_logs")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"{league}_{player}.jsonl"), "a") as f:
        for g in games:
            f.write(json.dumps({"player": player, "league": league, "source_url": source_url,
                                "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **g}) + "\n")
