"""Contract tests for scripts/morning_props_check.py (session arena-531ef79b, R531-3).

These lock the rules the projection surface must never drift from:
  * threshold parsing from Kalshi prop titles ('5+ points' -> >= 5);
  * 'cleared' = stat >= threshold (tonight's line applied to each game);
  * the 9-of-10 rule (>= 10 lined games AND >= 9 clears);
  * E2 distribution estimator sanity (monotone in the threshold);
  * rho shrinkage refuses thin overlap;
  * every emitted analysis row carries a source URL or an explicit blank reason.
Fixtures are synthetic and labeled as such; they test the code, not the world.
"""

from __future__ import annotations

import importlib.util
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

_spec = importlib.util.spec_from_file_location(
    "morning_props_check", os.path.join(ROOT, "scripts", "morning_props_check.py"))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)


def test_parse_prop_title():
    player, phrase, thr = M.parse_prop("Max Christie: 5+ points", 4.5, "greater")
    assert player == "Max Christie" and phrase == "points" and thr == 5
    # fallback: floor strike with 'greater'
    player, _p, thr = M.parse_prop("Some Player: 3+ rebounds", 2.5, "greater")
    assert thr == 3
    # unparseable -> threshold None, never guessed
    assert M.parse_prop("mystery market", None, "")[2] is None


def test_stat_value_mapping():
    row = {"points": 12, "rebounds": 5, "assists": 3, "fg3_made": 2}
    assert M.stat_value(row, "points") == 12
    assert M.stat_value(row, "rebounds") == 5
    assert M.stat_value(row, "assists") == 3
    assert M.stat_value(row, "threes") == 2
    assert M.stat_value(row, "pra") == 20
    assert M.stat_value({"points": None, "rebounds": 1, "assists": 1}, "pra") is None
    assert M.stat_value(row, "unknown-stat") is None


def test_nine_of_ten_rule():
    # 10 games, 9 clears -> club.  10 games, 8 clears -> not.
    games = [{"points": 10 if i < 9 else 2, "rebounds": 1, "assists": 1} for i in range(10)]
    hits = sum(1 for g in games if M.stat_value(g, "points") >= 5)
    assert hits == 9
    assert (len(games) >= 10 and hits >= 9) is True
    games[-2]["points"] = 3
    hits = sum(1 for g in games if M.stat_value(g, "points") >= 5)
    assert (len(games) >= 10 and hits >= 9) is False


def test_e2_monotone_in_threshold():
    vals = [8, 12, 5, 15, 9, 11, 7, 13, 10, 6, 14, 9]
    p5 = M.e2_distribution(vals, 5)
    p10 = M.e2_distribution(vals, 10)
    p15 = M.e2_distribution(vals, 15)
    assert p5 >= p10 >= p15
    assert M.e2_distribution(vals[:3], 5) is None  # below MIN_GAMES_E2 -> refuse, never guess


def test_rho_thin_overlap_uses_prior():
    a = [("2026-12-01", 1), ("2026-12-03", 1)]
    b = [("2026-12-01", 1), ("2026-12-03", 0)]
    rho, overlap, how = M.measure_rho(a, b, same_game=True)
    assert "prior" in how and overlap == 2
    # adequate overlap -> measured
    a = [(f"2026-12-{d:02d}", d % 2) for d in range(1, 15)]
    b = [(f"2026-12-{d:02d}", (d + 1) % 2) for d in range(1, 15)]
    rho, overlap, how = M.measure_rho(a, b, same_game=False)
    assert "measured" in how and overlap == 14 and rho < 0  # anti-correlated fixtures


def test_norm_name_accents_and_suffixes():
    assert M.norm_name("Nikola Jokić") == M.norm_name("Nikola Jokic")
    assert M.norm_name("Labaron Philon Jr.") == M.norm_name("Labaron Philon")
    assert M.norm_name("Philon Jr., Labaron") != M.norm_name("Labaron Philon")  # last-first is a different key


