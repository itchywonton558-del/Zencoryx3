# Validation and operating protocol

Status: design specification only. No input feed, model, strategy, paper order or performance result has been verified or run in this repository.

## Hypothesis to test

A recent hit-rate filter (for example, clearing a prespecified player threshold in at least 9 of the prior 10 eligible games) may identify stable output, but does not demonstrate mispricing. Test whether an independently estimated probability beats the contemporaneous offered price, after vig/fees, realistic execution and exact settlement rules, on a frozen out-of-sample sample. The null is no positive net edge versus the market baseline.

## Freeze before first prospective pick

For every strategy version, persist and hash: strategy ID and code version; signal; thresholds; supported league/market universe; data cut and retrieval times; quote side and snapshot time; exact settlement / void / push rule; entry and exit assumptions; cost model; staking/risk limits; validation protocol; and predeclared promotion criteria. Never revise a frozen record retroactively.

## Inputs and freshness gates

A slate cannot be rebuilt for publication unless its official schedule, team-stat inputs, market snapshots, and all required injury reports are archived with source URL, retrieval time, source-revision time when available, raw artifact hash, parser version and freshness result. Failed or stale sources block publication. Keep raw reports immutable; diff each consecutive injury report and retain status transition evidence. Capture player logs for injury-report players at minimum: minutes, points, rebounds, assists and opponent. Store one official result row per game with date, teams, final score and quarter scores, plus source and finality status. Settle only after the final is confirmed; preserve corrections and a visible settlement stamp.

## Modeling controls

- Keep two independently built estimators. Show estimator disagreement as the headline and show any blend underneath only after its out-of-sample weights are measured.
- Estimate game totals as projected possessions multiplied by points per possession, not an average of team scoring averages.
- Pin home-court effect to a measured, documented home-win rate rather than fitting an unconstrained free parameter.
- Derive rest, back-to-back and 3-in-4 from the official schedule. Use travel distance only from a sourced arena-coordinate table; retain coordinate source and route/distance method.
- Model availability with minutes redistribution: top-eight rotation minute shares and replacement shares, by team, with uncertainty. Keep status/revision time and retrieval time visible.
- Anchor to market closing line only with leakage-safe out-of-sample loss-based weighting. Do not let a post-event or closing snapshot leak into an earlier prediction.
- For parlays, display naive marginal-probability product and a dependence-adjusted joint price using measured rho. If dependence estimation is unstable or out of scope, suppress the adjusted price and the parlay recommendation.
- Report per-team luck as a standardized residual/z-score against a stated model and sample. Do not publish strategies whose apparent edge depends on a team outside a preregistered noise band; do not mistake this guardrail for proof that luck is removed.

## Evaluation and robustness

Use chronological splits and a genuinely untouched prospective or season holdout. Group resampling by game/day to preserve dependence. Record sample size, net return, yield, calibration, Brier/log loss, closing-line value, maximum drawdown, turnover, worst run, confidence intervals, voids and exposure. Correct for the number of strategies/thresholds searched. Compare with market-implied, simple frequency and closing-line baselines. Require walk-forward results, season holdout, price/fee/slippage stress, subgroup stability, placebo controls and leave-best-player/team/week-out tests. Publish the entire registered strategy leaderboard, including failures; never promote on a leaderboard rank without minimum sample and uncertainty criteria.

## Trading controls

Paper only. Use a server-side integration; no browser signing. Verify demo host and official API specification, demo account identity and market scope, before enabling an adapter. Use idempotency keys, order/position limits, an explicit demo-only hostname allowlist, rate limits, retries with reconciliation, audit logs, a kill switch and a daily loss/exposure cap. A simulated order must not be represented as a fill until the API confirms it. Reconcile fills and fees against the account. Stop on auth mismatch, stale source, settlement ambiguity or any production host.

## Known boundary

Kalshi binary event contracts and DraftKings player props are separate market products. No mapping, quote equivalence, account permission or settlement equivalence is established here. The supplied endpoints are untested candidate URLs. A private key was disclosed in the request; revoke/rotate it before any account work. GitHub Pages is static and cannot safely hold signing keys or run a persistent scheduler. A separate protected server/action and secure secret configuration would be required.
