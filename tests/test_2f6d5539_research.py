"""Offline tests for the frozen 2f6d5539 time/price replay.

All market rows in these tests are explicitly synthetic fixtures. The pinned
real-input replay is run separately only after this suite passes.
"""
from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest

from research_2f6d5539.data import (DataError, load_fee_schedule, load_ticks,
                                    parse_ts)
from research_2f6d5539.fees import taker_fee_cents
from research_2f6d5539.replay import market_url, mid_price, replay_strategy
from research_2f6d5539.report import run as run_report
from research_2f6d5539.specs import (SPECS_DIR, SpecError, load_spec,
                                     sha256_file, verify_lockfile,
                                     verify_pinned_inputs)
from research_2f6d5539.stats import (cluster_bootstrap, evaluate_gates,
                                     nearest_rank, strategy_correlations)

ROOT = Path(__file__).resolve().parents[1]
FADE = load_spec(SPECS_DIR / "jump_fade_next_quote_v1.json")
MOMENTUM = load_spec(SPECS_DIR / "jump_momentum_next_quote_v1.json")
FROZEN_INCLUDE = set(FADE["universe"]["include_series"])
for _spec in (FADE, MOMENTUM):
    _spec["universe"]["include_series"] = ["T"]
TEST_FEE_SCHEDULE = {
    "series": {
        "T": {
            "fee_type": "quadratic", "taker_multiplier": "1",
            "source_url": "https://external-api.demo.kalshi.co/trade-api/v2/series/T",
        }
    },
    "series_fee_changes": {
        "source_url": "https://external-api.demo.kalshi.co/trade-api/v2/series/fee_changes?show_historical=true",
        "records": [],
    },
    "event_fee_changes": {
        "source_url": "https://external-api.demo.kalshi.co/trade-api/v2/events/fee_changes?limit=1000",
        "cursor": "", "records": [],
    },
}


def replay(spec: dict, points: list[dict], resolutions: dict[str, dict],
           fee_schedule: dict | None = None) -> dict:
    return replay_strategy(spec, {"T": points}, resolutions,
                           fee_schedule or TEST_FEE_SCHEDULE)


def row(ts: str, mid: float, *, yes_size=10, no_size=10,
        close: str = "2026-12-20T00:00:00Z") -> dict:
    return {
        "ticker": "T", "event_ticker": "E", "topic": "KXTEST",
        "title": "SYNTHETIC TEST FIXTURE", "ts": ts, "status": "active",
        "yes_bid": mid - 1, "yes_ask": mid + 1,
        "no_bid": 99 - mid, "no_ask": 101 - mid,
        "yes_ask_size": yes_size, "no_ask_size": no_size,
        "last": 99,  # must not override the frozen bid/ask-mid signal
        "close_time": close, "result": None,
        "_input_line": 1, "_dt": parse_ts(ts),
    }


def resolution(result: str = "no", *,
               close: str = "2026-12-18T02:00:00Z",
               fetched: str = "2026-12-18T03:00:00Z") -> dict:
    return {
        "verified": True, "status": "finalized", "result": result,
        "close_time": close, "fetched_at": fetched,
        "source_url": market_url("T"),
    }


def three_points(*, entry_no_size=10):
    return [
        row("2026-12-18T00:00:00Z", 50),
        row("2026-12-18T00:30:00Z", 70),
        row("2026-12-18T01:00:00Z", 71, no_size=entry_no_size),
        row("2026-12-18T01:30:00Z", 72),
    ]


def test_lockfile_and_sidecars_verify() -> None:
    lock = verify_lockfile()
    assert lock["created_before_first_replay"] is True
    assert lock["revision"] == 3
    assert len(lock["specs"]) == 2
    assert lock["superseded_pre_replay_revisions"][0]["revision"] == 2


