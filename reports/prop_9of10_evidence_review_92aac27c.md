# 9-of-10 player-prop strategy: evidence and robustness review

**Session:** `arena-92aac27c` · **Date:** 2026-12-17 UTC  
**Scope:** repository-only audit and hypothetical statistical calculations. This review did not fetch sports, DraftKings, or Kalshi hosts; it did not access credentials, submit orders, or make any performance claim. It is not a pick sheet or an authorization to trade.

## Executive finding

**The 9-of-10 player-prop idea is still a hypothesis, not a tested or deployable edge. The correct current output is no picks.** In the checked-in snapshot:

- [`data/picks.json`](../data/picks.json) says the feed is `not_connected`, has no generation time, and contains zero picks.
- [`data/player-logs.json`](../data/player-logs.json) says `not_connected` and contains zero games.
- [`data/strategies/props_9of10.json`](../data/strategies/props_9of10.json) labels the strategy `hypothesis_only`; its exact sportsbook settlement rule is explicitly blocked and `settlement_rule_verified` is `false`.
- [`data/sources.json`](../data/sources.json) lists DraftKings as a price-comparison target but has no API configured. The published source registry [`docs/data/sources.json`](../docs/data/sources.json) says **0 validated** sources.
- There is no prospective 9-of-10 validation report at `data/props/9of10_validation.json` and no DraftKings price snapshot under `data/dk_snapshots/`.

The repository's [`data/marketlab/report.json`](../data/marketlab/report.json) is a **Kalshi recorded-market replay with simulated fills**, not a DraftKings player-prop backtest. Its checked-in snapshot (generated `2026-12-17T15:40:27Z`) reports 836 replay trades, 218 graded, 618 open, net −1,422.92¢, ROI −10.0632%, and zero robust strategies. Its four strategy IDs are `jump_fade_v1`, `longshot_fade_v1`, `mean_reversion_v1`, and `momentum_v1`; none is `props_9of10`. Those losses are useful negative evidence about those Kalshi replay rules, **not** a result for the requested player-prop hypothesis and not account P&L.

