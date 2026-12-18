"""Offline tests for pipeline/core/streaks.py — the 9-of-10 evidence engine.

Nothing here touches the network.  Fixtures are synthetic log rows and Kalshi-shaped
market dicts; the engine's refusal paths (ambiguity, short windows, unknown stats,
range strikes, look-ahead) are tested as hard requirements, because a candidate
generator that guesses is worse than one that stays empty.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.core import streaks  # noqa: E402


def log(player, date, *, pts=10, reb=5, ast=3, minutes=30.0, dnp=False, opp="OPP", **extra):
    row = {
        "player": player, "date": date, "points": pts, "rebounds": reb, "assists": ast,
        "minutes": None if dnp else minutes, "did_not_play": dnp, "opponent": opp,
        "league": "NBA", "source_url": f"https://www.nba.com/game/x-{date}/box-score",
        "retrieved_at": "2026-12-17T00:00:00Z", "source_sha256": "ab" * 32,
    }
    row.update(extra)
    return row


def market(ticker="KXNBAREB-26DEC17DALPHI-DALCMARTIN16-2", *, title="Caleb Martin: 2+ rebounds",
           series="KXNBAREB", floor=1.5, cap=None, strike_type="greater", league="nba",
           event="KXNBAREB-26DEC17DALPHI"):
    return {
        "ticker": ticker, "event_ticker": event, "series_ticker": series, "league": league,
        "title": title, "yes_sub_title": title.split(":")[0] + ": " + title.split(":")[1].strip().split()[0],
        "strike_type": strike_type, "floor_strike": floor, "cap_strike": cap,
        "api_market_url": f"https://external-api.demo.kalshi.co/trade-api/v2/markets/{ticker}",
    }


# ---------------------------------------------------------------- parsing

def test_parse_standard_nba_prop():
    ln = streaks.parse_prop_market(market())
    assert ln is not None
    assert ln.player == "Caleb Martin"
    assert ln.stat_fields == ("rebounds",)
    assert ln.floor_strike == 1.5
    assert ln.game_date == "2026-12-17"
    assert ln.line_label == "2+ rebounds"
    assert ln.source_url.startswith("https://external-api.demo.kalshi.co/")


def test_parse_composite_prop():
    m = market(series="KXNBAPRA", title="Joel Embiid: 30+ points rebounds assists", floor=29.5)
    ln = streaks.parse_prop_market(m)
    assert ln.stat_fields == ("points", "rebounds", "assists")
    assert ln.line_label == "30+ points+rebounds+assists"


def test_refuses_range_strikes_and_unknown_stats():
    assert streaks.parse_prop_market(market(cap=4.5)) is None
    assert streaks.parse_prop_market(market(strike_type="less")) is None
    assert streaks.parse_prop_market(market(series="KXUNKNOWN", title="A Player: 2+ widgets")) is None


def test_event_date_parsing():
    assert streaks._event_date("KXNBAREB-26DEC17DALPHI") == "2026-12-17"
    assert streaks._event_date("garbage") is None


# ---------------------------------------------------------------- window

def _window(rows, floor=1.5, fields=("rebounds",), game_date="2026-12-17"):
    return streaks.build_window(rows, fields, floor, game_date=game_date)


def test_window_is_last_10_appearances_no_lookahead():
    rows = [log("Caleb Martin", f"2026-12-{d:02d}", reb=2) for d in range(1, 16)]
    rows.append(log("Caleb Martin", "2026-12-17", reb=9))  # slate day: must never be read
    w = _window(rows)
    assert w["games_in_window"] == 10
    assert all(g["date"] < "2026-12-17" for g in w["games"])
    assert w["games"][-1]["date"] == "2026-12-15"  # most recent before the slate day
    assert w["games"][0]["date"] == "2026-12-06"   # oldest of the 10


def test_dnp_excluded_and_counted():
    rows = [log("Caleb Martin", f"2026-12-{d:02d}", reb=2, dnp=(d in (3, 4))) for d in range(1, 12)]
    w = _window(rows)
    assert w["dnp_excluded"] == 2
    assert w["games_in_window"] == 9  # one short of evidence: fail closed later


def test_clear_uses_floor_strike():
    rows = [log("Caleb Martin", f"2026-12-{d:02d}", reb=2 if d % 2 else 1) for d in range(1, 12)]
    w = _window(rows)  # floor 1.5 -> cleared iff rebounds >= 2
    # 11 games, window keeps the 10 most recent (Dec 2..Dec 11); odd dates clear
    assert [g["date"] for g in w["games"]] == [f"2026-12-{d:02d}" for d in range(2, 12)]
    assert w["clears"] == 5


# ---------------------------------------------------------------- matching

def test_player_match_exact_beats_initial_rule():
    rows = [log("Kawhi Leonard", "2026-12-01"), log("K. Leonard", "2026-12-02")]
    got, err = streaks.match_player(rows, "Kawhi Leonard")
    # exact normalized-name match wins and returns only those rows
    assert err is None and len(got) == 1 and got[0]["player"] == "Kawhi Leonard"
    # when there is no exact match, a unique last-name + first-initial match is accepted
    got2, err2 = streaks.match_player([log("K. Leonard", "2026-12-02")], "Kawhi Leonard")
    assert err2 is None and len(got2) == 1


def test_player_match_fails_closed_on_ambiguity():
    rows = [log("Jalen Green", "2026-12-01"), log("Javonte Green", "2026-12-01")]
    got, err = streaks.match_player(rows, "J. Green")
    assert got == [] and "ambiguous" in err


def test_player_match_absent():
    got, err = streaks.match_player([log("Someone Else", "2026-12-01")], "Caleb Martin")
    assert got == [] and "no log rows" in err


# ---------------------------------------------------------------- evidence

def test_streak_evidence_needs_full_window():
    w = {"games_in_window": 9, "clears": 9, "games": [], "dnp_excluded": 0, "missing_stat_excluded": 0}
    ev = streaks.streak_evidence(w, 0.5)
    assert ev["sufficient"] is False
    assert ev["hit_rate"] is None and ev["wilson_95"] is None


def test_streak_evidence_numbers():
    w = {"games_in_window": 10, "clears": 9, "games": [], "dnp_excluded": 0, "missing_stat_excluded": 0}
    ev = streaks.streak_evidence(w, 0.6)
    assert ev["hit_rate"] == 0.9
    lo, hi = ev["wilson_95"]
    assert 0.0 < lo < 0.9 < hi <= 1.0
    # P(>=9 of 10 | p=0.6) = 10*0.6^9*0.4 + 0.6^10 ≈ 0.0403 + 0.0060 ≈ 0.0463
    assert abs(ev["selection_noise_p"] - 0.04635) < 5e-4
    assert ev["streak_z_vs_base"] is not None


def test_base_rate_unavailable_is_flagged_not_guessed():
    rows = [log("Caleb Martin", f"2026-12-{d:02d}", reb=2) for d in range(1, 12)]
    out = streaks.build_rows([market()], {"nba": rows})
    row = out["rows"][0]
    ev = row["evidence"]
    assert ev["base_rate"] is None
    assert ev["selection_noise_p"] is None
    assert any("selection-noise correction unavailable" in f for f in row["flags"])


# ---------------------------------------------------------------- board rows

def test_candidate_row_shape_and_provenance():
    rows = [log("Caleb Martin", f"2026-12-{d:02d}", reb=3) for d in range(1, 12)]
    rows += [log("Other Guy", f"2026-12-{d:02d}", reb=1) for d in range(1, 12)]
    out = streaks.build_rows([market()], {"nba": rows})
    row = out["rows"][0]
    assert row["status"] == "candidate_9of10"
    assert row["evidence"]["clears"] == 10
    assert row["source_url"].startswith("https://external-api.demo.kalshi.co/")
    # every window game carries its official box-score URL
    assert all(g["source_url"].startswith("https://www.nba.com/") for g in row["evidence"]["games"])
    assert out["provenance"], "provenance rows must be aggregated"
    # the DK column is blank and explicitly blocked — never filled with a substitute
    assert row["prices"]["dk_price"] is None
    assert "F-02" in row["prices"]["edge_vs_dk_status"]


def test_nfl_row_flagged_when_logs_lack_the_stat():
    rows = [log("Oronde Gadsden", f"2026-12-{d:02d}", reb=1) for d in range(1, 12)]
    m = market(ticker="KXNFLRECYDS-26DEC17SFLAC-LACOGADSDEN86-20",
               title="Oronde Gadsden: 20+ receiving yards", series="KXNFLRECYDS",
               floor=19.5, league="nfl", event="KXNFLRECYDS-26DEC17SFLAC")
    out = streaks.build_rows([m], {"nfl": rows})
    row = out["rows"][0]
    assert row["status"] == "insufficient_evidence"
    assert any("receiving_yards" in f for f in row["flags"])


def test_missing_log_feed_is_a_flag_not_a_guess():
    out = streaks.build_rows([market(league="ncaab")], {"nba": []})
    row = out["rows"][0]
    assert row["status"] == "insufficient_evidence"
    assert row["evidence"] is None
    assert any("no verified" in f for f in row["flags"])


def test_model_block_never_fakes_estimator_b():
    rows = [log("Caleb Martin", f"2026-12-{d:02d}", reb=3, minutes=25 + d) for d in range(1, 12)]
    out = streaks.build_rows([market()], {"nba": rows})
    row = out["rows"][0]
    m = row["model"]
    assert m["b_prob_clear"] is None
    assert "RidgeContext" in m["b_missing_reason"]
    assert row["prices"]["model_prob"] == m["a_prob_clear"]


# ---------------------------------------------------------------- parlay card

def test_parlay_card_prices_both_ways():
    mk_a = market(ticker="KXNBAREB-26DEC17DALPHI-DALCMARTIN16-2", title="Caleb Martin: 2+ rebounds")
    mk_b = market(ticker="KXNBAAST-26DEC17DALPHI-PHIJEMBIID21-6", title="Joel Embiid: 6+ assists",
                  series="KXNBAAST", floor=5.5)
    logs = [
        log("Caleb Martin", f"2026-12-{d:02d}", reb=3, ast=1) for d in range(1, 12)
    ] + [
        log("Joel Embiid", f"2026-12-{d:02d}", reb=2, ast=7) for d in range(1, 12)
    ]
    out = streaks.build_rows([mk_a, mk_b], {"nba": logs})
    card = streaks.build_parlay_card(out["rows"], {"nba": logs})
    assert len(card["cards"]) == 1
    c = card["cards"][0]
    assert c["naive_prob"] == round(1.0 * 1.0, 4)
    assert "rho_source" in c and c["rho_n"] == 10
    assert {s["rho"] for s in c["sensitivity"]} == {-0.2, 0.0, 0.2}
    assert all(leg["source_url"].startswith("https://external-api.demo.kalshi.co/") for leg in c["legs"])
    # both prices are always printed — never only the product (G6)
    assert c["rho_prob"] is not None and c["naive_prob"] is not None


def test_parlay_card_empty_state_is_explained():
    out = streaks.build_rows([market()], {"nba": []})
    card = streaks.build_parlay_card(out["rows"], {"nba": []})
    assert card["cards"] == []
    assert "candidate" in card["no_card_reason"]


def test_no_look_ahead_through_slate_day_in_card():
    rows = [log("Caleb Martin", f"2026-12-{d:02d}", reb=3) for d in range(1, 17)]
    out = streaks.build_rows([market()], {"nba": rows})
    assert all(g["date"] < "2026-12-17" for g in out["rows"][0]["evidence"]["games"])


def test_base_rate_excludes_slate_day_and_future_games():
    prior = [log("Caleb Martin", f"2026-12-{d:02d}", reb=3) for d in range(1, 12)]
    prior += [log("Other Guy", f"2026-12-{d:02d}", reb=1) for d in range(1, 12)]
    # These rows would change a league-wide base rate if the engine read them.
    with_future = prior + [
        log("Other Guy", "2026-12-17", reb=100),
        log("Other Guy", "2026-12-18", reb=100),
    ]
    row = streaks.build_rows([market()], {"nba": with_future})["rows"][0]
    # 11 clears / 22 prior appeared games; the two future Other Guy rows are excluded.
    assert row["evidence"]["base_rate"] == 0.5
    assert row["evidence"]["selection_noise_p"] is not None


def test_estimator_a_excludes_slate_day_and_future_games():
    prior = [log("Caleb Martin", f"2026-12-{d:02d}", reb=3, minutes=25 + d)
             for d in range(1, 12)]
    with_future = prior + [
        log("Caleb Martin", "2026-12-17", reb=100, minutes=100),
        log("Caleb Martin", "2026-12-18", reb=100, minutes=100),
    ]
    before = streaks.build_rows([market()], {"nba": prior})["rows"][0]
    after = streaks.build_rows([market()], {"nba": with_future})["rows"][0]
    model = after["model"]
    assert model["a_training_games"] == 11
    assert model["a_game_date_cutoff"] == "2026-12-17"
    assert model["a_no_lookahead"] is True
    assert model["a_excluded_not_prior"] == 2
    assert model["a_mean"] == before["model"]["a_mean"]
    assert model["a_prob_clear"] == before["model"]["a_prob_clear"]


def test_unparseable_market_date_fails_closed():
    rows = [log("Caleb Martin", f"2026-12-{d:02d}", reb=3) for d in range(1, 12)]
    row = streaks.build_rows([market(event="not-a-date")], {"nba": rows})["rows"][0]
    assert row["status"] == "insufficient_evidence"
    assert row["evidence"]["games_in_window"] == 0
    assert row["model"]["a_training_games"] == 0
    assert any("market date unparseable" in f for f in row["flags"])
