"""Synthetic fixtures only. No fixture constitutes market evidence."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from kalshi_client import sign_request, KalshiError
from props_engine import parlay_price, measured_rho
from data_pipeline import check_gates
from strategies import evaluate_gates
from paper import fill, resolve


def test_ed25519_not_silently_accepted():
    with pytest.raises(KalshiError):
        sign_request(Ed25519PrivateKey.generate(), '1', 'GET', '/test')


def test_missing_evidence_fails():
    assert not check_gates([])['pass']
    assert measured_rho([1] * 10, [1] * 10) is None
    assert parlay_price([.8, .7, .6], .2)['rho_adjusted'] is None
    assert parlay_price([.9, .9], -1)['rho_adjusted'] is None
    assert parlay_price([.5, .5], .4)['rho_adjusted'] == pytest.approx(.35)


def test_fake_profitable_history_cannot_unlock_trading():
    trades = [dict(settled=True, ts='2026-12-17T01:00:00Z', model_prob=.9,
                   market_prob=.5, outcome='YES', pnl_cents=40) for _ in range(240)]
    gates = evaluate_gates('props_9of10', trades)
    assert not gates['all_pass']
    assert not gates['multiple_testing']
    assert not gates['luck_band']
    assert not gates['disagreement']


def fixtures():
    signal = dict(strategy_id='fixture', ticker='TEST', side='yes', yes_probability=.7)
    quote = dict(ticker='TEST', yes_ask_cents=50, yes_ask_size=2, fee_cents=2,
                 slippage_cents=1, observed_at='2026-12-17T01:00:00Z',
                 close_time='2026-12-18T00:00:00Z', status='open',
                 source_url='https://demo-api.kalshi.co/trade-api/v2/markets/TEST')
    prereg = dict(strategy_id='fixture', frozen_at='2026-12-17T00:00:00Z', min_edge_cents=5)
    return signal, quote, prereg


def test_paper_lifecycle_net_costs():
    signal, quote, prereg = fixtures()
    trade = fill(signal, quote, prereg, 10000, '2026-12-17T01:00:10Z')
    result = dict(ticker='TEST', result='yes', status='final',
                  verified_at='2026-12-18T01:00:00Z', source_url=quote['source_url'])
    settled = resolve(trade, result)
    assert settled['pnl_cents'] == 47
    with pytest.raises(ValueError):
        resolve(settled, result)
    result['result'] = 'no'
    assert resolve(trade, result)['pnl_cents'] == -53


def test_paper_stale_and_risk_rejected():
    args = fixtures()
    with pytest.raises(ValueError):
        fill(*args, 10000, '2026-12-17T01:01:00Z')
    with pytest.raises(ValueError):
        fill(*args, 100, '2026-12-17T01:00:10Z')
