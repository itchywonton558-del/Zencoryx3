"""NCAAB spread estimators and total-pricing guardrails.

The two spread estimators are separately specified, not assumed statistically
independent: both learn from the same official game results, so their OOS error
correlation is measured and reported. Their disagreement is the headline; no
blended line is calculated.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from statistics import median
from typing import Sequence

from .provenance import Game


@dataclass(frozen=True)
class HomeAdvantage:
    games: int
    home_wins: int
    measured_home_win_rate: float
    logistic_scale_points: float
    home_advantage_points: float


@dataclass(frozen=True)
class SpreadPair:
    margin_rating: float
    offense_defense: float
    home_win_rate: float
    home_advantage_points: float
    home_points_model_b: float
    away_points_model_b: float

    @property
    def disagreement_points(self) -> float:
        return abs(self.margin_rating - self.offense_defense)


class ModelUnavailable(ValueError):
    """Raised when the official training window cannot support a line estimate."""


def _logit(p: float) -> float:
    if not 0.0 < p < 1.0:
        raise ModelUnavailable("measured home-win rate is at a boundary")
    return math.log(p / (1.0 - p))


def measured_home_advantage(history: Sequence[Game], *, min_games: int = 30) -> HomeAdvantage:
    """Convert the measured prior home-win rate into a fixed point offset.

    HCA probability is *not* fitted as a free regression coefficient. For the
    prior completed games, ``p_home = home_wins / games``. The deterministic
    logit mapping uses the robust scale of the observed home-margin distribution:
    ``scale = MAD / ln(3)`` (the logistic median absolute deviation identity),
    then ``HCA_points = scale * logit(p_home)``. No future game is included.
    """
    if len(history) < min_games:
        raise ModelUnavailable(f"home-court sample {len(history)} < preregistered minimum {min_games}")
    wins = sum(g.home_score > g.away_score for g in history)
    rate = wins / len(history)
    margins = [float(g.margin) for g in history]
    center = median(margins)
    mad = median([abs(value - center) for value in margins])
    scale = mad / math.log(3.0)
    if not math.isfinite(scale) or scale <= 0:
        raise ModelUnavailable("historical margin dispersion is insufficient to map home-win rate")
    hca = scale * _logit(rate)
    if not math.isfinite(hca):
        raise ModelUnavailable("measured home-court offset is not finite")
    return HomeAdvantage(
        games=len(history),
        home_wins=wins,
        measured_home_win_rate=rate,
        logistic_scale_points=scale,
        home_advantage_points=hca,
    )


def fit_margin_ratings(
    history: Sequence[Game], hca_points: float, *, prior_games: float = 5.0, iterations: int = 40
) -> dict[str, float]:
    """Opponent-adjusted regularized margin ratings by Jacobi updates.

    Each prior game contributes ``home_margin - measured_HCA``. For each team,
    the rating is the shrunk average of adjusted game margin plus its opponent's
    current rating. The zero-point prior has ``prior_games`` equivalent games.
    The specification is frozen; these settings are not tuned on the test game.
    """
    if not history:
        raise ModelUnavailable("no historical games for margin rating")
    if prior_games <= 0 or iterations < 1:
        raise ValueError("prior_games and iterations must be positive")
    teams = {name for g in history for name in (g.home_team, g.away_team)}
    ratings = {team: 0.0 for team in teams}
    counts: dict[str, int] = defaultdict(int)
    for game in history:
        counts[game.home_team] += 1
        counts[game.away_team] += 1
    for _ in range(iterations):
        numerators: dict[str, float] = defaultdict(float)
        for game in history:
            adjusted = game.margin - hca_points
            numerators[game.home_team] += adjusted + ratings[game.away_team]
            numerators[game.away_team] += -adjusted + ratings[game.home_team]
        ratings = {
            team: numerators[team] / (counts[team] + prior_games)
            for team in teams
        }
    return ratings


def fit_offense_defense(
    history: Sequence[Game], hca_points: float, *, prior_games: float = 5.0, iterations: int = 40
) -> tuple[float, dict[str, float], dict[str, float], dict[str, int]]:
    """Fit regularized offense/defense score effects using past points only.

    Returns league scoring baseline, team attack, team prevention, and prior
    game counts. This model provides a second spread estimate. It does *not*
    authorize a game-total line: NCAAB totals remain blocked until source-verified
    possessions and PPP inputs are present.
    """
    if not history:
        raise ModelUnavailable("no historical games for offense/defense model")
    if prior_games <= 0 or iterations < 1:
        raise ValueError("prior_games and iterations must be positive")
    teams = {name for g in history for name in (g.home_team, g.away_team)}
    counts: dict[str, int] = defaultdict(int)
    total_points = 0.0
    for game in history:
        counts[game.home_team] += 1
        counts[game.away_team] += 1
        total_points += game.home_score + game.away_score
    league_mean = total_points / (2 * len(history))
    attack = {team: 0.0 for team in teams}
    prevention = {team: 0.0 for team in teams}

    for _ in range(iterations):
        attack_sum: dict[str, float] = defaultdict(float)
        prevention_sum: dict[str, float] = defaultdict(float)
        for game in history:
            half_hca = hca_points / 2.0
            # score = league mean + attack - opponent prevention +/- home offset
            attack_sum[game.home_team] += (
                game.home_score - league_mean + prevention[game.away_team] - half_hca
            )
            attack_sum[game.away_team] += (
                game.away_score - league_mean + prevention[game.home_team] + half_hca
            )
            prevention_sum[game.away_team] += (
                league_mean + attack[game.home_team] + half_hca - game.home_score
            )
            prevention_sum[game.home_team] += (
                league_mean + attack[game.away_team] - half_hca - game.away_score
            )
        next_attack = {
            team: attack_sum[team] / (counts[team] + prior_games)
            for team in teams
        }
        next_prevention = {
            team: prevention_sum[team] / (counts[team] + prior_games)
            for team in teams
        }
        # Damped Jacobi updates keep the two-way score effects stable on sparse schedules.
        attack = {team: 0.5 * attack[team] + 0.5 * next_attack[team] for team in teams}
        prevention = {
            team: 0.5 * prevention[team] + 0.5 * next_prevention[team]
            for team in teams
        }
    return league_mean, attack, prevention, dict(counts)


def predict_spreads(
    history: Sequence[Game], home_team: str, away_team: str, *,
    min_games: int = 30, min_team_games: int = 3, prior_games: float = 5.0,
) -> SpreadPair:
    """Predict home margin with two estimates and return their disagreement."""
    if home_team == away_team:
        raise ValueError("home and away team must differ")
    hca = measured_home_advantage(history, min_games=min_games)
    _, margin_ratings, counts = _fit_models(history, hca.home_advantage_points, prior_games=prior_games)
    for team in (home_team, away_team):
        if counts.get(team, 0) < min_team_games:
            raise ModelUnavailable(
                f"{team} has {counts.get(team, 0)} prior games; need {min_team_games}"
            )
    rating_margin = margin_ratings[home_team] - margin_ratings[away_team] + hca.home_advantage_points

    league_mean, attack, prevention, score_counts = fit_offense_defense(
        history, hca.home_advantage_points, prior_games=prior_games
    )
    for team in (home_team, away_team):
        if score_counts.get(team, 0) < min_team_games:
            raise ModelUnavailable(
                f"{team} has {score_counts.get(team, 0)} prior games; need {min_team_games}"
            )
    half_hca = hca.home_advantage_points / 2.0
    home_points = league_mean + attack[home_team] - prevention[away_team] + half_hca
    away_points = league_mean + attack[away_team] - prevention[home_team] - half_hca
    context_margin = home_points - away_points
    return SpreadPair(
        margin_rating=rating_margin,
        offense_defense=context_margin,
        home_win_rate=hca.measured_home_win_rate,
        home_advantage_points=hca.home_advantage_points,
        home_points_model_b=home_points,
        away_points_model_b=away_points,
    )


def _fit_models(
    history: Sequence[Game], hca_points: float, *, prior_games: float,
) -> tuple[dict[str, int], dict[str, float], dict[str, int]]:
    ratings = fit_margin_ratings(history, hca_points, prior_games=prior_games)
    counts: dict[str, int] = defaultdict(int)
    for game in history:
        counts[game.home_team] += 1
        counts[game.away_team] += 1
    return dict(counts), ratings, dict(counts)


def project_total_from_possessions(
    *, shared_possessions: float | None,
    home_points_per_possession: float | None,
    away_points_per_possession: float | None,
) -> float:
    """Return total = shared possessions × (home PPP + away PPP).

    Missing or invalid values raise rather than falling back to scoring averages.
    Inputs must already have official-source provenance checked by the caller.
    """
    values = (shared_possessions, home_points_per_possession, away_points_per_possession)
    if any(value is None for value in values):
        raise ModelUnavailable("official possessions and both PPP estimates are required")
    if any(not math.isfinite(float(value)) or float(value) <= 0 for value in values):
        raise ModelUnavailable("possessions and PPP values must be finite and positive")
    possessions, home_ppp, away_ppp = map(float, values)
    return possessions * (home_ppp + away_ppp)