def test_pinned_fee_evidence_schema_and_change_inventory() -> None:
    path = ROOT / "research_2f6d5539/evidence/fee_schedule.json"
    document, stats = load_fee_schedule(path, FROZEN_INCLUDE)
    assert stats["series"] == 29
    assert stats["series_fee_change_records"] == 19
    assert stats["eligible_series_with_changes"] == []
    assert {row["taker_multiplier"] for row in document["series"].values()} == {"1"}
    assert document["event_fee_changes"]["records"] == []


def test_input_preflight_uses_isolated_files_and_detects_changes(tmp_path: Path) -> None:
    spec = copy.deepcopy(FADE)
    ticks = tmp_path / "ticks.jsonl"
    resolutions = tmp_path / "resolutions.json"
    fees = tmp_path / "fees.json"
    ticks.write_text("{}\n", encoding="utf-8")
    resolutions.write_text("{}\n", encoding="utf-8")
    fees.write_text(json.dumps(TEST_FEE_SCHEDULE), encoding="utf-8")
    spec["universe"].update({
        "ticks_path": "ticks.jsonl", "ticks_sha256": sha256_file(ticks),
        "resolutions_path": "resolutions.json",
        "resolutions_sha256": sha256_file(resolutions),
        "fee_schedule_path": "fees.json", "fee_schedule_sha256": sha256_file(fees),
    })
    assert len(verify_pinned_inputs(spec, root=tmp_path)) == 3
    ticks.write_text('{"changed":true}\n', encoding="utf-8")
    with pytest.raises(SpecError, match="pinned ticks input changed"):
        verify_pinned_inputs(spec, root=tmp_path)


def test_sidecar_tamper_fails_closed(tmp_path: Path) -> None:
    target = tmp_path / "spec.json"
    target.write_text(json.dumps(FADE), encoding="utf-8")
    Path(str(target) + ".sha256").write_text("0" * 64 + "  spec.json\n", encoding="utf-8")
    with pytest.raises(SpecError, match="hash mismatch"):
        load_spec(target)


def test_fee_formula_rounds_up_to_centicent() -> None:
    assert taker_fee_cents(50, 1, multiplier=1) == Decimal("1.75")
    assert taker_fee_cents(99, 1, multiplier=1) == Decimal("0.07")
    assert taker_fee_cents(1, 1, multiplier=1) == Decimal("0.07")
    assert taker_fee_cents(50, 100, multiplier=1) == Decimal("175.0")
    assert taker_fee_cents(50, 1, multiplier=0.5) == Decimal("0.88")
    assert taker_fee_cents(50, 1, multiplier=0) == Decimal("0")
    with pytest.raises(ValueError):
        taker_fee_cents(0, 1, multiplier=1)
    with pytest.raises(ValueError):
        taker_fee_cents(50, 0, multiplier=1)
    with pytest.raises(ValueError):
        taker_fee_cents(50, 1, multiplier=-1)


def test_subcent_and_combined_position_cost_rounding() -> None:
    # 0.5 cents is sub-cent but aligned to a $0.0001 centicent.
    assert taker_fee_cents(Decimal("0.5"), 1, multiplier=1) == Decimal("0.04")
    # 0.001 cents is not centicent-aligned. Combined rounding gives 0.009c fee;
    # rounding the raw fee alone would incorrectly give 0.01c.
    price = Decimal("0.001")
    fee = taker_fee_cents(price, 1, multiplier=1)
    assert fee == Decimal("0.009")
    assert price + fee == Decimal("0.01")


def test_mid_uses_ordered_yes_book_not_last_trade() -> None:
    assert mid_price(row("2026-12-18T00:00:00Z", 50)) == pytest.approx(50)
    crossed = row("2026-12-18T00:00:00Z", 50)
    crossed["yes_bid"], crossed["yes_ask"] = 51, 50
    assert mid_price(crossed) is None


