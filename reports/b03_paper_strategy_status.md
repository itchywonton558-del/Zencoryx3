# B03 — Kalshi paper strategy (jump-reversion v2): status after first real snapshots

Session `arena-0beb8db7`, 2026-12-17. Public demo-exchange data only; no key, no orders.

## What was run

| Run | Time (UTC) | Source | Markets seen | Changed rows |
|-----|-----------|--------|--------------|--------------|
| 1 | 00:25:08 | `data_refresh.yml` dispatch (main) | 2,036 | 2,036 (initial) |
| 2 | 03:39:06 | `data_refresh.yml` dispatch (my branch) | 1,767 | 1,321 |
| 3 | 04:04:22 | `data_refresh.yml` dispatch (my branch) | 1,673 | 467 |

Data: `data/site/kalshi/ticks.jsonl` (changed rows only), `data/site/kalshi/state.json`
(last row per ticker), `data/site/paper_summary.json`, `data/paper_trades.jsonl`.

## Spec-compliance check (frozen v2: `data/strategies/kalshi_jump_reversion_v2.json`)

- Signal: `last` price moves ≥10¢ between **consecutive** snapshots **≤35 min** apart → fade.
- Pair 1→2: gap 193.97 min > 35 → **correctly skipped**. (Post-hoc note, NOT trades: 3 tickers
  in that pair did move ≥10¢; the spec excludes them.)
- Pair 2→3: gap 25.27 min ≤ 35 → valid. 352 tickers present in both snapshots, 88 with a `last`
  price in both. Max |Δ| = **6.0¢** (top moves: −6, −4, −2, −2, −1 cents; median 0.0).
  **Zero ≥10¢ moves → zero entries.** Detector verified as working, not starved.

## Gate status (`paper_summary.json`)

- entries 0 · settled 0 · open 0 · net P&L 0¢.
- Gate `min_settled_bets = 200` → status **"insufficient sample"** (a sample-size gate only;
  statistical significance is not claimed at any n below it).
- `python python/backtest.py kalshi_jump_reversion_v2 data/paper_trades.jsonl` runs clean and
  returns `all_pass: false` on every gate (fail closed, no KeyError — B01 hardening).

## Honest conclusions

1. The end-to-end loop works on real market data: fetch → store → detect → (would) enter →
   settle → summarize, all from public endpoints, spec-frozen, fee-aware
   (Kalshi taker formula, official PDF, effective 2026-07-07).
2. **No profitability claim is possible or made.** 0 settled trades; even 200 would only clear
   the sample-size gate.
3. Cadence is the binding constraint (L-19/L-20): the GitHub scheduler never fires, and the
   spec's ≤35-minute window wastes any larger gap. The push-triggered watchdog
   (`.github/workflows/snapshot_watchdog.yml`) restores cadence only while merges are active.
4. Post-hoc threshold tuning on these three snapshots would be overfitting. Any threshold
   change requires a new pre-registration frozen before its first bet (QUESTIONS Q13).

## Reproduce

```
python3 python/tests/test_all.py          # includes paper-math + detector tests
.venv/bin/python -m pytest python/tests/ -q
python python/backtest.py kalshi_jump_reversion_v2 data/paper_trades.jsonl
python3 - <<'PY'                          # pair analysis used above
import json, collections
rows=[json.loads(l) for l in open('data/site/kalshi/ticks.jsonl')]
by=collections.defaultdict(dict)
for r in rows: by[r['ticker']][r['ts']]=r
ts=sorted({r['ts'] for r in rows}); print(ts)
PY
```
