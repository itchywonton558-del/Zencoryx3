# Contract price and observation time — exploratory study

**Status:** Research only; not a validated strategy, pick, or evidence of profitability. Kalshi demo authentication succeeded in a read-only [GitHub Actions check](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50403067239). No new trade was placed in this study.

## Data and reproducibility

Run `python scripts/price_time_92c2b998.py data/demo/ticks.jsonl --output /tmp/price-time.json`. The input is the repository's [previously captured snapshot file](../data/demo/ticks.jsonl); the [official Kalshi demo market API](https://external-api.demo.kalshi.co/trade-api/v2/markets) is the original exchange source listed by the collector. Individual output pairs link to that market's official endpoint. These are repository-recorded observations, not independently re-fetched or verified source values in this sandbox. There may be no live market available at an old URL.

At the version inspected: 921 input rows, 124 rows missing or failing validation of ticker, timezone-aware timestamp or last price, and 797 valid rows across 608 tickers. There are 189 within-ticker consecutive observation pairs across 47 tickers, between 2026-12-17 03:53:53 UTC and 17:23:24 UTC. **Every pair includes at least one snapshot flagged truncated**; coverage is selective and incomplete. Time is the snapshot observation time, not the execution time of the last trade. A repeated or stale last price must not be treated as a trade occurring at snapshot time. Duplicate ticker/timestamps are excluded rather than picked arbitrarily.

| Observation gap | Pairs | Mean absolute last-price difference (cents) | Pairs with difference ≥10 cents | Source |
|---|---:|---:|---:|---|
| ≤5 minutes | 118 | 5.0593 | 20 | [Kalshi demo market API](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| >5 to 30 minutes | 58 | 5.2241 | 9 | [Kalshi demo market API](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| >30 minutes to 6 hours | 13 | 4.2308 | 3 | [Kalshi demo market API](https://external-api.demo.kalshi.co/trade-api/v2/markets) |

These gap buckets contain different markets and overlapping consecutive pairs. Their means are descriptive, not a controlled relationship between elapsed time and volatility. Last prices are not necessarily executable, and gaps can hide multiple unseen movements. Neither causes nor news catalysts have been verified.

## Research hypothesis — not yet frozen for trading

Conditional on event category, market price, liquidity, and time to close, a ≥10-cent observed price jump may have different subsequent executable-price behavior from matched non-jump observations. The null is no improvement in out-of-sample net returns versus a matched no-trade or baseline policy. First collect timestamped bids, asks, depth, last trade time, status, fees, settlement and capture gaps, preserving raw observations and capture provenance. Pre-register universe, signal, entry/exit and resolution before collecting the evaluation sample. Compare forward windows with chronological train/validation/test splits grouped by event and avoid overlapping event leakage; account for spreads, fees, latency, fill availability, selection and multiple testing. Evaluate calibration and net expectancy with event-clustered uncertainty, regime/league subgroups and adverse execution assumptions. Reject or defer a strategy if costs or uncertainty erase the effect. No statistical procedure can eliminate luck entirely.

## Blockers and review requests

- The [independent audit](audit-2026-12-18-92c2b998.md) reproduced a missing-fill reconciliation error and identified multi-contract settlement arithmetic that can distort demo P&L. Repair and independently reconcile before interpreting automated performance; no new trades were submitted here.
- No live DraftKings player-prop price or matched rules were independently verified for this study; no bet or parlay is published.
- This offline study does not start a continuous feed, implement perpetual futures, prove a strategy, verify official sports results, or complete the full site. Ask the existing capture/workflow owners to schedule durable append-only quote/depth sampling and expose observations plus capture gaps to the dashboard.
- Results generated from sampled data should not be relabeled as verified exchange fills, official finals, or causal explanations. Documentation reference: [Kalshi API documentation](https://docs.kalshi.com/), not freshly fetched during this session.

## Tests

`python -m pytest tests/test_price_time_92c2b998.py -q`: 3 passed. Tests cover gap thresholds, invalid/missing data, duplicate timestamps, chronological order, source links and truncation propagation. The full suite had two pre-existing failures in the earlier [audit](audit-2026-12-18-92c2b998.md); this narrow test pass does not imply the site is ready to merge.
