"""Rest, back-to-back, 3-in-4 and travel — and the refusal to invent a distance."""

import pytest

from pipeline.core.rest import (build_contexts, haversine_km, home_court_advantage,
                                schedule_features_summary)


def test_haversine_known_distance():
    # New York to Los Angeles: ~3,936 km great-circle
    d = haversine_km(40.7128, -74.0060, 34.0522, -118.2437)
    assert 3900 < d < 3980


def test_haversine_zero_for_same_point():
    assert haversine_km(1.0, 2.0, 1.0, 2.0) == pytest.approx(0.0, abs=1e-9)


def test_back_to_back_and_games_in_four():
    games = [
        {"date": "2026-12-01", "opponent": "A", "home": True, "venue_key": "v1"},
        {"date": "2026-12-02", "opponent": "B", "home": False, "venue_key": "v2"},
        {"date": "2026-12-04", "opponent": "C", "home": True, "venue_key": "v3"},
        {"date": "2026-12-09", "opponent": "D", "home": True, "venue_key": "v3"},
    ]
    ctx = build_contexts(games)
    assert ctx[0].rest_days is None                 # first game of the slate
    assert ctx[1].back_to_back is True
    assert ctx[2].rest_days == 1
    assert ctx[2].games_in_4 == 3                   # 12-01, 12-02, 12-04
    assert ctx[3].games_in_7 == 2      # 12-04 and 12-09 fall inside 7 days


def test_travel_withheld_when_coordinates_missing():
    games = [
        {"date": "2026-12-01", "opponent": "A", "home": True, "venue_key": "v1"},
        {"date": "2026-12-03", "opponent": "B", "home": False, "venue_key": "v2"},
    ]
    ctx = build_contexts(games, arenas={"v1": {}, "v2": {}})
    assert ctx[1].travel_km is None
    assert any("unverified" in n for n in ctx[1].notes)


def test_travel_computed_when_coordinates_present_but_flagged_unverified():
    games = [
        {"date": "2026-12-01", "opponent": "A", "home": True, "venue_key": "v1"},
        {"date": "2026-12-03", "opponent": "B", "home": False, "venue_key": "v2"},
    ]
    arenas = {"v1": {"lat": 40.0, "lon": -74.0, "verified": False},
              "v2": {"lat": 34.0, "lon": -118.0, "verified": False}}
    ctx = build_contexts(games, arenas=arenas)
    assert ctx[1].travel_km and ctx[1].travel_km > 3000
    assert ctx[1].travel_verified is False


def test_home_court_advantage_refuses_without_data():
    out = home_court_advantage(0, 0, 0, 0)
    assert out["home_win_rate"] is None and out["logit_offset"] is None


def test_home_court_advantage_is_pinned_to_measured_rate():
    out = home_court_advantage(home_wins=600, home_games=1000, away_wins=420, away_games=1000)
    assert out["home_win_rate"] == pytest.approx(0.6)
    assert out["away_win_rate"] == pytest.approx(0.42)
    assert out["logit_offset"] > 0
    assert out["pinned"] is True


def test_summary_counts():
    games = [
        {"date": "2026-12-01", "opponent": "A", "home": True, "venue_key": "v1"},
        {"date": "2026-12-02", "opponent": "B", "home": False, "venue_key": "v2"},
        {"date": "2026-12-04", "opponent": "C", "home": True, "venue_key": "v3"},
    ]
    s = schedule_features_summary(build_contexts(games))
    assert s["games"] == 3
    assert s["back_to_backs"] == 1
    assert s["travel_verified_share"] == 0.0
