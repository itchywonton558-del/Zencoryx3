"""Paper engine: size discipline, fee accounting, verified settlement only."""

from datetime import timedelta

import pytest

from pipeline.core.provenance import VERIFIED, Cell, Source, iso, utcnow
from pipeline.kalshi.fees import fee_per_contract, trade_fee_usd
from pipeline.kalshi.paper import PaperAccount


def acct() -> PaperAccount:
    return PaperAccount(starting_cash=1000.0)


def buy(a: PaperAccount, **over):
    kw = dict(ticker="T1", event_ticker="E1", league="NBA", market_type="player_prop",
              side="YES", price=0.50, contracts=10, strategy_id="S1", category="nba")
    kw.update(over)
    return a.buy(**kw)


def make_evidence():
    source = Source(
        id="unit-test-source", name="unit-test-only fixture", url="https://example.com/test",
        publisher="test fixture", dataset="game_results", retrieved_at=iso(utcnow()),
        http_status=200, sha256="a" * 64, url_validated=True,
    )
    cells = {
        "home_final": Cell(value=104, status=VERIFIED, source_id=source.id),
        "away_final": Cell(value=99, status=VERIFIED, source_id=source.id),
        "market_resolution": Cell(value="YES", status=VERIFIED, source_id=source.id),
    }
    return cells, {source.id: source}


def test_buy_debits_cash_and_records_fee():
    a = acct()
    out = buy(a)
    assert out["filled"] == 10
    assert a.cash == pytest.approx(1000.0 - 5.00 - trade_fee_usd(10, 0.5))
    assert a.trades[0].fee > 0


def test_fill_is_capped_by_quoted_size():
    a = acct()
    out = buy(a, contracts=50, quote_size=12)
    assert out["filled"] == 12
    assert out["partial"] is True
    assert a.trades[0].partial is True


def test_no_size_means_no_fill():
    a = acct()
    out = buy(a, quote_size=0)
    assert out["filled"] == 0
    assert a.trades == []


def test_insufficient_cash_buys_what_it_can():
    a = PaperAccount(starting_cash=6.0)
    out = buy(a, contracts=50, price=0.50)
    assert out["filled"] > 0
    assert out["filled"] < 50
    assert a.cash >= 0


def test_price_outside_range_is_rejected():
    with pytest.raises(ValueError):
        buy(acct(), price=1.20)


def test_win_and_loss_settlement():
    a = acct()
    buy(a, contracts=10, price=0.5)
    buy(a, ticker="T2", contracts=10, price=0.5)
    win = a.settle_trade(a.trades[0].trade_id, "YES", allow_simulated=True)
    lose = a.settle_trade(a.trades[1].trade_id, "NO", allow_simulated=True)
    assert win["state"] == "won" and win["payout"] == 10.0
    assert lose["state"] == "lost" and lose["payout"] == 0.0
    assert a.trades[0].pnl() > 0 > a.trades[1].pnl()


def test_side_flips_win_condition():
    a = acct()
    buy(a, side="NO", price=0.4)
    r = a.settle_trade(a.trades[0].trade_id, "NO", allow_simulated=True)
    assert r["state"] == "won"


def test_void_returns_the_stake():
    a = acct()
    buy(a, contracts=10, price=0.5)
    cost = a.trades[0].cost
    r = a.settle_trade(a.trades[0].trade_id, "VOID", allow_simulated=True)
    assert r["state"] == "void"
    assert a.trades[0].payout == pytest.approx(cost)


def test_settlement_refused_with_unverified_final_score():
    a = acct()
    buy(a)
    r = a.settle_trade(a.trades[0].trade_id, "YES",
                       verified_cells={"home_final": Cell(reason="no source")})
    assert r["settled"] is False
    assert a.trades[0].state == "open"


def test_settlement_allowed_with_live_verified_final_score():
    a = acct()
    buy(a)
    cells, sources = make_evidence()
    r = a.settle_trade(a.trades[0].trade_id, "YES", verified_cells=cells, sources=sources)
    assert r["settled"] is True
    assert r["data_class"] == "VERIFIED"
    trade = a.trades[0]
    assert trade.settlement_data_class == "VERIFIED"
    assert trade.settlement_evidence["sources"]["unit-test-source"]["sha256"] == "a" * 64


def test_settlement_refuses_missing_evidence():
    a = acct()
    buy(a)
    r = a.settle_trade(a.trades[0].trade_id, "YES")
    assert r["settled"] is False
    assert "evidence is required" in r["reason"]
    assert a.trades[0].state == "open"


