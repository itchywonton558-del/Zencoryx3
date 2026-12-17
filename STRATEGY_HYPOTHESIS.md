# Strategy Hypothesis, Test Plan & Robustness Critique

## 1. Hypothesis

> Players who cleared their prop line in **9 of their last 10** games, where
> the **two-estimator disagreement is small** (< threshold) and the team is
> **inside the luck noise band** (|z| ≤ 2.58), will clear again at a rate
> **≥ 5 percentage points above the DraftKings implied probability**,
> out-of-sample, across NBA / NFL / NCAAF / NCAAB-M / NCAAB-W.

Null: clear rate = implied probability (no edge). The system publishes only
when the null is rejected at the pre-registered gate (see §5).

## 2. Why it might work (mechanism)

- **Role stability:** 9/10 clear-rate selects players with stable minutes and
  usage — the largest source of prop variance (DNP / blowout / foul trouble)
  is already filtered out.
- **Disagreement as confidence:** two estimators built from different inputs
  (pace×PPP vs efficiency margin) agreeing means the projection is not an
  artifact of one model's quirks.
- **Luck removal:** teams outside the noise band are winning/losing on luck;
  their players' props regress. Refusing those teams removes the biggest
  false-edge source.
- **Correlation pricing:** parlays fail when legs are priced as independent.
  ρ-adjusted pricing prevents systematically overpriced parlays.

## 3. Test plan (end-to-end, automated)

1. **Freeze** pre-registration per strategy (signal, thresholds, universe,
   settlement rule) in `PRE_REGISTRATIONS/` **before** first bet.
2. **Daily pipeline** (`scripts/run_pipeline.py`):
   refresh → freshness/provenance gates → model → 9/10 filter → edge gate →
   hash-seal picks in ledger → paper-trade on Kalshi demo → track to resolution.
3. **Settle** from official finals only after verified final scores; verify
   ledger hashes; stamp settlement time.
4. **Score** leaderboard: ROI, log-loss, Brier, hit rate, luck-adjusted ROI
   (shrinkage toward 0 by sample size).
5. **Critique** (§6) before any strategy is promoted.

## 4. Estimators (two, independent)

- **Estimator A — Possessions × PPP:** `Total = Pace × PPP_home + Pace × PPP_away`
  (possessions per game × points per possession). Team score = pace × PPP.
- **Estimator B — Efficiency margin:** `(ORtg − DRtg)` per 100 poss, pace-adjusted.
- **Disagreement** `|A − B|` is the headline confidence signal.
- **Blend** underneath: weight by measured out-of-sample log-loss
  (`w_A = L_B / (L_A + L_B)`).
- **Market prior:** blend model line with closing line, same log-loss weights.
- **HCA pinned:** `HCA_pts = logit(measured_home_win_rate) × 2.5` (scale fixed,
  not fitted). Recomputed each refresh from official results.
- **Luck z:** `(W − E[W]) / sqrt(n·p·(1−p))` where `E[W]` from point
  differential via Pythagorean expectation. |z| > 2.58 → refuse.
- **Rest/B2B/3-in-4** from official schedule; **travel** = haversine from
  `data/arena_coords.json`.
- **Minutes redistribution:** top-8 shares; when player out, redistribute
  proportionally; replacement shares printed per team.
- **Parlay ρ pricing:** Gaussian-copula approximation
  `P(all) ≈ Φ( (Σ Φ⁻¹(pᵢ)) / sqrt(n + n(n−1)ρ) )^n`-style adjustment;
  naive product printed alongside.

## 5. Validation gates (all must pass to publish)

| Gate | Rule |
|------|------|
| G1 Freshness | All inputs < 24 h old, provenance allowlist pass |
| G2 Sample | ≥ 30 OOS bets for strategy before promotion |
| G3 Edge | Model prob − implied prob ≥ 0.05 (pre-registered) |
| G4 Disagreement | \|A − B\| ≤ 0.10 (prob points) |
| G5 Luck | Team \|z\| ≤ 2.58 for every leg's team |
| G6 Clear-rate | Player cleared line in ≥ 9 of last 10 (parlay legs) |
| G7 Log-loss | Strategy OOS log-loss < baseline (implied-prob) log-loss |
| G8 Ledger | Hash sealed before tip; verified after settle |

## 6. Robustness critique (vigorous, pre-committed)

- **Walk-forward OOS** with 7-day embargo — no in-sample tuning.
- **Bootstrap** (10k resamples) on ROI; report 95% CI. Promote only if CI
  lower bound > 0.
- **Sensitivity:** edge threshold ±0.02, disagreement threshold ±0.05,
  HCA scale ±20% — strategy must stay profitable in ≥ 80% of perturbations.
- **Multiple-testing:** Bonferroni across strategies/leagues; leaderboard
  shows adjusted p-values.
- **Regime split:** report by league, by home/away, by rest bucket. A
  strategy profitable only in one regime is demoted to that regime.
- **Kill rule:** 20 consecutive losses or log-loss worse than baseline for
  30 bets → strategy auto-disabled, logged in COORDINATION.md.
- **Known weaknesses:** ρ is single-parameter (v1); NCAA lines are in-house
  (no market to beat — leaderboard only); DraftKings prices unverified until
  sourced snapshot exists; Kalshi demo fills may be optimistic.

## 7. What would falsify the hypothesis

- OOS clear rate within ±2 pp of implied probability over ≥ 200 bets, OR
- Bootstrap CI includes 0, OR
- Edge disappears when disagreement gate is removed (meaning disagreement
  was not the mechanism).

Any of these → hypothesis rejected, strategy retired, ledger kept as record.