def test_fade_enters_at_next_quote_not_signal_quote() -> None:
    result = replay(FADE, three_points(), {"T": resolution("no")})
    assert len(result["trades"]) == 1
    trade = result["trades"][0]
    assert trade["side"] == "no"
    assert trade["signal_ts"] == "2026-12-18T00:30:00Z"
    assert trade["entry_ts"] == "2026-12-18T01:00:00Z"
    assert trade["entry_price_cents"] == pytest.approx(30)  # next row, not 31 at signal
    assert trade["graded"] is True and trade["result"] == "no"
    assert trade["pnl_cents"] == pytest.approx(100 - 30 - trade["fee_cents"])
    assert Decimal(trade["position_cost_exact_cents"]) + Decimal(trade["fee_exact_cents"]) == Decimal(trade["total_cost_exact_cents"])


def test_momentum_uses_same_next_quote_execution_rule() -> None:
    result = replay(MOMENTUM, three_points(), {"T": resolution("yes")})
    trade = result["trades"][0]
    assert trade["side"] == "yes"
    assert trade["entry_ts"] == "2026-12-18T01:00:00Z"
    assert trade["entry_price_cents"] == pytest.approx(72)
    assert trade["graded"] is True


def test_failed_next_quote_is_never_chased() -> None:
    result = replay(FADE, three_points(entry_no_size=0), {"T": resolution("no")})
    assert result["trades"] == []
    assert len(result["skips"]) == 1
    assert result["skips"][0]["reason"] == "no_displayed_liquidity"
    assert result["skips"][0]["entry_ts"] == "2026-12-18T01:00:00Z"


def test_same_timestamp_entry_is_rejected_even_if_loader_is_bypassed() -> None:
    points = three_points()
    points[2]["ts"] = points[1]["ts"]
    points[2]["_dt"] = points[1]["_dt"]
    result = replay(FADE, points, {"T": resolution("no")})
    assert result["trades"] == []
    assert result["skips"][0]["reason"] == "entry_lag_out_of_bounds"


def test_duplicate_timestamp_fails_loader(tmp_path: Path) -> None:
    path = tmp_path / "ticks.jsonl"
    first = row("2026-12-18T00:00:00Z", 50)
    first.pop("_dt")
    path.write_text(json.dumps(first) + "\n" + json.dumps(first) + "\n", encoding="utf-8")
    with pytest.raises(DataError, match="duplicate ticker/timestamp"):
        load_ticks(path)


def test_equivalent_offset_duplicate_timestamp_fails_loader(tmp_path: Path) -> None:
    path = tmp_path / "ticks.jsonl"
    first = row("2026-12-18T00:00:00Z", 50)
    second = row("2026-12-17T19:00:00-05:00", 50)
    for item in (first, second):
        item.pop("_dt")
    path.write_text(json.dumps(first) + "\n" + json.dumps(second) + "\n", encoding="utf-8")
    with pytest.raises(DataError, match="duplicate ticker/timestamp"):
        load_ticks(path)


def test_signal_gap_over_75_minutes_is_not_a_trade() -> None:
    points = [
        row("2026-12-18T00:00:00Z", 50),
        row("2026-12-18T02:00:00Z", 70),
        row("2026-12-18T02:30:00Z", 71),
    ]
    result = replay(FADE, points, {"T": resolution("no")})
    assert result["trades"] == [] and result["skips"] == []
    assert result["stats"]["qualifying_signals"] == 0


def test_missing_no_depth_is_explicitly_unverified() -> None:
    points = three_points()
    for point in points:
        point["no_ask_size"] = None
    result = replay(FADE, points, {"T": resolution("no")})
    assert result["trades"][0]["fill_quality"] == "liquidity_unverified"
    assert result["trades"][0]["size_at_ask"] is None


def test_invalid_depth_fails_closed() -> None:
    points = three_points()
    points[2]["no_ask_size"] = "not-a-number"
    with pytest.raises(ValueError, match="invalid no ask size"):
        replay(FADE, points, {"T": resolution("no")})


