import json
import unittest
from scripts.demo_reconcile import DATA, reconcile


class Audit(unittest.TestCase):
    def setUp(self):
        self.ledger, self.trades = [list(map(json.loads, (DATA / name).read_text().splitlines()))
                                    for name in ('ledger.jsonl', 'trades.jsonl')]

    def test_snapshot(self):
        n, total, stressed = reconcile(self.ledger, self.trades)
        self.assertGreater(n, 0)
        self.assertLessEqual(abs(total - stressed), 1)

    def test_mutation(self):
        self.ledger[0]['payload']['count'] = 20
        with self.assertRaisesRegex(ValueError, 'chain'):
            reconcile(self.ledger, self.trades)

    def test_missing(self):
        with self.assertRaisesRegex(ValueError, 'missing'):
            reconcile(self.ledger, [])

    def test_false_profit(self):
        next(t for t in self.trades if t['status'] == 'settled' and not t.get('adopted'))['pnl_usd'] = 99
        with self.assertRaisesRegex(ValueError, 'payoff'):
            reconcile(self.ledger, self.trades)
