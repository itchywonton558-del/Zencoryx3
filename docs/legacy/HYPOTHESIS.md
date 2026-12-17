# Hypothesis & Strategy Framework

**Status: hypotheses only. No live data, out-of-sample result or profitable strategy is established.**

## Primary hypothesis (H1)

A predeclared player-prop signal based on injury-related rotation redistribution, rest/travel, and a calibrated projection may identify some mispriced outcomes. The test is whether the estimated probability beats the exact offered price after vig, fees, realistic execution and settlement rules on a frozen out-of-sample sample. The recent 9-of-10 hit-rate filter is only descriptive selection; it does not establish value. Null: no net edge beyond market baseline and noise.

## Secondary hypotheses

- **H2 (Kalshi jump response):** for a prespecified event universe, 10-cent price moves without a timestamp-aligned, verifiable source may mean-revert within a frozen horizon. Test with archived bid/ask, depth, timestamps, news/source links, fees and a prospective holdout. The current dashboard has no validated attribution feed.
- **H3 (parlay dependence):** a two-leg combination may differ from the naive marginal-probability product when leg outcomes are correlated. Estimate dependence on aligned historical outcomes. A single rho does not specify a valid joint distribution for 3+ legs; suppress such adjusted prices absent a validated joint model.

## Validation gates to implement and verify

1. Freeze strategy ID/version, signal, thresholds, universe, data cut, quote time, exact settlement/void rule, costs, sizing and promotion criteria before first prospective pick.
2. Compare out-of-sample calibration/log loss and net results against market-implied and simple baselines on a genuinely untouched sample.
3. Use chronological walk-forward and season holdouts; bootstrap at game/day level; report uncertainty, drawdown, sample count, turnover and fees.
4. Correct for all tested variants using a predeclared multiple-testing procedure; retain failed trials.
5. Estimate per-team/player standardized residuals only with a declared model and enough history; missing history is unavailable, never z=0.
6. Keep two genuinely independent estimators. Publish disagreement as headline; only publish a blend when its weights are measured out of sample.
7. Require prospective paper-trade probation and account reconciliation before any strategy promotion. The current client order method is disabled.

## Model controls

- Project total as possessions × points per possession.
- Pin home effect to a measured home-win rate with documented sample; do not fit it freely.
- Derive rest, back-to-back and 3-in-4 from official schedules and travel only from a sourced arena-coordinate table.
- Model top-eight minutes shares and replacement shares when players are unavailable, with uncertainty.
- Use closing-line anchoring only with leakage-safe out-of-sample log-loss weights.
- For a two-leg parlay, show naive product and a dependence-adjusted probability only when rho is measured on aligned data; for 3+ legs withhold adjustment unless a validated joint model exists.

## Exact settlement matters

Prespecify the official result source, market contract text, finality/correction handling, player-prop void/push rules and event settlement rule. The current ledger helper hashes pick content, but official source verification and immutable publication timestamps are not yet operational.