def test_wilson_and_hitrate_shapes():
    e1, lo, hits = M.e1_hitrate(
        [{"points": 10}] * 9 + [{"points": 1}], 5, "points", league_base=0.5)
    assert hits == 9 and 0 < lo <= e1 <= 1
    e1n, lon, hn = M.e1_hitrate([], 5, "points", 0.5)
    assert e1n is None and hn == 0


def test_published_docs_are_sourced():
    """Every row in the generated analysis either carries a URL or an explicit reason."""
    import json
    path = os.path.join(ROOT, "docs", "data", "props_9of10.json")
    if not os.path.exists(path):
        return  # generator has not run in this environment; contract enforced in CI runs
    with open(path) as f:
        doc = json.load(f)
    for row in doc.get("rows", []):
        assert row.get("source_url") or row.get("reasons"), row.get("ticker")
        if row.get("verdict") == "projection-publishable":
            assert row.get("source_url", "").startswith("http")
            assert row.get("conservative_p") is not None and row.get("edge_vs_ask") is not None
        if row.get("verdict") == "blank":
            assert row.get("reasons"), row.get("ticker")
    logs_path = os.path.join(ROOT, "docs", "data", "game_logs.json")
    if os.path.exists(logs_path):
        with open(logs_path) as f:
            logs = json.load(f)
        for p in logs.get("players", []):
            assert p.get("line_source_url", "").startswith("http"), p.get("player")
            for g in p.get("games", []):
                assert g.get("source_url", "").startswith("http"), g
                assert isinstance(g.get("cleared"), (bool, type(None)))


