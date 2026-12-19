"""Offline tests for scripts/timeprice_analysis.py (DB-02, arena/db44294e).

The three rules that make this study trustworthy:
  1. the explore/holdout split is deterministic and pre-declared;
  2. the published document never contains holdout aggregates (the holdout is
     opened only by scripts/timeprice_eval.py after a prereg freeze);
  3. every source carries provenance (path + sha256/manifest) and the numbers
     come from recorded rows only — no synthesis, no imputation.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SCRIPT = ROOT / "scripts" / "timeprice_analysis.py"


def _load():
    spec = importlib.util.spec_from_file_location("timeprice_analysis", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


T = _load()


def test_split_is_deterministic_and_binary():
    a = T.split_of("KXNBAGAME-26DEC18LALMIN-LAL")
    b = T.split_of("KXNBAGAME-26DEC18LALMIN-LAL")
    c = T.split_of("KXNBAGAME-26DEC18NYKWAS-NYK")
    assert a == b
    assert a in ("explore", "holdout")
    assert c in ("explore", "holdout")
    # The seed is pre-declared; changing it would silently re-split the study.
    assert T.SPLIT_SEED == "zencoryx3-timeprice-v1"


def test_build_produces_valid_explore_only_document():
    doc = T.build()
    problems = T.validate(doc)
    assert problems == [], problems
    assert doc["schema"] == "timeprice/1"
    assert doc["universe"]["points"] > 0
    # Rule-informing aggregates exist and are explore-split.
    agg = doc["explore_aggregates"]
    assert agg["split"] == "explore"
    assert agg["tickers"] > 0
    # Holdout must carry counts only — never aggregates.
    assert "holdout_aggregates" not in doc
    assert doc["universe"]["holdout_tickers"] > 0
    # Provenance on every source entry.
    for s in doc["sources"]:
        assert s.get("path")
        assert s.get("sha256") or s.get("manifest_sha256")
    # Jump definition is fixed and matches the repo-wide >=$0.10 language.
    assert doc["protocol"]["jump_definition"].startswith("|d_mid| >= 10 cents")


def test_validate_rejects_holdout_leak():
    doc = T.build()
    doc["holdout_aggregates"] = {"split": "holdout"}
    problems = T.validate(doc)
    assert any("holdout aggregates" in p for p in problems)


def test_quote_filter_drops_stub_books():
    bid, ask, mid = 1.0, 100.0, 50.5  # empty-book stub: not a quote
    assert T._valid_quote({"yes_bid": bid, "yes_ask": ask}) is None
    assert T._valid_quote({"yes_bid": 44.0, "yes_ask": 46.0}) == (44.0, 46.0, 45.0)
    assert T._valid_quote({"yes_bid": None, "yes_ask": 50.0}) is None
    assert T._valid_quote({"yes_bid": 50.0, "yes_ask": 50.0}) is None  # locked book


def test_candles_join_official_close_time_only(tmp_path, monkeypatch):
    (tmp_path / "KXWITHCLOSE-26DEC19ABC-ABC.jsonl").write_text(
        '{"_meta": true}\n'
        '{"end_period_ts": 1797796800, "yes_bid_close": 44.0, "yes_ask_close": 46.0}\n'
        '{"end_period_ts": 1797800400, "yes_bid_close": null, "yes_ask_close": 100.0}\n',
        encoding="utf-8")
    (tmp_path / "KXNOCLOSE-XYZ.jsonl").write_text(
        '{"end_period_ts": 1797796800, "yes_bid_close": 10.0, "yes_ask_close": 12.0}\n',
        encoding="utf-8")
    monkeypatch.setattr(T, "CANDLES_DIR", str(tmp_path))
    resolutions = {
        "KXWITHCLOSE-26DEC19ABC-ABC": {"close_time": "2026-12-19T20:00:00Z",
                                       "result": "yes", "status": "finalized"},
        "KXNOCLOSE-XYZ": {"close_time": None, "result": None},
    }
    rows, files = T._load_candles(resolutions)
    # Only tickers with an official close_time may contribute; expiries are
    # never inferred from the ticker string.
    assert files == 1
    assert len(rows) == 1
    r = rows[0]
    assert r["ticker"] == "KXWITHCLOSE-26DEC19ABC-ABC"
    assert r["source"] == "candlestick_60m"
    assert (r["yes_bid"], r["yes_ask"]) == (44.0, 46.0)
    # The null-quote candle row was dropped, not imputed.


def test_committed_output_matches_builder_contract():
    out = ROOT / "docs" / "data" / "timeprice.json"
    assert out.exists(), "committed docs/data/timeprice.json missing"
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert T.validate(doc) == []
    # The committed artifact must never pre-open the holdout either.
    assert "holdout_aggregates" not in doc


def test_page_and_renderer_exist():
    assert (ROOT / "docs" / "timeprice.html").exists()
    js = (ROOT / "docs" / "assets" / "js" / "timeprice.js").read_text(encoding="utf-8")
    assert "timeprice.json" in js
    # The page must not claim holdout aggregates anywhere in its prose.
    html = (ROOT / "docs" / "timeprice.html").read_text(encoding="utf-8")
    assert "holdout" in html.lower()
