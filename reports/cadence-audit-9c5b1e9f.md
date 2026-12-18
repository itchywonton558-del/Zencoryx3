# Price–time data quality audit — 2026-12-18

This is a descriptive audit of the **committed** `data/marketlab/candles/*.jsonl`
files at the branch base, not a live fetch or a profitability test. Reproduce with
`python scripts/cadence_audit_9c5b1e9f.py`; tests use synthetic examples.
The recorded source URL is the [Kalshi demo candlesticks endpoint](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks).
This sandbox could not independently retrieve or verify the underlying API responses.

| Diagnostic | Count | Source for manual review |
|---|---:|---|
| Candle files / candle rows | 377 / 2,171 | [Recorded source](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks) |
| Files with two or more recorded timestamps | 341 | [Recorded source](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks) |
| Consecutive sorted timestamp pairs over 1 minute and at most 60 minutes | 1,638 | [Recorded source](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks) |
| Consecutive sorted timestamp pairs over 60 minutes | 156 | [Recorded source](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks) |
| Rows where `trade_close` is null or missing | 1,226 | [Recorded source](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks) |
| Rows where `yes_bid_close` is null or missing | 681 | [Recorded source](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks) |

Counts reflect only the repository subset, not the whole exchange or a representative
sample. Each gap is between adjacent **sorted recorded candle-end timestamps in one
file**, not a duration between trades, not evidence of uninterrupted observation, and
not a forecast. A candle close is not necessarily executable; a quote can be stale,
missing or lack size. These counts do not verify fill assumptions. Do not use them to
infer second-level price behavior or a causal relationship between time and returns.
The diagnostic never imputes absent prices or labels a strategy profitable.

**Next steps:** preserve retrieval times and exact response provenance; build a longer,
prospective time-stamped quote/order-book archive, explicitly distinguish bid, ask and
trade; record exchange-side fills and fees; evaluate any frozen strategy with genuinely
out-of-sample, time-ordered data, realistic spread and depth. Perpetual contracts have
separate funding, liquidation and market-structure risks; this binary-contract dataset
cannot validate them. Perpetual data and source access are unverified here.
