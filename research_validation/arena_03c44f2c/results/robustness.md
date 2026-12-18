# Recorded-replay robustness diagnostics — arena-03c44f2c

Generated: **2026-12-18T22:47:29Z** · Data class: **RECORDED-REPLAY**
Protocol: `arena-03c44f2c-replay-robustness-v1` · SHA-256: `d094b2f5c0cc1323b7981d026080f7021d5541b60a334afc82c0b8cdfa20295a`
Input manifest: `f393e529629dcf804c6c25098d17b6e2a97e5697bc8712c55ed553b001682aa8`
Evaluator code manifest: `64c8d0c1ee9eace2599357a02e9eb9a3189c15507294c97a5ea6be914811b8aa`

> **NOT CERTIFIED · NO BET · NO TRADE AUTHORIZATION.** These are simulated fills on recorded demo prices, not an executable track record. Every strategy remains `strategy_promotion=not_implemented`, `publishable_as_bet=false`, and `trading_authorized=false`, even if every diagnostic gate passes.

## Read this first

- Frozen before this harness's first evaluation, after existing published replay summaries had been inspected. This is not prospective pre-registration and must not be represented as such.
- The evaluator consumes full `results[].trades` from a fresh offline replay; it does not use the published, truncated `trades[]` display table.
- Source links identify the frozen rule and official origin endpoints. Derived values come from the fingerprinted local replay and were **not independently refetched** from those endpoints in this run.
- Open positions are excluded from observed PnL. Best/worst columns are arithmetic settlement scenarios that expose censoring, not confidence intervals.
- Strategy results overlap; do not sum them as independent portfolio performance. Familywise correction covers only the strategies in this replay, not all prior research choices.

## Evidence and settlement coverage

Max drawdown is ordered by `settlement_observed_at`, never by eventual PnL at entry time; it is blank when any graded row lacks that timestamp.

