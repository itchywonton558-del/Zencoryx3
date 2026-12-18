"""Synthetic tests for arena-03c44f2c; no network, credentials, or real orders."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from research_validation.arena_03c44f2c import cli
from research_validation.arena_03c44f2c.robustness import (
    PROTOCOL_PATH, ProtocolError, TradeError, clustered_uncertainty,
    evaluate_replay, execution_stress, fingerprint_inputs, load_protocol,
    max_drawdown, normalize_trade, strategy_correlations,
)

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def make_trade(i: int, *, strategy: str = "s", graded: bool = True,
               day: int | None = None, event: str | None = None,
               ticker: str | None = None, result: str | None = None,
               side: str = "yes", price: float = 40.0, fee: float = 1.0,
               contracts: float = 1.0, topic: str = "A",
               settlement_day: int | None = None) -> dict:
    day = i // 6 if day is None else day
    event = f"E{i % 10}" if event is None else event
    entry_at = START + timedelta(days=day, minutes=i * 10)
    settlement_at = START + timedelta(
        days=(day + 1 if settlement_day is None else settlement_day), minutes=i * 10)
    if graded:
        result = result or "yes"
        payoff = 100.0 * contracts if result == side else 0.0
        pnl = round(payoff - price * contracts - fee, 4)
        settlement_source = f"https://external-api.demo.kalshi.co/trade-api/v2/markets/T{i}"
        settlement_observed_at = settlement_at.isoformat()
    else:
        result = None
        pnl = None
        settlement_source = None
        settlement_observed_at = None
    return {
        "strategy_id": strategy,
        "ticker": ticker or f"{strategy}-T{i}",
        "event_ticker": event,
        "topic": topic,
        "entry_ts": entry_at.isoformat(),
        "settlement_observed_at": settlement_observed_at,
        "entry_source": "snapshot_30m",
        "side": side,
        "entry_price_cents": price,
        "fee_cents": fee,
        "contracts": contracts,
        "fill_quality": "liquidity_checked",
        "result": result,
        "settlement_source": settlement_source,
        "graded": graded,
        "pnl_cents": pnl,
    }


def make_result(strategy: str, trades: list[dict]) -> dict:
    return {
        "spec": {"id": strategy, "frozen_at": "2025-12-01T00:00:00Z"},
        "trades": trades,
        "skips": [],
    }


def protocol_for_test() -> dict:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    protocol["diagnostic_thresholds"]["bootstrap_resamples"] = 200
    return protocol


def positive_result(strategy: str = "s", n: int = 30) -> dict:
    return make_result(strategy, [make_trade(i, strategy=strategy) for i in range(n)])


def test_frozen_protocol_verifies_and_tamper_is_refused(tmp_path):
    loaded = load_protocol()
    assert loaded["protocol_id"] == "arena-03c44f2c-replay-robustness-v1"
    assert len(loaded["_sha256"]) == 64
    target = tmp_path / "protocol.json"
    target.write_text(PROTOCOL_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    Path(str(target) + ".sha256").write_text(
        Path(str(PROTOCOL_PATH) + ".sha256").read_text(encoding="utf-8"), encoding="utf-8")
    changed = json.loads(target.read_text(encoding="utf-8"))
    changed["diagnostic_thresholds"]["min_graded_trades"] = 1
    target.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ProtocolError, match="hash mismatch"):
        load_protocol(target)


def test_normalize_trade_recomputes_accounting_and_rejects_tampering():
    row = make_trade(0, contracts=2, fee=1.5)
    normalized = normalize_trade(row)
    assert normalized["pnl_cents"] == 118.5  # 200 - 80 - 1.5
    assert normalized["_stake_cents"] == 80
    changed = dict(row, pnl_cents=row["pnl_cents"] + 0.01)
    with pytest.raises(TradeError, match="PnL mismatch"):
        normalize_trade(changed)
    with pytest.raises(TradeError, match="strategy mismatch"):
        normalize_trade(row, "another")


def test_open_rows_cannot_carry_pnl_or_final_result():
    row = make_trade(0, graded=False)
    assert normalize_trade(row)["pnl_cents"] is None
    with pytest.raises(TradeError, match="null pnl_cents"):
        normalize_trade(dict(row, pnl_cents=0))
    with pytest.raises(TradeError, match="final yes/no"):
        normalize_trade(dict(row, result="yes"))


def test_naive_timestamp_is_rejected():
    row = make_trade(0)
    row["entry_ts"] = "2026-01-01T00:00:00"
    with pytest.raises(TradeError, match="timezone"):
        normalize_trade(row)


def test_open_position_bounds_and_settlement_coverage_gate():
    graded = [make_trade(i) for i in range(30)]
    open_rows = [make_trade(100 + i, graded=False, day=8, event=f"OPEN{i}")
                 for i in range(10)]
    document = evaluate_replay(
        {"results": [make_result("s", graded + open_rows)]}, protocol_for_test())
    strategy = document["strategies"][0]
    assert strategy["n_graded"] == 30 and strategy["n_open"] == 10
    assert strategy["settlement_coverage"] == 0.75
    assert strategy["gates"]["G2_settlement_coverage"]["status"] == "fail"
    expected_observed = sum(t["pnl_cents"] for t in graded)
    expected_best = expected_observed + sum(
        100 - t["entry_price_cents"] - t["fee_cents"] for t in open_rows)
    expected_worst = expected_observed + sum(
        -t["entry_price_cents"] - t["fee_cents"] for t in open_rows)
    assert strategy["observed_net_pnl_cents"] == expected_observed
    bounds = strategy["open_position_bounds"]
    assert bounds["observed_plus_all_open_best_cents"] == expected_best
    assert bounds["observed_plus_all_open_worst_cents"] == expected_worst
    assert bounds["observed_plus_all_open_worst_cents"] < expected_observed


def test_unknown_event_ids_fail_independence_gate():
    trades = [make_trade(i, event="") for i in range(30)]
    document = evaluate_replay({"results": [make_result("s", trades)]}, protocol_for_test())
    strategy = document["strategies"][0]
    assert strategy["clusters"]["unknown_event_graded_rows"] == 30
    assert strategy["gates"]["G3_independent_clusters"]["status"] == "fail"
    assert strategy["gates"]["G4_clustered_lower_bounds"]["status"] == "not_evaluable"


def test_all_green_diagnostics_still_never_authorize_trading():
    # Top-level display trades are deliberately empty/truncated. Evaluation must
    # use results[0].trades (all 30), never this display table.
    document = evaluate_replay(
        {"results": [positive_result()], "trades": []}, protocol_for_test())
    strategy = document["strategies"][0]
    assert strategy["n_trades"] == 30
    assert strategy["all_diagnostic_gates_pass"] is True, strategy["gates"]
    assert all(gate["status"] == "pass" for gate in strategy["gates"].values())
    assert document["totals"]["all_diagnostic_gates_pass"] == 1
    assert strategy["strategy_promotion"] == "not_implemented"
    assert strategy["publishable_as_bet"] is False
    assert strategy["trading_authorized"] is False
    assert document["certification"] == "not_certified"
    assert document["trading_authorized"] is False


def test_negative_chronological_fold_fails_even_when_total_is_positive():
    trades = [make_trade(i, result=("no" if 10 <= i < 20 else "yes"))
              for i in range(30)]
    document = evaluate_replay({"results": [make_result("s", trades)]}, protocol_for_test())
    strategy = document["strategies"][0]
    assert strategy["observed_net_pnl_cents"] > 0
    assert strategy["chronological_folds"][1]["net_pnl_cents"] < 0
    assert strategy["gates"]["G5_chronological_folds"]["status"] == "fail"


def test_execution_stress_subtracts_slippage_and_incremental_fee():
    row = normalize_trade(make_trade(0, contracts=2, fee=1.0))
    # Recorded PnL = 200 - 80 - 1 = 119. Stress = 119 - 2*2 - 1*(2-1) = 114.
    assert row["pnl_cents"] == 119
    assert execution_stress([row], slippage_cents=2, fee_multiplier=2) == 114
    assert execution_stress([row], slippage_cents=0, fee_multiplier=1) == 119


def test_drawdown_uses_settlement_order_and_is_blank_when_timestamp_missing():
    # Entry order W,L,L,W has an 82c peak-to-trough drawdown. Settlement order
    # L,W,L,W has 41c. Recognizing eventual PnL at entry would report 82c.
    specs = [(0, "yes", 3), (1, "no", 0), (2, "no", 2), (3, "yes", 1)]
    rows = [normalize_trade(make_trade(i, day=0, event=f"E{i}", result=result,
                                      settlement_day=settlement_day))
            for i, result, settlement_day in specs]
    assert max_drawdown(rows) == 41
    missing = [dict(row, settlement_observed_at=None, _settlement_dt=None)
               for row in rows]
    assert max_drawdown(missing) is None


def test_cluster_bootstrap_is_deterministic_and_familywise_bound_is_stricter():
    trades = [normalize_trade(make_trade(i, result=("no" if i % 3 == 0 else "yes")))
              for i in range(30)]
    kwargs = dict(cluster="event_ticker", seed=77, resamples=200,
                  confidence=0.95, familywise_alpha=0.05, strategies_tested=4)
    first = clustered_uncertainty(trades, **kwargs)
    second = clustered_uncertainty(trades, **kwargs)
    assert first == second
    assert first["clusters"] == 10
    assert first["familywise_lower"] <= first["ci_lb"]
    assert first["familywise_quantile"] == 0.0125


def test_moving_block_refuses_too_few_days():
    trades = [normalize_trade(make_trade(i, day=0 if i < 15 else 1)) for i in range(30)]
    result = clustered_uncertainty(
        trades, "_day", seed=1, resamples=100, confidence=0.95,
        familywise_alpha=0.05, strategies_tested=1, moving_block_days=3)
    assert result["method"] == "moving_block_day"
    assert result["familywise_lower"] is None
    assert "insufficient" in result["reason"]
    # block length == sample length is also refused: every circular draw would
    # contain all days once and falsely produce a zero-width interval.
    equal_length = [normalize_trade(make_trade(i, day=i // 10)) for i in range(30)]
    degenerate = clustered_uncertainty(
        equal_length, "_day", seed=1, resamples=100, confidence=0.95,
        familywise_alpha=0.05, strategies_tested=1, moving_block_days=3)
    assert degenerate["clusters"] == 3
    assert degenerate["familywise_lower"] is None


def test_day_correlation_and_ticker_overlap():
    a_trades, b_trades = [], []
    for i in range(5):
        result = "no" if i % 2 else "yes"
        a_trades.append(make_trade(i, strategy="a", day=i, event=f"EA{i}",
                                   ticker=f"SHARED{i}", result=result))
        b_trades.append(make_trade(i, strategy="b", day=i, event=f"EB{i}",
                                   ticker=f"SHARED{i}", result=result))
    pairs = strategy_correlations(
        [make_result("a", a_trades), make_result("b", b_trades)], minimum_days=5)
    assert pairs[0]["shared_day_pearson"] == 1.0
    assert pairs[0]["ticker_overlap_jaccard"] == 1.0
    too_few = strategy_correlations(
        [make_result("a", a_trades[:4]), make_result("b", b_trades[:4])], minimum_days=5)
    assert too_few[0]["shared_day_pearson"] is None
    assert "only 4" in too_few[0]["correlation_reason"]


def test_zero_variance_correlation_is_null_not_zero():
    a = [make_trade(i, strategy="a", day=i) for i in range(5)]
    b = [make_trade(i, strategy="b", day=i) for i in range(5)]
    pair = strategy_correlations([make_result("a", a), make_result("b", b)], 5)[0]
    assert pair["shared_day_pearson"] is None
    assert pair["correlation_reason"] == "zero variance in one leg"


def test_input_fingerprint_hashes_content_and_reports_missing(tmp_path):
    first = tmp_path / "a.json"
    second = tmp_path / "b.json"
    first.write_text("one", encoding="utf-8")
    second.write_text("two", encoding="utf-8")
    manifest = fingerprint_inputs([first, second, tmp_path / "missing.json"])
    assert manifest["file_count"] == 2
    assert manifest["missing"] == ["missing.json"]
    before = manifest["combined_sha256"]
    first.write_text("changed", encoding="utf-8")
    after = fingerprint_inputs([first, second, tmp_path / "missing.json"])
    assert after["combined_sha256"] != before


def test_cli_supplied_full_replay_is_offline_and_source_linked(tmp_path, monkeypatch, capsys):
    replay_path = tmp_path / "replay.json"
    replay_path.write_text(json.dumps({"results": [positive_result()], "trades": []}),
                           encoding="utf-8")
    output = tmp_path / "out.json"
    markdown = tmp_path / "out.md"
    html = tmp_path / "out.html"
    monkeypatch.setattr(cli, "fresh_offline_replay",
                        lambda: (_ for _ in ()).throw(AssertionError("network/rebuild path used")))
    assert cli.main(["--replay-input", str(replay_path), "--output", str(output),
                     "--markdown", str(markdown), "--html", str(html)]) == 0
    document = json.loads(output.read_text(encoding="utf-8"))
    assert document["trading_authorized"] is False
    assert document["input_provenance"]["network"] is False
    assert document["input_provenance"]["credentials"] is False
    assert document["input_provenance"]["display_trades_table_used"] is False
    assert document["input_provenance"]["orders_attempted"] is False
    assert len(document["code_provenance"]["combined_sha256"]) == 64
    assert document["strategies"][0]["n_trades"] == 30
    text = markdown.read_text(encoding="utf-8")
    assert "NO BET" in text and "Kalshi demo markets" in text and "frozen spec" in text
    page = html.read_text(encoding="utf-8")
    assert "NOT CERTIFIED" in page and "Kalshi demo markets" in page
    assert "Evaluator code manifest" in page
    summary = json.loads(capsys.readouterr().out)
    assert summary["ok"] is True and summary["certification"] == "not_certified"
    assert len(summary["code_combined_sha256"]) == 64


def test_cli_refuses_to_overwrite_replay_input(tmp_path):
    replay = tmp_path / "replay.json"
    replay.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        cli.main(["--replay-input", str(replay), "--output", str(replay)])
    assert error.value.code == 2
    assert replay.read_text(encoding="utf-8") == "{}"
