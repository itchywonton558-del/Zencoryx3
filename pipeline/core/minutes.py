"""Rotation and minutes redistribution.

Player props are minutes props in disguise. The rotation model is therefore explicit and
auditable: for each team it holds the top-8 minutes shares plus the replacement shares used
when a player is ruled out, instead of silently re-normalising a depth chart.

Assumptions are *parameters*, not hidden constants: every default here is frozen inside a
strategy's pre-registration before its first bet, so a later change is a visible strategy
change rather than a quiet refit.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Iterable

NBA_TEAM_MINUTES = 240.0   # 5 players × 48 minutes
NCAA_TEAM_MINUTES = 200.0  # 5 players × 40 minutes

#: Share of an absent player's minutes that goes to the remaining top-8, versus the bench.
#: 0.75 is the pre-registered default; it is testable (see ``tests/test_minutes.py``).
DEFAULT_CORE_ABSORB = 0.75
#: Production does not scale one-for-one with minutes (foul trouble, fatigue, usage).
DEFAULT_MINUTES_ELASTICITY = 0.90


@dataclass
class Player:
    player_id: str
    name: str
    minutes_share: float           # season share of team minutes, 0..1
    available: bool = True
    status: str = "available"      # from the official injury report, verbatim
    usage_rate: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Rotation:
    team: str
    team_minutes: float = NBA_TEAM_MINUTES
    core_absorb: float = DEFAULT_CORE_ABSORB
    elasticity: float = DEFAULT_MINUTES_ELASTICITY
    players: list[Player] = field(default_factory=list)

    def sorted_players(self) -> list[Player]:
        return sorted(self.players, key=lambda p: (-p.minutes_share, p.player_id))

    def core(self, size: int = 8) -> list[Player]:
        return self.sorted_players()[:size]

    def projected_minutes(self, core_size: int = 8) -> dict[str, Any]:
        """Redistribute minutes after accounting for who is out.

        Returns projected minutes for every player plus an audit trail: how many minutes
        were freed, how much of that the core absorbed, and how much went to the bench.
        """
        core = self.core(core_size)
        bench = self.sorted_players()[core_size:]

        base = {p.player_id: p.minutes_share * self.team_minutes
                for p in self.players}
        out_players = [p for p in core if not p.available]
        freed = sum(base[p.player_id] for p in out_players)

        avail_core = [p for p in core if p.available]
        core_share_total = sum(p.minutes_share for p in avail_core) or 1.0
        bench_share_total = sum(p.minutes_share for p in bench) or 1.0

        projected: dict[str, float] = {}
        for p in self.players:
            if not p.available:
                projected[p.player_id] = 0.0
            elif p in avail_core:
                projected[p.player_id] = base[p.player_id] + \
                    freed * self.core_absorb * (p.minutes_share / core_share_total)
            else:
                projected[p.player_id] = base[p.player_id] + \
                    freed * (1.0 - self.core_absorb) * (p.minutes_share / bench_share_total)

        total = sum(projected.values())
        # numerical guard: rescale to exactly the team total
        if total > 0:
            projected = {k: v * self.team_minutes / total for k, v in projected.items()}

        return {
            "team": self.team,
            "team_minutes": self.team_minutes,
            "core_size": core_size,
            "core_absorb": self.core_absorb,
            "minutes_freed": round(freed, 3),
            "absorbed_by_core": round(freed * self.core_absorb, 3),
            "to_bench": round(freed * (1.0 - self.core_absorb), 3),
            "out": [{"player_id": p.player_id, "name": p.name, "status": p.status}
                    for p in out_players],
            "minutes": {k: round(v, 3) for k, v in sorted(projected.items())},
            "top8": [
                {"player_id": p.player_id, "name": p.name,
                 "season_share": round(p.minutes_share, 4),
                 "projected_minutes": round(projected[p.player_id], 2),
                 "delta": round(projected[p.player_id] - base[p.player_id], 2)}
                for p in core
            ],
            "bench": [
                {"player_id": p.player_id, "name": p.name,
                 "season_share": round(p.minutes_share, 4),
                 "projected_minutes": round(projected[p.player_id], 2),
                 "delta": round(projected[p.player_id] - base[p.player_id], 2)}
                for p in bench
            ],
        }

    def availability_column(self, core_size: int = 8) -> list[dict[str, Any]]:
        """The row shape used by the picks table's dedicated 'rotation availability' column."""
        pm = self.projected_minutes(core_size)
        rows = []
        for p in self.sorted_players():
            rows.append({
                "player_id": p.player_id,
                "name": p.name,
                "status": p.status,
                "available": p.available,
                "season_minutes_share": round(p.minutes_share, 4),
                "projected_minutes": pm["minutes"][p.player_id],
                "rotation_role": "core" if p in self.core(core_size) else "bench",
            })
        return rows


def production_factor(projected_minutes: float, baseline_minutes: float,
                      elasticity: float = DEFAULT_MINUTES_ELASTICITY) -> float:
    if baseline_minutes <= 0:
        return 1.0
    return (projected_minutes / baseline_minutes) ** elasticity
