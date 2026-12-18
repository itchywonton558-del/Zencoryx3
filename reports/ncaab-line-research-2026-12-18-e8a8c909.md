# NCAA men's and women's basketball line-origin research

**As of:** 2026-12-18T22:47:33Z · **Decision:** NO_BET · **Class:** OBSERVED_HISTORICAL_REPLAY

> Historical walk-forward research only. This is not a current slate projection, DraftKings comparison, recommendation, or evidence of profitability. The input artifact's source claims were checked structurally from local files; this session did not fetch NCAA or sportsbook pages.

## Executive summary

- A pre-registration was frozen and hash-verified **before** the first replay. The exact rules are in [`ncaab_game_lines_v1.json`](../ncaab_lab/specs/ncaab_game_lines_v1.json).
- Men's and women's games are kept separate. Two separately implemented spread estimators report their disagreement as the primary confidence signal; their errors are not assumed independent because they share official result inputs.
- Historical results do not include executable DraftKings prices. Profitability and reward eligibility are therefore **not evaluable** and the bet surface remains blocked.
- Totals are blocked unless official possessions and PPP are sourced. No points-per-game fallback is used.
- No live trades, demo orders, external connector calls, or credentials were used.

## Evidence and coverage

| League | Accepted official final rows | Historical OOS spread estimates | Source artifact | Official source |
|---|---:|---:|---|---|
| NCAA Division I men's basketball | 2260 | 1317 | `data/results/ncaa_results_web.json` (SHA-256 `f85474ca01486885be17ceac6a7a67700d839cca00d383d54459ba51f93cba6e`) | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I women's basketball | 2247 | 1373 | `data/results/ncaa_results_web.json` (SHA-256 `f85474ca01486885be17ceac6a7a67700d839cca00d383d54459ba51f93cba6e`) | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |

The source artifact marks each accepted final as three-source verified (scoreboard, gamecenter and boxscore), includes payload hashes and retrieval times, and requires period scores to sum to the final. These are local artifact claims checked against the schema, **not a fresh independent re-fetch**. Any rejected rows remain listed in the JSON output with reasons.

## Home-rate input: descriptive, not an identified venue effect

| League | Verified finals | Full-archive home-designated win rate | Full-archive mean margin | First OOS mapped offset | Prior-only mapped offset range (OOS) | Venue/neutral fields | Interpretation | Official source |
|---|---:|---:|---:|---:|---:|---|---|---|
| NCAA Division I men's basketball | 2260 | 0.757 | 15.831 | 22.169 | 14.803 to 22.169 | none in input schema | UNIDENTIFIED venue effect; full-archive summary is descriptive only | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I women's basketball | 2247 | 0.705 | 15.148 | 22.532 | 13.223 to 22.872 | none in input schema | UNIDENTIFIED venue effect; full-archive summary is descriptive only | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |

The frozen prior-only home-rate mapping is retained without post-hoc tuning. However, the result archive has no neutral-site indicator, and home/away designation is confounded by opponent and schedule selection. These numbers are not evidence of causal home-court advantage; the full-archive descriptive rate is not used in any prediction. See `home_court_audit` in the JSON for the audit details.

## Research leaderboard — predictive accuracy, not betting profit

MAE improvement is the preregistered home-rate-only baseline MAE minus model MAE; positive is better. The prior home-designated win-rate mapping is not a causal venue estimate (see the audit above). The confidence interval resamples ISO calendar-week blocks and applies the preregistered familywise correction. A short season window is not treated as proof of skill.

| League | Estimator | OOS games | MAE | Baseline MAE | Improvement | Familywise LCB | Week blocks | Team luck outliers | Skill gate | Bet/reward gate | Official source |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| NCAA Division I men's basketball | Opponent-adjusted margin rating | 1317 | 15.640 | 16.028 | 0.388 | 0.110 | 6 | 0 | not_evaluable | NOT EVALUABLE — no authorized timestamped DraftKings quotes | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I men's basketball | Regularized offense/prevention | 1317 | 15.640 | 16.028 | 0.388 | 0.097 | 6 | 3 | fail | NOT EVALUABLE — no authorized timestamped DraftKings quotes | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I women's basketball | Opponent-adjusted margin rating | 1373 | 16.640 | 19.291 | 2.651 | 1.464 | 6 | 6 | fail | NOT EVALUABLE — no authorized timestamped DraftKings quotes | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |
| NCAA Division I women's basketball | Regularized offense/prevention | 1373 | 16.640 | 19.291 | 2.651 | 1.581 | 6 | 4 | fail | NOT EVALUABLE — no authorized timestamped DraftKings quotes | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |

**Interpretation:** a strategy cannot win a reward or be called profitable from prediction MAE alone. Each leaderboard row is `research-only` until its pre-registered skill gates pass and a separate fee-aware, market-quoted, settlement-correct profitability test is available.

## Disagreement and estimator independence

