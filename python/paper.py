"""Isolated paper execution accounting. Never calls an exchange.

Caller must independently authenticate observations and resolution evidence.
A paper fill is an assumption at displayed ask, NOT an actual executable fill.
No paper result is evidence of demo-account performance.
"""
from datetime import datetime
import math


def stamp(value):
    t = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if t.tzinfo is None:
        raise ValueError('timezone required')
    return t


def fill(signal, quote, preregistration, bankroll_cents, now):
    """Conservative one-contract buy simulation, fee and slippage in cents."""
    if signal['strategy_id'] != preregistration['strategy_id']:
        raise ValueError('strategy mismatch')
    now = stamp(now)
    if not stamp(preregistration['frozen_at']) < now < stamp(quote['close_time']):
        raise ValueError('registration must precede entry, and entry must precede close')
    age = (now - stamp(quote['observed_at'])).total_seconds()
    if not 0 <= age <= 30 or quote['status'] != 'open':
        raise ValueError('quote not fresh/open')
    if signal['ticker'] != quote['ticker'] or signal['side'] not in ('yes', 'no'):
        raise ValueError('market or side mismatch')
    side = signal['side']
    price, depth = quote[side + '_ask_cents'], quote[side + '_ask_size']
    prob = signal['yes_probability'] if side == 'yes' else 1 - signal['yes_probability']
    fee, slippage = quote['fee_cents'], quote['slippage_cents']
    if any(type(x) is not int for x in (price, depth, fee, slippage, bankroll_cents)):
        raise ValueError('integer cents and sizes required')
    if not 1 <= price <= 99 or depth < 1 or fee < 0 or slippage < 0:
        raise ValueError('invalid quote')
    if not math.isfinite(prob) or not 0 <= prob <= 1:
        raise ValueError('invalid probability')
    cost = price + fee + slippage
    if cost > min(bankroll_cents // 100, 100) or cost >= 100:
        raise ValueError('one percent bankroll / one dollar risk limit exceeded')
    if prob * 100 - cost < preregistration['min_edge_cents']:
        raise ValueError('no net edge')
    return {'mode': 'paper_assumed_fill', 'strategy_id': signal['strategy_id'],
            'ticker': signal['ticker'], 'side': side, 'count': 1,
            'entry_at': now.isoformat(), 'cost_cents': cost, 'settled': False,
            'source_url': quote['source_url']}


def resolve(trade, result):
    """Accounting only; result provenance must be verified upstream."""
    if trade['settled'] or trade['ticker'] != result['ticker']:
        raise ValueError('duplicate settlement or market mismatch')
    if result['result'] not in ('yes', 'no') or result['status'] != 'final':
        raise ValueError('final binary result required')
    if not result.get('source_url') or stamp(result['verified_at']) < stamp(trade['entry_at']):
        raise ValueError('missing or invalid settlement evidence')
    return {**trade, 'settled': True, 'outcome': result['result'],
            'settled_at': result['verified_at'], 'settlement_source': result['source_url'],
            'pnl_cents': (100 if trade['side'] == result['result'] else 0) - trade['cost_cents']}
