"""edgeboard tests: capture freshness, frozen specs, signal/EV math, verdicts,
and the published document contract. No network, no credentials, no orders.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import pytest

from edgeboard import SCHEMA
from edgeboard.build import (PUBLISH_RULE, build_document, write_document)
from edgeboard.capture import (CaptureError, freshness, load_capture,
                               provenance_summary)
from edgeboard.family import (apply_universe, expand_topics, load_family,
                              normalise_topic, replay_family)
from edgeboard.signals import (ev_cents, fire, history_prev, market_point,
                               row_checks, signal_row)

UTC = timezone.utc
NOW = datetime(2026, 12, 17, 16, 10, 0, tzinfo=UTC)


# --------------------------------------------------------------- capture

def _capture_doc(generated_at="2026-12-17T15:35:20Z", markets=None, history=None):
    return {
        "generated_at": generated_at,
        "data_class": "LIVE",
        "markets": markets if markets is not None else [_market()],
        "history": history or {},
        "provenance": [{"url": "https://x/y", "status": 200,
                        "retrieved_at": generated_at}],
        "exchange": {"http_status": 200, "exchange_active": True,
                     "trading_active": True},
    }


def _market(ticker="KXNCAAFGAME-26DEC19BSUTEX-TEX", **over):
    m = {
        "ticker": ticker,
        "event_ticker": ticker.rsplit("-", 1)[0],
        "league": "ncaaf",
        "kind": "game",
        "title": "Texas wins",
        "status": "active",
        "close_time": "2026-12-20T18:00:00Z",
        "yes_bid": 0.83, "yes_ask": 0.85,
        "no_bid": 0.15, "no_ask": 0.17,
        "yes_ask_size": 120.0, "no_ask_size": 50.0,
        "spread": 0.02, "mid": 0.84,
        "volume_24h": 1000, "open_interest": 5000,
        "api_market_url": "https://external-api.demo.kalshi.co/trade-api/v2/markets/KX",
        "api_event_url": "https://external-api.demo.kalshi.co/trade-api/v2/events/KX",
        "missing_fields": [],
    }
    m.update(over)
    return m


def test_freshness_fresh_and_stale():
    doc = _capture_doc("2026-12-17T15:35:20Z")
    f = freshness(doc, now=NOW)
    assert f["fresh"] is True and f["verdict"] == "fresh"
    assert f["age_minutes"] == pytest.approx(34.67, abs=0.2)
    f2 = freshness(doc, now=datetime(2026, 12, 17, 18, 0, 0, tzinfo=UTC))
    assert f2["fresh"] is False and f2["verdict"] == "stale"
    f3 = freshness(doc, now=datetime(2026, 12, 17, 15, 0, 0, tzinfo=UTC))
    assert f3["fresh"] is False and f3["verdict"] == "future_dated"


def test_load_capture_rejects_missing_and_malformed(tmp_path):
    with pytest.raises(CaptureError):
        load_capture(str(tmp_path / "nope.json"))
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(CaptureError):
        load_capture(str(bad))
    no_url = tmp_path / "nourl.json"
    no_url.write_text(json.dumps(_capture_doc(markets=[{"ticker": "X",
                                                        "status": "active"}])))
    with pytest.raises(CaptureError, match="source URL"):
        load_capture(str(no_url))


def test_provenance_summary_counts():
    doc = _capture_doc()
    p = provenance_summary(doc)
    assert p["requests"] == 1 and p["requests_ok"] == 1


# ------------------------------------------------------ frozen specs/family

def test_all_seven_specs_verify():
    specs = load_family()
    ids = [s["id"] for s, _ in specs]
    assert len(specs) == 7
    assert {"jump_fade_v1", "longshot_fade_v1", "mean_reversion_v1",
            "momentum_v1"} <= set(ids)
    assert {"eb_jump_fade_sports_v1", "eb_longshot_sports_v1",
            "eb_longshot_strong_v1"} <= set(ids)
    # every spec carries the pre-registration marker and a hash sidecar
    for spec, path in specs:
        assert spec.get("created_before_first_replay") is True
        assert os.path.exists(path + ".sha256")


def test_topic_expansion_both_forms_no_fx():
    series = {
        "A": [{"topic": "KXNBAPTS"}, {"topic": "NBAPTS"},
              {"topic": "KXUSDTWD15M"}, {"topic": "KXDEMOFUTHOURLY"}],
        "B": [{"topic": "KXNCAAFGAME"}, {"topic": "ITFMATCH"}],
    }
    expanded = expand_topics(series, ("NBA", "NFL", "NCAAF", "ITF"))
    assert expanded == sorted(["ITFMATCH", "KXNCAAFGAME", "KXNBAPTS", "NBAPTS"])
    assert "KXUSDTWD15M" not in expanded and "KXDEMOFUTHOURLY" not in expanded
    assert normalise_topic("KXNBAPTS") == "NBAPTS"
    assert normalise_topic("NBAPTS") == "NBAPTS"


def test_apply_universe_expands_or_keeps():
    series = {"A": [{"topic": "KXNBAPTS"}]}
    spec = {"id": "x", "universe": {"topics": None,
                                    "topic_prefixes": ["NBA"]}}
    patched, expanded = apply_universe(spec, series)
    assert expanded == ["KXNBAPTS"]
    assert patched["universe"]["topics"] == ["KXNBAPTS"]
    spec2 = {"id": "y", "universe": {"topics": ["NBAPTS"], "topic_prefixes": None}}
    patched2, expanded2 = apply_universe(spec2, series)
    assert expanded2 is None and patched2["universe"]["topics"] == ["NBAPTS"]


def test_replay_family_smoke():
    fam = replay_family()
    assert fam["k"] == 7
    assert len(fam["summaries"]) == 7
    ids = {s["id"] for s in fam["summaries"]}
    assert "eb_longshot_sports_v1" in ids
    for s in fam["summaries"]:
        assert s["n_graded"] >= 0
        assert s["spec_sha256"], f"{s['id']} missing real spec sha256"
        assert "_promotion" not in s["gates"]  # promotion popped into summary
    # the sports variants really did apply their prefix expansion
    assert fam["expanded_topics"].get("eb_longshot_sports_v1")
    assert fam["expanded_topics"].get("eb_jump_fade_sports_v1")
    assert fam["expanded_topics"].get("eb_longshot_strong_v1") is None


# ------------------------------------------------------------ signal math

def test_market_point_converts_dollars_to_cents():
    p = market_point(_market(), "2026-12-17T15:35:20Z")
    assert p["yes_ask"] == 85.0 and p["no_ask"] == 17.0
    assert p["yes_ask_size"] == 120.0 and p["ts"] == "2026-12-17T15:35:20Z"


def test_fire_longshot_level_rule():
    specs = dict((s["id"], s) for s, _ in load_family())
    cur = market_point(_market(), "2026-12-17T15:35:20Z")  # no ask 17c > 15c
    assert fire(specs["longshot_fade_v1"], None, cur) is None
    cur2 = market_point(_market(no_ask=0.12, yes_bid=0.87, yes_ask=0.89),
                        "2026-12-17T15:35:20Z")
    hit = fire(specs["longshot_fade_v1"], None, cur2)
    assert hit and hit["side"] == "yes"
    # strong variant needs <=10c
    assert fire(specs["eb_longshot_strong_v1"], None, cur2) is None
    cur3 = market_point(_market(no_ask=0.09, yes_bid=0.90, yes_ask=0.92),
                        "2026-12-17T15:35:20Z")
    hit3 = fire(specs["eb_longshot_strong_v1"], None, cur3)
    assert hit3 and hit3["side"] == "yes"


def test_fire_jump_move_rule_and_gap():
    specs = dict((s["id"], s) for s, _ in load_family())
    cur = market_point(_market(yes_bid=0.55, yes_ask=0.58, no_bid=0.42,
                               no_ask=0.45), "2026-12-17T15:35:20Z")
    prev = {"ts": "2026-12-17T15:30:00Z", "yes_bid": 98.0, "yes_ask": 99.0,
            "last": 99.0, "trade_close": None, "status": None}
    hit = fire(specs["jump_fade_v1"], prev, cur)  # delta ~ -42c -> fade = YES
    assert hit and hit["side"] == "yes"
    # gap > 120 minutes is refused by the frozen rule
    far = dict(prev, ts="2026-12-17T13:00:00Z")
    assert fire(specs["jump_fade_v1"], far, cur) is None
    # missing prev for a move rule: signal function returns None
    assert fire(specs["jump_fade_v1"], None, cur) is None


def test_history_prev_skips_same_snapshot():
    hist = {
        "T": [
            {"t": 1797520000, "bid": 0.90, "ask": 0.92, "px": 0.91,
             "px_src": "trade"},
            {"t": 1797521500, "bid": 0.56, "ask": 0.58, "px": 0.56,
             "px_src": "trade"},          # 220s before capture -> skipped
            {"t": 1797521720, "bid": 0.56, "ask": 0.58, "px": 0.58,
             "px_src": "snapshot_ask"},   # == capture time -> skipped
        ],
    }
    doc = _capture_doc(history=hist)
    prev = history_prev(doc, "T", 1797521720.0)
    assert prev is not None
    assert prev["last"] == 91.0 and prev["ts"].startswith("2026-")
    # no older point at all -> None
    assert history_prev(_capture_doc(history={"T": [hist["T"][-1]]}),
                        "T", 1797521720.0) is None


def test_ev_cents_hand_computed():
    ev = ev_cents(0.90, 80.0)
    # 0.9*20 - 0.1*80 - fee; fee = ceil(0.07*0.8*0.2*10000)/100 = 1.12c
    assert ev["win_leg_cents"] == 18.0
    assert ev["lose_leg_cents"] == 8.0
    assert ev["fee_cents"] == pytest.approx(1.12)
    assert ev["ev_cents"] == pytest.approx(8.88)


# ---------------------------------------------------------- verdict rules

def _summary(promising=False, robust=False, win_rate=0.95, n_graded=40,
             gates=None):
    g = gates or {f"G{i}": {"status": "pass"} for i in range(1, 6)}
    return {
        "id": "jump_fade_v1", "n_graded": n_graded,
        "net_pnl_cents": 12.0, "win_rate": win_rate,
        "gates": g,
        "promotion": {"promising": promising,
                      "robust_to_multiple_testing": robust,
                      "bonferroni_lb": 3.0 if robust else -5.0,
                      "bonferroni_k": 7},
    }


def _fresh():
    return freshness(_capture_doc(), now=NOW)


def test_signal_row_published_when_everything_clears():
    specs = dict((s["id"], s) for s, _ in load_family())
    m = _market(no_ask=0.12, yes_bid=0.87, yes_ask=0.89)
    row = signal_row(specs["longshot_fade_v1"],
                     _summary(promising=True, robust=True), m,
                     _capture_doc(), _fresh())
    assert row["verdict"] == "published"
    assert row["ev"]["ev_cents"] >= 1.0
    assert row["blockers"] == []


def test_signal_row_candidate_when_promising_but_not_robust():
    specs = dict((s["id"], s) for s, _ in load_family())
    m = _market(no_ask=0.12, yes_bid=0.87, yes_ask=0.89)
    row = signal_row(specs["longshot_fade_v1"],
                     _summary(promising=True, robust=False), m,
                     _capture_doc(), _fresh())
    assert row["verdict"] == "candidate"
    assert [b["code"] for b in row["blockers"]] == ["not_robust"]


def test_signal_row_blocked_on_gates_and_on_price():
    specs = dict((s["id"], s) for s, _ in load_family())
    m = _market(no_ask=0.12, yes_bid=0.87, yes_ask=0.89)
    row = signal_row(specs["longshot_fade_v1"],
                     _summary(promising=False, robust=False), m,
                     _capture_doc(), _fresh())
    assert row["verdict"] == "blocked"
    assert "strategy_gates_failed" in [b["code"] for b in row["blockers"]]
    # pooled win rate 0.50 at an 89c ask: EV deeply negative -> price test fails
    row2 = signal_row(specs["longshot_fade_v1"],
                      _summary(promising=True, robust=True, win_rate=0.50,
                               gates={f"G{i}": {"status": "pass"}
                                      for i in range(1, 6)}),
                      m, _capture_doc(), _fresh())
    assert row2["verdict"] == "blocked"
    assert "does_not_beat_price" in [b["code"] for b in row2["blockers"]]


def test_signal_row_stale_capture_fails_closed():
    specs = dict((s["id"], s) for s, _ in load_family())
    m = _market(no_ask=0.12, yes_bid=0.87, yes_ask=0.89)
    stale = freshness(_capture_doc(),
                      now=datetime(2026, 12, 17, 18, 0, 0, tzinfo=UTC))
    row = signal_row(specs["longshot_fade_v1"],
                     _summary(promising=True, robust=True), m,
                     _capture_doc(), stale)
    assert row["verdict"] == "blocked"
    assert "capture_stale" in [b["code"] for b in row["blockers"]]


def test_row_checks_closed_and_wide_spread():
    m = _market(close_time="2026-12-16T18:00:00Z")
    codes = [b["code"] for b in row_checks(m, _fresh())]
    assert "closed" in codes
    m2 = _market(yes_bid=0.80, yes_ask=0.90)
    codes2 = [b["code"] for b in row_checks(m2, _fresh())]
    assert "spread_too_wide" in codes2


# -------------------------------------------------------- document contract

def _fake_family():
    specs = [s for s, _ in load_family()]
    summaries = [_summary(promising=True, robust=True) for _ in specs]
    for spec, s in zip(specs, summaries):
        s["id"] = spec["id"]
        s["title"] = spec.get("title")
        s["frozen_at"] = spec.get("frozen_at")
        s["spec_sha256"] = "ab" * 32
        s["n_trades"] = 10
        s["n_open"] = 2
        s["staked_cents"] = 100.0
        s["roi"] = 0.1
    return {"k": len(specs), "specs": specs, "summaries": summaries,
            "results": [], "series_stats": None,
            "inputs": {"sha256": "f" * 64, "parts": {}},
            "expanded_topics": {}}


def test_build_document_contract(tmp_path):
    cap = tmp_path / "cap.json"
    cap.write_text(json.dumps(_capture_doc(markets=[
        _market(no_ask=0.12, yes_bid=0.87, yes_ask=0.89)])))
    doc = build_document(capture_path=str(cap), family=_fake_family(), now=NOW)
    assert doc["schema"] == SCHEMA
    assert doc["publish_rule"] == PUBLISH_RULE
    assert doc["draftkings"]["price_column"] is None
    assert doc["draftkings"]["status"] == "unavailable"
    assert doc["capture"]["freshness"]["fresh"] is True
    assert len(doc["strategies"]) == 7
    assert doc["totals"]["markets_evaluated"] == 1
    for row in doc["rows"]:
        assert row["source"]["api_market_url"].startswith("https://")
        assert row["verdict"] in ("published", "candidate", "blocked")
        for s in row["signals"]:
            assert s["verdict"] in ("published", "candidate", "blocked")
            assert isinstance(s["blockers"], list)
    # the single market has a 17c NO ask -> longshot signals fire and, with
    # the fake all-clear family, publish
    fired = [s for r in doc["rows"] for s in r["signals"] if s["fired"]]
    assert fired and all(s["verdict"] == "published" for s in fired)
    out = tmp_path / "out.json"
    write_document(doc, str(out))
    assert json.loads(out.read_text())["schema"] == SCHEMA


def test_published_document_contract():
    """The checked-in board must satisfy its own contract (when present)."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "docs", "data", "edge_board.json")
    if not os.path.exists(path):
        pytest.skip("edge_board.json not built yet")
    doc = json.load(open(path, encoding="utf-8"))
    assert doc["schema"] == SCHEMA
    assert doc["replay"]["k_strategies"] == 7
    assert len(doc["strategies"]) == 7
    for s in doc["strategies"]:
        assert s["spec_sha256"] and len(s["spec_sha256"]) == 64
        assert "gates" in s and "promotion" in s
    assert doc["draftkings"]["price_column"] is None
    for row in doc["rows"]:
        assert row["source"]["api_market_url"].startswith("https://")
        assert row["source"]["capture_sha256"]
    # a published row requires a published signal (never a bare claim)
    for row in doc["rows"]:
        if row["verdict"] == "published":
            assert any(s["verdict"] == "published" for s in row["signals"])