The latest checked-in DraftKings candidate probe at [`data/strategy_lab/dk_probe.json`](../data/strategy_lab/dk_probe.json) records five HTTP 403 errors at `2026-12-17T15:46:49Z` ([commit `e55f045`](https://github.com/itchywonton558-del/Zencoryx3/commit/e55f0450fc8ecbfcb9a0b0d67d81f235a71608b7), labeled as a runner-egress probe). Treat this as a timestamped record of those five attempted URLs, not proof that every DraftKings access path is unavailable. It also merits a manual reconciliation: `data/sources.json` says “CI fetches,” while this latest probe records 403 errors; that note is not evidence of a working odds feed. No price snapshot or connected player-prop feed appears in the audited files.

The repository's [`docs/data/falsification.json`](../docs/data/falsification.json) is explicitly **SIMULATED**, not sports data. Its eight-seed harness reports zero strategy acceptances under a calibrated null, but the `streak_9of10` rule passes only 3/8 seeds in the planted-model control (and 8/8 in the generator-edge control, where the fixture plants the signal by construction). This is a useful warning in both directions: the gates did not false-positive in that null, but the simulation's gate stack has limited sensitivity to its planted signal. Neither outcome proves or disproves real-world player-prop skill; the synthetic generator assumptions and small seed count must be reviewed before using the harness to calibrate promotion policy.

## Why “9 of 10” is not an edge by itself

A recent hit count does not price a bet. It does not account for the line or offered odds, whether the line changed from game to game, pushes/voids, changes in minutes or role, injury status, opponent, market vig, or the fact that many player/stat/line candidates are screened each slate. The 9-of-10 condition should be a **candidate filter only**. A bet still needs a timestamped, source-backed price and a calibrated probability that clears the actual break-even threshold after settlement rules and costs.

The registered rule currently says “cleared the predeclared line in at least 9 of the prior 10 eligible games,” but the implementation must freeze whether each historical game is evaluated against the **current pre-game line** or that game's historical line. Those are different signals. The exact DraftKings push, DNP, postponement, and stat-correction rules also need to be archived and frozen before the first prospective pick.

## Reproducible, hypothetical selection-bias calculations

The script [`tools/prop_9of10_audit_92aac27c.py`](../tools/prop_9of10_audit_92aac27c.py) computes the following with standard-library math. The tests are in [`tests/test_prop_9of10_audit_92aac27c.py`](../tests/test_prop_9of10_audit_92aac27c.py). These are **illustrations under explicitly stated assumptions**, not estimates from sports outcomes.

1. Under a null where each of 10 independent trials has a 50% clear probability, the chance of at least 9 clears is `11/1024 = 1.0742%` for one pre-specified candidate.
2. If `N` independent candidates were screened under that same null, the illustrative chance of at least one 9/10 result is `1 − (1 − 11/1024)^N`: 10 candidates → 10.24%; 50 → 41.73%; 100 → 66.04%; 250 → 93.28%; 500 → 99.55%; 1,000 → 99.998%. Actual player props are dependent and not identically distributed; these numbers show why the screen's universe and multiple-testing correction must be recorded, not what today's slate will do.
3. With a uniform `Beta(1,1)` prior and **one pre-specified, stationary Bernoulli process**, observing 9 successes and 1 miss gives a `Beta(10,2)` posterior mean of 83.33% and an equal-tail 95% interval of 58.72%–97.72%. The interval is wide, and it is not a probability forecast for a current line. Choosing the 9/10 row from a large candidate pool adds selection bias that this simple interval does not model.
4. At a hypothetical American price of −110, the no-push break-even probability is 52.38%. A hypothetical true probability of 55% produces 5% expected return per unit risk before pushes/other costs. A simple one-sided normal-approximation power calculation at 5% significance and 80% power requires about **2,243 independent settled decisions** to distinguish 55% from 52.38%. This calculation assumes one fixed test and independent trials; slate/game clustering and multiple strategy tests would increase the evidence burden. The current preregistered 200-bet minimum is a floor, not proof of a modest edge.

The statistical illustration is deliberately separate from the Kalshi replay results and the empty player-prop feed. The audit never writes these calculations into the picks surface.

## Falsifiable strategy hypothesis

**Hypothesis:** after controlling for the exact pre-game line, price, player availability, minutes/role, opponent, league, and game context, a pre-registered 9-of-10 recent-clear indicator can help rank candidates whose independently estimated probability beats the offered price after costs. The indicator itself is not assumed to be profitable.

The hypothesis is falsified or the strategy remains unpromoted if any of these occur:

- prospective, chronological out-of-sample net return after the actual quoted price/settlement rules is non-positive;
- a cluster-bootstrap confidence interval for net return includes zero, or the edge vanishes under reasonable threshold perturbations;
- the result fails to beat a market-implied baseline on proper probability scores (log loss/Brier) or is materially miscalibrated;
- the advantage disappears on later folds, a league/prop subgroup, or a held-out period;
- promotion depends on selecting players/markets after seeing outcomes, one team, one slate, or a favorable odds source;
- no independently timestamped price/settlement record can reproduce a supposed win or loss.

## Proposed prospective test protocol

1. **Freeze before the first pick.** Extend the preregistration only before future observations: league, stat, market ID, candidate universe, definition of “cleared,” line timing, eligible-game rule, availability/minutes inputs, odds source, time cutoff, thresholds, bankroll/stake, void/push/DNP/postponement/stat-correction settlement rules, and the exact official grading source. Hash the spec and publish it before the first eligible tip.
2. **Require provenance, not inferred rows.** Store each price/line with source URL, raw-payload hash, retrieval timestamp, event start, market identity, both sides where available, and line/price changes. Store player game logs from official league sources with the same provenance. Missing, stale, mismatched, or unverified fields block a candidate.
3. **Separate discovery from confirmation.** Generate every eligible candidate using only information available at the signal timestamp. Evaluate in chronological walk-forward folds, with a time/game-level purge so a game or slate cannot leak across train and test. Keep a final untouched holdout. Record every screened candidate, not just winners.
4. **Price the actual offer.** Convert the timestamped offered odds to a break-even probability and compute expected value using the exact payout and settlement rule. If both Over and Under prices are present, report a no-vig market probability separately; do not confuse it with the offered-price break-even. No current DraftKings price means no bet row.
5. **Use independent, calibrated estimates.** Keep at least two independently constructed estimators; report disagreement as the primary uncertainty signal and any blend underneath. Use the 9/10 rate as one feature, with shrinkage and line/role/minutes context, not as the headline probability. Compare against a market-anchored baseline using out-of-sample log loss/Brier and calibration plots.
6. **Preserve dependence.** Bootstrap by game/slate (not by individual leg) and correct for all strategies, leagues, props, and threshold variants examined. Parlays require observed joint outcomes and a pre-specified dependence estimator; show the naive product beside the dependence-adjusted probability and the actual parlay price. Unknown or weakly estimated correlation blocks publication.
7. **Promote only on prospective evidence.** Retain the existing 200 settled-bet minimum as a minimum gate, not a guarantee. Set the final sample target by an a-priori power calculation for the smallest economically meaningful net edge, then require positive net return, a positive robustness interval, calibration improvement, positive later-fold results, and sensitivity/regime checks. Do not tune on the holdout. Keep paper/demo execution distinct from real-money readiness.
8. **Settle and audit.** Reconcile every result to an official source and the frozen sportsbook settlement rule. Hash-seal each published candidate before tip; keep the original odds and settlement evidence; audit ledger continuity after settlement.

## Missing information and next discovery steps

These links are listed in the repository as source candidates for manual review. **They were not fetched or validated in this session**, so they do not verify any statistic, price, rule, or coverage field:

- [DraftKings Sportsbook](https://sportsbook.draftkings.com/) — public price-comparison target; the repository has no configured API and no archived player-prop price snapshot.
- [NBA official player box scores](https://www.nba.com/stats/players/boxscores) — confirm player-game-log fields and historical coverage.
- [NFL official player stats](https://www.nfl.com/stats/player-stats/) — confirm game-level player fields and season scoping.
- [NCAA official FBS football stats](https://www.ncaa.com/stats/football/fbs/current/individual/) — confirm player-level fields/season coverage.
- [NCAA official men's basketball stats](https://www.ncaa.com/stats/basketball-men/d1/current/individual/) — confirm player-level fields/season coverage.
- [NCAA official women's basketball stats](https://www.ncaa.com/stats/basketball-women/d1/current/individual/) — confirm player-level fields/season coverage.

The URLs above come from [`data/source-register.json`](../data/source-register.json), which itself labels them candidates and says coverage was not independently checked. DraftKings' exact prop settlement rules and a licensed, timestamped odds feed remain unresolved. The separate [Kalshi Pro Canvas](https://pro.kalshi.com/canvas) and [Kalshi demo Trade API](https://external-api.demo.kalshi.co/trade-api/v2) are relevant to Kalshi markets only; Kalshi demo prices are not DraftKings prop prices.

## Verification performed in this session

- Read the current coordination board and claimed only this report/tool/test scope.
- Ran the audit tool against the checked-in JSON files; it reports no connected player-log feed, no DraftKings snapshot, no verified settlement rule, no prospective 9-of-10 report, and keeps publication authorization false.
- Added 10 offline tests for the exact binomial tail, multiple-screen calculation, Beta posterior interval, odds break-even, approximate power example, fail-closed repository status, missing inputs, replay-vs-prop separation, and invalid arguments.
- No official external source was fetched, no player-prop numbers were confirmed, no key was used, and no demo order was submitted. The source URLs above are review leads only.
