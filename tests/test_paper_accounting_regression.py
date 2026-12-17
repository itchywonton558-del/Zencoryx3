"""Synthetic accounting regressions; not exchange or profitability evidence."""
import pytest
from pipeline.kalshi.paper import PaperAccount


def buy(a, **kw):
    args = dict(ticker='T', event_ticker='E', league='NBA', market_type='prop',
                side='YES', price=0.5, contracts=10, strategy_id='S', category='nba')
    args.update(kw)
    return a.buy(**args)


def test_affordability_accounts_for_full_rounded_fee_and_size():
    a = PaperAccount(starting_cash=5.01)
    r = buy(a, contracts=100, quote_size=30)
    assert r['filled'] == 9
    assert a.cash >= 0
    assert r['filled'] <= 30


def test_realized_roi_excludes_open_positions_and_includes_fees():
    a = PaperAccount()
    buy(a)
    a.settle_trade(a.trades[0].trade_id, 'YES')
    buy(a, ticker='open', contracts=100)
    r = a.report()
    t = a.trades[0]
    assert r['roi'] == pytest.approx(round(t.pnl() / (t.cost + t.fee), 4))
    assert r['by_strategy'][0]['roi'] == r['roi']
    assert r['fee_breakdown'][2]['net'] == pytest.approx(t.pnl())


def test_open_only_has_no_realized_roi():
    a = PaperAccount()
    buy(a)
    assert a.report()['roi'] is None
    assert a.by('strategy_id')[0]['roi'] is None


def test_no_mark_and_luck_use_purchased_side():
    a = PaperAccount()
    buy(a, side='NO', price=0.4, model_prob=0.7)
    assert a.equity({'T': 0.8}) == pytest.approx(a.cash + 2)
    a.settle_trade(a.trades[0].trade_id, 'NO')
    assert a.luck()['expected'] == pytest.approx(0.7)


def test_unknown_resolution_does_not_settle():
    a = PaperAccount()
    buy(a)
    assert not a.settle_trade(a.trades[0].trade_id, 'PENDING')['settled']
    assert a.trades[0].state == 'open'
