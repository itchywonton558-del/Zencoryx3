"""Player-log ingest tied back to the verified official NCAA boxscore for each game."""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

from .provenance import Game, SUPPORTED_LEAGUES

HEX_256 = re.compile(r"^[0-9a-f]{64}$")
OFFICIAL_BOX_HOST = "sdataprod.ncaa.com"


@dataclass(frozen=True)
class PlayerGame:
    league: str
    date: date
    game_id: str
    team: str
    opponent: str
    player: str
    minutes: float
    points: float
    source_url: str
    source_sha256: str


@dataclass
class LoadedPlayerLogs:
    rows_by_team_game: dict[tuple[str, str, str], list[PlayerGame]]
    clean_games: set[tuple[str, str]]
    artifact_sha256: str
    files_scanned: int
    rows_scanned: int
    rows_source_matched: int
    clean_team_games: int
    rejected_rows: dict[str, int]
    rejected_game_samples: list[dict[str, Any]]
    official_source_urls: dict[str, list[str]]


def _parse_timestamp(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def _finite_nonnegative(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) and result >= 0 else None


def load_verified_player_logs(root: str | Path, games: Iterable[Game]) -> LoadedPlayerLogs:
    """Accept player rows only if they match the verified game's boxscore hash and URL.

    The team's player points must sum exactly to that team's final score. If
    either side of a game fails that check, both team-game groups are excluded
    from this player model and the failure is visible in the counts.
    """
    root = Path(root)
    final_by_key = {(game.league, game.game_id): game for game in games}
    digest = hashlib.sha256()
    rejected: Counter[str] = Counter()
    files_scanned = rows_scanned = rows_source_matched = 0
    game_groups: dict[tuple[str, str, str], list[PlayerGame]] = defaultdict(list)
    seen_players: set[tuple[str, str, str, str]] = set()
    rejected_samples: list[dict[str, str]] = []
    source_urls: dict[str, set[str]] = {league: set() for league in sorted(SUPPORTED_LEAGUES)}

    def reject(reason: str, game_id: str = "") -> None:
        rejected[reason] += 1
        if game_id and len(rejected_samples) < 100:
            matching_games = [game for (league, candidate), game in final_by_key.items() if candidate == game_id]
            urls = sorted({url for game in matching_games for url in game.source_urls()})
            rejected_samples.append({"game_id": game_id, "reason": reason, "source_urls": urls})

    for league in sorted(SUPPORTED_LEAGUES):
        for path in sorted((root / league).glob("*.jsonl")):
            files_scanned += 1
            relative = str(path.relative_to(root))
            digest.update(relative.encode("utf-8") + b"\0")
            with path.open("rb") as stream:
                for raw_line in stream:
                    digest.update(raw_line)
                    if not raw_line.strip():
                        continue
                    rows_scanned += 1
                    try:
                        row = json.loads(raw_line)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        reject("invalid_json")
                        continue
                    if not isinstance(row, dict):
                        reject("row_not_object")
                        continue
                    row_league = row.get("league")
                    game_id = row.get("game_id") if isinstance(row.get("game_id"), str) else ""
                    if row_league not in SUPPORTED_LEAGUES:
                        reject("unsupported_league", game_id)
                        continue
                    game = final_by_key.get((row_league, game_id))
                    if game is None:
                        reject("no_verified_final_game", game_id)
                        continue
                    if row.get("date") != game.date.isoformat():
                        reject("date_mismatch", game_id)
                        continue
                    if row.get("source_url") != game.box_source_url or row.get("source_sha256") != game.box_sha256:
                        reject("boxscore_source_hash_or_url_mismatch", game_id)
                        continue
                    parsed_url = urlparse(row.get("source_url", ""))
                    if parsed_url.scheme != "https" or parsed_url.hostname != OFFICIAL_BOX_HOST:
                        reject("nonofficial_boxscore_url", game_id)
                        continue
                    if not _parse_timestamp(row.get("retrieved_at")):
                        reject("invalid_retrieval_timestamp", game_id)
                        continue
                    team, opponent, player = row.get("team"), row.get("opponent"), row.get("player")
                    if not all(isinstance(value, str) and value.strip() for value in (team, opponent, player)):
                        reject("missing_team_opponent_or_player", game_id)
                        continue
                    # The official results normalizer trims scoreboard names;
                    # the original boxscore log may retain surrounding spaces.
                    team_clean, opponent_clean, player_clean = team.strip(), opponent.strip(), player.strip()
                    if team_clean == game.home_team and opponent_clean == game.away_team:
                        pass
                    elif team_clean == game.away_team and opponent_clean == game.home_team:
                        pass
                    else:
                        reject("team_opponent_not_in_verified_game", game_id)
                        continue
                    minutes = _finite_nonnegative(row.get("minutes"))
                    points = _finite_nonnegative(row.get("points"))
                    if minutes is None or points is None:
                        reject("invalid_minutes_or_points", game_id)
                        continue
                    player_key = (row_league, game_id, team_clean, player_clean)
                    if player_key in seen_players:
                        reject("duplicate_player_team_game", game_id)
                        continue
                    seen_players.add(player_key)
                    rows_source_matched += 1
                    source_urls[row_league].add(game.box_source_url)
                    game_groups[(row_league, game_id, team_clean)].append(PlayerGame(
                        league=row_league,
                        date=game.date,
                        game_id=game_id,
                        team=team_clean,
                        opponent=opponent_clean,
                        player=player_clean,
                        minutes=minutes,
                        points=points,
                        source_url=game.box_source_url,
                        source_sha256=game.box_sha256,
                    ))

    clean_games: set[tuple[str, str]] = set()
    clean_groups: dict[tuple[str, str, str], list[PlayerGame]] = {}
    for key, game in sorted(final_by_key.items()):
        league, game_id = key
        home_rows = game_groups.get((league, game_id, game.home_team), [])
        away_rows = game_groups.get((league, game_id, game.away_team), [])
        if not home_rows or not away_rows:
            reject("missing_home_or_away_player_rows", game_id)
            continue
        home_points = sum(row.points for row in home_rows)
        away_points = sum(row.points for row in away_rows)
        if home_points != game.home_score or away_points != game.away_score:
            reject("player_points_do_not_sum_to_official_finals", game_id)
            continue
        clean_games.add(key)
        clean_groups[(league, game_id, game.home_team)] = home_rows
        clean_groups[(league, game_id, game.away_team)] = away_rows

    return LoadedPlayerLogs(
        rows_by_team_game=clean_groups,
        clean_games=clean_games,
        artifact_sha256=digest.hexdigest(),
        files_scanned=files_scanned,
        rows_scanned=rows_scanned,
        rows_source_matched=rows_source_matched,
        clean_team_games=len(clean_games) * 2,
        rejected_rows=dict(sorted(rejected.items())),
        rejected_game_samples=rejected_samples,
        official_source_urls={league: sorted(urls) for league, urls in source_urls.items()},
    )
