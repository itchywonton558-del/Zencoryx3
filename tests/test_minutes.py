"""Minutes are the product; redistribution must conserve the team total."""

import pytest

from pipeline.core.minutes import (DEFAULT_CORE_ABSORB, NCAA_TEAM_MINUTES, Player, Rotation,
                                   production_factor)


def roster(n: int = 11) -> list[Player]:
    shares = [0.145, 0.132, 0.121, 0.112, 0.104, 0.098, 0.091, 0.084, 0.055, 0.032, 0.026]
    return [Player(f"p{i+1}", f"Player {i+1}", shares[i]) for i in range(n)]


def test_healthy_rotation_sums_to_team_minutes():
    rot = Rotation("T", players=roster())
    out = rot.projected_minutes()
    assert sum(out["minutes"].values()) == pytest.approx(240.0, abs=0.01)


def test_ncaa_uses_200_minutes():
    rot = Rotation("T", team_minutes=NCAA_TEAM_MINUTES, players=roster())
    out = rot.projected_minutes()
    assert sum(out["minutes"].values()) == pytest.approx(200.0, abs=0.01)


def test_out_player_gets_zero_and_core_absorbs_the_rest():
    players = roster()
    players[0].available = False
    players[0].status = "Out"
    out = Rotation("T", players=players).projected_minutes()
    assert out["minutes"]["p1"] == 0.0
    assert out["minutes_freed"] == pytest.approx(0.145 * 240, abs=0.01)
    assert out["absorbed_by_core"] == pytest.approx(out["minutes_freed"] * DEFAULT_CORE_ABSORB,
                                                    abs=0.01)
    assert sum(out["minutes"].values()) == pytest.approx(240.0, abs=0.01)


def test_available_core_gains_and_nobody_loses_minutes():
    base = Rotation("T", players=roster()).projected_minutes()
    players = roster()
    players[6].available = False
    hurt = Rotation("T", players=players).projected_minutes()
    for pid, mins in base["minutes"].items():
        if pid == "p7":
            assert hurt["minutes"][pid] == 0.0
        else:
            assert hurt["minutes"][pid] >= mins - 0.01


def test_core_size_is_respected():
    out = Rotation("T", players=roster()).projected_minutes(core_size=8)
    assert len(out["top8"]) == 8
    assert len(out["bench"]) == 3
    assert out["top8"][0]["player_id"] == "p1"


def test_availability_column_shape():
    rows = Rotation("T", players=roster()).availability_column()
    keys = {"player_id", "name", "status", "available", "season_minutes_share",
            "projected_minutes", "rotation_role"}
    assert keys <= set(rows[0])
    assert [r["rotation_role"] for r in rows].count("core") == 8


def test_production_factor_is_sublinear():
    assert production_factor(36, 30) > 1.0
    assert production_factor(36, 30) < 36 / 30      # elasticity < 1
    assert production_factor(30, 30) == pytest.approx(1.0)
    assert production_factor(30, 0) == 1.0
