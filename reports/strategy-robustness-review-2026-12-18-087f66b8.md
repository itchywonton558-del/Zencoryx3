# Strategy robustness review — 2026-12-18

**Scope:** evidence-based review of committed strategy definitions and evaluation design. This is not a pick sheet, proof of an edge, investment advice, or authorization to trade. No market, sportsbook, league, or Kalshi API was reachable/queried for this review; no external data is represented as verified.

## Executive finding

There is currently **no verified evidence of a profitable strategy**. The repository's preregistration snapshots label their backtests `SIMULATED`; for example, `strategies/streak_9of10.json` reports 291 simulated bets and ROI 0.1697, and `strategies/value_edge_v1.json` reports 5,312 simulated bets and ROI 0.2067. These numbers are fixture/simulation snapshots, not observed executions, not an out-of-sample result, and not grounds for a leaderboard reward or order. The separate `research_validation` evaluator explicitly returns `publishable: false` and `trading_authorized: false`; its README says source URLs, outcomes, fee inputs and claimed freezes are not independently verified.

### Hypothesis worth testing (not established)

A player-level forecast that uses only pre-decision information (official game logs, availability, expected minutes/role, opponent and rest) and is evaluated against the actual executable DraftKings price could beat the price **after vig, limits, line movement, and unavailable/void/push rules** on a future, untouched slate. For Kalshi, test its distinct binary contract and fee/settlement economics separately; do not transfer sports-book results across venues. The 9-of-10 streak is at most a candidate feature, not a selection rule with demonstrated predictive value. Recent-form rates are noisy, lines differ across games, opponent/role changes confound comparisons, and scanning many players/markets creates winner's curse.

## Test plan and promotion gates

1. **Freeze the experiment.** Before observing evaluation outcomes, hash and externally timestamp the exact signal, league/market universe, feature cutoff, quote-selection rule, thresholds, settlement/void/push rule, sizing, costs, missing-data treatment, and all attempted variants. Record a complete candidate/skip log. Existing frozen JSON hashes are useful integrity references, but the repository documentation itself notes that a claimed freeze/hash does not prove an independent timestamp or complete experiment history.
2. **Build an as-of dataset.** Preserve original timestamped quotes and official source identifiers. Features must have been available before the decision; no closing line as a feature for an earlier bet, no revised injury report backdated, no post-event game log leakage. Keep player/game/market identifiers stable and document corrections.
3. **Use chronological, grouped evaluation.** Train/tune only on earlier seasons/slates, calibrate on a later validation interval, then evaluate once on a locked future interval. Group correlated props from one game together; report per-league and per-market results. Keep a final date block untouched until all design choices stop. Record every tested variant and correct for multiple comparisons; do not promote the best of many backtests without adjustment.
4. **Benchmark appropriately.** Compare probabilistic forecasts to a timestamp-matched market probability and simple baselines using Brier score/log loss and calibration; report closing-line value only as a retrospective benchmark. For wager economics, use executable prices, actual fills or conservative quote-to-fill assumptions, full fee/vig and slippage, limits, void/push handling and rejected/unfilled picks. Report net yield, turnover, drawdown and uncertainty, not hit rate alone.
5. **Stress-test.** Recompute under worse prices/fees, delayed quotes, missing/injured players, minutes errors, correlated same-game exposure, alternate date windows, exclusion of the best team/player/month, and reasonable line/threshold perturbations. Bootstrap by event date/game clusters and show interval width. A team luck z-score, estimator agreement, or a small p-value is not a substitute for these tests.
6. **Require enough evidence.** Do not award/publish a strategy as skill-based based on simulated data or a tiny live sample. Predeclare minimum independent events and minimum time span, uncertainty/ROI criterion, calibration criterion, and operational fill completeness. Preserve negative results and retire failed variants without quietly retuning on the holdout.
7. **Separate surfaces and authority.** Projection-only output may be exploratory and clearly labeled. The gated bet surface remains empty until sourced price, provenance, frozen strategy, validated settlement, costs, calibration, robustness and operational checks pass. Paper execution and actual demo-account trading are distinct evidence classes; never label paper fills as account trades.

## Questions blocking a decision

| Question | Current answer from repository evidence | What resolves it |
|---|---|---|
| Does any strategy beat executable DK prices net of vig? | Unknown; no verified odds/settlement sample established here. | Timestamped, complete odds/fill + official outcome archive and untouched holdout. |
| Are the cited ROI values empirical? | No: both reviewed prereg records state `SIMULATED`. | Re-run with observed, provenance-checked events; keep simulation separate. |
| Can the evaluator certify source authenticity or preregistration? | No; URL syntax and claimed digest/time are not independently verified (per `research_validation/README.md`). | Independent source retrieval/signature/archive and durable timestamp proof. |
| What is the true cost of a bet? | Not established for DK or Kalshi in this review. | Venue-specific fee schedule, executable quote, fill/limit/slippage and void accounting. |
| Are player-prop lines comparable over the last ten games? | Not established; line, role, minutes, opponent and availability may change. | Store game-by-game line/role inputs and evaluate calibrated forecast vs quote, not raw streak alone. |
| Is the demo account actually being traded? | Not established by this review; no API request made. | Safe credential rotation, Actions secret availability, demo-order acknowledgements and reconciliation; never expose a private key in source/chat. |
| Can results be reproduced? | Existing evaluator is deliberately diagnostics-only; external data integrity is not proven. | Immutable input snapshots, run manifest, versions, deterministic replay and ledger reconciliation. |

## Source and verification notes

- Repository files reviewed: `strategies/streak_9of10.json`, `strategies/value_edge_v1.json`, `research_validation/README.md`, and `research_validation/evaluate.py`. These are local evidence, not independent official-source validation.
- Official primary-source starting points for manual review: [DraftKings NCAAF sportsbook](https://sportsbook.draftkings.com/leagues/football/ncaaf); [NBA official stats](https://www.nba.com/stats); [NCAA Division I women's basketball](https://www.ncaa.com/sports/basketball-women/d1); [Kalshi API documentation](https://docs.kalshi.com/). These URLs are references only; this session did not retrieve or verify their current contents.
- Key security irregularity: the user supplied a private key in chat. It was not copied into this report or repository and must be treated as compromised: rotate/revoke it in Kalshi and provide any replacement only through the repository's approved encrypted secret configuration. No authenticated API request or order was attempted.
- Tool limitation: the user requested GitHub-only use; no connected-app or external connector was accessed. Current tool network policy also restricts outbound hosts, so this report deliberately leaves external/current facts unverified.
