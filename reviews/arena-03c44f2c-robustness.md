# Flagged for Review — recorded-replay robustness (`arena-03c44f2c`)

**Decision: NO BET / NOT CERTIFIED.** No strategy is promoted, no new order was
placed, no credential was read or used, and no external URL was fetched by the
offline evaluator. This review covers `marketlab/` recorded replay only; it does
not duplicate the live-demo reconciliation in PR #140 or the general execution
audit in PR #161.

## Executive summary

The frozen diagnostic was regenerated on combined main `6781731` at
`2026-12-18T23:02:05Z`: **4 strategies, 2,241 simulated positions, 278 graded,
1,963 open/ungraded; aggregate row coverage 12.4052%; 0 strategies passed every
diagnostic gate**. This post-merge run supersedes PR #175's earlier fingerprint
after 14 additional open rows; graded outcomes and observed net PnL are unchanged. Strategy results overlap and must not be summed as
independent portfolio PnL. Every output retains `trading_authorized=false`,
`publishable_as_bet=false`, and `strategy_promotion=not_implemented`.

| Strategy | Graded / open | Coverage | Observed net ¢ | ROI on recorded stake | Max DD ¢* | Combined stress net ¢ | Gate result | Sources |
|---|---:|---:|---:|---:|---:|---:|---|---|
| `jump_fade_v1` | 65 / 209 | 23.7226% | -572.16 | -19.0213% | 808.13 | -766.32 | G1 pass; G2/G3/G5/G6 fail; G4 not evaluable | [spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/jump_fade_v1.json) · [Kalshi markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) · [derived JSON](../research_validation/arena_03c44f2c/results/robustness.json) |
| `longshot_fade_v1` | 87 / 1,305 | 6.2500% | -587.32 | -7.1114% | 685.45 | -789.74 | G1 pass; G2/G3/G5/G6 fail; G4 not evaluable | [spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/longshot_fade_v1.json) · [Kalshi markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) · [derived JSON](../research_validation/arena_03c44f2c/results/robustness.json) |
| `mean_reversion_v1` | 49 / 179 | 21.4912% | -372.12 | -16.0327% | 835.47 | -521.24 | G1 pass; G2/G3/G5/G6 fail; G4 not evaluable | [spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/mean_reversion_v1.json) · [Kalshi markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) · [derived JSON](../research_validation/arena_03c44f2c/results/robustness.json) |
| `momentum_v1` | 77 / 270 | 22.1902% | -734.25 | -13.9459% | 746.00 | -957.50 | G1 pass; G2/G3/G5/G6 fail; G4 not evaluable | [spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/specs/momentum_v1.json) · [Kalshi markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) · [derived JSON](../research_validation/arena_03c44f2c/results/robustness.json) |

\* Max drawdown is ordered by `settlement_observed_at`; all 278 graded rows had
that timestamp. It is not an entry-time recognition of eventual PnL. Combined
stress subtracts 2¢/contract and doubles recorded fees. All values above are
computations from the fingerprinted local replay, not freshly refetched official
quotes. Full definitions and per-fold/per-topic/per-fill data:
[JSON](../research_validation/arena_03c44f2c/results/robustness.json) ·
[Markdown](../research_validation/arena_03c44f2c/results/robustness.md) ·
[standalone HTML](../site/arena-03c44f2c-review.html).

## Findings and irregularities