| League | OOS error correlation (A vs B) | Mean spread disagreement | Median spread disagreement | Interpretation | Official source |
|---|---:|---:|---:|---|---|
| NCAA Division I men's basketball | 1.000 | 0.000 | 0.000 | Raw disagreement is shown; shared data means it is not a calibrated probability | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I women's basketball | 1.000 | 0.000 | 0.000 | Raw disagreement is shown; shared data means it is not a calibrated probability | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |

The table does not blend the estimators. Residual correlation is evidence about whether their errors co-move; it is not treated as proof of independence or as a parlay rho.

## Per-team luck diagnostics

Each team z-score is a model residual mean divided by its standard error, with a two-sided normal-reference p-value Bonferroni-adjusted over measurable teams in that league/model. Team rows with fewer than five OOS observations are explicitly `UNMEASURED`; any adjusted p below 0.05 blocks skill promotion. The machine-readable report contains every team row and that team's official scoreboard-date source links.

| League | Estimator | Teams assessed | Measurable teams | Out-of-noise-band teams | Gate | Official source |
|---|---|---:|---:|---:|---|---|
| NCAA Division I men's basketball | Opponent-adjusted margin rating | 376 | 358 | 0 | pass | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I men's basketball | Regularized offense/prevention | 376 | 358 | 3 | fail | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I women's basketball | Opponent-adjusted margin rating | 367 | 355 | 6 | fail | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |
| NCAA Division I women's basketball | Regularized offense/prevention | 367 | 355 | 4 | fail | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |

Full per-team rows (including z, adjusted p-value, status, and official source URLs): [`ncaab_lab/report.json`](../ncaab_lab/report.json). A team residual is a model diagnostic, not proof that an individual team's performance is luck or skill.

## Data and publication gates

| Item | Status | Evidence/needed input | Official manual-review source |
|---|---|---|---|
| Current NCAAB game projections | BLOCKED | Upcoming-row provenance audit: accepted=0, rejected=74; no prediction is emitted from rows missing row-level retrieval time and SHA-256 | [NCAA men's scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) / [NCAA women's scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |
| Game total model | BLOCKED: official possessions/pace and PPP inputs not present in the scanned committed NCAA player-game-log schemas; points-per-game fallback is prohibited | Formula: shared possessions × (home PPP + away PPP); no scoring-average substitute | [NCAA men's stats](https://www.ncaa.com/stats/basketball-men/d1/current) / [NCAA women's stats](https://www.ncaa.com/stats/basketball-women/d1/current) |
| DraftKings price comparison | BLOCKED | No authorized quote artifact was supplied to this replay; no edge, ROI, or bet is calculated | [DraftKings Sportsbook](https://sportsbook.draftkings.com/) |
| Parlays | BLOCKED | Require synchronized OOS event probabilities, measured correlation, rho-priced quote, and the naive product side-by-side | [DraftKings Sportsbook]({DRAFTKINGS_SOURCE}) |
| Live demo order | NOT RUN | This task is offline research only; no credential was loaded or used | [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |

## Risks, unresolved questions, and suggestions

1. **Authorized odds feed:** Can a licensed DraftKings quote source provide market/selection identifiers, line, price, retrieval timestamp, and settlement rules for both NCAAB leagues? Until yes, the profit leaderboard remains empty.
2. **Official possessions and PPP:** Can the NCAA official boxscore or team-stat source provide the exact possession inputs needed for a reproducible PPP total model? The currently scanned player-log schema contains no explicit possessions, pace, PPP, or offensive-rebound field; the total formula is implemented but unavailable on this dataset.
3. **Future schedule provenance:** Can the collector persist a per-fixture payload hash and retrieval time, then refresh shortly before games? Current upcoming rows lack row-level freshness markers in this input artifact.
4. **Injuries/availability:** Is there a canonical, public, official NCAA injury/availability feed for these player props? No verified injury input is included here; do not infer availability from missing rows.
5. **Robustness window:** The season-to-date archive spans only a limited set of game dates. The skill gates require at least 20 week blocks, and current results report fewer when applicable; wait for more seasons or archived history rather than relax the gate after seeing results.
6. **Rewards and risk:** What competition payout and eligibility rules apply, and are entries permitted to be paper-only? No reward or payout assumption is made.

## Sources and verification limits

- Results artifact: `data/results/ncaa_results_web.json`; SHA-256 `f85474ca01486885be17ceac6a7a67700d839cca00d383d54459ba51f93cba6e`; generated `2026-12-18T17:50:47Z`.
- Pre-registration SHA-256: `68824d75d8c858b87c0ccad37fdfc6687f2321b885150b87ced8310625535cb9`; frozen `2026-12-18T22:34:03Z` (before this replay).
- Player-log field audit: 95 files and 96857 rows scanned; explicit possession fields `[]`, PPP fields `[]`, offensive-rebound fields `[]`.
- Official links in the tables are manual-review pointers. This session had no outbound access to NCAA or DraftKings pages and did not freshly fetch them.
- The user-provided Kalshi private key is treated as compromised: it was not copied, used, or tested. Rotate/revoke it outside this repository before any future demo-account execution.