| Strategy | Graded | Open | Coverage | Observed net ¢ | ROI on recorded stake | Max drawdown ¢ | All-open worst ¢ | All-open best ¢ | Sources |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `jump_fade_v1` | 65 | 207 | 23.8971% | -572.1600 | -19.0213% | 808.1300 | -12,369.3300 | 8,330.6700 | [frozen spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/jump_fade_v1.json) · [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| `longshot_fade_v1` | 87 | 1295 | 6.2952% | -587.3200 | -7.1114% | 685.4500 | -124,116.2600 | 5,383.7400 | [frozen spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/longshot_fade_v1.json) · [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| `mean_reversion_v1` | 49 | 178 | 21.5859% | -372.1200 | -16.0327% | 835.4700 | -10,670.2300 | 7,129.7700 | [frozen spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/mean_reversion_v1.json) · [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| `momentum_v1` | 77 | 269 | 22.2543% | -734.2500 | -13.9459% | 746.0000 | -21,997.8600 | 4,902.1400 | [frozen spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/momentum_v1.json) · [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) |

## Dependence, time, and execution robustness

FW lower = one-sided familywise bootstrap lower bound at α/k. Event and day methods resample whole clusters; moving block resamples chronological UTC days. These are descriptive intervals, not exact tests.

| Strategy | Event / day clusters | Event FW lower ¢ | Day FW lower ¢ | Moving-block FW lower ¢ | Chronological fold nets ¢ | Combined stress net ¢ | Diagnostic gates | Sources |
|---|---:|---:|---:|---:|---|---:|---|---|
| `jump_fade_v1` | 12 / 3 | -2,127.9405 | -1,527.8400 | — | -262.4900, -143.0400, -166.6300 | -766.3200 | G1 pass; G2 fail; G3 fail; G4 not_evaluable; G5 fail; G6 fail | [frozen spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/jump_fade_v1.json) · [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| `longshot_fade_v1` | 15 / 3 | -1,463.2480 | -1,877.9400 | — | -62.4900, -75.4900, -449.3400 | -789.7400 | G1 pass; G2 fail; G3 fail; G4 not_evaluable; G5 fail; G6 fail | [frozen spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/longshot_fade_v1.json) · [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| `mean_reversion_v1` | 11 / 2 | -1,802.0970 | -519.9200 | — | 21.3300, -212.6700, -180.7800 | -521.2400 | G1 pass; G2 fail; G3 fail; G4 not_evaluable; G5 fail; G6 fail | [frozen spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/mean_reversion_v1.json) · [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| `momentum_v1` | 16 / 3 | -1,440.5489 | -1,463.5200 | — | -183.0100, -397.6300, -153.6100 | -957.5000 | G1 pass; G2 fail; G3 fail; G4 not_evaluable; G5 fail; G6 fail | [frozen spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/momentum_v1.json) · [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) |

## Cross-strategy dependence

Pearson is computed on days where **both** strategies traded; it is conditional and is not a zero-fill portfolio correlation. Jaccard uses all signal tickers, including open rows.

| Strategy pair | Shared days | Shared-day Pearson | Shared tickers | Ticker Jaccard | Sources |
|---|---:|---:|---:|---:|---|
| `jump_fade_v1` / `longshot_fade_v1` | 3 | — | 111 | 0.0719 | [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) · [jump_fade_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/jump_fade_v1.json) · [longshot_fade_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/longshot_fade_v1.json) |
| `jump_fade_v1` / `mean_reversion_v1` | 2 | — | 227 | 0.8346 | [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) · [jump_fade_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/jump_fade_v1.json) · [mean_reversion_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/mean_reversion_v1.json) |
| `jump_fade_v1` / `momentum_v1` | 3 | — | 260 | 0.7263 | [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) · [jump_fade_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/jump_fade_v1.json) · [momentum_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/momentum_v1.json) |
| `longshot_fade_v1` / `mean_reversion_v1` | 2 | — | 88 | 0.0579 | [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) · [longshot_fade_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/longshot_fade_v1.json) · [mean_reversion_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/mean_reversion_v1.json) |
| `longshot_fade_v1` / `momentum_v1` | 3 | — | 154 | 0.0978 | [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) · [longshot_fade_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/longshot_fade_v1.json) · [momentum_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/momentum_v1.json) |
| `mean_reversion_v1` / `momentum_v1` | 2 | — | 218 | 0.6141 | [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) · [mean_reversion_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/mean_reversion_v1.json) · [momentum_v1 spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/momentum_v1.json) |

## Provenance and official references

| Item | Verified in this run | Source |
|---|---|---|
| Input files | 389 hashed; missing=[] | [Repository](https://github.com/itchywonton558-del/Zencoryx3) |
| Evaluator code | combined SHA-256 `64c8d0c1ee9eace2599357a02e9eb9a3189c15507294c97a5ea6be914811b8aa` | [Scoped module](https://github.com/itchywonton558-del/Zencoryx3/blob/main/research_validation/arena_03c44f2c) |
| Frozen protocol | SHA-256 `d094b2f5c0cc1323b7981d026080f7021d5541b60a334afc82c0b8cdfa20295a` | [Protocol](https://github.com/itchywonton558-del/Zencoryx3/blob/main/research_validation/arena_03c44f2c/protocol.json) |
| Network / credentials | network=False; credentials=False | [Kalshi API keys](https://docs.kalshi.com/getting_started/api_keys) |
| Price history reference | Origin endpoint only; not refetched | [Kalshi candlesticks](https://external-api.demo.kalshi.co/trade-api/v2/markets/candlesticks) |
| Fee reference | Existing replay fee formula; not independently refetched | [Kalshi fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf) |

## Limitations / flagged for review

- Recorded replay uses simulated fills at recorded quotes; it is not an executable track record.
- Settlement source stamps and official results are inherited from replay inputs and are not independently refetched here.
- Open-position bounds are arithmetic scenarios and expose censoring; they are not confidence intervals.
- Bootstrap intervals are descriptive and can be unreliable with few clusters, nonstationarity, or unmodeled cross-day dependence.
- Familywise correction covers only the strategies in this replay, not all research degrees of freedom or previously tried ideas.
- Chronological folds are diagnostics, not proof of an untouched holdout or walk-forward training process.
- No team-level luck z-score is computed without verified team mappings and ex-ante expected probabilities.
- Team luck z-score: **not_computed** — Requires verified team mapping and ex-ante expected probabilities. Parsing teams from tickers or treating realized outcomes as expectations would be inference.

The complete per-topic, per-fill-quality, per-fold, stress-scenario, uncertainty, correlation, and per-input-hash data are in the companion JSON document.
