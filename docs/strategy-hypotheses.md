# Strategy hypotheses and validation plan

## Executive summary

The repository now contains three **pre-bet, paper-only hypotheses**, a fail-closed validation library, and an append-only hash-ledger format. None is a demonstrated edge. There are no verified schedules, player logs, injury reports, sportsbook quotes, Kalshi snapshots, or settlements in the repository; therefore there are **no picks and no authorized trades**.

The central test is whether an independently estimated sports outcome probability beats a timestamp-matched, no-vig market baseline after the price, fees, uncertainty, selection bias, and correlation are accounted for. A 9-of-last-10 trend is only descriptive: the window and denominator must be shown, and it cannot qualify a pick on its own. Luck cannot be removed from sports; it can only be measured, bounded, and made a reason to withhold a pick.

## Hypothesis A — NCAA Division I game markets

A possession-based game model can provide selective value on NCAA men's and women's Division I moneyline, spread, or total markets when:

1. The schedule and game ID are official and fresh.
2. Total points are derived from projected possessions × points per possession, with separate offense/defense inputs. Team stats are cut off before the prediction time.
3. Home effect is fixed to the training window's measured home-win rate, never freely tuned on the test slate.
4. Rest, back-to-back and 3-in-4 are derived only from official schedules; travel is used only after arena coordinates have an official source and hash.
5. Rotation availability and top-eight minutes/replacement shares are explicit. Missing injury/rotation information blocks any affected pick.
6. Two separately versioned estimators agree on the selected side. Their signed and absolute disagreement is the headline; a loss-weighted blend is secondary.
7. A calibrated probability edge exceeds the frozen threshold against a timestamp-matched, de-vigged DraftKings quote, and the exact market settlement rule is archived.

The current registration sets a 5 percentage-point absolute probability-edge threshold and a 1.25-point maximum line disagreement. These are **researcher-chosen starting thresholds**, not empirically validated facts. The threshold may not be tuned against the locked holdout.

## Hypothesis B — player props and rotation

An opportunity-first player distribution that explicitly models minutes/snaps and replacement shares can beat a price-only baseline out of sample. The two estimators must be independently versioned; one may use player opportunity and official game logs, while the other is market-anchored with a weight learned from earlier rolling-origin out-of-sample log loss.

Required inputs include the exact player, opponent, stat definition, line, both-side price, source timestamp, availability report revision/retrieval times, and official game log. For each basketball team, publish the top-eight minutes shares and the replacement shares when a player is absent; use an analogous snap/opportunity model for football. Unknown availability is not treated as active.

The familiar "cleared the line in 9 of the last 10" statistic is reported only as a descriptive count with the underlying sourced games and opponents. It is not an independent signal and is especially vulnerable to selection, role changes, opponent mix, and small-sample noise.

## Hypothesis C — correlated parlays

Only legs that independently pass a validated single-bet gate may enter a parlay. Estimate pairwise residual correlations from prior-only, time-ordered out-of-sample residuals; report pair sample counts and shrinkage. Require a positive-semidefinite correlation matrix. If rho is absent, too noisy, or not positive semidefinite, do not substitute independence.

The registered price uses a Gaussian-copula joint-probability simulation with calibrated marginal probabilities. Display side by side:

- the rho-adjusted joint probability and fair price;
- the naive product of marginal probabilities and its fair price;
- the actual timestamped quoted DraftKings parlay price;
- net expected value after vig/fees and simulation uncertainty.

The Gaussian-copula assumption is a model choice, not a fact. Robustness work must compare it with empirical joint bootstrap and tail-sensitive alternatives, stress rho estimates, and block the parlay if conclusions change materially.

## Frozen registrations

The JSON files under `data/site/signal-desk/strategies/preregistrations/` pin each strategy's signal, threshold, universe, risk rule, and exact **internal paper settlement** rule before any bet. `data/site/signal-desk/strategies/manifest.json` records their SHA-256 digests. A material change requires a new version, hash, and registration before its first wager. Git history supplies the public registration commit; the file's `registered_at_utc` is not proof that an external data set was available.

The internal paper rules are not DraftKings house rules. Each actual market must carry its own official sportsbook settlement source, and incompatible/unavailable rules block publication.

## Validation protocol

1. **Freeze inputs and target.** Store a point-in-time snapshot of official schedule, results, stats, injury report, market quotes, rules, and source hashes. A correction is a new revision, not a silent overwrite.
2. **Chronological folds.** Train only on past seasons/games, validate on later time blocks, and keep a final untouched holdout. Never random-shuffle games across time.
3. **Avoid leakage.** In particular, an eventual closing price cannot be used as a feature for a pick placed before that close. The estimator may use the latest quote available at the registered decision cutoff; the later close is an evaluation benchmark only unless the pick itself is placed at that close.
4. **Benchmark.** Compare both estimators with the time-matched no-vig market baseline using log loss, Brier score, calibration plots, closing-line value, net ROI, drawdown, and exposure. Publish all sample sizes and the full selection policy.
5. **Uncertainty.** Use season/game-day block bootstrap intervals rather than treating correlated games as independent. Require the registered minimum sample and multiple seasons, positive lower 95% net-ROI bound, and better out-of-sample log loss than the closing-market benchmark.
6. **Multiple testing.** Track every explored variant. Apply a preregistered family-wise/FDR correction and keep a locked holdout. A leaderboard must show sample count, risk, uncertainty, calibration, and drawdown beside ROI; it must not rank on raw ROI alone.
7. **Luck.** For each team, report schedule-adjusted residual luck z-score with its uncertainty. A team outside the pre-registered ±2 noise band blocks any strategy that relies on that team's apparent residual edge. The band is a policy choice requiring robustness sensitivity checks, not a way to "remove" randomness.
8. **Parlay correlation.** Estimate rho only from earlier out-of-sample residuals. Validate matrix PSD, report per-pair effective sample, and compare joint-price methods. No measured rho means no parlay price/pick.
9. **Paper first.** Run paper settlements from official finals, then demo-account order tracking only after credential rotation, endpoint verification, and a private backend are available. No real-money order path is included.

## Leaderboard proposal

Rank strategy versions only after the registered gates pass. Suggested leaderboard columns: strategy/version and registration hash; sport/market; settled sample and seasons; net ROI with block-bootstrap interval; log loss/Brier versus market; calibration; closing-line value; maximum drawdown; exposure/concentration; team-luck z-scores; correlation method; provenance completeness; and last official settlement timestamp. The current project has no leaderboard rows because no results exist.

## Current result

**No strategy is validated, no pick is publishable, no paper or demo trade has been placed, and no profit claim is supported.** The code tests below use synthetic fixtures only and verify arithmetic/gates, not model skill or profitability.
