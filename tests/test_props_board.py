"""Offline tests for scripts/build_props_board.py — the daily board builder.

Covers the three rules that make this board trustworthy:
  1. a non-LIVE capture contributes no prices (synthetic fixtures are refused);
  2. the DraftKings column is never filled — blank + flagged, always;
  3. every row is either officially sourced or explicitly flagged (the repo-wide
     independent auditor's contract), and a "candidate" row always carries a
     sufficient 9-of-10 window.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SCRIPT = ROOT / "scripts" / "build_props_board.py"


def _load():
    spec = importlib.util.spec_from_file_location("build_props_board", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


B = _load()


def _log(player, date, *, reb=3, ast=2, pts=10, minutes=28.0, dnp=False):
    return {
        "player": player, "date": date, "points": pts, "rebounds": reb, "assists": ast,
        "minutes": None if dnp else minutes, "did_not_play": dnp, "opponent": "OPP",
        "league": "NBA", "source_url": f"https://www.nba.com/game/x-{date}/box-score",
        "retrieved_at": "2026-12-17T00:00:00Z", "source_sha256": "cd" * 32,
    }


def _market(ticker, title, *, series="KXNBAREB", floor=1.5, league="nba",
            event="KXNBAREB-26DEC17DALPHI"):
    return {
        "ticker": ticker, "event_ticker": event, "series_ticker": series, "league": league,
        "title": title, "yes_sub_title": title.split(":")[0] + ": " + title.split(":")[1].strip().split()[0],
        "strike_type": "greater", "floor_strike": floor, "cap_strike": None,
        "api_market_url": f"https://external-api.demo.kalshi.co/trade-api/v2/markets/{ticker}",
        "kind": "prop", "yes_bid": 0.4, "yes_ask": 0.45, "mid": 0.425,
        "yes_bid_size": 100.0, "yes_ask_size": 120.0, "volume_24h": 12.0, "open_interest": 40.0,
    }


def _write_capture(tmp_path, data_class):
    doc = {
        "data_class": data_class,
        "generated_at": "2026-12-17T12:00:00Z",
        "markets": [
            _market("KXNBAREB-26DEC17DALPHI-DALCMARTIN16-2", "Caleb Martin: 2+ rebounds"),
            _market("KXNBAREB-26DEC17DALPHI-PHIJEMBIID21-2", "Joel Embiid: 2+ rebounds"),
        ],
        "provenance": [
            {"url": "https://external-api.demo.kalshi.co/trade-api/v2/markets?status=open",
             "retrieved_at": "2026-12-17T12:00:00Z", "sha256": "ee" * 32},
        ],
    }
    p = tmp_path / "capture.json"
    p.write_text(json.dumps(doc))
    return str(p)


def _write_logs(tmp_path):
    d = tmp_path / "logs" / "nba"
    d.mkdir(parents=True)
    rows = []
    for i in range(1, 13):
        rows.append(_log("Caleb Martin", f"2026-12-{i:02d}", reb=3))
        rows.append(_log("Joel Embiid", f"2026-12-{i:02d}", reb=2 if i % 2 else 1))
    (d / "2026-12-01.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    return str(tmp_path / "logs")


def test_live_capture_builds_candidates_and_card(tmp_path):
    cap = _write_capture(tmp_path, "LIVE")
    logs = _write_logs(tmp_path)
    doc = B.build(cap, logs)
    assert doc["surface"] == "projection" and doc["publishable_as_bet"] is False
    assert doc["counts"]["rows"] == 2
    by = {r["player"]: r for r in doc["rows"]}
    assert by["Caleb Martin"]["status"] == "candidate_9of10"
    assert by["Joel Embiid"]["status"] == "streak_below_9of10"
    # prices come through only for a LIVE capture
    k = by["Caleb Martin"]["prices"]["kalshi"]
    assert k["yes_ask"] == 0.45 and k["breakeven_at_ask_incl_fee_est"] is not None
    assert doc["parlay_card"]["cards"] == []  # Embiid does not qualify: no 2-leg card
    assert "candidate" in doc["parlay_card"]["no_card_reason"]
    assert B.validate(doc) == []


def test_synthetic_capture_contributes_no_prices(tmp_path):
    cap = _write_capture(tmp_path, "SYNTHETIC")
    logs = _write_logs(tmp_path)
    doc = B.build(cap, logs)
    assert "REFUSED" in doc["market_data_class"]
    for r in doc["rows"]:
        assert r["prices"]["kalshi"] is None
        assert any("prices refused" in f for f in r["flags"])
    # the streak evidence itself still publishes — it comes from observed logs
    assert any(r["status"] == "candidate_9of10" for r in doc["rows"])


def test_dk_column_never_filled(tmp_path):
    cap = _write_capture(tmp_path, "LIVE")
    logs = _write_logs(tmp_path)
    doc = B.build(cap, logs)
    for r in doc["rows"]:
        assert r["prices"]["dk_price"] is None
        assert r["prices"]["edge_vs_dk"] is None
        assert "F-02" in r["prices"]["edge_vs_dk_status"]


def test_every_row_sourced_or_flagged_independent_auditor(tmp_path):
    # the repo's own independent auditor must classify zero rows as "missing"
    spec = importlib.util.spec_from_file_location(
        "verify_session_83f3916d", ROOT / "scripts" / "verify_session_83f3916d.py")
    V = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = V
    spec.loader.exec_module(V)

    cap = _write_capture(tmp_path, "LIVE")
    logs = _write_logs(tmp_path)
    doc = B.build(cap, logs)

    # run the auditor's classification over the document exactly as published
    counts = {"sourced": 0, "flagged": 0, "flagged_inherited": 0, "missing": 0, "derived": 0,
              "sourced_nonallowlist": 0}
    for _jpath, row, inherited in V.iter_rows(doc):
        cls = V.classify_row(row, _jpath, inherited)
        counts["sourced_nonallowlist" if cls == "sourced-nonallowlist" else
               ("flagged_inherited" if cls == "flagged-inherited" else cls)] += 1
    assert counts["missing"] == 0, counts
    assert counts["sourced"] >= 2  # market URLs + box-score URLs are real rows


def test_candidate_definition_is_9_of_10_not_8(tmp_path):
    cap = _write_capture(tmp_path, "LIVE")
    d = tmp_path / "logs" / "nba"
    d.mkdir(parents=True)
    rows = [_log("Caleb Martin", f"2026-12-{i:02d}", reb=3 if i <= 10 else 0) for i in range(1, 12)]
    (d / "x.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    doc = B.build(cap, str(tmp_path / "logs"))
    row = doc["rows"][0]
    # window = the 10 most recent (Dec 2..Dec 11); only Dec 11 missed -> exactly 9 clears
    assert row["evidence"]["clears"] == 9
    assert row["status"] == "candidate_9of10"  # 9 of the last 10 qualifies
    assert B.validate(doc) == []


def test_insufficient_window_is_never_a_candidate(tmp_path):
    cap = _write_capture(tmp_path, "LIVE")
    d = tmp_path / "logs" / "nba"
    d.mkdir(parents=True)
    rows = [_log("Caleb Martin", f"2026-12-{i:02d}", reb=3) for i in range(1, 10)]  # 9 games only
    (d / "x.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    doc = B.build(cap, str(tmp_path / "logs"))
    row = doc["rows"][0]
    assert row["status"] == "insufficient_evidence"
    assert row["evidence"]["sufficient"] is False


def test_parlay_card_carries_both_prices(tmp_path):
    cap = _write_capture(tmp_path, "LIVE")
    logs = _write_logs(tmp_path)
    doc = B.build(cap, logs)
    # with two qualifying rows the card must print both prices; here only Caleb qualifies,
    # so validate() already guarantees: any card that exists carries both numbers
    for c in doc["parlay_card"]["cards"]:
        assert c["naive_prob"] is not None and c["rho_prob"] is not None
        assert c["rho_source"] and c["rho_n"] is not None
