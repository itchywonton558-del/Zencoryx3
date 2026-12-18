# Pre-Registration S8 — morning-9of10-parlay (FROZEN 2026-12-17)

Frozen BEFORE first construction on 2026-12-17 morning board. Implements the
brief's daily parlay product: legs that cleared their line in 9 of their last 10
games, priced with measured rho.

- **Signal:** 2-leg (or 1-leg report-only) parlay of qualifying prop legs.
- **Leg qualification:** `cleared(line) ≥ 9 of last 10` official games (line = threshold − 0.5 on an integer stat); threshold source must be a captured market line (Kalshi quoted or DK SGP leg captured verbatim). No hand-picked thresholds.
- **Pricing:**
  - naive product of leg probs: `p1 × p2`;
  - rho-adjusted joint: `p1p2 + rho·sqrt(p1(1−p1)p2(1−p2))` clamped to Frechet bounds;
  - `rho` = Pearson correlation of the two legs' per-game binary clear/miss indicators over ≥ 10 aligned common games (same team or same game date); if < 10 aligned games, rho is `null` and the parlay is reported with naive product only, flagged `rho insufficient`.
  - For cross-team legs where game dates don't overlap, use date-aligned season games; alignment count reported.
- **Publish:** legs + their hit counts + per-leg sources + naive product + rho-adjusted product + any verified market parlay price (DK SGP parlay price = unverified unless captured). If the price is unverified the parlay is PROJECTION-ONLY (not a bet).
- **Bet gate (parity with S1):** every leg must also pass S7-style single gates vs a verified price (edge ≥ 0.05, disagreement ≤ 0.15, luck in band, rotation verified) before the parlay becomes an executable bet. Price of the parlay itself must be verified. Otherwise: candidate board only.
- **Stake:** flat 1 unit (paper/demonstration).
- **Settlement:** all legs must verify against official finals; any void leg voids the parlay. Hash sealed before tip.
- **Kill rule:** same as S7.
