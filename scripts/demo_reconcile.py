"""Read-only sensitivity check for the single-contract jump strategy."""
import hashlib
import json
from decimal import Decimal
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'data/demo'


def require(ok, label):
    if not ok:
        raise ValueError(label)


def reconcile(ledger, trades):
    prev = '0' * 64
    picks, orders, finals = {}, {}, {}
    for i, row in enumerate(ledger, 1):
        core = {k: row[k] for k in ('seq', 'ts', 'type', 'payload', 'prev')}
        body = json.dumps(core, sort_keys=True, separators=(',', ':'))
        require(row['seq'] == i and row['prev'] == prev and row.get('body', body) == body
                and hashlib.sha256(body.encode()).hexdigest() == row['hash'], f'chain {i}')
        prev = row['hash']
        p = row['payload']
        if row['type'] == 'pick':
            picks[prev] = p
        elif row['type'] == 'order' and p['pick_hash'] in picks:
            key = p['pick_hash']
            require(key not in orders, 'duplicate order')
            orders[key] = p
        elif row['type'] == 'settlement' and p['pick_hash'] in picks:
            key = p['pick_hash']
            require(key in orders and key not in finals, 'settlement sequence')
            finals[key] = p
    seen = set()
    values = []
    for t in trades:
        if t.get('adopted') or t['status'] != 'settled':
            continue
        key = t['pick_hash']
        pick, order, final = picks[key], orders[key], finals.pop(key)
        oid = order['order_id']
        require(oid and oid not in seen and oid == t['order']['order_id'], 'order identity')
        seen.add(oid)
        require(t['settled'] and t['count'] == pick['count'] == 1
                and Decimal(order['fill_count']) == Decimal(t['order']['fill_count']) == 1, 'fill')
        require(t['strategy_id'] == pick['strategy_id'] == 'kalshi_jump_reversion_v2'
                and t['ticker'] == pick['ticker'] and t['side'] == pick['prop_side'] in ('yes','no')
                and t['result'] == final['result'] in ('yes','no'), 'identity')
        won = int(t['side'] == t['result'])
        price = Decimal(str(t['price_cents'])) / 100
        fee = Decimal(str(t['fee_usd']))
        net = won - price - fee
        require(0 < price < 1 and fee >= 0 and won == final['won']
                and net == Decimal(str(final['pnl_usd'])) == Decimal(str(t['pnl_usd'])), 'payoff')
        values.append(net)
    require(not finals and values, 'missing settled trades')
    return len(values), sum(values), sum(values) - max(values)


if __name__ == '__main__':
    def read(name):
        return map(json.loads, (DATA / name).read_text().splitlines())
    n, total, stressed = reconcile(read('ledger.jsonl'), read('trades.jsonl'))
    print(f'Settled: {n}; recorded net USD: {total}; excluding best: {stressed}')
