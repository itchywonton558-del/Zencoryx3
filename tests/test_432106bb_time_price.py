"""Hermetic tests for the session-432106bb time-price study (T1_time_price_atlas_v1).

No network, no credentials. Validates the frozen prereg/amendment integrity,
the analyzer's fail-closed behaviour on synthetic fixtures, the committed
review document's honesty contract, and panel build consistency.
"""
from __future__ import annotations

import gzip
import csv
import hashlib
import json
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "research_432106bb"))

import analyze  # noqa: E402

PREREG = os.path.join(ROOT, "research_432106bb", "PREREG_432106bb.json")
AMEND = os.path.join(ROOT, "research_432106bb", "AMENDMENT_A1_432106bb.json")
REVIEW = os.path.join(ROOT, "docs", "data", "review_432106bb.json")


def _sha(path: str) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


# ------------------------------------------------------------ frozen integrity

def test_prereg_sidecar_matches():
    sidecar = open(PREREG + ".sha256").read().strip()
    assert sidecar == _sha(PREREG)


def test_amendment_sidecar_matches_and_references_prereg():
    sidecar = open(AMEND + ".sha256").read().strip()
    assert sidecar == _sha(AMEND)
    amend = json.load(open(AMEND))
    assert amend["amends_sha256"] == _sha(PREREG)
    assert amend["frozen_before_outcome_computation"] is True
    assert amend["amendment"] == "A1"


def test_analyzer_windows_match_frozen_documents():
    prereg = json.load(open(PREREG))
    amend = json.load(open(AMEND))
    import re
    def nums(s):
        return tuple(int(x) for x in re.findall(r"-?\d+", s))
    # H1 far window changed only by amendment U3 (documented text must name it)
    assert nums(prereg["hypotheses"]["H1_convergence"]["windows"]["near"]) == analyze.H1_NEAR
    assert analyze.H1_FAR == (-24, -12)
    assert "[-24h,-12h]" in amend["changes"]["U3"]
    assert "[-48h,-24h]" in amend["changes"]["U3"]
    assert nums(prereg["hypotheses"]["H2_volatility_decay"]["windows"]["near"]) == analyze.H2_NEAR
    assert nums(prereg["hypotheses"]["H2_volatility_decay"]["windows"]["far"]) == analyze.H2_FAR
    assert nums(prereg["hypotheses"]["H4_jump_timing"]["windows"]["near"]) == analyze.H4_NEAR
    assert nums(prereg["hypotheses"]["H4_jump_timing"]["windows"]["far"]) == analyze.H4_FAR
    # amendment T1 lowered only the point minimum
    assert analyze.MIN_PTS_WINDOW == 5
    assert amend["changes"]["T1"].startswith("H1 and H2 minimum points per window: 20 -> 5")
    # frozen statistics
    assert analyze.BOOT == prereg["statistics"]["bootstrap_replicates"] == 2000
    assert analyze.SEED == prereg["statistics"]["seed"] == 432106
    assert analyze.FEE_COEFF == 0.07


def test_kalshi_date_format():
    assert analyze._kalshi_date("KXNBAGAME-26DEC16LALMIN") == "2026-12-16"
    assert analyze._kalshi_date("KXNCAAWBGAME-26DEC18HAMPNCCU") == "2026-12-18"
    assert analyze._kalshi_date("bad") is None


def test_fee_matches_marketlab_official_formula():
    sys.path.insert(0, ROOT)
    from marketlab.fees import taker_fee_cents
    for price_cents in (1, 5, 25, 45, 50, 75, 95, 99):
        ours = analyze.fee(price_cents / 100.0, 1) * 100  # dollars -> cents
        theirs = taker_fee_cents(price_cents, 1)
        assert abs(ours - theirs) < 1e-9, (price_cents, ours, theirs)


# ------------------------------------------------------------ fail-closed units

