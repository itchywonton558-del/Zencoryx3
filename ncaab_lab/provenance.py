"""Fail-closed loader for the committed, three-source-verified NCAA results feed.

No HTTP calls are made here. The loader checks the provenance fields and
integrity markers already present in the artifact; it does not claim to
re-fetch or independently re-verify the NCAA pages during this run.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

OFFICIAL_HOSTS = {"www.ncaa.com", "sdataprod.ncaa.com"}
SUPPORTED_LEAGUES = {"ncaab_m", "ncaab_w"}
HEX_256 = re.compile(r"^[0-9a-f]{64}$")


class ProvenanceError(ValueError):
    """Raised when the source artifact itself cannot be trusted as a dataset."""


@dataclass(frozen=True)
class Game:
    league: str
    date: date
    game_id: str
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    schedule_source: str
    verified_source: str
    box_source_url: str
    retrieved_at: str
    scoreboard_sha256: str
    game_gql_sha256: str
    box_sha256: str

    @property
    def margin(self) -> int:
        return self.home_score - self.away_score

    @property
    def total(self) -> int:
        return self.home_score + self.away_score

    def source_urls(self) -> list[str]:
        return [self.schedule_source, self.verified_source, self.box_source_url]


@dataclass
class LoadedResults:
    games: list[Game]
    artifact_sha256: str
    generated_at: str
    accepted_counts: dict[str, int]
    rejected_rows: list[dict[str, str]]
    nonbasketball_rows: int
    source_urls: dict[str, list[str]]


def _is_official_https_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and parsed.hostname in OFFICIAL_HOSTS


def _timestamp(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def _score(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not float(value).is_integer() or value < 0:
        return None
    return int(value)


def _row_error(row: Any) -> str | None:
    if not isinstance(row, dict):
        return "row_not_object"
    if row.get("status") != "FINAL":
        return "not_final"
    if row.get("league") not in SUPPORTED_LEAGUES:
        return "unsupported_league"
    if not isinstance(row.get("game_id"), str) or not row["game_id"].strip():
        return "missing_game_id"
    if not isinstance(row.get("date"), str):
        return "missing_date"
    try:
        date.fromisoformat(row["date"])
    except ValueError:
        return "invalid_date"
    for team_key in ("home_team", "away_team"):
        if not isinstance(row.get(team_key), str) or not row[team_key].strip():
            return f"missing_{team_key}"
    home_score = _score(row.get("home_final"))
    away_score = _score(row.get("away_final"))
    if home_score is None or away_score is None:
        return "invalid_final_score"
    for side in ("home", "away"):
        periods = row.get(f"{side}_periods")
        if not isinstance(periods, list) or not periods:
            return f"missing_{side}_period_scores"
        period_scores = [_score(value) for value in periods]
        if any(value is None for value in period_scores):
            return f"invalid_{side}_period_score"
        if sum(period_scores) != (home_score if side == "home" else away_score):
            return f"{side}_periods_do_not_sum_to_final"
    if not isinstance(row.get("verification"), str) or not row["verification"].startswith("three-source verified"):
        return "missing_three_source_verification_marker"
    for key in ("schedule_source", "verified_source", "box_source_url"):
        if not _is_official_https_url(row.get(key)):
            return f"nonofficial_or_missing_{key}"
    for key in ("retrieved_at", "scoreboard_retrieved_at", "box_retrieved_at"):
        if not _timestamp(row.get(key)):
            return f"missing_or_invalid_{key}"
    for key in ("scoreboard_sha256", "game_gql_sha256", "box_sha256"):
        value = row.get(key)
        if not isinstance(value, str) or not HEX_256.fullmatch(value):
            return f"missing_or_invalid_{key}"
    return None


def load_verified_results(path: str | Path) -> LoadedResults:
    """Read only valid NCAAB-M/NCAAB-W final rows and preserve rejection reasons.

    Every accepted row must carry three official HTTPS URLs, three source
    hashes, source retrieval times, final status and period-score agreement.
    Invalid rows are never used; the rejection list is returned for review.
    """
    path = Path(path)
    raw = path.read_bytes()
    try:
        document = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProvenanceError(f"invalid JSON input: {exc}") from exc
    if not isinstance(document, dict) or document.get("schema") != "ncaa_results_web/v1":
        raise ProvenanceError("expected schema ncaa_results_web/v1")
    if not isinstance(document.get("generated_at"), str) or not _timestamp(document["generated_at"]):
        raise ProvenanceError("missing or invalid dataset generated_at")
    rows = document.get("rows")
    if not isinstance(rows, list):
        raise ProvenanceError("results rows must be an array")

    accepted: list[Game] = []
    rejected: list[dict[str, str]] = []
    nonbasketball = 0
    seen: set[tuple[str, str]] = set()
    sources: dict[str, set[str]] = {league: set() for league in sorted(SUPPORTED_LEAGUES)}

    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            rejected.append({"row": str(index), "reason": "row_not_object"})
            continue
        league = row.get("league")
        if league not in SUPPORTED_LEAGUES:
            nonbasketball += 1
            continue
        reason = _row_error(row)
        if reason:
            rejected.append({"row": str(row.get("game_id", index)), "reason": reason})
            continue
        key = (league, row["game_id"])
        if key in seen:
            rejected.append({"row": row["game_id"], "reason": "duplicate_game_id"})
            continue
        seen.add(key)
        game = Game(
            league=league,
            date=date.fromisoformat(row["date"]),
            game_id=row["game_id"],
            home_team=row["home_team"].strip(),
            away_team=row["away_team"].strip(),
            home_score=_score(row["home_final"]),
            away_score=_score(row["away_final"]),
            schedule_source=row["schedule_source"],
            verified_source=row["verified_source"],
            box_source_url=row["box_source_url"],
            retrieved_at=row["retrieved_at"],
            scoreboard_sha256=row["scoreboard_sha256"],
            game_gql_sha256=row["game_gql_sha256"],
            box_sha256=row["box_sha256"],
        )
        accepted.append(game)
        sources[league].update(game.source_urls())

    if not accepted:
        raise ProvenanceError("no provenance-valid NCAA men's or women's basketball finals")

    accepted.sort(key=lambda g: (g.league, g.date, g.game_id))
    counts = {league: sum(g.league == league for g in accepted) for league in sorted(SUPPORTED_LEAGUES)}
    return LoadedResults(
        games=accepted,
        artifact_sha256=hashlib.sha256(raw).hexdigest(),
        generated_at=document["generated_at"],
        accepted_counts=counts,
        rejected_rows=rejected,
        nonbasketball_rows=nonbasketball,
        source_urls={league: sorted(urls) for league, urls in sources.items()},
    )


def inspect_upcoming_rows(document: dict[str, Any]) -> dict[str, Any]:
    """Fail closed on future fixtures lacking row-level retrieval/hash provenance.

    The current NCAA collector stores a scoreboard URL on each upcoming row,
    while the top-level artifact has the capture timestamp. That is not enough
    to prove freshness for each fixture. No current projection is emitted from
    this helper unless each row carries its own official URL, retrieval time,
    payload hash and team/date identifiers.
    """
    rows = document.get("upcoming")
    if not isinstance(rows, list):
        return {"publishable": False, "reason": "upcoming_array_missing", "accepted": 0, "rejected": 0}
    accepted = 0
    rejected = 0
    for row in rows:
        valid = (
            isinstance(row, dict)
            and row.get("league") in SUPPORTED_LEAGUES
            and isinstance(row.get("game_id"), str)
            and isinstance(row.get("date"), str)
            and _is_official_https_url(row.get("source_url"))
            and _timestamp(row.get("retrieved_at"))
            and isinstance(row.get("source_sha256"), str)
            and bool(HEX_256.fullmatch(row["source_sha256"]))
        )
        accepted += int(valid)
        rejected += int(not valid)
    return {
        "publishable": bool(rows) and rejected == 0,
        "reason": "" if rows and rejected == 0 else "row_level_timestamp_or_hash_missing",
        "accepted": accepted,
        "rejected": rejected,
    }
