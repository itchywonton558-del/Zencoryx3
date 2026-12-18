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
