"""Offline tests for scripts/build_dk_feed.py (session arena-1242aca9, task 1242-4)."""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import build_dk_feed as B  # noqa: E402


def _row(league="nba", event_id="1", true_odds=1.9, market="Moneyline", **kw):
    base = {
        "league": league, "league_id": "42648", "league_name": "NBA",
        "event_id": event_id, "event": "A @ B", "start": "2026-12-19T00:10:00Z",
        "status": "NOT_STARTED", "home": "B", "away": "A",
        "market_id": "1_" + event_id, "market": market, "subcategory_id": 4511,
        "main_market": True,
        "selection_id": "s_" + league + "_" + event_id, "selection": "A",
        "outcome": "Away", "points": None, "american_raw": "-110", "american": -110,
        "decimal_display": "1.91", "true_odds": true_odds, "main_selection": True,
        "source_url": "https://sportsbook-nash.draftkings.com/api/sportscontent/dkusva/v1/leagues/42648",
        "retrieved_at": "2026-12-18T23:00:00Z", "doc_sha256": "a" * 64,
    }
    base.update(kw)
    return base


def _write_daily(tmp_path, rows, captured_at="2026-12-18T23:00:00Z", leagues=("nba",)):
    dk_dir = tmp_path / "dk"
    dk_dir.mkdir(parents=True, exist_ok=True)
    league_counts = {}
    for lg in leagues:
        league_counts[lg] = {"events": 1, "markets": 1, "selections": 2,
                             "rows": sum(1 for r in rows if r["league"] == lg),
                             "dropped": {}}
    doc = {
        "schema": "1242aca9/dk-sportscontent/1/daily", "data_class": "OBSERVED",
        "date": captured_at[:10], "site": "dkusva", "host": "sportsbook-nash.draftkings.com",
        "captures": [{
            "captured_at": captured_at,
            "leagues": {lg: {
                "source_url": "https://sportsbook-nash.draftkings.com/api/sportscontent/dkusva/v1/leagues/x",
                "retrieved_at": captured_at, "doc_sha256": "a" * 64, "http_status": 200,
                "counts": league_counts[lg]} for lg in leagues},
        }],
        "latest": {"captured_at": captured_at, "rows": rows, "league_counts": league_counts},
    }
    path = dk_dir / f"dk_{captured_at[:10]}.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return str(dk_dir)


def _write_history(tmp_path, lines):
    h = tmp_path / "dk" / "history"
    h.mkdir(parents=True, exist_ok=True)
    (h / "ncaab_w.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n",
                                     encoding="utf-8")
    return str(h)


def test_build_without_capture_publishes_unobserved_not_zeros(tmp_path):
    out = str(tmp_path / "out.json")
    doc = B.build(str(tmp_path / "dk"), str(tmp_path / "history"), out)
    assert doc["rows"] == []
    assert len(doc["unobserved"]) == 5
    assert doc["freshness"]["captured_at"] is None
    stored = json.load(open(out, encoding="utf-8"))
    assert stored["counts"]["rows"] == 0
    assert all(u["reason"] for u in stored["unobserved"])


def test_build_publishes_rows_with_provenance(tmp_path):
    dk_dir = _write_daily(tmp_path, [_row(), _row(event_id="2", league="nba")])
    out = str(tmp_path / "out.json")
    doc = B.build(dk_dir, str(tmp_path / "history"), out)
    assert doc["counts"]["rows"] == 2
    assert doc["counts"]["leagues"] == 1
    assert doc["leagues"][0]["league"] == "nba"
    assert doc["leagues"][0]["source_url"].startswith("https://sportsbook-nash.")
    assert doc["freshness"]["fresh"] is True
    assert doc["freshness"]["captured_at"] == "2026-12-18T23:00:00Z"
    for row in doc["rows"]:
        assert row["source_url"].startswith("https://")
        assert row["doc_sha256"] == "a" * 64
    assert {u["league"] for u in doc["unobserved"]} == {"nfl", "ncaaf", "ncaab_m", "ncaab_w"}


def test_build_flags_missing_leagues_as_unobserved(tmp_path):
    dk_dir = _write_daily(tmp_path, [_row()], leagues=("nba",))
    doc = B.build(dk_dir, str(tmp_path / "history"), str(tmp_path / "out.json"))
    unobs = {u["league"] for u in doc["unobserved"]}
    assert unobs == {"nfl", "ncaaf", "ncaab_m", "ncaab_w"}


def test_freshness_goes_stale_past_threshold(tmp_path):
    dk_dir = _write_daily(tmp_path, [_row()], captured_at="2026-12-18T03:00:00Z")
    doc = B.build(dk_dir, str(tmp_path / "history"), str(tmp_path / "out.json"))
    # the capture is hours old relative to now (test runs at wall-clock time)
    assert doc["freshness"]["fresh"] is False
    assert doc["freshness"]["age_minutes"] > B.FRESH_MINUTES


