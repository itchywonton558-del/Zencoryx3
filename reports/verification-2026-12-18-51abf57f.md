# Independent time–price execution replay — `arena-51abf57f`

**Decision:** `NO_BET` · **Data class:** `RECORDED-REPLAY` · **Trading authorized:** `false`

This is an offline, recorded-replay robustness check, not a live account track record or a bet recommendation. The protocol was frozen before this session's first evaluation; existing published summaries had already been inspected, so it is not prospective pre-registration.

## Evidence boundary

- This replay performs no network request, reads no credentials, invokes no order endpoint, and places no order.
- Kalshi read-only authentication **succeeded** in protected-main GitHub Actions run `50410598299` (authentication step exit 0 at `2026-12-18T23:29:35Z`). The workflow sends one signed GET to `/portfolio/balance`; it has no order step. This is authentication evidence only, not balance, fill, or profit evidence. No credential or balance value is reproduced here, and no orders were placed by this session.
- The recorded resolution links are provenance pointers, not freshly fetched official verification in this offline run.

## Inputs and frozen method

| Input | SHA-256 | Rows |
|---|---|---:|
| `data/site/kalshi/ticks.jsonl` | `9c8edcb5c2ab011a3cf9559959def736426db84a787f64bee1b85f660b9bdb6e` | 20066 |
| `data/marketlab/resolutions.json` | `477b84c4bd88ce7eb487bbd2356aa9ecf6df37b99425c01a96a080f744382c62` | 150 |

Protocol: `arena-51abf57f-time-price-execution-replay-v1` · SHA-256 `d608e38812583fc145f90930a0df41d8366aa786717adca6e734f7ae10564eaf` · frozen `2026-12-18T23:17:34Z`. Evaluator SHA-256: `2e5360338ae055b1550849ce0ab9755886cbbbc3b95c94851220d8d625da9479`.

The signal uses only the current and previous snapshot YES mid. Fade and momentum control enter at the actual current-row `yes_ask` or `no_ask`; missing/zero displayed size is skipped. Tick result fields are never used as settlement evidence.

## Recorded replay results

PnL values are cents after the recorded entry fee. Blank PnL means there are no verified graded rows; zero is never substituted. Aggregate rows are reproducible from the two input files above; unresolved or unverified positions are excluded from PnL and counted separately.

| Strategy | Fold | Entered | Graded | Coverage | Wins | Net PnL (cents) | ROI | Event/day clusters |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| fade | fold_1 | 24 | 1 | 0.041666666666666664 | 0 | -2.14 | -1.07 | 1/1 |
| fade | fold_2 | 0 | 0 | blank | 0 | blank | blank | 0/0 |
| fade | fold_3_holdout | 18 | 0 | 0.0 | 0 | blank | blank | 0/0 |
| momentum_control | fold_1 | 29 | 0 | 0.0 | 0 | blank | blank | 0/0 |
| momentum_control | fold_2 | 0 | 0 | blank | 0 | blank | blank | 0/0 |
| momentum_control | fold_3_holdout | 11 | 0 | 0.0 | 0 | blank | blank | 0/0 |

Source for every aggregate row: [recorded snapshots](../data/site/kalshi/ticks.jsonl) and [recorded resolutions](../data/marketlab/resolutions.json). No sports final score or account fill is inferred.

## Execution stress (recorded graded rows)

| Strategy | Slippage (cents/contract) | Fee multiplier | Net PnL (cents) | Holdout net PnL (cents) |
|---|---:|---:|---:|---:|
| fade | 0 | 1.0 | -2.14 | blank |
| fade | 0 | 2.0 | -2.28 | blank |
| fade | 1 | 1.0 | -3.14 | blank |
| fade | 1 | 2.0 | -3.28 | blank |
| fade | 2 | 1.0 | -4.14 | blank |
| fade | 2 | 2.0 | -4.28 | blank |
| momentum_control | 0 | 1.0 | blank | blank |
| momentum_control | 0 | 2.0 | blank | blank |
| momentum_control | 1 | 1.0 | blank | blank |
| momentum_control | 1 | 2.0 | blank | blank |
| momentum_control | 2 | 1.0 | blank | blank |
| momentum_control | 2 | 2.0 | blank | blank |

Fee context for manual review: [Kalshi fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf). Stress scenarios are sensitivity calculations, not predicted fills.

## Robustness critique and missing information

- Evaluability: 1/82 entered positions have verified recorded settlement; 81 remain ungraded or unverified. No profitability inference is made from an empty or tiny sample.
- Execution audit: 82 actual-side-ask rows; 0 derived-opposite-price rows.
- Sports entries left ungraded: 61 (46 without an explicit resolution; 15 with official final/rule provenance unverified).
- Fade/momentum shared-day Pearson correlation: blank (0 shared days; fewer than 5 shared day clusters).
- Team luck z-scores: **not computed** because verified team mapping and ex-ante expected probabilities are absent.
- Capture cadence is irregular; rows within a market and within a capture wave are not independent.
- Diagnostic gates are descriptive and never promote a strategy. Missing values remain blank or explicit skips.
- Official sports result links and exchange market links are manual-review pointers; this session did not fetch them.

## Flagged for Review

- **Censoring:** 81 of 82 entered positions lack verified recorded settlement; no win/loss or profit inference is made for them. Sources: [snapshots](../data/site/kalshi/ticks.jsonl), [resolutions](../data/marketlab/resolutions.json).
- **Existing D2 execution irregularity:** the prior momentum control derives a price as `100 - fade_ask`; this session uses the recorded opposite-side ask instead and does not edit D2. [Prior D2 report](../reports/time-price-2026-12-18-d32410b4.md).
- **Sports provenance:** official final-score and contract-rule fields are required for the scoped sports prefixes; missing fields remain ungraded rather than inferred. [Recorded resolutions](../data/marketlab/resolutions.json).
- **Authentication provenance:** earlier dispatch attempts were rate-limited, but protected-main run [50410598299](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410598299) subsequently succeeded using the GET-only workflow. No secret or balance value is included; no order workflow was dispatched. [Workflow source](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/kalshi_readonly_auth.yml).
- **Execution context:** [Kalshi demo markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) and [fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf) are manual-review links; this offline run did not fetch their current contents.

## Reproducibility and source links

- [Frozen protocol](../research_validation/arena_51abf57f/protocol.json) · [detached SHA-256](../research_validation/arena_51abf57f/protocol.json.sha256)
- [Machine-readable result](../research_validation/arena_51abf57f/results/replay.json) · [session claim and checks](https://github.com/itchywonton558-del/Zencoryx3/pull/192)

## Diagnostic gates

| Gate | Status |
|---|---|
| G0_protocol_hash | pass |
| G1_graded_sample | fail |
| G2_settlement_coverage | fail |
| G3_independent_clusters | fail |
| G4_holdout_positive_with_uncertainty | not_evaluable |
| G5_all_folds_populated_and_positive | not_evaluable |
| G6_combined_execution_stress_positive | fail |
| G7_actual_side_ask_execution | pass |
| G8_team_luck_z_score | not_evaluable |

**Promotion:** `not_implemented`; **publishable:** `false`; **trading authorized:** `false`.