| ID | Severity | Finding | Effect / required action | Sources |
|---|---|---|---|---|
| 03-F01 | High | The current published replay display is truncated: report totals are 2,241 total / 278 graded, but its 500 display rows contain only 66 graded rows. Summaries are computed before truncation. | Do not audit or recompute from `report.trades[]`. This harness uses every `results[].trades` row from a fresh full replay. Integrator should label display truncation beside every affected table. | [report](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/marketlab/report.json) · [report builder](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/report.py) · [Kalshi markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| 03-F02 | High | Only 278/2,241 simulated positions are graded (12.4052%). Per-strategy coverage ranges from 6.2500% to 23.7226%. | Settlement/censoring coverage fails G2 for every strategy. Determine whether each open row is pending, outside backfill selection, or missing a result. Never impute outcomes. | [derived JSON](../research_validation/arena_03c44f2c/results/robustness.json) · [resolutions](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/marketlab/resolutions.json) · [Kalshi markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| 03-F03 | High | Unknown `event_ticker` graded rows: jump 41, longshot 42, mean-reversion 30, momentum 42. UTC entry-day counts are only 3, 3, 2, and 3. | G3 fails; clustered promotion bounds are not evaluable. Add sourced event ids at collection time and collect more independent days; do not parse ids post hoc. | [derived JSON](../research_validation/arena_03c44f2c/results/robustness.json) · [candle loader](https://github.com/itchywonton558-del/Zencoryx3/blob/main/marketlab/series.py) · [Kalshi candlesticks](https://external-api.demo.kalshi.co/trade-api/v2/markets/candlesticks) |
| 03-F04 | High | All six shared-day Pearson values are uncomputed because no pair has the frozen minimum of 5 shared days. Ticker overlap is nevertheless high: jump/mean Jaccard 0.832117, jump/momentum 0.725000, mean/momentum 0.615169. | Do not call these strategies independent evidence or add their PnL as a diversified portfolio. Report overlap; collect enough days for correlation. | [derived JSON](../research_validation/arena_03c44f2c/results/robustness.json) · [Kalshi markets](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| 03-F05 | High | Graded liquidity is predominantly unverified: jump 53/65, longshot 86/87, mean 39/49, momentum 60/77 rows are `liquidity_unverified`. Every combined execution-stress result is negative. | Recorded-ask fills are not executable proof. Small liquidity-checked subsets (jump +112.22¢ on 12 rows; mean +66.31¢ on 10) are not promoted and may be selected. Capture depth and actual fills. | [derived JSON](../research_validation/arena_03c44f2c/results/robustness.json) · [Kalshi fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf) · [orderbook client route](https://github.com/itchywonton558-del/Zencoryx3/blob/main/pipeline/kalshi/client.py) |
| 03-F06 | Medium | The first diagnostic run exposed a degenerate equal-length moving block and entry-time drawdown ordering. Both code issues were corrected without changing protocol thresholds; the first artifact is preserved. A later main replay also changed the inputs, so all final metrics were regenerated rather than carried forward. | Use only `results/robustness.*` as final; `results/robustness.first-run.json` is explicitly superseded. Final code and input manifests are distinct. | [correction log](../research_validation/arena_03c44f2c/README.md#first-run-correction-log) · [first run](../research_validation/arena_03c44f2c/results/robustness.first-run.json) · [final run](../research_validation/arena_03c44f2c/results/robustness.json) |
| 03-F07 | Medium (resolved externally) | Initial base `a8af2f9` had 694 passed / 3 skipped / 2 failed. On rebased `ec89f9f` with this module, the suite was 713 passed / 3 skipped / 1 failed: the console and NBA-clock failures were fixed, but a stale test still expected `probe.auth_ok=false`. PR #165 subsequently merged a conditional authenticated-reconciliation assertion. | Resolved by PR #165 before this session edited that test; this session withdrew its duplicate handoff and made no edit to the file. Preserve the 200-settlement gate and require successful fill/order reconciliation when authenticated. Final suite evidence is recorded separately. | [safety test](https://github.com/itchywonton558-del/Zencoryx3/blob/main/tests/test_a8bcc84c_demo_safety.py) · [current summary](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/demo/summary.json) · [merged repair PR](https://github.com/itchywonton558-del/Zencoryx3/pull/165) |
| 03-F08 | High | Team-level luck z-scores cannot be computed from available verified inputs. | No ticker-derived team mapping or realized-outcome “expectation” is substituted. Supply verified team mappings and ex-ante probabilities before any luck adjustment. | [protocol](../research_validation/arena_03c44f2c/protocol.json) · [derived JSON](../research_validation/arena_03c44f2c/results/robustness.json) |
| 03-F09 | High | The chat-exposed Kalshi private key remains a credential-security issue. It was not copied, used, committed, logged, or sent as a workflow input in this scope. A newer artifact's `auth_ok=true` does **not** prove that the repository secret is a different/rotated key. | Rotate/revoke. Before any authenticated dispatch, derive the secret's public key inside the runner and compare only a boolean against the already-published compromised public key; never print private material. | [Kalshi API keys](https://docs.kalshi.com/getting_started/api_keys) · [GitHub encrypted secrets](https://docs.github.com/en/actions/security-for-github-actions/security-guides/using-secrets-in-github-actions) · [published public-key self-check](https://github.com/itchywonton558-del/Zencoryx3/blob/main/artifacts/signing_selfcheck.json) |

## Questions that must be answered before a decision

1. **Complete settlements:** is there an official yes/no result and observation
   timestamp for every signal ticker, including tickers outside the current
   backfill selection? What exact rule distinguishes pending from censored?
2. **Event identity:** can every candle and snapshot be joined to a sourced
   `event_ticker` without parsing or inference? Are same-team/same-day positions
   also clustered?
3. **Executable fills:** what were the actual order acknowledgements, fills,
   depths, fees, rejections, and adverse-selection outcomes? A recorded ask is not
   a fill.
4. **Prospective isolation:** was the exact strategy, universe, threshold set,
   settlement/void rule, evaluation cutoff, and complete variant search frozen
   before the untouched evaluation period? This harness explicitly is not
   prospective pre-registration.
5. **Dependence:** what are the event-, day-, team-, and strategy-level
   correlations over a sufficiently long complete panel? Current Pearson values
   are blank, not zero.
6. **Luck/skill:** what verified ex-ante probability and team mapping supports
   each luck z-score? How are multiple comparisons across all research attempts
   counted?
7. **Requested props:** where is the verified DraftKings player-prop price and
   exact settlement rule paired with each NCAA/NBA/NFL signal? Game moneylines do
   not answer player-prop questions.
8. **Credential readiness:** has the exposed key been revoked and replaced? Can a
   runner prove the configured keypair differs from the compromised public key
   and complete a signed read-back without disclosing the secret?

Official starting points for those answers: [Kalshi markets](https://external-api.demo.kalshi.co/trade-api/v2/markets),
[Kalshi API keys](https://docs.kalshi.com/getting_started/api_keys),
[Kalshi fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf),
[DraftKings sportsbook](https://sportsbook.draftkings.com/), and the
[repository source register](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/source-register.json).
Their current content was not independently fetched in this offline run.

## Verification performed

| Check | Result | Evidence |
|---|---|---|
| Frozen protocol | Sidecar verification `protocol.json: OK`; SHA-256 `d094b2f5c0cc1323b7981d026080f7021d5541b60a334afc82c0b8cdfa20295a` | [protocol](../research_validation/arena_03c44f2c/protocol.json) · [sidecar](../research_validation/arena_03c44f2c/protocol.json.sha256) |
| Scoped synthetic tests | **17 passed**; includes tamper, censoring, unknown events, fold failure, stress arithmetic, settlement-order drawdown, equal-length block refusal, correlation, and all-green/no-authorization cases | [tests](../tests/test_03c44f2c_robustness.py) |
| Full offline evaluator | 4 strategies / 2,241 trades / 278 graded / 1,963 open; 0 all-gates-pass; input manifest `991deb44a0c652c3cd614fa92d4585cbd75a11994c911fe8629c123dee2b5727` across 389 files | [JSON](../research_validation/arena_03c44f2c/results/robustness.json) |
| Evaluator code identity | Combined SHA-256 `64c8d0c1ee9eace2599357a02e9eb9a3189c15507294c97a5ea6be914811b8aa` | [code manifest](../research_validation/arena_03c44f2c/results/robustness.json) · [module](https://github.com/itchywonton558-del/Zencoryx3/tree/main/research_validation/arena_03c44f2c) |
| Static review page | HTML parsed: 4 tables, 23 rows, 56 links, 0 missing local links | [HTML](../site/arena-03c44f2c-review.html) |
| Full repository suite | Initial base: **694 passed, 3 skipped, 2 failed**. Intermediate rebase `ec89f9f`: **713 passed, 3 skipped, 1 failed** (03-F07). Consolidated tree `3380b11`: **715 passed, 3 skipped, 15 subtests passed**. Rebased tree `d4a5cb0`: **739 passed, 15 subtests passed**. Final post-merge combined tree `6781731`: **796 passed, 15 subtests passed** (no skips reported). Exact commands and follow-up CI are in `reports/verification-2026-12-18-03c44f2c.md`. | [verification](../reports/verification-2026-12-18-03c44f2c.md) · [coordination](../COORDINATION.md) · [safety test](../tests/test_a8bcc84c_demo_safety.py) |

## Scope and integration requests

- Final integrator: deduplicate against PRs #140/#150/#161; link the standalone
  review from the main Flagged for Review page only during shared integration.
  This session did not edit shared navigation or generated shared tables.
- PR #165 has already repaired the stale authenticated-summary assertion. This
  session withdrew its duplicate handoff and did not edit that test.
- Data owners: preserve event ids, complete settlement coverage, depth, actual
  fills/fees, and official result-observation timestamps at collection time.
- Credential owner: revoke/rotate the chat-exposed key and provision only the
  replacement through GitHub secrets. Do not infer rotation from `auth_ok=true`.
