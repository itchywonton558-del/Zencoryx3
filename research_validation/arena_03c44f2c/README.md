# Recorded-replay robustness diagnostics — arena-03c44f2c

Offline, source-fingerprinted, **non-trading** diagnostics for the separate
`marketlab/` recorded replay. This is not the live-demo ledger/fill reconciliation
claimed in PR #140 and not the general demo-execution artifact audit in PR #161.

## Decision boundary

Every result has:

- `certification: not_certified`
- `strategy_promotion: not_implemented`
- `publishable_as_bet: false`
- `trading_authorized: false`

Those values remain false/not-implemented **even when every synthetic diagnostic
gate passes**. This module cannot place an order, retrieve a URL, read a
credential, or promote a strategy. Recorded replay fills are simulated at recorded
quotes; they are not an executable track record.

## Reproduce

From the repository root, with the repository's Python requirements installed:

```bash
python -m pytest tests/test_03c44f2c_robustness.py -q
python -m research_validation.arena_03c44f2c.cli \
  --html site/arena-03c44f2c-review.html
```

The default command:

1. verifies `protocol.json` against `protocol.json.sha256`;
2. verifies every frozen marketlab strategy spec through `load_specs()`;
3. builds a **full fresh replay** from committed local snapshots, candles, and
   resolutions—no network and no credentials;
4. hashes every market/protocol input and the evaluator code, each with a combined
   path+content manifest;
5. writes `results/robustness.json`, `results/robustness.md`, and—when `--html` is
   supplied—the standalone `site/arena-03c44f2c-review.html` page. Shared navigation
   and shared generated tables are never edited.

For manual review of an already captured **full** replay:

```bash
python -m research_validation.arena_03c44f2c.cli \
  --replay-input /path/to/full-replay.json \
  --output /tmp/robustness.json --markdown /tmp/robustness.md
```

A supplied document is hashed, but its original market inputs are not rebuilt;
the output says so explicitly. The CLI refuses to overwrite its replay input.
There are no flags for thresholds, network, credentials, orders, or promotion.

## Why the published display table is not an input

`data/marketlab/report.json` computes summaries before truncating its display
`trades[]`. At the audited snapshot it contained 2,057 total trades and 257 graded
trades, but only 500 display rows and 92 graded display rows. Using that table for
coverage, correlation, folds, or uncertainty would silently drop evidence. This
harness therefore reads every `results[].trades` row from a fresh replay and never
uses the top-level display table.

## Frozen diagnostic protocol

Protocol SHA-256:
`d094b2f5c0cc1323b7981d026080f7021d5541b60a334afc82c0b8cdfa20295a`.

The protocol was frozen at `2026-12-18T22:31:36Z` before this harness's first
evaluation, **after existing published replay summaries had already been
inspected**. It is not prospective pre-registration and is labeled accordingly in
every output. Thresholds were not changed after the first run.

| Diagnostic | Frozen rule |
|---|---|
| G1 graded sample | at least 30 graded rows; otherwise `not_evaluable` |
| G2 settlement coverage | graded/all signals ≥ 0.80 and every graded row has a settlement-source stamp |
| G3 independent clusters | at least 10 event ids and 5 UTC entry days; any unknown event id fails |
| G4 clustered bounds | event and day one-sided familywise bootstrap lower bounds both > 0, with G3 satisfied |
| G5 chronological folds | 3 folds, at least 5 graded rows per fold, every fold net > 0 |
| G6 combined execution stress | net > 0 after 2¢/contract adverse slippage and 2× recorded fees |
| Uncertainty | 2,000 resamples, seed base 20261218, 95% interval, familywise α=0.05 across the strategies in this replay |
| Moving-block sensitivity | chronological UTC day totals, circular block length 3; refused when days ≤ block length |
| Other stress scenarios | 0/1/2¢ adverse slippage crossed with 1×/2× fees; scenarios are not fitted |
| Cross-strategy dependence | shared-UTC-entry-day Pearson when ≥5 shared days, plus all-signal ticker Jaccard |

`pass`/`fail`/`not_evaluable` describes only this checklist. No combination
promotes a strategy. Familywise correction does not cover all previous research
choices or unknown researcher degrees of freedom.

## Accounting and time rules

- Every row is validated and its PnL recomputed as
  `payoff − entry_price×contracts − recorded_fee`; a mismatch is rejected.
- Open rows must have null PnL and no final result or settlement-observation
  timestamp. They never count as wins or losses.
- Observed net includes graded rows only. Separate all-open best/worst arithmetic
  bounds expose settlement censoring; they are not confidence intervals.
- Chronological folds use entry time and eventual graded outcomes as retrospective
  cohort diagnostics; they are not proof of an untouched holdout or walk-forward
  training process.
- Max drawdown is ordered by `settlement_observed_at`, so eventual PnL is not
  recognized at entry time. It is null if any graded row lacks that timestamp.
- Event/day bootstraps resample whole clusters. The moving-block method preserves
  within-day totals and short-range chronological order. Few clusters,
  nonstationarity, and unmodeled dependence can still make intervals misleading.
- Team luck z-scores are **not computed**: verified team mappings and ex-ante
  expected probabilities are required. Parsing tickers or using realized outcomes
  as expectations would be inference.

## First-run correction log

`results/robustness.first-run.json` is preserved and superseded. The first run
exposed two code issues; the frozen protocol and input manifest did not change:

1. A circular moving block whose length equals the number of days degenerates to
   the same total on every draw. The corrected code refuses `days <= block_length`
   and returns null with a reason. A regression test covers the equal-length case.
2. The initial drawdown helper ordered eventual PnL by entry time. The corrected
   code orders realized equity by `settlement_observed_at` and returns null when
   timestamps are missing. A regression test uses different entry/settlement
   orderings to pin the distinction.

The corrected run is `results/robustness.*`; both runs retain the same protocol
hash and input combined hash. Code corrections are not presented as new strategy
evidence or as threshold tuning. The final CLI also fingerprints the evaluator
code itself, so the code manifest—not just the market-input manifest—identifies
the implementation that produced a result.

## Missing information / manual review

- Why are so many signals ungraded? Determine whether each is genuinely pending,
  outside the backfill selection, missing a result field, or otherwise censored.
  Do not convert open rows to losses or wins to make coverage look better.
- Candle-derived rows can lack `event_ticker`; unknown ids fail the independence
  gate. Add a sourced event mapping at collection time rather than parsing one
  from a ticker after seeing results.
- Only 2–3 UTC entry days are available per strategy in the audited run, so
  shared-day Pearson and moving-block intervals are generally not evaluable.
  Collect a longer, complete, timestamped panel before interpreting correlation.
- Settlement source stamps are inherited from replay inputs and are not
  independently refetched here. Authenticated fills/fees and official finals are
  separate evidence requirements.
- A future prospective protocol must be published before any new strategy's first
  bet, with its universe, signal, thresholds, exact settlement/void rules,
  evaluation cutoff, all tried variants, and execution assumptions.

## Sources for manual review

- [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets)
- [Kalshi demo candlesticks](https://external-api.demo.kalshi.co/trade-api/v2/markets/candlesticks)
- [Kalshi API keys](https://docs.kalshi.com/getting_started/api_keys)
- [Kalshi fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf)
- [Frozen strategy specs](https://github.com/itchywonton558-del/Zencoryx3/tree/main/marketlab/specs)
- [This protocol](protocol.json) and [detached hash](protocol.json.sha256)
- [Corrected JSON results](results/robustness.json) · [Markdown](results/robustness.md)

These links are references for review; the offline run did not fetch them or claim
that their current contents were independently verified.