def _synth_series(n_near=10, n_far=10, result="yes"):
    """Synthetic minute-ish points: far window [-24,-12), near [-6,0)."""
    anchor = 1_800_000_000
    pts = []
    # far window: price 0.30 (mid), near window converges to result
    for h in range(-24, -12):
        t = anchor + h * 3600
        pts.append((t, 0.29, 0.31, None))
    target = 0.95 if result == "yes" else 0.05
    for i in range(n_near):
        t = anchor - 6 * 3600 + i * 30 * 60
        mid = 0.30 + (target - 0.30) * (i + 1) / n_near
        pts.append((t, round(mid - 0.005, 4), round(mid + 0.005, 4), None))
    return pts


def test_h1_evaluates_on_synthetic_and_direction_holds():
    meta, series = {}, {}
    for i in range(12):
        tk = f"KXTEST-26DEC18T{i}"
        series[tk] = _synth_series(result="yes" if i % 2 == 0 else "no")
        meta[tk] = {"ticker": tk, "result": "yes" if i % 2 == 0 else "no",
                    "anchor_ts": 1_800_000_000, "league": "test",
                    "series_ticker": "KXTEST"}
    out, rows = analyze.h1_convergence(series, meta)
    assert out["status"] == "evaluated"
    assert out["tickers_qualifying"] == 12
    # synthetic prices converge to the result -> paired diff strongly negative
    assert out["mean_paired_diff"] < 0
    assert out["supported"] is True


def test_h1_insufficient_below_frozen_minimum():
    meta, series = {}, {}
    for i in range(9):  # 9 < min_tickers 10
        tk = f"KXTEST-26DEC18T{i}"
        series[tk] = _synth_series()
        meta[tk] = {"ticker": tk, "result": "yes", "anchor_ts": 1_800_000_000}
    out, _ = analyze.h1_convergence(series, meta)
    assert out["status"] == "insufficient"
    assert "frozen minimum" in out["reason"]


def test_h1_insufficient_when_windows_thin():
    meta, series = {}, {}
    for i in range(12):
        tk = f"KXTEST-26DEC18T{i}"
        # only near-window points -> far window fails the >=5 rule
        series[tk] = [(1_800_000_000 - 3 * 3600 + j * 60, 0.5, 0.51, None)
                      for j in range(30)]
        meta[tk] = {"ticker": tk, "result": "yes", "anchor_ts": 1_800_000_000}
    out, _ = analyze.h1_convergence(series, meta)
    assert out["status"] == "insufficient"


def test_bootstrap_is_deterministic_under_seed():
    vals = [0.1, -0.2, 0.3, 0.05, -0.1, 0.2]
    assert analyze.bootstrap_ci(vals) == analyze.bootstrap_ci(vals)


def test_st2_rule_never_fires_without_book_sizes(tmp_path, monkeypatch):
    # two legs with ask sum above 1 after fees -> no candidate, fail-closed
    rows = [
        {"capture_ts": "1797600000", "capture_gen": "x", "commit": "abc123",
         "ticker": "KXNBAGAME-26DEC18ABCCDE-ABC", "event_ticker": "KXNBAGAME-26DEC18ABCCDE",
         "series_ticker": "KXNBAGAME", "league": "nba",
         "best_bid": "0.5", "best_ask": "0.52", "spread": "0.02",
         "depth_yes": "10", "depth_no": "10", "yes_ask": "0.52", "yes_ask_size": "5",
         "yes_bid": "0.51", "yes_bid_size": "5", "status": "active",
         "market_type": "binary", "expected_expiration_time": "2026-12-19T00:00:00Z",
         "close_time": "2026-12-19T00:00:00Z", "api_market_url": "https://example.invalid/a"},
        {"capture_ts": "1797600000", "capture_gen": "x", "commit": "abc123",
         "ticker": "KXNBAGAME-26DEC18ABCCDE-CDE", "event_ticker": "KXNBAGAME-26DEC18ABCCDE",
         "series_ticker": "KXNBAGAME", "league": "nba",
         "best_bid": "0.46", "best_ask": "0.48", "spread": "0.02",
         "depth_yes": "10", "depth_no": "10", "yes_ask": "0.48", "yes_ask_size": "5",
         "yes_bid": "0.47", "yes_bid_size": "5", "status": "active",
         "market_type": "binary", "expected_expiration_time": "2026-12-19T00:00:00Z",
         "close_time": "2026-12-19T00:00:00Z", "api_market_url": "https://example.invalid/b"},
    ]
    path = tmp_path / "liquidity_snapshots.csv"
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    monkeypatch.setattr(analyze, "DATA", str(tmp_path))
    out = analyze.st2_event_pair_arb({}, {})
    assert out["rule_fired"] == 0
    assert out["skips"].get("no_arb_after_fees") == 1
    # 0.52 + 0.48 + fees > 0.99
    assert out["min_cost_with_fees_observed"] > 0.99
    assert out["promotable"] is False
    assert out["gates"]["G1_n"]["pass"] is False


