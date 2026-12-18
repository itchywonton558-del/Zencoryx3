"""Offline tests for the independent cluster audit (synthetic rows only)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from research_validation.cluster_audit import (
    build_audit, close_time_audit, cluster_bootstrap, correlation_audit,
    flatten_trades, luck_diagnostic,
)

BASE = datetime(2026, 12, 17, tzinfo=timezone.utc)
MARKET = "https://demo-api.kalshi.co/trade-api/v2/markets"


def iso(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def trade(index: int, *, strategy: str = "s1", day: int = 0, topic: str = "A",
          result: str = "yes", fill: str = "liquidity_checked", ticker: str | None = None,
          entry: datetime | None = None) -> dict:
    entry = entry or BASE + timedelta(days=day, hours=index % 4)
    ticker = ticker or f"T{index}"
    price, fee = 50.0, 1.75
    return {
        "strategy_id": strategy, "ticker": ticker, "topic": topic,
        "entry_ts": iso(entry), "entry_source": "snapshot_30m",
        "side": "yes", "entry_price_cents": price, "fee_cents": fee,
        "contracts": 1, "fill_quality": fill, "size_at_ask": 5.0 if fill == "liquidity_checked" else None,
        "provenance": {"url": MARKET, "fetched_at": iso(entry)},
        "result": result, "settlement_source": f"{MARKET}/{ticker}",
        "settlement_observed_at": iso(entry + timedelta(days=1)),
        "graded": True, "pnl_cents": 100.0 - price - fee if result == "yes" else -price - fee,
        "state": "won" if result == "yes" else "lost",
    }


def replay(rows: list[dict]) -> dict:
    grouped = {}
    for row in rows:
        grouped.setdefault(row["strategy_id"], []).append(row)
    return {"results": [{"spec": {"id": strategy}, "trades": rows}
                        for strategy, rows in grouped.items()]}


def resolutions(rows: list[dict], *, close_delta: timedelta = timedelta(days=2)) -> dict:
    output = {}
    for row in rows:
        entry = datetime.fromisoformat(row["entry_ts"].replace("Z", "+00:00"))
        output[row["ticker"]] = {
            "close_time": iso(entry + close_delta), "result": row["result"],
            "source_url": row["settlement_source"],
        }
    return output


def test_pnl_arithmetic_mismatch_fails_closed():
    row = trade(0)
    row["pnl_cents"] += 1
    with pytest.raises(ValueError, match="arithmetic mismatch"):
        flatten_trades(replay([row]))


def test_open_trade_cannot_carry_result_or_pnl():
    row = trade(0)
    row["graded"] = False
    with pytest.raises(ValueError, match="grading state is inconsistent"):
        flatten_trades(replay([row]))
    row["result"] = None
    row["pnl_cents"] = None
    assert flatten_trades(replay([row]))[0]["_pnl"] is None


def test_close_audit_rejects_equality_and_preserves_official_source():
    row = trade(0)
    entry = datetime.fromisoformat(row["entry_ts"].replace("Z", "+00:00"))
    res = resolutions([row], close_delta=timedelta(0))
    result = close_time_audit(flatten_trades(replay([row])), res)
    assert result["count"] == result["graded_count"] == 1
    assert result["violations"][0]["seconds_at_or_after_close"] == 0
    assert result["violations"][0]["source_url"] == row["settlement_source"]
    assert entry == BASE


def test_close_audit_missing_close_is_not_assumed():
    row = trade(0)
    result = close_time_audit(flatten_trades(replay([row])), {})
    assert result["count"] == 0
    assert result["missing_close_rows"] == 1
    assert result["missing_close_by_strategy"] == {"s1": 1}


def test_cluster_bootstrap_is_deterministic_and_needs_two_days():
    one_day = flatten_trades(replay([trade(i, day=0) for i in range(4)]))
    assert cluster_bootstrap(one_day, resamples=500, seed=7)["ci95_lb"] is None
    rows = flatten_trades(replay([trade(i, day=i % 2) for i in range(8)]))
    a = cluster_bootstrap(rows, resamples=500, seed=7, bonferroni_k=4)
    b = cluster_bootstrap(rows, resamples=500, seed=7, bonferroni_k=4)
    assert a == b
    assert a["clusters"] == 2
    assert a["bonferroni_lb"] <= a["ci95_lb"] <= a["ci95_ub"]


def test_market_null_luck_diagnostic_centers_fees_and_leaves_team_blank():
    rows = flatten_trades(replay([
        trade(0, day=0, result="yes"), trade(1, day=1, result="no"),
    ]))
    result = luck_diagnostic(rows)
    assert result["expected_net_cents"] == -3.5
    assert result["centered_net_cents"] == 0
    assert result["iid_z"] == 0
    assert result["utc_day_cluster_z"] == 0
    assert result["team_z"] is None
    assert "UNVERIFIED" in result["team_flag"]


def test_research_pass_is_possible_but_never_authorizes_trading():
    rows = [trade(i, day=i % 10, topic="A" if i % 2 else "B") for i in range(40)]
    result = build_audit(replay(rows), resolutions(rows), label="TEST", resamples=500)
    summary = result["strategies"][0]
    assert summary["status"] == "RESEARCH_PASS_ONLY"
    assert summary["independent_checks_not_frozen_gates"]["fill_coverage"] == "PASS"
    assert summary["trading_authorized"] is False
    assert result["trading_authorized"] is False
    assert result["publishable_as_bet"] is False
    assert result["totals"]["trading_authorized"] == 0


def test_unverified_fill_prevents_research_pass_and_is_not_blended():
    rows = [trade(i, day=i % 10, topic="A" if i % 2 else "B") for i in range(40)]
    rows.append(trade(40, day=0, topic="A", result="no", fill="liquidity_unverified"))
    result = build_audit(replay(rows), resolutions(rows), label="TEST", resamples=500)
    summary = result["strategies"][0]
    assert summary["counts"]["liquidity_checked_graded"] == 40
    assert summary["counts"]["liquidity_unverified_graded"] == 1
    assert summary["independent_checks_not_frozen_gates"]["fill_coverage"] == "NOT_EVALUABLE"
    assert summary["status"] == "NOT_EVALUABLE"
    assert summary["trading_authorized"] is False


def test_close_violation_forces_failure_even_with_positive_pnl():
    rows = [trade(i, day=i % 10, topic="A" if i % 2 else "B") for i in range(40)]
    res = resolutions(rows)
    # Make one entry exactly at close; all other evidence remains valid.
    first = rows[0]
    res[first["ticker"]]["close_time"] = first["entry_ts"]
    result = build_audit(replay(rows), res, label="TEST", resamples=500)
    assert result["close_time_audit"]["graded_count"] == 1
    assert result["strategies"][0]["status"] == "FAIL"
    assert result["strategies"][0]["trading_authorized"] is False


def test_correlation_uses_common_units_and_flags_zero_variance():
    rows = []
    for i in range(6):
        rows.append(trade(i, strategy="a", day=i, ticker=f"T{i}"))
        other = trade(i, strategy="b", day=i, ticker=f"T{i}")
        other["pnl_cents"] = rows[-1]["pnl_cents"]
        rows.append(other)
    flat = flatten_trades(replay(rows))
    close = close_time_audit(flat, resolutions(rows))
    correlations = correlation_audit(["a", "b"], flat, close)
    assert len(correlations) == 2
    assert all(row["pearson"] is None for row in correlations)  # constant PnL
    assert all("zero variance" in row["reason"] for row in correlations)

    varied = []
    for i in range(6):
        result = "yes" if i % 2 else "no"
        varied.append(trade(i, strategy="a", day=i, ticker=f"T{i}", result=result))
        varied.append(trade(i, strategy="b", day=i, ticker=f"T{i}", result=result))
    flat = flatten_trades(replay(varied))
    close = close_time_audit(flat, resolutions(varied))
    correlations = correlation_audit(["a", "b"], flat, close)
    assert all(row["pearson"] == 1 for row in correlations)
    assert {row["common"] for row in correlations} == {6}


def test_missing_settlement_observation_prevents_research_pass():
    rows = [trade(i, day=i % 10, topic="A" if i % 2 else "B") for i in range(40)]
    rows[0]["settlement_observed_at"] = None
    result = build_audit(replay(rows), resolutions(rows), label="TEST", resamples=500)
    summary = result["strategies"][0]
    assert summary["independent_checks_not_frozen_gates"]["settlement_observation"] == "NOT_EVALUABLE"
    assert summary["counts"]["observation_unverified_graded"] == 1
    assert summary["status"] != "RESEARCH_PASS_ONLY"
    assert result["settlement_observation_audit"]["missing"] == 1
    assert any(i["id"] == "SETTLE-002" for i in result["irregularities"])


def test_preentry_settlement_observation_is_critical_and_not_verified():
    rows = [trade(i, day=i % 10, topic="A" if i % 2 else "B") for i in range(40)]
    rows[0]["settlement_observed_at"] = rows[0]["entry_ts"]
    result = build_audit(replay(rows), resolutions(rows), label="TEST", resamples=500)
    summary = result["strategies"][0]
    assert summary["independent_checks_not_frozen_gates"]["settlement_observation"] == "FAIL"
    assert summary["counts"]["fully_verified_graded"] == 39
    assert summary["status"] == "FAIL"
    assert result["settlement_observation_audit"]["not_after_entry"] == 1
    assert any(i["id"] == "SETTLE-001" for i in result["irregularities"])


def test_empty_replay_is_not_a_vacuous_pass():
    with pytest.raises(ValueError, match="at least one"):
        build_audit({"results": []}, {}, label="EMPTY")