def test_settlement_refuses_unregistered_or_unvalidated_source():
    a = acct()
    buy(a)
    cells, _sources = make_evidence()
    r = a.settle_trade(a.trades[0].trade_id, "YES", verified_cells=cells, sources={})
    assert r["settled"] is False
    assert a.trades[0].state == "open"


def test_settlement_refuses_source_without_live_retrieval_proof():
    a = acct()
    buy(a)
    cells, sources = make_evidence()
    sources["unit-test-source"].url_validated = False
    r = a.settle_trade(a.trades[0].trade_id, "YES", verified_cells=cells, sources=sources)
    assert r["settled"] is False
    assert "not live" in r["reason"]
    assert a.trades[0].state == "open"


def test_settlement_refuses_stale_official_source():
    a = acct()
    buy(a)
    cells, sources = make_evidence()
    sources["unit-test-source"].retrieved_at = iso(utcnow() - timedelta(hours=13))
    r = a.settle_trade(a.trades[0].trade_id, "YES", verified_cells=cells, sources=sources)
    assert r["settled"] is False
    assert "freshness rejected" in r["reason"]
    assert a.trades[0].state == "open"


def test_verified_settlement_refuses_mismatched_resolution():
    a = acct()
    buy(a)
    cells, sources = make_evidence()
    r = a.settle_trade(a.trades[0].trade_id, "NO", verified_cells=cells, sources=sources)
    assert r["settled"] is False
    assert "must match" in r["reason"]
    assert a.trades[0].state == "open"


def test_simulated_settlement_is_explicitly_labeled():
    a = acct()
    buy(a)
    r = a.settle_trade(a.trades[0].trade_id, "YES", allow_simulated=True)
    assert r["settled"] is True
    assert r["data_class"] == "SIMULATED"
    assert a.trades[0].settlement_data_class == "SIMULATED"


def test_invalid_resolution_is_refused():
    a = acct()
    buy(a)
    r = a.settle_trade(a.trades[0].trade_id, "MAYBE", allow_simulated=True)
    assert r["settled"] is False
    assert a.trades[0].state == "open"


def test_cannot_settle_twice():
    a = acct()
    buy(a)
    a.settle_trade(a.trades[0].trade_id, "YES", allow_simulated=True)
    assert a.settle_trade(a.trades[0].trade_id, "NO", allow_simulated=True)["settled"] is False


def test_report_totals_are_consistent():
    a = acct()
    buy(a, contracts=10, price=0.4)
    buy(a, ticker="T2", contracts=10, price=0.6, side="NO")
    a.settle_trade(a.trades[0].trade_id, "YES", allow_simulated=True)
    a.settle_trade(a.trades[1].trade_id, "NO", allow_simulated=True)
    rep = a.report()
    assert rep["trades"] == 2 and rep["graded_trades"] == 2
    assert rep["wins"] == 2
    assert rep["returned"] == pytest.approx(20.0)
    assert rep["roi"] is not None
    assert rep["luck"]["n"] == 2


def test_fee_breakdown_shows_sensitivity():
    a = acct()
    buy(a)
    a.settle_trade(a.trades[0].trade_id, "YES", allow_simulated=True)
    rows = a.report()["fee_breakdown"]
    assert len(rows) == 3
    assert rows[0]["fees"] == 0.0
    assert rows[2]["fees"] > rows[0]["fees"]


def test_performance_groups_keep_verified_and_simulated_separate():
    a = acct()
    buy(a)
    buy(a, ticker="T2")
    cells, sources = make_evidence()
    a.settle_trade(a.trades[0].trade_id, "YES", verified_cells=cells, sources=sources)
    a.settle_trade(a.trades[1].trade_id, "YES", allow_simulated=True)
    rows = a.report()["by_settlement_data_class"]
    assert {row["settlement_data_class"] for row in rows} == {"SIMULATED", "VERIFIED"}
    assert {row["graded"] for row in rows} == {1}


def test_by_category_groups_trades():
    a = acct()
    buy(a, category="nba")
    buy(a, category="nfl", ticker="T3")
    rows = a.report()["by_category"]
    assert {r["category"] for r in rows} == {"nba", "nfl"}


def test_fee_formula_shape():
    assert fee_per_contract(0.50) == pytest.approx(0.02)     # 1.75 cents rounded up
    assert fee_per_contract(0.50) == fee_per_contract(0.50)
    assert fee_per_contract(0.10) == pytest.approx(0.01)
    assert trade_fee_usd(0, 0.5) == 0.0