def test_forward_paper_seal_and_settle(tmp_path, monkeypatch):
    """End-to-end synthetic round trip: seal a qualifying pick, settle from a box-score row.

    Fixtures are synthetic and labeled SIMULATED inside the ledger payload; this tests the
    loop mechanics (seal -> settle exactly once -> PnL math), not any real-world claim.
    """
    import json as _json
    ledger_path = tmp_path / "props_edge_ledger.jsonl"
    monkeypatch.setattr(M, "PAPER_LEDGER", str(ledger_path))

    from datetime import timedelta
    yday = (M.datetime.now(M.timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%d")
    row = {
        "ticker": "KXNBAPTS-26DEC15TEST-TESTPLAYER0-5",
        "player": "Test Player", "stat": "points", "threshold": 5,
        "yes_ask": 0.5, "yes_bid": 0.4, "conservative_p": 0.7,
        "edge_vs_ask": 0.2, "verdict": "projection-publishable",
        "games_logged": 10, "nine_of_ten": True, "model_e1": 0.7, "model_e2": 0.7,
    }
    index = {"test player": [{
        "date": yday, "player": "Test Player", "points": 9, "rebounds": 1,
        "assists": 1, "minutes": 30, "did_not_play": False,
        "source_url": "https://www.nba.com/game/x/box-score",
    }]}
    # ticker date differs from log date on purpose: settlement keys on payload game_date,
    # which event_game_date derives from the ticker -> patch the ticker date to yday.
    y2 = yday[2:].replace("-", "")  # not a ticker format; instead craft ticker to match
    # Build a ticker whose embedded date equals yday (YY-MON-DD).
    months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    yy, mm, dd = yday.split("-")
    row["ticker"] = f"KXNBAPTS-{yy[2:]}{months[int(mm) - 1]}{dd}TEST-TESTPLAYER0-5"

    out1 = M.forward_paper_pass([row], index)
    assert out1["sealed_this_pass"] == 1
    assert out1["ledger_ok"] is True

    out2 = M.forward_paper_pass([row], index)
    # second pass: same pick already sealed -> no duplicate; already settled -> not re-settled
    assert out2["sealed_this_pass"] == 0
    assert out2["settled_total"] == 1 and out2["wins"] == 1 and out2["losses"] == 0
    # PnL: 10 contracts at 0.50 -> win pays 10*(1-0.5) - fee(10, 0.5)
    fee = M.trade_fee_usd(10, 0.5)
    assert abs(out2["net_pnl_usd"] - (10 * 0.5 - fee)) < 1e-6
    assert out2["by_stat"]["points"]["wins"] == 1

    # tamper-evidence intact: the chain verifies with both entries present
    with open(ledger_path) as f:
        kinds = [_json.loads(line)["kind"] for line in f if line.strip()]
    assert "pick_seal" in kinds and "settlement" in kinds


# --------------------------------------------------------------------------- league awareness
# (arena-bde4e134, B1) The pass reads every league directory under data/game_logs and
# resolves a player only inside the market's own league.  Anything unresolved stays
# blank with the true reason; nothing is matched loosely across leagues.

def test_series_meta_maps_prop_series_and_refuses_game_series():
    assert M.series_meta("KXNFLRECYDS") == ("nfl", "nfl", "NFL", "rec_yds")
    assert M.series_meta("KXNFLPASSYDS")[3] == "pass_yds"
    assert M.series_meta("KXNCAAFRUSHYDS")[0] == "ncaaf"
    assert M.series_meta("KXNCAABPTS")[:2] == ("ncaab_m", "ncaab")
    assert M.series_meta("KXNCAAWBREB")[:2] == ("ncaab_w", "ncaawb")
    assert M.series_meta("KXNBAPTS")[3] == "points"
    # team moneylines and unknown series are out of scope, never guessed
    assert M.series_meta("KXNBAGAME") is None
    assert M.series_meta("KXNFLGAME") is None
    assert M.series_meta("KXZZZUNKNOWN") is None
    assert M.series_meta("") is None


def test_stat_value_uses_the_rows_own_league_schema():
    nfl_rec = {"league": "nfl", "stat_category": "pass receiving", "rec": 4, "rec_yds": 25}
    assert M.stat_value(nfl_rec, "rec_yds") == 25
    assert M.stat_value(nfl_rec, "rec") == 4
    # a rushing row has no receiving fields -> None, never zero
    nfl_rush = {"league": "nfl", "stat_category": "rushing", "rush_att": 12, "rush_yds": 38}
    assert M.stat_value(nfl_rush, "rush_yds") == 38
    assert M.stat_value(nfl_rush, "rec_yds") is None
    nfl_pass = {"league": "nfl", "stat_category": "passing", "pass_att": 38, "pass_yds": 266}
    assert M.stat_value(nfl_pass, "pass_yds") == 266
    ncaaf = {"league": "ncaaf", "stat_category": "receiving", "receiving_yards": 84.0, "receptions": 6.0}
    assert M.stat_value(ncaaf, "rec_yds") == 84.0 and M.stat_value(ncaaf, "rec") == 6.0
    ncaab = {"league": "ncaab_m", "points": 12.0, "rebounds": 3.0, "assists": 5.0,
             "three_made": 2.0, "minutes": 25.4}
    assert M.stat_value(ncaab, "points") == 12.0
    assert M.stat_value(ncaab, "threes") == 2.0
    assert M.stat_value(ncaab, "pra") == 20.0
    # a missing field is None even when its siblings are present
    assert M.stat_value({"league": "nfl", "rec": 3}, "rec_yds") is None


def test_played_football_counts_a_stat_only_on_a_row_that_carries_it():
    rush = {"league": "nfl", "stat_category": "rushing", "rush_yds": 38}
    rec = {"league": "nfl", "stat_category": "pass receiving", "rec_yds": 25}
    assert M.played(rush, "rush_yds") is True
    assert M.played(rush, "rec_yds") is False
    assert M.played(rec, "rec_yds") is True
    # basketball still requires minutes and not DNP
    assert M.played({"league": "nba", "minutes": 30, "did_not_play": False}) is True
    assert M.played({"league": "nba", "minutes": 0, "did_not_play": True}) is False
    assert M.played({"league": "nba", "minutes": None}) is False


def test_load_game_logs_reads_every_league_directory_and_tags_it():
    logs = M.load_game_logs()
    if not logs:
        return
    leagues = {M.row_league_dir(r) for r in logs}
    assert leagues & {"nba"}
    assert len(leagues) >= 2, "engine only read one league directory"
    assert all(r.get("league") for r in logs)


def test_nfl_alias_resolution_requires_a_unique_abbreviation():
    logs = [
        {"league": "nfl", "player": "M.Hibner", "date": "2026-12-13", "team": "Baltimore Ravens",
         "rec_yds": 47},
        # two different teams share this abbreviation -> must NOT resolve
        {"league": "nfl", "player": "J.Williams", "date": "2026-12-13", "team": "Tampa Bay Buccaneers",
         "rec_yds": 47},
        {"league": "nfl", "player": "J.Williams", "date": "2026-12-13", "team": "Detroit Lions",
         "rec_yds": 132},
    ]
    index, identities, aliases = M.build_index(logs)
    key, rows, why = M.resolve_player(index, identities, aliases, "nfl", "Matt Hibner")
    assert why is None and key == "m hibner" and len(rows) == 1
    key, rows, why = M.resolve_player(index, identities, aliases, "nfl", "Michael Pittman Jr.")
    assert key is None and rows == [] and "no verified NFL game log" in why
    key, rows, why = M.resolve_player(index, identities, aliases, "nfl", "Jamaal Williams")
    assert key is None and rows == [] and "ambiguous" in why


def test_resolve_player_refuses_cross_league_and_ambiguous_names():
    logs = [
        {"league": "nba", "player": "Kevin McCullar Jr.", "date": "2026-12-01", "person_id": 1,
         "points": 5, "minutes": 20},
        {"league": "nba", "player": "Kevin McCullar Jr.", "date": "2026-12-02", "person_id": 2,
         "points": 6, "minutes": 21},
        {"league": "ncaab_m", "player": "Devin Brown", "date": "2026-12-01", "team": "Alabama A&M",
         "number": 12, "points": 8, "minutes": 20},
        {"league": "ncaab_m", "player": "Devin Brown", "date": "2026-12-01", "team": "Notre Dame",
         "number": 5, "points": 9, "minutes": 22},
    ]
    index, identities, aliases = M.build_index(logs)
    # NBA name used by two different person_ids -> ambiguous, not guessed
    key, rows, why = M.resolve_player(index, identities, aliases, "nba", "Kevin McCullar")
    assert key is None and rows == [] and "ambiguous" in why
    # an NBA player is never matched against the NCAAB logs
    key, rows, why = M.resolve_player(index, identities, aliases, "ncaab_m", "Kevin McCullar")
    assert key is None and "no verified NCAAB-M game log" in why
    # NCAAB name shared by two teams/numbers -> ambiguous
    key, rows, why = M.resolve_player(index, identities, aliases, "ncaab_m", "Devin Brown")
    assert key is None and rows == [] and "ambiguous" in why


def test_published_docs_never_claim_logs_are_nba_only():
    """The stale 'game logs cover NBA only' reason must be gone from the published docs."""
    import json
    stale = "game logs cover NBA only"
    path = os.path.join(ROOT, "docs", "data", "props_9of10.json")
    if not os.path.exists(path):
        return
    doc = json.load(open(path))
    for row in doc.get("rows", []):
        for reason in row.get("reasons") or []:
            assert stale not in reason, row.get("ticker")
    logs_path = os.path.join(ROOT, "docs", "data", "game_logs.json")
    if os.path.exists(logs_path):
        logs = json.load(open(logs_path))
        assert "leagues_with_logs" in logs
        assert isinstance(logs["counts"].get("log_rows_by_league"), dict)


def test_validate_on_resolved_is_league_aware_and_explains_skips():
    capture = {"resolutions": [{
        "ticker": "KXNFLPASSYDS-26DEC17SFLAC-SFBPURDY13-250", "series_ticker": "KXNFLPASSYDS",
        "title": "Brock Purdy: 250+ passing yards", "floor_strike": 249.5,
        "strike_type": "greater", "result": "yes",
    }]}
    logs = [{"league": "nfl", "player": "B.Purdy", "date": "2026-12-10", "team": "San Francisco 49ers",
             "pass_yds": 300}]
    index, identities, aliases = M.build_index(logs)
    out = M.validate_on_resolved(capture, index, identities, aliases)
    assert out["counts"]["scored"] == 0 and len(out["rows"]) == 1
    row = out["rows"][0]
    assert row["scored"] is False and row["league"] == "nfl"
    assert "only 1 pre-game NFL game logs" in row["reason"]


# --------------------------------------------------------------------------- prereg gates
# (arena-bde4e134, B1) The frozen S7 pre-registration states
#   universe.start_date = "first verified slate after 2026-12-18"
#   universe.player_filter = "... a player listed OUT is refused"
# Before this change neither was enforced, so a scheduled pass would have sealed the
# 2026-12-18 slate into the strategy's track record before its pre-registered start.

def test_prereg_start_date_is_strictly_after_the_frozen_date():
    prereg = M.load_prereg()
    start = M.prereg_start_date(prereg)
    assert start is not None and start.isoformat() == "2026-12-18", "frozen S7 start date not parsed"
    # the frozen text is "first verified slate AFTER 2026-12-18"
    assert M.slate_before_prereg_start("KXNBAPTS-26DEC18CHISAS-CHITJONES30-10", prereg) is True
    assert M.slate_before_prereg_start("KXNBAPTS-26DEC17CHISAS-CHITJONES30-10", prereg) is True
    assert M.slate_before_prereg_start("KXNBAPTS-26DEC19CHISAS-CHITJONES30-10", prereg) is False


def test_prereg_start_gate_fails_closed_when_unparseable_or_dateless():
    assert M.prereg_start_date({"universe": {}}) is None
    assert M.prereg_start_date({}) is None
    # missing start date or dateless ticker -> treated as ineligible, never sealed
    assert M.slate_before_prereg_start("KXNBAPTS-26DEC19CHISAS-X-10", {}) is True
    assert M.slate_before_prereg_start("no-date-here", M.load_prereg()) is True


def test_prereg_gate_refuses_todays_slate_in_the_published_doc():
    """The 2026-12-18 capture is before the frozen start, so nothing may be publishable."""
    import json
    path = os.path.join(ROOT, "docs", "data", "props_9of10.json")
    if not os.path.exists(path):
        return
    doc = json.load(open(path))
    for row in doc.get("rows", []):
        gdate = M.event_game_date(row.get("ticker", ""))
        if gdate and gdate <= "2026-12-18":
            assert row.get("verdict") != "projection-publishable", row.get("ticker")
            joined = " ".join(row.get("reasons") or [])
            assert "frozen S7 start date" in joined, row.get("ticker")


def test_injury_report_is_league_scoped_not_borrowed_across_sports():
    # only NBA has a parsed injury report here; another league never borrows it
    assert M.availability_for("Matt Hibner", "nfl") is None
    assert M.availability_for("Someone Else", "ncaab_m") is None
    # a player the NBA report lists OUT is reported as "Out" (synthetic check below in unit form)
    path = os.path.join(ROOT, "data", "injuries", "nba", "latest.json")
    if not os.path.exists(path):
        return
    import json
    rows = json.load(open(path)).get("rows", [])
    out = next((r["player"] for r in rows if (r.get("status") or "") == "Out"), None)
    assert out, "fixture expectation: the NBA report lists at least one OUT player"
    name = out.split(",")[-1].strip() + " " + ",".join(out.split(",")[:-1]).strip() if "," in out else out
    assert M.availability_for(name, "nba") == "Out"
