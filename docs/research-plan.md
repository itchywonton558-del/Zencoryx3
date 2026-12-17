# Research plan and strategy hypothesis

**Status: proposal only; not backtested and not a recommendation.** This document intentionally separates research design from the blank data surfaces in the dashboard.

## Scope separation

Maintain two logically independent systems:

- **Sportsbook research:** NBA/NFL/NCAA football and men's/women's NCAA basketball player props, if source access and the exact rules are available. DraftKings prices are sportsbook odds and must be captured with market, side, line, price, and timestamp.
- **Kalshi event markets:** contracts listed on Kalshi with their contract rules, order book, fills, fees, and official settlement. Do not treat a player prop as a Kalshi contract or imply DraftKings offers a Kalshi instrument.

Kalshi's developer documentation is the official starting point for current API contracts: <https://docs.kalshi.com/>. NCAA official statistical landing pages: <https://www.ncaa.com/stats/basketball-men/d1> and <https://www.ncaa.com/stats/basketball-women/d1>. These URLs are references, not evidence that any current feed was accessed in this repository.

## Falsifiable candidate hypothesis

For NCAA men's and women's basketball player props, a pregame model using an explicit role/minutes distribution, opponent-adjusted per-minute production, pace/possessions, availability changes and a market-anchored prior will produce better probability calibration and positive net expected value than (a) the market-only baseline, (b) season-average rates, and (c) a recent-form-only “cleared line in 9 of 10” rule, on an untouched chronological forward sample after costs.

**Null:** the candidate does not improve proper scoring rules over the market-only baseline, or any apparent return is statistically indistinguishable from zero after vig, execution friction, and selection correction. Reject the claimed edge if the null cannot be rejected under preregistered criteria or if robustness gates fail.

## Required frozen pre-registration

Before observing results for a new test period, record and hash:

- immutable strategy identifier, version/commit, and date;
- allowed leagues, markets, player and game universe, and exclusions;
- data cutoff and publication timing (avoid post-tip information);
- features and transformations, including injury revisions and minutes assumptions;
- probability/line thresholds, odds rules, sizing, exposure caps, and stop conditions;
- market baseline and no-vig probability calculation;
- exact sportsbook/contract settlement rule and official result source;
- train/validation/forward-test dates, sample-size rule, metrics, and promotion/demotion thresholds;
- all tested variants and multiple-comparison method.

Never amend an active registration; create a new version and test it prospectively.

## Candidate estimators

1. **Estimator A — possession and rotation model:** predict possessions; estimate team points as possessions × points-per-possession. Distribute player minutes with a constrained rotation model. Estimate player stat distributions from per-minute rates, usage/role, opponent and game context. For absences, explicitly reallocate top-eight rotation shares rather than applying a generic uplift. Prop probabilities integrate over uncertain minutes and player production.
2. **Estimator B — market-anchored model:** independently project the same outcome, then combine its model line with a timestamped closing line using weights selected only by historical out-of-sample log loss. Do not use a closing price unavailable at the actual decision time to simulate a bet.
3. **Headline confidence:** publish estimator disagreement (difference in lines/probabilities) with uncertainty and freshness flags. The blend, if validated, is secondary. Pin home-court advantage to a measured home-win rate and report its uncertainty; do not fit it freely to improve a backtest.

For team luck, define the statistic and null distribution in advance; report team-level z-scores and uncertainty. Do not publish a strategy whose out-of-sample result depends on teams outside a preregistered noise band. A z-score is not proof of skill.

## Evaluation and robustness gates

- Split chronologically by season/date; keep all legs from one game in the same fold. Ensure features use only information available at decision time.
- Compare closing-line probability, market line, season-rate and recent-form-only baselines. Track log loss, Brier score, calibration slope/reliability, line/price movement, net ROI, and confidence intervals.
- Include vig/fees, plausible slippage, available liquidity, rejected/partial fills, and price limits. Distinguish quoted prices from actual fills.
- Use block/cluster bootstrap at game or slate level; correct for multiple strategy/feature trials. Report sample counts and uncertainty, not only point estimates.
- Run ablations, season/league/gender/opponent/player-role slices, injury-status and minutes-error sensitivity, closing-line comparisons, and adverse execution assumptions.
- Reject strategies with material calibration failure, leakage, stale/missing provenance, fragile subgroup dependence, or returns that disappear under conservative fills.
- Forward paper-test before any demo execution. Demo performance is not evidence of real-world profitability.

## Parlays and correlated outcomes

Estimate each leg's marginal probability, then estimate joint probability on game/slate grouped data or with a validated joint model. Report the correlation definition, observation count, interval, and assumptions. Show both the independence/product quote and dependence-adjusted joint price. Reject pricing if calibration is inadequate, samples are insufficient, or the legs' joint outcome is unavailable. Player prop combos and same-game parlays are not assumed independent.

## Operational and settlement evidence

- Archive each official schedule, each of the three team-stat categories where applicable (traditional, opponent, advanced), each injury PDF, source timestamps, retrieval timestamps, and consecutive report diffs.
- Preserve per-player game logs for injury-listed players: minutes, points, rebounds, assists, opponent, game/date, and official source link.
- Keep one official result row per game: date, teams, final score, quarter/period scores, retrieval timestamp, and official source. Reconcile only after a final is verified.
- Store every order attempt, client ID, server order ID, fill, fees, position, cancellation, and eventual resolution. Hash preregistered configuration and published picks; publish digest before start and retain an immutable timestamp proof.
- A public static site must not sign API calls. A backend with least-privilege secret storage is required; rotate any disclosed credential before read-only checks or demo orders.

## Decision boundary

No strategy is presently validated. No performance has been measured. There are no live forecasts or picks in this project scaffold. Promote only after data integrity, pre-registration, independent estimator, leakage, validation, execution, and settlement gates have all passed and the evidence is publicly reviewable.
