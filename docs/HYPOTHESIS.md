# HYPOTHESIS — How we generate a profitable strategy

Status: **pre-registered working hypothesis** (frozen per-strategy in `strategies/`
before each strategy's first bet; see `src/strategy/pre_registration.py`).
Every claim below is a *testable statement*, not a finding. Findings live in
`reports/` and must pass the validation gates before anything is published as a pick.

## H1 — The core edge: price beats probability only at the tail

**Statement.** DraftKings and Kalshi prices embed a margin (devig) plus a
retail-flow tilt: popular OVER props are shaded 1–4 cents rich; correlated
same-game combos are priced either naively-independently or over-shaded. If an
independent model produces probability `p` and the devigged market price is `q`,
then betting only where `p − q ≥ τ` (τ = edge threshold, pre-registered per
strategy) yields positive expected value after fees — *provided* `p` is measured
out-of-sample better than `q` (lower log-loss).

**Falsification.** If walk-forward OOS log-loss(p) ≥ log-loss(q), H1 fails for
that universe and no bet may be published (gate G3).

## H2 — Streak signal (the "9 of last 10" parlays)

**Statement.** Players who cleared the posted line in ≥9 of their last 10
games have a conditional hit probability exceeding the current line's implied
probability, *after* opponent/strength adjustment. Parlays built only from legs
where BOTH the streak signal AND both estimators agree are +EV.

**Falsification.** Measure conditional hit rate vs implied rate with Wilson CIs
on OOS slates. If the CI includes the implied rate, the streak adds nothing and
the leg is dropped (gate G1/G3).

## H3 — Two independent estimators, disagreement as confidence

**Statement.** Two structurally different estimators —
(E1) **shrunk baseline**: league-average rate + exponential decay toward
season mean, opponent-adjusted;
(E2) **ridge regression** on rest/travel/opponent-DEF/minutes features —
disagree in ways that correlate with realized calibration error. We publish
`|E1 − E2|` as the headline confidence signal and bet only when
(a) E1 and E2 agree on the side of the line and (b) both differ from the
devigged market by ≥ τ. The blend (E1+E2)/2 is reported underneath, never as
the headline.

**Falsification.** Bucket OOS absolute error by disagreement decile. If error
does not monotonically increase with disagreement, disagreement is not a
confidence signal and H3 fails.

## H4 — Market-anchored prior

**Statement.** `p_final = w·p_model + (1−w)·p_market` with `w` chosen on a
rolling OOS log-loss grid beats the raw model and the raw market alone.
Weights are re-fit only at pre-registered checkpoints.

## H5 — Totals as possessions × PPP

**Statement.** `total = possessions × points-per-possession`, where
possessions are predicted from pace factors and PPP from half-court &
transition rates — not an average of the two teams' scoring averages. This
reduces OOS MAE vs the average-of-averages baseline.

## H6 — Home court pinned, luck quantified

**Statement.** Home-win probability is pinned to the **measured** home-win
rate of the league/slate window (never freely fit). Team-level residual PnL is
reported as a z-score against a binomial null; if a strategy's profit leans on
any team with |z| > 2 (outside the noise band), the strategy is **refused**
publication (gate G4) — it is luck until proven otherwise.

## H7 — Correlation (rho) in combos

**Statement.** Leg outcomes in same-game player props are positively
correlated (rho > 0 for same-stat legs, minutes-driven). Consequences we act on:

1. **Basket EV is leg-additive.** For contracts that each pay 1, expectation of
   a basket = sum of leg expectations — correlation changes *variance*, not
   *EV*. So we price each leg on its own edge and size positions with the
   measured rho (risk of ruin drops when legs are positively correlated for
   wins, but concentration risk rises).
2. **Naive vs rho-adjusted price must both be printed.** For any combo quote,
   we print `naive = ∏ p_i` and `rho_adjusted` (Gaussian copula with measured
   pairwise rho from rolling residuals) next to each other. Where a venue prices
   combos (DraftKings SGP), a naive-independent book price vs a positive-rho
   truth is the mispricing we test; where the venue prices with its own
   correlation shading (Kalshi baskets have none — legs are separate), our edge
   must come from leg-level mispricing only. We never claim otherwise.

## Data, settlement, and anti-luck discipline

- Signals use only data timestamped before the bet (gate G7).
- Settlement uses official final scores only; one row per game: date, teams,
  final score, quarter scores.
- Injury reports stored as PDFs with retrieval timestamps; diffs between
  consecutive reports drive rotation-minutes redistribution (top-8 minutes
  shares → replacement shares) which feeds E2.
- Rest / back-to-back / 3-in-4 from the official schedule; travel distance
  from a sourced arena-coordinate table.
- Every pick is hashed into an append-only ledger **before** tip; settlement
  stamps the same entry after official final. Tamper-evident: chain hash.

## What would make us quit

1. OOS log-loss worse than devigged market for two consecutive checkpoints.
2. ROI CI including −fees after ≥ 200 settled bets.
3. Any gate failure that repeats across three strategy revisions.