def test_future_close_does_not_erase_entry_or_create_pnl() -> None:
    result = replay(
        FADE, three_points(),
        {"T": resolution("no", close="2026-12-18T01:00:00Z", fetched="2026-12-18T03:00:00Z")},
    )
    assert len(result["trades"]) == 1
    trade = result["trades"][0]
    assert trade["graded"] is False and trade["pnl_cents"] is None
    assert "verified_settlement_bad_timing" in trade["flags"]
    assert result["errors"]


def test_bad_settlement_timing_never_grades_pnl() -> None:
    result = replay(
        FADE, three_points(),
        {"T": resolution("no", close="2026-12-18T02:00:00Z", fetched="2026-12-18T01:30:00Z")},
    )
    trade = result["trades"][0]
    assert trade["graded"] is False and trade["pnl_cents"] is None
    assert "verified_settlement_bad_timing" in trade["flags"]
    assert result["errors"]


def test_lookalike_settlement_host_is_rejected() -> None:
    res = resolution("no")
    res["source_url"] = "https://demo-api.kalshi.co.evil.example/trade-api/v2/markets/T"
    result = replay(FADE, three_points(), {"T": res})
    assert result["trades"][0]["graded"] is False
    assert "verified_settlement_bad_source" in result["trades"][0]["flags"]


def test_settlement_userinfo_is_rejected() -> None:
    res = resolution("no")
    res["source_url"] = "https://user@demo-api.kalshi.co/trade-api/v2/markets/T"
    result = replay(FADE, three_points(), {"T": res})
    assert result["trades"][0]["graded"] is False
    assert "verified_settlement_bad_source" in result["trades"][0]["flags"]


def test_unverified_resolution_stays_open_without_provenance_error() -> None:
    res = resolution("no")
    res["verified"] = False
    result = replay(FADE, three_points(), {"T": res})
    trade = result["trades"][0]
    assert trade["graded"] is False and trade["pnl_cents"] is None
    assert trade["flags"] == ["settlement_unverified"]
    assert result["errors"] == []


def test_unmodeled_fee_change_fails_closed() -> None:
    fees = copy.deepcopy(TEST_FEE_SCHEDULE)
    fees["series_fee_changes"]["records"].append({"series_ticker": "T"})
    with pytest.raises(ValueError, match="unmodeled historical fee change"):
        replay(FADE, three_points(), {"T": resolution("no")}, fees)


def test_cluster_bootstrap_is_deterministic_and_counts_events() -> None:
    trades = [
        {"graded": True, "event_cluster": "A", "ticker": "A1", "pnl_cents": 10},
        {"graded": True, "event_cluster": "A", "ticker": "A2", "pnl_cents": -5},
        {"graded": True, "event_cluster": "B", "ticker": "B1", "pnl_cents": 7},
    ]
    first = cluster_bootstrap(trades, resamples=100, seed=7, k_strategies=2)
    second = cluster_bootstrap(trades, resamples=100, seed=7, k_strategies=2)
    assert first == second
    assert first["n_trades"] == 3 and first["n_clusters"] == 2
    assert nearest_rank([1, 2, 3, 4], 0.05) == 1
    assert nearest_rank([1, 2, 3, 4], 0.95) == 4


def test_empty_sample_cannot_promote() -> None:
    result = {"trades": [], "errors": [],
              "preflight": {"specs_and_inputs_verified": True}}
    bootstrap = cluster_bootstrap([], resamples=10, seed=1, k_strategies=2)
    gates, promotion = evaluate_gates(FADE, result, bootstrap, 2)
    assert gates["G0_provenance"]["status"] == "pass"
    assert gates["G1_sample"]["status"] == "not_evaluable"
    assert promotion == {
        "promising": False, "robust": False,
        "rule": FADE["gates"]["promotion"],
        "not_evaluable_counts_as_pass": False,
    }


