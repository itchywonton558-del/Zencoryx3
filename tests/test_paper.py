"""Paper engine: size discipline, fee accounting, verified settlement only."""

import pytest

from pipeline.core.provenance import VERIFIED, Cell
from pipeline.kalshi.fees import fee_per_contract, trade_fee_usd
from pipeline.kalshi.paper import PaperAccount


def acct() -> PaperAccount:
    return PaperAccount(starting_cash=1000.0)


def buy(a: PaperAccount, **over):
    kw = dict(ticker="T1", event_ticker="E1", league="NBA", market_type="player_prop",
              side="YES", price=0.50, contracts=10, strategy_id="S1", category="nba")
    kw.update(over)
    return a.buy(**kw)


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
    win = a.settle_trade(a.trades[0].trade_id, "YES")
    lose = a.settle_trade(a.trades[1].trade_id, "NO")
    assert win["state"] == "won" and win["payout"] == 10.0
    assert lose["state"] == "lost" and lose["payout"] == 0.0
    assert a.trades[0].pnl() > 0 > a.trades[1].pnl()


def test_side_flips_win_condition():
    a = acct()
    buy(a, side="NO", price=0.4)
    r = a.settle_trade(a.trades[0].trade_id, "NO")
    assert r["state"] == "won"


def test_void_returns_the_stake():
    a = acct()
    buy(a, contracts=10, price=0.5)
    cost = a.trades[0].cost
    r = a.settle_trade(a.trades[0].trade_id, "VOID")
    assert r["state"] == "void"
    assert a.trades[0].payout == pytest.approx(cost)


def test_settlement_refused_with_unverified_final_score():
    a = acct()
    buy(a)
    r = a.settle_trade(a.trades[0].trade_id, "YES",
                       verified_cells={"home_final": Cell(reason="no source")})
    assert r["settled"] is False
    assert a.trades[0].state == "open"


def test_settlement_allowed_with_verified_final_score():
    a = acct()
    buy(a)
    ok = Cell(value=104, status=VERIFIED, source_id="src")
    r = a.settle_trade(a.trades[0].trade_id, "YES", verified_cells={"home_final": ok})
    assert r["settled"] is True


def test_cannot_settle_twice():
    a = acct()
    buy(a)
    a.settle_trade(a.trades[0].trade_id, "YES")
    assert a.settle_trade(a.trades[0].trade_id, "NO")["settled"] is False


def test_report_totals_are_consistent():
    a = acct()
    buy(a, contracts=10, price=0.4)
    buy(a, ticker="T2", contracts=10, price=0.6, side="NO")
    a.settle_trade(a.trades[0].trade_id, "YES")
    a.settle_trade(a.trades[1].trade_id, "NO")
    rep = a.report()
    assert rep["trades"] == 2 and rep["graded_trades"] == 2
    assert rep["wins"] == 2
    assert rep["returned"] == pytest.approx(20.0)
    assert rep["roi"] is not None
    assert rep["luck"]["n"] == 2


def test_fee_breakdown_shows_sensitivity():
    a = acct()
    buy(a)
    a.settle_trade(a.trades[0].trade_id, "YES")
    rows = a.report()["fee_breakdown"]
    assert len(rows) == 3
    assert rows[0]["fees"] == 0.0
    assert rows[2]["fees"] > rows[0]["fees"]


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
