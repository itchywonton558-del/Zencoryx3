"""Rest, back-to-back, 3-in-4 and travel — all computed from the official schedule.

Nothing here calls a model. Given a team's official game dates it returns the derived
schedule features; given arena coordinates it returns great-circle travel distance. If the
coordinates are missing (unverified) it returns ``None`` with a reason instead of inventing
an arena location — that is the whole point of the provenance layer.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Sequence

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres (no elevation, no routing: cited as such)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def _as_date(d: str | date) -> date:
    if isinstance(d, date):
        return d
    return datetime.strptime(d, "%Y-%m-%d").date()


@dataclass
class GameContext:
    game_date: str
    opponent: str
    home: bool
    rest_days: int | None = None       # days since previous game (None if first of season)
    back_to_back: bool = False
    games_in_4: int = 0
    games_in_7: int = 0
    travel_km: float | None = None
    travel_verified: bool = False
    notes: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "game_date": self.game_date, "opponent": self.opponent, "home": self.home,
            "rest_days": self.rest_days, "back_to_back": self.back_to_back,
            "games_in_4": self.games_in_4, "games_in_7": self.games_in_7,
            "travel_km": None if self.travel_km is None else round(self.travel_km, 1),
            "travel_verified": self.travel_verified,
            "notes": self.notes or [],
        }


def build_contexts(games: Sequence[dict[str, Any]],
                   arenas: dict[str, dict[str, Any]] | None = None) -> list[GameContext]:
    """``games`` rows: {date, opponent, home, venue_key}. Sorted internally by date."""
    arenas = arenas or {}
    rows = sorted(games, key=lambda g: _as_date(g["date"]))
    out: list[GameContext] = []
    prev_date: date | None = None
    prev_venue: str | None = None
    dates: list[date] = []
    for g in rows:
        d = _as_date(g["date"])
        dates.append(d)
        ctx = GameContext(game_date=g["date"], opponent=g.get("opponent", ""),
                          home=bool(g.get("home", False)), notes=[])
        if prev_date is not None:
            ctx.rest_days = (d - prev_date).days - 1
            ctx.back_to_back = ctx.rest_days == 0
        ctx.games_in_4 = sum(1 for x in dates if 0 <= (d - x).days <= 3)
        ctx.games_in_7 = sum(1 for x in dates if 0 <= (d - x).days <= 6)

        venue = g.get("venue_key")
        if venue and prev_venue and venue != prev_venue:
            a, b = arenas.get(venue, {}), arenas.get(prev_venue, {})
            lat1, lon1, lat2, lon2 = a.get("lat"), a.get("lon"), b.get("lat"), b.get("lon")
            if None in (lat1, lon1, lat2, lon2):
                ctx.notes.append("travel distance withheld: arena coordinates unverified")
            else:
                ctx.travel_km = haversine_km(float(lat1), float(lon1), float(lat2), float(lon2))
                ctx.travel_verified = bool(a.get("verified") and b.get("verified"))
                if not ctx.travel_verified:
                    ctx.notes.append("travel distance computed from unverified coordinates")
        elif venue and prev_venue is None:
            ctx.notes.append("no previous venue: travel distance undefined for first game")

        out.append(ctx)
        prev_date, prev_venue = d, venue or prev_venue
    return out


def home_court_advantage(home_wins: int, home_games: int, away_wins: int, away_games: int
                         ) -> dict[str, Any]:
    """Pin HCA to the *measured* home-win rate rather than fitting it freely.

    Returns the measured home win rate and the log-odds offset implied by it. The projection
    models take this number as a fixed input, so HCA cannot quietly absorb model error.
    """
    if home_games <= 0:
        return {"home_win_rate": None, "logit_offset": None,
                "reason": "no verified home/away split available"}
    p_home = home_wins / home_games
    p_away = (away_wins / away_games) if away_games else 0.5
    eps = 1e-6
    lo = math.log((p_home + eps) / (1 - p_home + eps))
    la = math.log((p_away + eps) / (1 - p_away + eps))
    return {
        "home_win_rate": round(p_home, 4),
        "away_win_rate": round(p_away, 4),
        "logit_offset": round(lo - la, 4),
        "source": "official standings home/away splits",
        "pinned": True,
    }


def schedule_features_summary(contexts: Iterable[GameContext]) -> dict[str, Any]:
    cs = list(contexts)
    b2b = [c for c in cs if c.back_to_back]
    three_in_four = [c for c in cs if c.games_in_4 >= 3]
    trips = [c for c in cs if c.travel_km and c.travel_km > 1500]
    return {
        "games": len(cs),
        "back_to_backs": len(b2b),
        "three_in_four": len(three_in_four),
        "long_travel_games": len(trips),
        "travel_verified_share": (None if not cs else
                                  round(sum(1 for c in cs if c.travel_verified) / len(cs), 3)),
    }
