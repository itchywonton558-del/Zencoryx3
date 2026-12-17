# Research protocol (proposed; not validated)

## Executive summary

There is no verified price feed, official historical dataset, implemented model, backtest, live position, order, or measured profit in this repository. Do not treat the interface as investment advice. The project starts with falsifiable hypotheses and publication gates rather than an asserted edge. Profit is not guaranteed; random outcomes, model error, transaction costs and selection bias can overwhelm apparent performance.

## Hypotheses

1. Conditional on opponent, schedule, availability, and pregame market price, a player clearing a comparable line in at least nine of the last ten games might identify candidates whose estimated probability exceeds the bookmaker's break-even probability after vig. This is a selection feature, not a probability estimate. Record the exact historical lines, opponents, minutes, dates, pushes, and selection universe as of each decision; do not backfill with today's line.
2. In men's and women's NCAA basketball, two independently developed, temporally trained estimators using available pregame schedule and team data may be better calibrated than a fixed baseline. One candidate estimates possessions and points per possession; another uses independently specified team/game features. Both must be tested independently, and disagreement is displayed before a blend.
3. A demo Kalshi contract may offer positive net expected value when a calibrated probability exceeds executable contract cost plus fees and slippage. A DraftKings prop and a Kalshi contract are not interchangeable; match the exact event, rules, deadline and settlement before comparison.

## Preregister before first signal

Freeze a version-controlled file identifying strategy ID, universe, direction, signal, thresholds, training window, decision time, allowed data and availability cutoffs, market and odds source, execution assumptions, fee schedule, exposure limits, stop conditions, exact settlement/void/push rules and metrics. Publish its content hash with an independently verifiable timestamp before the first decision. No preregistration exists yet. Do not revise a strategy in place after observing outcomes; version changes and start a new evaluation.

## Validation and robustness

- Split chronologically by game date, retain an untouched final holdout, and use rolling walk-forward training and validation. Keep all same-game outcomes in the same fold. Separate men's and women's results and account for rule differences.
- Capture point-in-time inputs and quoted prices before decisions, not closing values or revised reports. Closing lines may be compared after the fact; a closing-line prior is only available to a decision made at the close. Fit its weight on prior out-of-sample predictions using log-loss, then evaluate on later unseen games.
- Pin home advantage to a measured training-period home-win rate with appropriate mapping and uncertainty; do not fit an unconstrained home parameter. Report per-team residual-based luck z-scores with sample size and uncertainty, computed only from information available at prediction time. Define the noise band and refusal rule in preregistration; do not assume extreme residuals are proof of luck.
- Measure net ROI, total return, drawdown, log-loss, Brier score and calibration, including fees, spreads, fill probability, slippage, limits, pushes and voids. Compare with market and no-bet baselines. Use game/date-clustered uncertainty estimates and account for multiple strategy searches; include all tried variants and losing results.
- Stress-test by season, competition, market type, favorite/underdog, availability and temporal regime. Avoid declaring a winner based on a handful of bets. Predefine sample-size and statistical thresholds rather than choosing them after seeing results.
- Parlays require joint outcome probabilities estimated from historical paired outcomes with uncertainty, not an assumed universal rho. Display the naive independent product next to an adjusted joint estimate only if sufficient relevant data and a validated dependency model exist. Do not convert a correlation coefficient into a joint price without a specified distribution and validation.
- Define position limits, max loss, stale-data shutdown, duplicate-order prevention, circuit breaker and daily reconciliation before any demo trading. No live-money trading is authorized or implemented here.

## Data and settlement design

Archive raw official schedule, standings, traditional/opponent/advanced team statistics, and injury documents with source URL, revision time, retrieval time and content hash. Ingest player minutes, points, rebounds, assists and opponents, especially players on injury reports; capture source and timestamp. Compute schedule rest, back-to-back, 3-in-4 and sourced arena-coordinate travel; handle neutral venues. Model top-eight rotation shares and replacements explicitly, and enforce plausible team-minute totals. Injury-report coverage and source availability must be verified separately for each league.

Freshness and provenance gates must fail closed before rebuilding or publishing. Store a result record per game with teams, game date, final score and period scores from official finals; don't manufacture quarters for competitions using halves. Settle only after final verification and preserve corrections. Seal canonical pick content with a cryptographic hash before start and publish it to a timestamped, independently observable log; retain settlement stamps and verification history. A hash by itself does not prove when it existed.

## Official references

- [Kalshi authenticated requests](https://docs.kalshi.com/getting_started/quick_start_authenticated_requests) — reviewed; documents Ed25519 and RSA signing and demo examples.
- [NCAA men's statistics](https://www.ncaa.com/stats/basketball-men/d1) — landing page reviewed; no data imported.
- [NCAA women's statistics](https://www.ncaa.com/stats/basketball-women/d1) — reference, not reviewed in this session.
- [NBA injury report](https://www.nba.com/injuryreport) — attempted retrieval failed.
- [DraftKings sportsbook](https://sportsbook.draftkings.com/) — reference, no prices retrieved.