# ------------------------------------------------------------ analyzer end-to-end

def test_analyzer_runs_fail_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(analyze, "OUT_JSON", str(tmp_path / "review.json"))
    assert analyze.main() == 0
    doc = json.load(open(tmp_path / "review.json"))
    assert doc["schema"] == "review_432106bb/1"
    assert doc["session"] == "arena/432106bb-zencoryx3"
    for key in ("H1_convergence", "H2_volatility_decay", "H3_spread_time", "H4_jump_timing"):
        assert doc["hypotheses"][key]["status"] in ("evaluated", "insufficient")
    for key in ("ST1_late_drift", "ST2_event_pair_arb"):
        st = doc["strategies"][key]
        assert st["status"] == "evaluated"
        # promotion only when EVERY gate passes
        all_pass = all(g["pass"] for g in st["gates"].values())
        assert st["promotable"] == all_pass
    # ST1 candle fills are size-unverified -> G7 must be false by construction
    assert doc["strategies"]["ST1_late_drift"]["gates"]["G7_fill_size"]["pass"] is False
    # sources carry provenance
    assert len(doc["sources"]) >= 3
    assert any("kalshi_sports" in (s.get("path") or "") for s in doc["sources"])
    # no credential material anywhere in the output
    assert "BEGIN PRIVATE KEY" not in json.dumps(doc)


def test_a5_counts_are_partitioned():
    a5 = analyze.a5_resolution_crosscheck()
    total = (a5["events_agree"] + a5["events_disagree"] + a5["events_unmatched"])
    assert total == a5["events_total"]
    assert a5["events_disagree"] >= 0
    # every row carries a status
    assert all(r.get("status") in ("agree", "disagree", "unmatched") for r in a5["rows"])


# ------------------------------------------------------------ committed outputs

@pytest.mark.skipif(not os.path.exists(REVIEW), reason="review output not committed yet")
def test_committed_review_honesty():
    doc = json.load(open(REVIEW))
    txt = json.dumps(doc)
    assert "BEGIN PRIVATE KEY" not in txt
    assert doc["prereg"]["frozen_before_outcome_computation"] is True
    # no profitability claim outside gates
    for st in doc["strategies"].values():
        if st.get("promotable"):
            assert all(g["pass"] for g in st["gates"].values())
    assert doc["promotion_rule_note"]


def test_panel_summary_matches_committed_panel():
    summary = json.load(open(os.path.join(ROOT, "research_432106bb", "data", "panel_summary.json")))
    path = os.path.join(ROOT, "research_432106bb", "data", "panel_full.csv.gz")
    with gzip.open(path, "rt") as fh:
        n = sum(1 for _ in csv.DictReader(fh))
    assert n == summary["panel_points_unique"]
    assert summary["captures_used"] >= 10
    # every capture provenance entry has a github blob URL + sha256
    for p in summary["provenance"]:
        assert p["url"].startswith("https://github.com/itchywonton558-del/Zencoryx3/blob/")
        assert p["raw_sha256"] is None or len(p["raw_sha256"]) == 64


def test_workflow_is_credential_free():
    wf = open(os.path.join(ROOT, ".github/workflows/432106bb_timeprice.yml")).read()
    assert "secrets." not in wf
    assert "KALSHI" not in wf
    assert "BEGIN PRIVATE KEY" not in wf
    assert "fetch_candles.py" in wf