def test_history_stats_and_events_are_ordered_and_sourced(tmp_path):
    lines = [
        {"captured_at": "2026-12-18T22:00:00Z", "league": "ncaab_w", "event": "A @ B",
         "market": "Moneyline", "selection": "A", "points": None,
         "prev_true_odds": 1.9, "true_odds": 2.1, "delta_true_odds": 0.2,
         "american": 110, "change": "price",
         "source_url": "https://sportsbook-nash.draftkings.com/api/sportscontent/dkusva/v1/leagues/36647",
         "doc_sha256": "b" * 64},
        {"captured_at": "2026-12-18T21:00:00Z", "league": "ncaab_w", "event": "A @ B",
         "market": "Moneyline", "selection": "A", "points": None,
         "prev_true_odds": 1.8, "true_odds": 1.9, "delta_true_odds": 0.1,
         "american": -110, "change": "price",
         "source_url": "https://sportsbook-nash.draftkings.com/api/sportscontent/dkusva/v1/leagues/36647",
         "doc_sha256": "b" * 64},
    ]
    hdir = _write_history(tmp_path, lines)
    stats, events = B.history_stats(hdir, window_hours=24)
    assert stats[0]["league"] == "ncaab_w"
    assert stats[0]["lines"] == 2
    assert stats[0]["max_abs_delta_last_window"] == pytest.approx(0.2)
    assert [e["captured_at"] for e in events] == ["2026-12-18T22:00:00Z",
                                                  "2026-12-18T21:00:00Z"]
    assert all(e["source_url"].startswith("https://") for e in events)


def test_history_events_are_capped(tmp_path):
    lines = [{"captured_at": f"2026-12-18T{i // 60:02d}:{i % 60:02d}:00Z", "league": "nba",
              "event": "A @ B", "market": "Moneyline", "selection": "A",
              "prev_true_odds": 1.0, "true_odds": 1.1, "delta_true_odds": 0.1,
              "change": "price",
              "source_url": "https://sportsbook-nash.draftkings.com/x", "doc_sha256": "c" * 64}
             for i in range(200)]
    hdir = _write_history(tmp_path, lines)
    _, events = B.history_stats(hdir, events_limit=150)
    assert len(events) == 150


def test_row_cap_truncates_and_explains():
    rows = [_row(event_id=str(i), market="First Team To Score" if i % 2 else "Moneyline")
            for i in range(B.MAX_ROWS + 50)]
    kept, info = B.cap_rows(rows)
    assert info["truncated"] is True
    assert info["rows_observed"] == B.MAX_ROWS + 50
    assert all(r["market"] in B.GAME_LINE_MARKETS for r in kept)


def test_check_passes_on_a_good_document(tmp_path):
    dk_dir = _write_daily(tmp_path, [_row()])
    out = str(tmp_path / "out.json")
    B.build(dk_dir, str(tmp_path / "history"), out)
    assert B.check(out) == 0


def test_check_fails_when_a_row_loses_its_source(tmp_path):
    dk_dir = _write_daily(tmp_path, [_row()])
    out = str(tmp_path / "out.json")
    B.build(dk_dir, str(tmp_path / "history"), out)
    doc = json.load(open(out, encoding="utf-8"))
    del doc["rows"][0]["source_url"]
    json.dump(doc, open(out, "w", encoding="utf-8"))
    assert B.check(out) == 1


def test_check_fails_on_wrong_schema(tmp_path):
    out = str(tmp_path / "out.json")
    json.dump({"schema": "wrong", "rows": [], "unobserved": [{"league": "nba", "reason": "x"}]},
              open(out, "w", encoding="utf-8"))
    assert B.check(out) == 1


def test_cli_build_and_check_round_trip(tmp_path, capsys):
    dk_dir = _write_daily(tmp_path, [_row()])
    out = str(tmp_path / "out.json")
    assert B.main(["--dk-dir", dk_dir, "--history-dir", str(tmp_path / "h"),
                   "--out", out]) == 0
    captured = capsys.readouterr().out
    assert '"rows":1' in captured.replace(" ", "")
    assert B.main(["--check", "--out", out]) == 0


def test_built_doc_exposes_history_stats_and_limits_for_the_page(tmp_path):
    dk_dir = _write_daily(tmp_path, [_row()])
    hdir = tmp_path / "history"
    hdir.mkdir()
    (hdir / "nba.jsonl").write_text(json.dumps({
        "captured_at": "2026-12-18T23:00:00Z", "change": "price",
        "delta_true_odds": -0.03, "true_odds": 1.9, "prev_true_odds": 1.93,
        "event": "A @ B", "market": "Moneyline", "selection": "A",
        "source_url": "https://sportsbook-nash.draftkings.com/x"}) + "\n",
        encoding="utf-8")
    doc = B.build(dk_dir, str(hdir), str(tmp_path / "out.json"))
    stats = doc["history_stats"]
    assert isinstance(stats, list) and stats and stats[0]["league"] == "nba"
    assert stats[0]["max_abs_delta_last_window"] == 0.03
    limits = doc["limits"]
    assert limits["freshness_threshold_minutes"] == 180
    assert limits["row_cap"] == 8000
    assert B.check(str(tmp_path / "out.json")) == 0
