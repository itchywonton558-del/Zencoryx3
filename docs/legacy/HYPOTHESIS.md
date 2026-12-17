# Hypothesis & Strategy Framework

## Primary hypothesis (H1)
> Player-prop lines set by sportsbooks are systematically slower than reality to incorporate **rotation/minutes redistribution** after injuries and **rest/travel** effects. A model that (a) recomputes expected minutes when a player is out, (b) models totals as possessions × points-per-possession, and (c) only bets when its probability beats the offered price by a margin exceeding estimation noise, will beat the closing line out-of-sample on a selective subset of props.

## Secondary hypotheses
- **H2 (Kalshi mispricing):** On Kalshi event contracts, price jumps ≥ $0.10 within 5 minutes that are *not* accompanied by a verifiable news event revert toward the pre-jump price within 24h (liquidity/overreaction effect). Testable via demo trades + jump log.
- **H3 (correlation edge):** Same-game parlays priced by the naive product (independent legs) are systematically mispriced vs. the measured-rho price; legs with high positive rho are overpriced by the naive product, legs with negative rho underpriced.

## Null hypothesis (H0)
All apparent edges are luck + multiple-testing artifacts. The validation gates are designed so H0 wins unless evidence is strong.

## Validation gates (ALL must pass before a strategy may trade)
1. **Pre-registration frozen** before first bet (signal, thresholds, universe, settlement rule) — `data/strategies/<id>.json`.
2. **Out-of-sample log-loss** better than the market-anchored prior (blend weight set by measured OOS log-loss) on ≥ 200 settled bets.
3. **Walk-forward stability:** edge present in ≥ 70% of folds, no single fold contributing > 40% of profit.
4. **Multiple-testing correction:** Bonferroni/Holm across all strategies tested; report raw and corrected p-values.
5. **Luck z-score:** per-team/per-player performance z-score must be within the noise band (|z| < 2) — strategies leaning on outlier luck are refused.
6. **Two-estimator disagreement:** the two independent estimators must agree within tolerance; disagreement is the headline confidence signal. High disagreement = no bet.
7. **Paper-trade probation:** ≥ 30 demo trades with positive net P&L after fees before any gate is considered passed.

## Correlation & luck removal
- Leg correlation (rho) is **measured** from historical game logs (joint clear rates), never assumed 0.
- Luck is quantified as a z-score per team/player vs. expectation; strategies are selectively skill-based only if the edge survives removing the luck component.
- NCAAB (men's & women's) lines are originated in-house: model line = possessions × PPP blend with closing line, weight by OOS log-loss.

## Settlement
Sealed ledger settled from official finals only, after final scores verified. One row per game: date, teams, final score, quarter scores.
