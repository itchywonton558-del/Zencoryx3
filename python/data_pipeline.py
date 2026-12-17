"""Data pipeline primitives for provenance manifests, artifact storage and records.
No official sports-source fetchers are implemented. Callers must provide a
complete source manifest; `check_gates` fails closed on missing required inputs.
"""
from __future__ import annotations
import hashlib, json, os, time
from datetime import datetime, timezone
from urllib.parse import urlparse
from typing import Optional

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
MAX_AGE_HOURS = {"schedule": 24, "standings": 24, "stats": 24, "injuries": 12, "results": 6}


def _hash(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def store_artifact(kind: str, name: str, content: bytes, source_url: str,
                   source_revision_time: Optional[str] = None) -> dict:
    """Store supplied bytes with provenance; this function does not fetch sources."""
    allowed_kinds = {"schedule", "standings", "stats", "injuries", "results", "game_logs"}
    if kind not in allowed_kinds or os.path.basename(name) != name or name in ("", ".", ".."):
        raise ValueError("invalid artifact kind or filename")
    parsed = urlparse(source_url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("source_url must be HTTPS")
    d = os.path.join(DATA_DIR, kind)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, name)
    with open(path, "wb") as f:
        f.write(content)
    entry = {"kind": kind, "name": name, "source_url": source_url,
             "source_revision_time": source_revision_time,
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


def check_gates(manifest_entries: list, required_kinds: Optional[set] = None) -> dict:
    """Fail closed on missing coverage, invalid provenance, stale/future timestamps or hashes."""
    failures = []
    required_kinds = required_kinds or {"schedule", "standings", "stats", "injuries"}
    if not manifest_entries:
        return {"pass": False, "failures": ["no source artifacts supplied"]}
    seen_kinds = set()
    now = datetime.now(timezone.utc)
    for index, entry in enumerate(manifest_entries):
        label = f"{entry.get('kind', 'unknown')}/{entry.get('name', index)}"
        kind = entry.get("kind")
        if kind:
            seen_kinds.add(kind)
        parsed_url = urlparse(entry.get("source_url", ""))
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            failures.append(f"{label}: missing or non-HTTPS source_url")
        digest = entry.get("sha256", "")
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest.lower()):
            failures.append(f"{label}: missing/invalid SHA-256 content hash")
        else:
            artifact = os.path.realpath(os.path.join(DATA_DIR, str(kind), str(entry.get("name", ""))))
            root = os.path.realpath(DATA_DIR) + os.sep
            if not artifact.startswith(root) or not os.path.isfile(artifact):
                failures.append(f"{label}: artifact missing or outside data directory")
            else:
                with open(artifact, "rb") as handle:
                    if _hash(handle.read()) != digest:
                        failures.append(f"{label}: artifact hash mismatch")
        try:
            raw_time = entry["retrieved_at"].replace("Z", "+00:00")
            retrieved = datetime.fromisoformat(raw_time)
            if retrieved.tzinfo is None:
                raise ValueError("timestamp must include timezone")
            age_h = (now - retrieved.astimezone(timezone.utc)).total_seconds() / 3600
            if age_h < -0.05:
                failures.append(f"{label}: source timestamp is in the future")
            elif age_h > MAX_AGE_HOURS.get(kind, 24):
                failures.append(f"{label}: stale ({age_h:.1f}h)")
        except (KeyError, TypeError, ValueError) as exc:
            failures.append(f"{label}: invalid/missing retrieved_at ({exc})")
    for kind in sorted(required_kinds - seen_kinds):
        failures.append(f"missing required source category: {kind}")
    return {"pass": not failures, "failures": failures}


def record_result(game: dict) -> dict:
    """Upsert one final, source-verified result row per game.

    The caller must supply the official-source verification outcome; this helper
    cannot independently establish that a URL is authoritative.
    """
    required = ["date", "home_team", "away_team", "home_score", "away_score",
                "quarters", "source_url", "retrieved_at", "finality_status"]
    missing = [key for key in required if key not in game or game[key] in (None, "")]
    if missing:
        raise ValueError(f"result missing fields: {missing}")
    if game["finality_status"] != "final" or game.get("source_verified") is not True:
        raise ValueError("result requires finality_status='final' and source_verified=True")
    if urlparse(game["source_url"]).scheme != "https":
        raise ValueError("result source must be HTTPS")
    if not isinstance(game["quarters"], (dict, list)):
        raise ValueError("quarter scores must be a list or mapping")
    d = os.path.join(DATA_DIR, "results")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "results.jsonl")
    key = (game["date"], game["away_team"], game["home_team"])
    rows = []
    if os.path.isfile(path):
        with open(path) as handle:
            rows = [json.loads(line) for line in handle if line.strip()]
    rows = [row for row in rows if (row.get("date"), row.get("away_team"), row.get("home_team")) != key]
    rows.append(game)
    with open(path, "w") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")
    return game


def record_game_log(player: str, league: str, games: list, source_url: str) -> None:
    """Store supplied player logs after field and HTTPS provenance checks; no fetch occurs."""
    if not player or not league or urlparse(source_url).scheme != "https":
        raise ValueError("player, league and HTTPS source_url are required")
    required = {"date", "minutes", "points", "rebounds", "assists", "opponent"}
    for game in games:
        if not required.issubset(game):
            raise ValueError(f"game log missing fields: {sorted(required - set(game))}")
    d = os.path.join(DATA_DIR, "game_logs")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"{league}_{player}.jsonl"), "a") as f:
        for g in games:
            f.write(json.dumps({"player": player, "league": league, "source_url": source_url,
                                "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **g}) + "\n")
