# Price-definition transitions in the recorded replay

Reproduce with `python -m scripts.price_kind_audit_9c5b1e9f` from this branch's
committed snapshot (base `a8af2f9`). This is an offline data-quality diagnostic,
not a live feed, prediction, execution record or profitability estimate. The
recorded input sources are the public [Kalshi demo markets](https://demo-api.kalshi.co/trade-api/v2/markets)
and [candlesticks endpoint](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks);
these external API responses were not independently fetched in this session.

`marketlab.series.reference_price` chooses last trade if present, otherwise candle
trade close, otherwise the midpoint of bid and ask. These are not guaranteed to
represent observations of the same kind or age. For each ticker, the audit
compares adjacent valid points already sorted by the existing series builder,
excluding zero/negative time differences and gaps over 120 minutes. A threshold
pair has a reference-price difference of at least 10 cents.

| Measurement | Recorded subset | Official source for review |
|---|---:|---|
| Eligible adjacent pairs (positive gap, ≤120 min) | 4,526 | [Kalshi markets](https://demo-api.kalshi.co/trade-api/v2/markets), [candlesticks](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks) |
| Eligible pairs switching reference-price kind | 1,466 | [Kalshi markets](https://demo-api.kalshi.co/trade-api/v2/markets), [candlesticks](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks) |
| Pairs with ≥10¢ reference-price difference | 495 | [Kalshi markets](https://demo-api.kalshi.co/trade-api/v2/markets), [candlesticks](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks) |
| Threshold pairs also switching kind | 221 | [Kalshi markets](https://demo-api.kalshi.co/trade-api/v2/markets), [candlesticks](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks) |
| Adjacent pairs excluded for a gap over 120 minutes | 1,855 | [Kalshi markets](https://demo-api.kalshi.co/trade-api/v2/markets), [candlesticks](https://demo-api.kalshi.co/trade-api/v2/markets/candlesticks) |

These counts overlap and are not independent trades. A kind switch does **not**
prove the move was spurious: last and trade-close can coincide, and a genuine
market move can occur between either kind. Nor does a same-kind pair establish
that a quote was executable or a last trade fresh. This test is not restricted to
sports and is not directly comparable to the separate time-to-close study.

**Request to replay owner:** retain reference-price kind and its actual observation
semantics in each decision; show same-kind and mixed-kind sensitivity results
separately, reject or flag stale last trades and zero-depth quotes, and run any
proposed trading rule on a prospective holdout with actual fills and fees. Do not
retroactively change a frozen strategy or assert a move's cause from this audit.
