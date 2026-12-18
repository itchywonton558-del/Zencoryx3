"""Player-level spread estimator with explicit top-eight/replacement minutes."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Iterable, Sequence

from .models import ModelUnavailable
from .player_logs import LoadedPlayerLogs, PlayerGame
from .provenance import Game


@dataclass(frozen=True)
class TeamRotationProjection:
    team: str
    projected_points: float
    projected_minutes: dict[str, float]
    points_per_minute: dict[str, float]
    recent_games: list[str]
    top8_players: list[str]
    top8_minute_share: float
    replacement_minute_share: float
    replacement_players: list[str]
    redistributed_out_players: list[str]
    redistributed_minutes: float
    observed_team_minutes_target: float
    availability_status: str


def redistribute_minutes(
    recent_minutes: dict[str, float],
    *,
    out_players: Iterable[str] = (),
    team_minutes: float | None = None,
    max_player_minutes: float | None = None,
) -> dict[str, float]:
    """Normalize a rotation and reallocate only explicitly sourced OUT players.

    Removed minutes are redistributed in proportion to the remaining players'
    observed recent-minute shares. The caller supplies a team-minute target
    computed from clean official prior boxscores; no fixed regulation-minute
    constant is assumed. A cap is optional and is not used in the current model.
    The caller is responsible for validating that ``out_players`` came from an
    official availability source; this function never infers absence from a
    missing player row.
    """
    if team_minutes is None or not math.isfinite(team_minutes) or team_minutes <= 0:
        raise ModelUnavailable("observed positive team-minute target is required")
    if max_player_minutes is not None and (not math.isfinite(max_player_minutes) or max_player_minutes <= 0):
        raise ValueError("max_player_minutes must be finite and positive when provided")
    if not recent_minutes:
        raise ModelUnavailable("no eligible rotation players")
    if any(not math.isfinite(value) or value < 0 for value in recent_minutes.values()):
        raise ModelUnavailable("recent player minutes must be finite and nonnegative")
    out = set(out_players)
    active = {player: value for player, value in recent_minutes.items() if player not in out and value > 0}
    if len(active) < 5:
        raise ModelUnavailable("fewer than five active players remain for a basketball rotation")
    weights = dict(active)
    allocations: dict[str, float] = {}
    if max_player_minutes is None:
        weight_total = sum(weights.values())
        if weight_total <= 0:
            raise ModelUnavailable("remaining rotation has no positive minute weights")
        allocations = {player: team_minutes * weight / weight_total for player, weight in weights.items()}
    else:
        unfilled = team_minutes
        remaining = set(weights)
        while remaining:
            weight_total = sum(weights[player] for player in remaining)
            if weight_total <= 0:
                raise ModelUnavailable("remaining rotation has no positive minute weights")
            proposals = {player: unfilled * weights[player] / weight_total for player in remaining}
            capped = {player for player, value in proposals.items() if value > max_player_minutes}
            if not capped:
                allocations.update(proposals)
                unfilled = 0.0
                break
            for player in capped:
                allocations[player] = max_player_minutes
                unfilled -= max_player_minutes
            remaining -= capped
            if unfilled < -1e-8:
                raise ModelUnavailable("minute cap overfilled team-minute target")
        if unfilled > 1e-6:
            raise ModelUnavailable("rotation could not cover the team-minute target")
    return allocations


def project_team_points(
    team: str,
    history_games: Sequence[Game],
    logs: LoadedPlayerLogs,
    *,
    window_games: int = 5,
    min_team_games: int = 3,
    min_player_rows: int = 3,
    top_rotation_players: int = 8,
    player_minute_prior: float = 50.0,
    out_players: Iterable[str] = (),
    availability_verified: bool = False,
    before_date: date | None = None,
) -> TeamRotationProjection:
    """Estimate a team's scoring from its recent official player boxscores.

    This function produces a team score component for a *spread* estimator,
    not a total/pace model. It uses only clean historical boxscores and does not
    use an injury status unless the caller supplies a separately verified OUT
    list. The output is research-only without a verified current availability
    source.
    """
    if window_games < min_team_games or min_team_games < 1:
        raise ValueError("rotation window must be at least the minimum team-game count")
    team_games: list[Game] = []
    for game in history_games:
        if before_date is not None and game.date >= before_date:
            continue
        if team not in (game.home_team, game.away_team):
            continue
        if (game.league, game.game_id) in logs.clean_games:
            team_games.append(game)
    team_games.sort(key=lambda game: (game.date, game.game_id))
    recent = team_games[-window_games:]
    if len(recent) < min_team_games:
        raise ModelUnavailable(f"{team} has {len(recent)} clean recent team games; need {min_team_games}")

    by_player: dict[str, list[PlayerGame]] = defaultdict(list)
    all_rows: list[PlayerGame] = []
    for game in recent:
        rows = logs.rows_by_team_game.get((game.league, game.game_id, team), [])
        if not rows:
            continue
        all_rows.extend(rows)
        for row in rows:
            by_player[row.player].append(row)
    if not all_rows:
        raise ModelUnavailable(f"{team} has no clean player rows in the rotation window")
    team_minutes_observed = sum(row.minutes for row in all_rows)
    team_points_observed = sum(row.points for row in all_rows)
    if team_minutes_observed <= 0 or team_points_observed <= 0:
        raise ModelUnavailable(f"{team} has no positive points/minutes in the rotation window")
    team_minutes_target = team_minutes_observed / len(recent)
    team_rate = team_points_observed / team_minutes_observed

    recent_minutes: dict[str, float] = {}
    ppg_rates: dict[str, float] = {}
    for player, rows in by_player.items():
        if len(rows) < min_player_rows:
            continue
        total_minutes = sum(row.minutes for row in rows)
        total_points = sum(row.points for row in rows)
        if total_minutes <= 0:
            continue
        recent_minutes[player] = sum(row.minutes for row in rows) / len(rows)
        ppg_rates[player] = (total_points + player_minute_prior * team_rate) / (total_minutes + player_minute_prior)
    if len(recent_minutes) < 5:
        raise ModelUnavailable(f"{team} has fewer than five eligible rotation players")

    out = set(out_players)
    if out and not availability_verified:
        raise ModelUnavailable("OUT players require an independently verified official availability source")
    base_allocations = redistribute_minutes(
        recent_minutes, out_players=out, team_minutes=team_minutes_target,
    )
    eligible_by_minute = sorted(recent_minutes, key=lambda player: (-recent_minutes[player], player))
    top8 = eligible_by_minute[:top_rotation_players]
    replacements = eligible_by_minute[top_rotation_players:]
    points = sum(ppg_rates[player] * base_allocations.get(player, 0.0) for player in base_allocations)
    top8_share = sum(base_allocations.get(player, 0.0) for player in top8) / team_minutes_target
    replacement_share = sum(base_allocations.get(player, 0.0) for player in replacements) / team_minutes_target
    removed_minutes = sum(recent_minutes.get(player, 0.0) for player in out)
    if abs(sum(base_allocations.values()) - team_minutes_target) > 1e-6:
        raise ModelUnavailable("projected rotation minutes do not equal the observed team-minute target")
    return TeamRotationProjection(
        team=team,
        projected_points=points,
        projected_minutes=base_allocations,
        points_per_minute=ppg_rates,
        recent_games=[game.game_id for game in recent],
        top8_players=top8,
        top8_minute_share=top8_share,
        replacement_minute_share=replacement_share,
        replacement_players=replacements,
        redistributed_out_players=sorted(out),
        redistributed_minutes=removed_minutes,
        observed_team_minutes_target=team_minutes_target,
        availability_status="VERIFIED_OFFICIAL_AVAILABILITY" if availability_verified else "NOT_VERIFIED_NO_INJURY_FEED",
    )
