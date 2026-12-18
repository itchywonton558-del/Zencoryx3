# Session 2f6d5539 — frozen offline time/price study

## Data class and boundaries

This is **RECORDED-REPLAY** research over committed public Kalshi **demo** snapshots. It places no orders, reads no credentials, and uses no connected apps. Demo prices and simulated fills are not real-money performance. The two strategies are alternatives; their PnL is never added into a combined portfolio return.

At the revision-3 freeze (`2026-12-18T22:44:06Z`), no pinned PnL replay had been executed. Later files under `data/review/2f6d5539/` and `docs/data/review_2f6d5539.json` are generated results, not changes to the frozen rules.

## Frozen revision 3

`specs/LOCKFILE.json` is the authority. It preserves the superseded revision-2 pre-replay hashes and records:

- `jump_fade_next_quote_v1`: SHA-256 `e38d46db05e669f219bb9d2000d403607acd8b3fa2d9c96b61b4cfa117857685`.
- `jump_momentum_next_quote_v1`: SHA-256 `b1c679ffcdfd23adcfef231b748416d47218097d3ce482c18f8594b41229693f`.
- Fee evidence `evidence/fee_schedule.json`: SHA-256 `ad05c0e5ab25fc5d6b5f3aa057eae8c361c70786db678225c045c11bdd12c65a`.

The signal, thresholds, entry rule, settlement rule, and promotion gates are in the two hashed spec files and their `.sha256` sidecars. The loader fails closed on a hash mismatch, missing field, duplicate ticker/timestamp, malformed timestamp, or changed pinned input.

### Universe

Only `snapshot_30m` rows are used. Revision 3 explicitly whitelists 29 NBA, NFL, NCAA men's basketball, and NCAA women's basketball series selected from **pre-outcome raw coverage**: each had at least one multi-snapshot ticker. Single-snapshot-only series cannot produce the required signal plus next quote and are excluded. All non-listed markets, including crypto, financials, combos, and `KXMVE`, are excluded before signal evaluation. No strategy result is claimed for an excluded league or series.

Pinned raw inputs:

- `data/site/kalshi/ticks.jsonl`, SHA-256 `b4c9de03cb6e88c00bbe8e78bd9a070745d20470b996263e1b6ef6ffa7da1341`.
- `data/marketlab/resolutions.json`, SHA-256 `bccffbd4e72f9efab23346c9b037f0e5b950b14c6a0c1dfb660939ac9ad3f3e5`.
- Both raw blobs were last committed in source commit `a8af2f99a1ca5e06d0de03d83d80e078141016d2` when the study was frozen. Scheduled captures may change the live paths; a hash mismatch must stop the replay rather than silently study a new sample.

To check the original raw blobs without overwriting live captures:

```bash
git show a8af2f99a1ca5e06d0de03d83d80e078141016d2:data/site/kalshi/ticks.jsonl | sha256sum
git show a8af2f99a1ca5e06d0de03d83d80e078141016d2:data/marketlab/resolutions.json | sha256sum
```

### Execution and settlement

The first valid YES-mid jump of at least 10 cents, with `0 < gap <= 75 minutes`, consumes the market's only opportunity. Fade buys the opposite side; momentum buys the same side. The sole entry is the chosen-side ask at the immediate next strictly later active quote with `0 < lag <= 75 minutes`. A failed opportunity is never chased, and future resolution data never influences entry selection.

Displayed size below one skips the entry. Missing size permits only a `liquidity_unverified` simulated fill. In the pinned eligible rows, NO ask size is missing throughout, so the report and liquidity gate must not present those fills as depth-checked.

PnL remains null unless the exact ticker has `verified=true`, `status=finalized`, a YES/NO result, an official exact-market HTTPS source, and `entry < close <= fetched`. Open, unresolved, unverified, and bad-provenance rows are excluded from PnL, wins, losses, stake, and ROI.

### Fees

The official schedule is <https://kalshi.com/docs/kalshi-fee-schedule.pdf>, last updated/effective 2026-07-07. For price `P` in dollars, `C` contracts, and explicit series multiplier `M`:

```text
rawFee        = M * 0.07 * C * P * (1-P)
positionCost  = C * P
roundedTotal  = ceil((positionCost + rawFee) / 0.0001) * 0.0001
fee           = roundedTotal - positionCost
```

This is combined position-cost-plus-fee rounding to a $0.0001 centicent, not unconditional fee-only rounding. Every included series reports `fee_type=quadratic` and taker multiplier `1` in the pinned official demo metadata. Each series row in `evidence/fee_schedule.json` carries its official manual-review URL and API `last_updated_ts`.

The demo historical series-fee-change response contained 19 records, none for an included series; the event-fee-change response was empty. Any missing metadata, non-quadratic type, invalid multiplier, or unmodeled series/event change fails closed. This evidence is **not an exchange-certified historical fee invoice**, so the report carries `2F-FEE-HISTORY-01` for manual review.

## Verification and reproduction

```bash
# Hash/schema/coverage preflight only; replay_executed=false and no PnL is computed.
.venv/bin/python -m research_2f6d5539.cli verify-specs

# Isolated synthetic tests; these do not run the pinned outcome replay.
.venv/bin/python -m pytest tests/test_2f6d5539_research.py -q

# Actual recorded replay. Intentionally requires clean Git status for all pinned
# study/evidence paths and records exact source commits in the report preflight.
.venv/bin/python -m research_2f6d5539.cli run
```

`run` writes:

- `data/review/2f6d5539/report.json` and full `trades.jsonl`, `skips.jsonl`, and `provenance_errors.jsonl`.
- `docs/data/review_2f6d5539.json`, the session-scoped data payload for the separately scoped standalone review page. This does not edit shared navigation or claim that the page is published.

The report includes per-trade lineage, exact decimal cost fields, per-series coverage/depth and official fee links, event-cluster bootstrap (10,000 resamples, seed `20261218`), chronological halves, one-cent adverse-entry stress, topic and best-trade concentration, pairwise strategy correlations, and separate `promising`/`robust` labels. `not_evaluable` never counts as a pass. No reward program is assumed.
