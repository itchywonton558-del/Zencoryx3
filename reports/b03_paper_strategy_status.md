# B03 — Kalshi paper strategy (jump-reversion v2): status after first real snapshots

Session `arena-0beb8db7`, 2026-12-17. Public demo-exchange data only; no key, no orders.

## What was run

| Run | Time (UTC) | Source | Markets seen | Changed rows |
|-----|-----------|--------|--------------|--------------|
| 1 | 00:25:08 | `data_refresh.yml` dispatch (main) | 2,036 | 2,036 (initial) |
| 2 | 03:39:06 | `data_refresh.yml` dispatch (my branch) | 1,767 | 1,321 |
| 3 | 04:04:22 | `data_refresh.yml` dispatch (my branch) | 1,673 | 467 |
| 4 | 04:31:49 | `data_refresh.yml` dispatch (my branch) | 1,302 | 437 |
| 5 | 04:33:44 | `data_refresh.yml` dispatch (my branch) | — | 109 |
| 6 | 04:40:11 | `data_refresh.yml` dispatch (my branch) | — | — |
| 7 | 05:01:22 | `data_refresh.yml` dispatch (my branch) | — | — |

Data: `data/site/kalshi/ticks.jsonl` (changed rows only), `data/site/kalshi/state.json`
(last row per ticker), `data/site/paper_summary.json`, `data/paper_trades.jsonl`.

## Entries produced (real market data, spec-frozen v2 signal)

| # | Ticker | Title (from exchange) | Jump ¢ / gap min | Side @ price | Fee ¢ | Entered UTC | Status |
|---|--------|-------|--------------------|--------------|---------|---------------|--------|
| 1 | KXNHLSPREAD-26DEC16NYICOL-COL4 | Colorado wins by over 3.5 goals | -11.0 / 27.45 | YES @ 15 | 0.9 | 04:31:49 | open |
| 2 | KXNBAPTS-26DEC16LALMIN-MINTLYLES41-10 | Trey Lyles: 10+ points | -17.0 / 27.45 | YES @ 31 | 1.5 | 04:31:49 | open |
| 3 | KXDEMOFUTHOURLY-26DEC17H05-UP | Demo BTC at or above 45044.72 USD | -20.0 / 1.92 | YES @ 99 | 0.07 | 04:33:44 | **settled: result no → P&L -99.07¢** |
| 4 | KXNBAPTS-26DEC16LALMIN-LALZWILLIAMS11-5 | Ziaire Williams: 5+ points | -26.0 / 6.45 | YES @ 27 | 1.38 | 04:40:11 | open |
| 5 | KXNBAPTS-26DEC16LALMIN-MINADOSUNMU13-30 | Ayo Dosunmu: 30+ points | -27.0 / 21.18 | YES @ 54 | 1.74 | 05:01:22 | open |
| 6 | KXNBAPTS-26DEC16LALMIN-LALLDONCIC77-55 | Luka Dončić: 55+ points | -14.0 / 21.18 | YES @ 3 | 0.21 | 05:01:22 | open |
| 7 | KXNBAPTS-26DEC16LALMIN-LALLDONCIC77-50 | Luka Dončić: 50+ points | -18.0 / 21.18 | YES @ 6 | 0.4 | 05:01:22 | open |
| 8 | KXNBAPTS-26DEC16LALMIN-LALLDONCIC77-45 | Luka Dončić: 45+ points | -16.0 / 21.18 | YES @ 34 | 1.58 | 05:01:22 | open |
| 9 | KXNBAPTS-26DEC16LALMIN-MINLBALL1-30 | LaMelo Ball: 30+ points | -14.0 / 21.18 | YES @ 2 | 0.14 | 05:01:22 | open |
| 10 | KXATPCHALLENGERMATCH-26DEC16MATPUR-PUR | Max Purcell wins | -16.0 / 21.18 | YES @ 62 | 1.65 | 05:01:22 | open |

All entries satisfy the frozen signal: `last` moved ≥10¢ between consecutive snapshots ≤35 min
apart; entry is the fade (jump down → buy YES) at the displayed ask, 1 contract, taker fee
`round_up(0.07 · C · P · (1−P))` per the official Kalshi fee schedule (effective 2026-07-07,
https://kalshi.com/docs/kalshi-fee-schedule.pdf).
`demo_order` is `null` on every row: no credentials, no order was sent (F-21).

## P&L after the first settlement (2026-12-17T05:01Z)

- Settled: 1 trade — **−99.07¢** (realized).
- Open: 9 trades — mark-to-bid **−6.0¢** (unrealized, reporting only; spec never closes early).
- Server-owned close times for the 9 open trades: 8 × 2026-12-19 (02:00/02:30Z), 1 × 2026-12-24T04:00Z.
  They settle on refresh runs after those times, provided the watchdog/scheduler is running (L-19).
- Net (settled only, as reported by `paper_summary.json`): **−99.07¢**.
- Gate `min_settled_bets = 200` → "insufficient sample" (1/200). No significance, no edge claim.

## Spec-compliance checks (all 7 snapshot pairs)

- Pair 1→2: gap 193.97 min > 35 → **correctly skipped**. (Post-hoc note, NOT trades: 3 tickers
  in that pair did move ≥10¢; the spec excludes them.)
- Pair 2→3: gap 25.27 min ≤ 35 → valid, but max |Δ| = 6.0¢ → 0 entries (detector verified
  working, not starved).
- Pair 3→4: gap 27.45 min → 2 entries (#1–2).
- Pair 4→5 (04:33:44): gap 1.92 min → 1 entry (#3).
- Pair 5→6 (04:33:44 → 04:40:11): gap 6.45 min → 1 entry (#4).
- Pair 6→7 (04:40:11 → 05:01:22): gap 21.18 min → 6 entries (#5–10).

## Gate status (`paper_summary.json`)

- entries 10 · settled 1 · open 9 · net P&L (settled) −99.07¢ · open MTM at last bid −6.0¢.
- Gate `min_settled_bets = 200` → status **"insufficient sample"** (a sample-size gate only;
  statistical significance is not claimed at any n below it).
- `python python/backtest.py kalshi_jump_reversion_v2 data/paper_trades.jsonl` runs clean and
  returns `all_pass: false` on every gate (fail closed, no KeyError — B01 hardening).

## Honest conclusions

1. The end-to-end loop works on real market data: fetch → store → detect → enter (3 entries)
   → settlement pending → summarize, all from public endpoints, spec-frozen, fee-aware.
2. **No profitability claim is possible or made — and the first settlement lost.** 1 settled
   trade (−99.07¢), 9 open (−6¢ MTM), n=1 against a 200-trade sample gate. Any "profitable"
   reading of this data would be noise.
3. Cadence is the binding constraint (L-19/L-20): the GitHub scheduler never fires, and the
   spec's ≤35-minute window wastes any larger gap. The push-triggered watchdog
   (`.github/workflows/snapshot_watchdog.yml`) restores cadence only while merges are active.
4. Post-hoc threshold tuning on this data would be overfitting. Any threshold change requires a
   new pre-registration frozen before its first bet (QUESTIONS Q13).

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
