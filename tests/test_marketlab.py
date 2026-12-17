"""Tests for marketlab — the recorded-market strategy testbed.

Everything runs offline on fixtures that are explicitly labeled SYNTHETIC.
The only touch of real repo data is the end-to-end `cmd_run` smoke, which reads
the committed recorded snapshots and writes the published report.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from marketlab import fees, report, series  # noqa: E402
from marketlab.backfill import fetch_candlesticks, fetch_resolutions, select_tickers  # noqa: E402
from marketlab.replay import replay_all, replay_strategy  # noqa: E402
from marketlab.strategies import (SPECS_DIR, SpecError, load_spec,  # noqa: E402
                                  load_specs, signal_for, sha256_file)

TS0 = datetime(2026, 12, 17, 0, 0, tzinfo=timezone.utc)


def ts(min_offset: int) -> str:
    return (TS0 + timedelta(minutes=min_offset)).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------- fees

def test_taker_fee_matches_official_formula():
    # 0.07 * 1 * 0.50 * 0.50 = 0.0175 -> 175.0 centicents -> 1.75c
    assert fees.taker_fee_cents(50.0, 1) == 1.75
    # 0.07 * 0.95 * 0.05 = 0.003325 -> 33.25 centicents -> ceil -> 34 -> 0.34c
    assert fees.taker_fee_cents(95.0, 1) == 0.34
    # monotone around the middle, zero at the extremes is NOT true: p=1c
    # 0.07*0.01*0.99 = 0.000693 -> 6.93 -> ceil 7 -> 0.07c
    assert fees.taker_fee_cents(1.0, 1) == 0.07


def test_settlement_pnl_arithmetic():
    # YES bought at 60c with 2.80c fee, market resolves yes: 100 - 60 - 2.80
    assert fees.settlement_pnl_cents("yes", 60.0, 2.80, "yes") == 37.2
    assert fees.settlement_pnl_cents("yes", 60.0, 2.80, "no") == -62.8
    with pytest.raises(ValueError):
        fees.settlement_pnl_cents("maybe", 60.0, 1.0, "yes")
    with pytest.raises(ValueError):
        fees.settlement_pnl_cents("yes", 60.0, 1.0, "maybe")


# -------------------------------------------------------------------- specs

def test_all_specs_frozen_and_verify():
    specs = load_specs()
    assert len(specs) >= 4
    for s in specs:
        assert s["created_before_first_replay"] is True
        assert s["settlement_rule"]
        assert s["entry_model"]["look_ahead"].startswith("signal at point i")


def test_tampered_spec_is_refused(tmp_path):
    src = os.path.join(SPECS_DIR, "jump_fade_v1.json")
    dst = str(tmp_path / "jump_fade_v1.json")
    doc = json.load(open(src))
    doc["thresholds"]["jump_cents"] = 1.0  # post-hoc tuning: the exact thing
    with open(dst, "w") as fh:              # freezing exists to prevent
        json.dump(doc, fh)
    with open(dst + ".sha256", "w") as fh:  # sidecar of the ORIGINAL file
        fh.write(sha256_file(src) + "  jump_fade_v1.json\n")
    with pytest.raises(SpecError, match="mismatch"):
        load_spec(dst)


def test_missing_sidecar_is_refused(tmp_path):
    src = os.path.join(SPECS_DIR, "momentum_v1.json")
    dst = str(tmp_path / "momentum_v1.json")
    with open(dst, "w") as fh:
        fh.write(open(src).read())
    with pytest.raises(SpecError, match="sidecar"):
        load_spec(dst)


# ------------------------------------------------------------------- series

def _tick_row(ticker, ts_str, yes_bid=None, yes_ask=None, no_bid=None, no_ask=None,
              last=None, size=None, status="active", result=None, volume=0):
    return {"ts": ts_str, "ticker": ticker, "event_ticker": f"KXTEST-{ticker}",
            "topic": "KXTEST", "title": "t", "status": status,
            "yes_bid": yes_bid, "yes_ask": yes_ask, "no_bid": no_bid,
            "no_ask": no_ask, "last": last, "yes_ask_size": size,
            "no_ask_size": size, "volume": volume, "open_interest": 0,
            "close_time": None, "result": result}


def test_snapshot_series_sorted_and_valid_only(tmp_path):
    p = tmp_path / "ticks.jsonl"
    rows = [
        _tick_row("M1", ts(30), yes_bid=40, yes_ask=42, no_bid=58, no_ask=60, last=41),
        _tick_row("M1", ts(0), yes_bid=50, yes_ask=52, no_bid=48, no_ask=50, last=51),
        _tick_row("M1", ts(60), yes_bid=None, yes_ask=None, last=None),  # no price
        _tick_row("M2", ts(0), yes_bid=10, yes_ask=12, no_bid=88, no_ask=90),
    ]
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    points = series.load_snapshot_points(str(p))
    assert len(points) == 4
    assert all(pt["source"] == "snapshot_30m" for pt in points)

    candles = tmp_path / "candles"
    candles.mkdir()
    (candles / "M1.jsonl").write_text(json.dumps({"_meta": True}) + "\n" +
        json.dumps({"end_period_ts": int((TS0 + timedelta(minutes=90)).timestamp()),
                    "yes_bid_close": 44.0, "yes_ask_close": 46.0,
                    "trade_close": 45.0, "source_url": "u", "fetched_at": "f"}) + "\n")
    by_ticker, stats = series.build_series(str(p), str(candles),
                                           str(tmp_path / "missing.json"))
    m1 = by_ticker["M1"]
    # sorted by ts; invalid (price-less) point dropped and counted
    assert [x["ts"] for x in m1] == [ts(0), ts(30), ts(60 + 30)]  # candle at +90
    assert stats["points_dropped_no_price"] == 1
    assert stats["tickers"] == 2
    # derived NO side: no_ask = 100 - yes_bid (official identity)
    candle_pt = [x for x in m1 if x["source"] == "candlestick_60m"][0]
    assert candle_pt["no_ask"] == 100.0 - 44.0
    assert candle_pt["no_side_derived"] is True


def test_reference_price_preference():
    assert series.reference_price({"last": 55.0, "trade_close": 44.0}) == 55.0
    assert series.reference_price({"last": None, "trade_close": 44.0}) == 44.0
    assert series.reference_price({"yes_bid": 40, "yes_ask": 44}) == 42.0
    assert series.reference_price({}) is None
    assert series.reference_price({"last": 150.0, "yes_bid": 40, "yes_ask": 44}) == 42.0


# ------------------------------------------------------------------- replay

def _spec(rule_id="jump_fade_v1"):
    return load_spec(os.path.join(SPECS_DIR, f"{rule_id}.json"))


def _mk_series_moves(deltas, base=50.0, size=5.0, start_min=0, ticker="MX"):
    """Series where ref price walks by `deltas`; asks straddle the ref."""
    pts, price = [], base
    for i, d in enumerate(deltas):
        price += d
        pts.append({
            "ts": ts(start_min + i * 30), "ticker": ticker, "event_ticker": "E",
            "topic": "KXTEST", "source": "snapshot_30m",
            "yes_bid": price - 1, "yes_ask": price + 1,
            "no_bid": 100 - (price + 1), "no_ask": 100 - (price - 1),
            "last": price, "trade_close": None,
            "yes_ask_size": size, "no_ask_size": size,
            "status": "active", "recorded_result": None,
            "provenance": {"job": "fixture"},
        })
    return pts


def test_jump_fade_signal_and_fill():
    spec = _spec("jump_fade_v1")
    fn = signal_for(spec)
    prev = {"ts": ts(0), "yes_bid": 49, "yes_ask": 51, "no_bid": 49, "no_ask": 51,
            "last": 50}
    cur_up = {"ts": ts(30), "yes_bid": 61, "yes_ask": 63, "no_bid": 37, "no_ask": 39,
              "last": 62}  # +12c jump -> fade -> buy NO
    sig = fn(spec, prev, cur_up)
    assert sig and sig["side"] == "no"
    cur_small = dict(cur_up, last=54, yes_bid=53, yes_ask=55, no_bid=45, no_ask=47)
    assert fn(spec, prev, cur_small) is None  # +4c < 10c threshold
    # gap beyond 120 min refuses the signal
    far = dict(cur_up, ts=ts(300))
    assert fn(spec, prev, far) is None


def test_replay_settles_and_counts_one_position():
    spec = _spec("jump_fade_v1")
    series_map = {"MX": _mk_series_moves([0, +12, -20, +30])}
    resolutions = {"MX": {"result": "yes", "source_url": "https://example.invalid/m"}}
    doc = replay_strategy(spec, series_map, resolutions)
    trades = doc["trades"]
    assert len(trades) == 1  # one position per market, first signal wins
    t = trades[0]
    assert t["side"] == "no"          # jumped up -> faded
    assert t["graded"] is True
    assert t["state"] in ("won", "lost")
    # NO bought at no_ask of the +12c point: ref 62 -> yes_bid 61 -> no_ask 39
    assert t["entry_price_cents"] == 39.0
    assert t["fee_cents"] == fees.taker_fee_cents(39.0, 1)
    assert t["pnl_cents"] == fees.settlement_pnl_cents(
        "no", 39.0, t["fee_cents"], "yes")


def test_replay_open_trade_carries_no_pnl():
    spec = _spec("jump_fade_v1")
    series_map = {"MX": _mk_series_moves([0, +12])}
    doc = replay_strategy(spec, series_map, {})  # no resolution recorded
    t = doc["trades"][0]
    assert t["graded"] is False and t["state"] == "open"
    assert t["pnl_cents"] is None
    assert t["settlement_observed_at"] is None


def test_settlement_observation_time_is_recorded_not_invented():
    spec = _spec("jump_fade_v1")
    series_map = {"MX": _mk_series_moves([0, +12])}
    res = {"MX": {"result": "yes", "fetched_at": "2026-12-17T04:12:07Z",
                  "source_url": "https://demo-api.kalshi.co/trade-api/v2/markets/MX"}}
    t = replay_strategy(spec, series_map, res)["trades"][0]
    assert t["settlement_observed_at"] == "2026-12-17T04:12:07Z"
    # snapshot-sourced result: observation time is the snapshot that carried it
    series_map["MX"][1]["recorded_result"] = "yes"
    t2 = replay_strategy(spec, series_map, {"MX": {"result": None}})["trades"][0]
    assert t2["settlement_observed_at"] == series_map["MX"][1]["ts"]


def test_zero_size_ask_does_not_fill():
    spec = _spec("jump_fade_v1")
    series_map = {"MX": _mk_series_moves([0, +12], size=0.0)}
    doc = replay_strategy(spec, series_map, {"MX": {"result": "yes"}})
    assert doc["trades"] == []
    assert any(s["reason"] == "no_displayed_liquidity" for s in doc["skips"])


def test_missing_size_fills_as_unverified():
    spec = _spec("jump_fade_v1")
    series_map = {"MX": _mk_series_moves([0, +12])}
    series_map["MX"][1]["yes_ask_size"] = None
    series_map["MX"][1]["no_ask_size"] = None
    doc = replay_strategy(spec, series_map, {"MX": {"result": "no"}})
    assert len(doc["trades"]) == 1
    assert doc["trades"][0]["fill_quality"] == "liquidity_unverified"


def test_no_lookahead_truncated_series_same_first_trade():
    spec = _spec("jump_fade_v1")
    full = _mk_series_moves([0, +12, -20, +30])
    trunc = _mk_series_moves([0, +12])
    a = replay_strategy(spec, {"MX": full}, {"MX": {"result": "yes"}})["trades"]
    b = replay_strategy(spec, {"MX": trunc}, {"MX": {"result": "yes"}})["trades"]
    assert a and b
    assert a[0]["entry_ts"] == b[0]["entry_ts"]
    assert a[0]["entry_price_cents"] == b[0]["entry_price_cents"]


def test_non_active_status_blocks_market():
    spec = _spec("jump_fade_v1")
    pts = _mk_series_moves([0, +12])
    pts[1]["status"] = "closed"
    doc = replay_strategy(spec, {"MX": pts}, {"MX": {"result": "yes"}})
    assert doc["trades"] == []
    assert any("status_closed" in s["reason"] for s in doc["skips"])


def test_longshot_fade_buys_favorite():
    spec = _spec("longshot_fade_v1")
    fn = signal_for(spec)
    cur = {"ts": ts(0), "yes_bid": 84, "yes_ask": 86, "no_bid": 14, "no_ask": 16,
           "last": 85}
    # NO ask 16 > 15 -> no signal
    assert fn(spec, None, cur) is None
    cur2 = dict(cur, yes_bid=85, yes_ask=87, no_bid=13, no_ask=15)
    sig = fn(spec, None, cur2)
    assert sig and sig["side"] == "yes"  # favorite is YES (NO longshot ask <=15)


# ------------------------------------------------------------------- report

def _mk_graded_trade(i, topic="KXTEST", pnl=1.0, ts_min=None):
    return {"strategy_id": "s", "ticker": f"T{i}", "topic": topic,
            "entry_ts": ts(ts_min if ts_min is not None else i * 30),
            "entry_price_cents": 50.0, "fee_cents": 1.75, "side": "yes",
            "graded": True, "pnl_cents": pnl, "state": "won" if pnl > 0 else "lost",
            "fill_quality": "liquidity_checked", "entry_source": "snapshot_30m",
            "provenance": {}, "result": "yes", "settlement_source": "x",
            "event_ticker": "E", "contracts": 1, "reason": "r", "size_at_ask": 5.0}


def test_bootstrap_deterministic_and_bounded():
    pnls = [3.0, -1.5, 2.0, 4.5, -2.0, 1.0, 5.0, -0.5, 2.5, 3.5, -1.0, 2.0]
    a = report.bootstrap_total_pnl(pnls)
    b = report.bootstrap_total_pnl(pnls)
    assert a["ci95_lb"] == b["ci95_lb"]  # fixed seed
    assert a["ci95_lb"] <= a["ci95_ub"]
    totals = a.pop("_totals")
    lb4 = report.bonferroni_lower_bound(totals, 4)
    assert lb4 <= a["ci95_lb"]  # k=4 -> stricter (lower) bound


def test_gates_fail_closed_on_small_samples():
    spec = _spec("jump_fade_v1")
    graded = [_mk_graded_trade(i, pnl=2.0) for i in range(5)]
    boot = {"ci95_lb": 1.0, "ci95_ub": 9.0}
    g = report.evaluate_gates(spec, graded, boot, 4)
    assert g["G1_sample"]["status"] == "not_evaluable"   # 5 < 30, NOT a pass
    assert g["G3_bootstrap_ci"]["status"] == "not_evaluable"  # 5 < 10
    assert g["G4_chrono_split"]["status"] == "not_evaluable"
    assert g["_promotion"]["promising"] is False


def test_gates_pass_when_warranted():
    spec = _spec("jump_fade_v1")
    graded = [_mk_graded_trade(i, topic="A" if i % 2 else "B", pnl=2.0)
              for i in range(40)]
    boot = {"ci95_lb": 12.0, "ci95_ub": 90.0}
    g = report.evaluate_gates(spec, graded, boot, 4)
    assert all(g[k]["status"] == "pass" for k in
               ("G1_sample", "G2_positive_pnl", "G3_bootstrap_ci",
                "G4_chrono_split", "G5_topic_concentration"))
    assert g["_promotion"]["promising"] is True
    assert g["_promotion"]["robust_to_multiple_testing"] is False  # bonf None


def test_correlation_needs_common_tickers():
    r = report.strategy_correlations(
        [{"id": "a"}, {"id": "b"}],
        [{"trades": [_mk_graded_trade(i) for i in range(3)]},
         {"trades": [_mk_graded_trade(i) for i in range(3)]}])
    assert len(r) == 1
    assert r[0]["pearson"] is None
    assert "common tickers" in r[0]["reason"]
    # identical PnL vectors over >=5 common tickers -> r == 1
    r2 = report.strategy_correlations(
        [{"id": "a"}, {"id": "b"}],
        [{"trades": [_mk_graded_trade(i, pnl=float(i % 3)) for i in range(8)]},
         {"trades": [_mk_graded_trade(i, pnl=float(i % 3)) for i in range(8)]}])
    assert r2[0]["pearson"] == 1.0


# ----------------------------------------------------------------- backfill

def _fake_transport_factory(candles_body=None, market_bodies=None,
                            fail_candles=False):
    calls = []

    def transport(method, url, params=None, timeout=30.0):
        calls.append((method, url, params))
        if "candlesticks" in url:
            if fail_candles:
                return 404, "not found", "HTTP 404: not found"
            return 200, candles_body, None
        # /markets/{ticker}
        ticker = url.rsplit("/", 1)[-1]
        body = (market_bodies or {}).get(ticker)
        if body is None:
            return 404, "nope", "HTTP 404: nope"
        return 200, {"market": body}, None

    transport.calls = calls
    return transport


def test_backfill_writes_provenance_and_evidence(tmp_path, monkeypatch):
    import marketlab.backfill as bf
    monkeypatch.setattr(bf, "CANDLES_DIR", str(tmp_path / "candles"))
    monkeypatch.setattr(bf, "RESOLUTIONS_PATH", str(tmp_path / "resolutions.json"))
    monkeypatch.setattr(bf, "STATUS_PATH", str(tmp_path / "status.json"))
    monkeypatch.setattr(bf, "PER_REQUEST_PAUSE_S", 0.0)
    monkeypatch.setattr(bf, "select_tickers", lambda limit=5: ["KXA-1"])

    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    candles_body = {"markets": [{
        "market_ticker": "KXA-1",
        "candlesticks": [
            {"end_period_ts": int((now - timedelta(hours=2)).timestamp()),
             "yes_bid": {"close_dollars": "0.4000"},
             "yes_ask": {"close_dollars": "0.4200"},
             "price": {"close_dollars": "0.4100"}, "volume_fp": "10.00"},
            {"end_period_ts": int((now - timedelta(hours=1)).timestamp()),
             "yes_bid": {"close_dollars": None}, "yes_ask": {"close_dollars": None},
             "price": {"close_dollars": None}, "volume_fp": "0.00"},  # dropped
        ]}]}
    market_bodies = {"KXA-1": {"ticker": "KXA-1", "status": "finalized",
                               "result": "yes", "close_time": "2026-12-16T12:00:00Z"}}
    tr = _fake_transport_factory(candles_body, market_bodies)
    st = bf.run(max_tickers=5, transport=tr)

    assert st["status"] == "ok"
    assert st["credentials_used"] is False and st["read_only"] is True
    assert st["endpoint_evidence"]["GET /markets/candlesticks"]["http_200"] >= 1
    assert st["endpoint_evidence"]["GET /markets/{ticker}"]["http_200"] == 1

    rows = [json.loads(x) for x in open(tmp_path / "candles" / "KXA-1.jsonl")]
    meta, data = rows[0], rows[1:]
    assert meta["_meta"] is True and meta["source_url"].endswith("/candlesticks")
    assert len(data) == 1  # empty candle dropped, not guessed
    assert data[0]["yes_bid_close"] == 40.0 and data[0]["source_url"]

    res = json.load(open(tmp_path / "resolutions.json"))
    assert res["markets"]["KXA-1"]["result"] == "yes"
    assert res["markets"]["KXA-1"]["verified"] is True


def test_backfill_failure_is_recorded_not_guessed(tmp_path, monkeypatch):
    import marketlab.backfill as bf
    monkeypatch.setattr(bf, "CANDLES_DIR", str(tmp_path / "candles"))
    monkeypatch.setattr(bf, "RESOLUTIONS_PATH", str(tmp_path / "resolutions.json"))
    monkeypatch.setattr(bf, "STATUS_PATH", str(tmp_path / "status.json"))
    monkeypatch.setattr(bf, "PER_REQUEST_PAUSE_S", 0.0)
    monkeypatch.setattr(bf, "select_tickers", lambda limit=5: ["KXA-1"])
    tr = _fake_transport_factory(fail_candles=True, market_bodies={})
    st = bf.run(max_tickers=5, transport=tr)
    assert st["status"] == "failed"
    assert st["candle_files"] == 0 and st["errors"]
    # no resolutions file invented on total failure? resolutions endpoint still
    # ran per ticker and recorded only real responses -> empty is fine
    res = json.load(open(tmp_path / "resolutions.json"))
    assert res["markets"] == {}


def test_select_tickers_excludes_combos_and_caps(tmp_path):
    p = tmp_path / "ticks.jsonl"
    rows = [_tick_row("KXMVE-X", ts(0), yes_bid=1, yes_ask=2, volume=999),
            _tick_row("A", ts(0), yes_bid=1, yes_ask=2, volume=10),
            _tick_row("B", ts(0), yes_bid=1, yes_ask=2, volume=50),
            _tick_row("C", ts(0), yes_bid=1, yes_ask=2, volume=0)]
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    got = select_tickers(str(p), limit=10)
    assert got == ["B", "A", "C"]  # combo excluded, volume desc
    assert select_tickers(str(p), limit=2) == ["B", "A"]


# ------------------------------------------------------------- end-to-end

def test_cli_run_offline_end_to_end(tmp_path, monkeypatch, capsys):
    from marketlab import cli
    monkeypatch.setattr(report, "OUT_PATH", str(tmp_path / "report.json"))
    monkeypatch.setattr(report, "SITE_PATH", str(tmp_path / "market_lab.json"))
    monkeypatch.setattr(cli, "REPORT_PATH", str(tmp_path / "report.json"))
    rc = cli.main(["run"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["backfill_status"] in ("not_run", "ok", "partial", "failed")
    doc = json.load(open(tmp_path / "market_lab.json"))
    assert doc["data_class"] == "RECORDED-REPLAY"
    assert doc["totals"]["strategies"] >= 4
    # specs re-verify inside the run
    for s in doc["specs"]:
        assert len(s["sha256"]) == 64


def test_cli_verify_specs(capsys):
    from marketlab import cli
    assert cli.main(["verify-specs"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and len(out["specs"]) >= 4


# ------------------------------------------------------- churn/interval guard

def test_cli_run_skips_when_inputs_unchanged(tmp_path, monkeypatch, capsys):
    from marketlab import cli
    rp = tmp_path / "report.json"
    monkeypatch.setattr(report, "OUT_PATH", str(rp))
    monkeypatch.setattr(report, "SITE_PATH", str(tmp_path / "site.json"))
    monkeypatch.setattr(cli, "REPORT_PATH", str(rp))
    assert cli.main(["run"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert "totals" in first and first.get("skipped") is None
    # identical inputs, no fetch -> second run must be a no-op (no churn)
    assert cli.main(["run"]) == 0
    second = json.loads(capsys.readouterr().out)
    assert "skipped" in second and len(second["inputs_fingerprint"]) == 16


def test_cli_fetch_interval_guard_blocks_network(tmp_path, monkeypatch, capsys):
    from marketlab import cli
    import marketlab.backfill as bf
    rp = tmp_path / "report.json"
    monkeypatch.setattr(report, "OUT_PATH", str(rp))
    monkeypatch.setattr(report, "SITE_PATH", str(tmp_path / "site.json"))
    monkeypatch.setattr(cli, "REPORT_PATH", str(rp))
    assert cli.main(["run"]) == 0
    capsys.readouterr()
    # fresh backfill status -> network leg must be skipped by the interval
    status = tmp_path / "backfill_status.json"
    status.write_text(json.dumps({"fetched_at": datetime.now(timezone.utc)
                                  .strftime("%Y-%m-%dT%H:%M:%SZ"),
                                  "status": "ok"}))
    monkeypatch.setattr(cli, "STATUS_PATH", str(status))
    calls = []
    monkeypatch.setattr(bf, "run", lambda **kw: calls.append(kw) or {"status": "ok"})
    assert cli.main(["run", "--fetch", "--min-interval-min", "55"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert calls == []                      # no network leg fired
    assert "interval" in out["skipped"]     # and the reason is printed
