"""Tests for verified official captures and docs/data/verified_slate.json."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_verified_slate as bvs  # noqa: E402


def test_validate_official_url_enforces_allowlist():
    ok = bvs.validate_official_url("https://www.nba.com/standings", "test")
    assert ok == "https://www.nba.com/standings"
    with pytest.raises(ValueError):
        bvs.validate_official_url("http://www.nba.com/standings", "http_rejected")
    with pytest.raises(ValueError):
        bvs.validate_official_url("https://example.com/fake", "unofficial_host")
    with pytest.raises(ValueError):
        bvs.validate_official_url("", "empty")


def test_verified_slate_deterministic_and_checksums_match():
    on_disk = json.loads((ROOT / "docs" / "data" / "verified_slate.json").read_text(encoding="utf-8"))
    rebuilt = bvs.build()
    assert on_disk == rebuilt, "docs/data/verified_slate.json is out of sync with verified_inputs/"

    assert len(on_disk["input_checksums"]) == 7
    for fname, expected_sha in on_disk["input_checksums"].items():
        actual_sha = hashlib.sha256((ROOT / "verified_inputs" / fname).read_bytes()).hexdigest()
        assert actual_sha == expected_sha


def test_standings_sync_and_pinned_hca():
    d = bvs.build()
    by_league = {h["league"]: h for h in d["pinned_hca"]}
    assert by_league["NBA"]["teams_count"] == 30
    assert by_league["NBA"]["home_wins"] == 197
    assert by_league["NBA"]["home_losses"] == 191
    assert by_league["NBA"]["sync_delta_home_w_minus_road_l"] == 0
    assert by_league["NBA"]["sync_delta_home_l_minus_road_w"] == 0
    assert by_league["NBA"]["pinned"] is True

    assert by_league["NFL"]["teams_count"] == 32
    assert by_league["NFL"]["home_wins"] == 109
    assert by_league["NFL"]["home_losses"] == 98
    assert by_league["NFL"]["sync_delta_home_w_minus_road_l"] == 0
    assert by_league["NFL"]["sync_delta_home_l_minus_road_w"] == 0


def test_surface_separation_and_two_independent_estimators():
    d = bvs.build()
    assert d["surface_policy"]["projection_surface_publishable"] is True
    assert d["surface_policy"]["bet_surface_publishable"] is False
    assert d["surface_policy"]["bets_published"] == 0

    assert len(d["projections"]) == 4
    for p in d["projections"]:
        assert p["surface"] == "PROJECTION_ONLY"
        assert p["bet_publishable"] is False
        assert p["draftkings_price"] is None
        assert p["travel_km"] is None
        assert abs(p["disagreement_p_headline"] - abs(p["est_a_home_win_p"] - p["est_b_home_win_p"])) <= 0.0002
        expected_blend = 0.5 * (p["est_a_home_win_p"] + p["est_b_home_win_p"])
        assert abs(p["blend_home_win_p_underneath"] - expected_blend) <= 0.0002
        bvs.validate_official_url(p["source_url"], p["matchup"])

    by_matchup = {p["matchup"]: p for p in d["projections"]}
    # Dec 17 back-to-backs verified directly from Dec 16 schedule
    assert by_matchup["POR @ IND"]["home_b2b"] is True
    assert by_matchup["POR @ IND"]["away_b2b"] is False
    assert by_matchup["DAL @ PHI"]["away_b2b"] is True
    assert by_matchup["DAL @ PHI"]["home_b2b"] is False
    assert by_matchup["ATL @ DEN"]["away_b2b"] is False
    assert by_matchup["ATL @ DEN"]["home_b2b"] is False
    # Dec 20 DET @ BOS linked to live Kalshi demo market
    assert by_matchup["DET @ BOS"]["kalshi_demo_ticker"] == "KXNBAGAME-26DEC20DETBOS-BOS"
    assert by_matchup["DET @ BOS"]["kalshi_demo_yes_bid"] == "0.6100"
    assert by_matchup["DET @ BOS"]["kalshi_demo_yes_ask"] == "0.7200"


def test_irregularities_and_unverified_blanks_flagged():
    d = bvs.build()
    ids = {ir["id"] for ir in d["irregularities"]}
    for expected in (
        "IRR-GP-DAL",
        "IRR-GP-BKN",
        "IRR-INJ-DAL",
        "IRR-INJ-IND",
        "IRR-DK-ODDS",
        "IRR-ARENA-COORDS",
        "IRR-KALSHI-AUTH",
    ):
        assert expected in ids, f"Missing expected irregularity {expected}"

    # Verify in-progress games stay excluded from finals settlement
    assert len(d["verified_finals"]["nba_dec16"]) == 9
    assert len(d["verified_finals"]["nba_in_progress_excluded"]) == 4
    for g in d["verified_finals"]["nba_dec16"]:
        assert g["status"].upper() == "FINAL"
        assert g["quarter_scores"] is None  # left blank, never inferred
        bvs.validate_official_url(g["source_url"], g["game_id"])

    # Verify Kalshi boundary market left unverified fields as None
    km = {m["ticker"]: m for m in d["kalshi_v2"]["live_demo_nba_markets"]}
    assert km["KXNBAGAME-26DEC21PHXMIN-MIN"]["yes_bid_dollars"] is None
    assert km["KXNBAGAME-26DEC21PHXMIN-MIN"]["yes_ask_dollars"] is None
    assert km["KXNBAGAME-26DEC21PHXMIN-MIN"]["volume_fp"] is None


def test_no_private_keys_in_verified_artifacts():
    targets = list((ROOT / "verified_inputs").glob("*.json")) + [
        ROOT / "docs" / "data" / "verified_slate.json",
        ROOT / "docs" / "verified-slate.html",
        ROOT / "scripts" / "build_verified_slate.py",
    ]
    for p in targets:
        text = p.read_text(encoding="utf-8")
        assert "BEGIN PRIVATE KEY" not in text
        assert "BEGIN RSA PRIVATE KEY" not in text
        assert "BEGIN EC PRIVATE KEY" not in text