def test_missing_hash_preflight_fails_provenance_gate() -> None:
    result = {"trades": [], "errors": []}
    bootstrap = cluster_bootstrap([], resamples=10, seed=1, k_strategies=2)
    gates, promotion = evaluate_gates(FADE, result, bootstrap, 2)
    assert gates["G0_provenance"]["status"] == "fail"
    assert promotion["promising"] is False and promotion["robust"] is False


def test_small_sample_bootstrap_gates_do_not_invent_extra_cutoffs() -> None:
    trades = [{
        "graded": True, "ticker": f"T{i}", "event_cluster": "A" if i < 4 else "B",
        "topic": "KXNBAPTS", "entry_ts": f"2026-12-18T0{i}:00:00Z",
        "entry_price_cents": 50, "fee_cents": 1, "contracts": 1,
        "pnl_cents": 10, "fill_quality": "liquidity_checked",
    } for i in range(7)]
    result = {"trades": trades, "errors": [],
              "preflight": {"specs_and_inputs_verified": True}}
    bootstrap = cluster_bootstrap(trades, resamples=100, seed=7, k_strategies=2)
    gates, promotion = evaluate_gates(FADE, result, bootstrap, 2)
    assert bootstrap["n_clusters"] == 2 and bootstrap["lower_95"] > 0
    assert gates["G1_sample"]["status"] == "not_evaluable"
    assert gates["G5_cluster_bootstrap"]["status"] == "pass"
    assert gates["G6_multiple_testing"]["status"] == "pass"
    assert gates["G8_concentration"]["status"] == "fail"
    assert promotion["promising"] is False and promotion["robust"] is False


def test_strategy_correlation_reports_sample_and_null_reason() -> None:
    def result(strategy_id: str, multiplier: float) -> dict:
        return {
            "spec": {"id": strategy_id},
            "trades": [{
                "graded": True, "ticker": f"T{i}", "entry_ts": "2026-12-18T00:00:00Z",
                "pnl_cents": multiplier * (i + 1),
            } for i in range(5)],
        }
    rows = strategy_correlations([result("a", 1), result("b", 2)])
    assert rows[0]["per_ticker"]["common"] == 5
    assert rows[0]["per_ticker"]["pearson"] == pytest.approx(1.0)
    assert rows[0]["per_utc_entry_day"]["pearson"] is None
    assert "fewer than 5" in rows[0]["per_utc_entry_day"]["reason"]


def test_end_to_end_synthetic_report_and_artifacts(tmp_path: Path, monkeypatch) -> None:
    import research_2f6d5539.stats as stats_module

    specs = [copy.deepcopy(FADE), copy.deepcopy(MOMENTUM)]
    for spec in specs:
        (tmp_path / f"{spec['id']}.json").write_text(json.dumps(spec), encoding="utf-8")
    monkeypatch.setattr(stats_module, "SPECS_DIR", tmp_path)
    out_dir = tmp_path / "out"
    site_out = tmp_path / "site.json"
    report = run_report(
        specs, [], {"T": three_points()}, {"T": resolution("no")},
        {"eligible": {"no_ask_size": {"positive": 4}}}, TEST_FEE_SCHEDULE,
        {"specs_and_inputs_verified": True, "synthetic_fixture": True},
        out_dir=out_dir, site_out=site_out,
    )
    assert report["data_class"] == "RECORDED-REPLAY"
    assert report["totals"]["simulated_fills"] == 2
    assert report["totals"]["graded"] == 2
    assert report["totals"]["combined_portfolio_pnl"] is None
    assert report["totals"]["promising"] == 0 and report["totals"]["robust"] == 0
    assert len(report["trades"]) == 2
    assert all(row["fee_multiplier"] == "1" for row in report["trades"])
    assert json.loads((out_dir / "report.json").read_text()) == report
    assert json.loads(site_out.read_text()) == report
    assert len((out_dir / "trades.jsonl").read_text().splitlines()) == 2
    assert (out_dir / "provenance_errors.jsonl").read_text() == ""
