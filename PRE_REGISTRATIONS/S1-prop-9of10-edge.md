# Pre-Registration S1 — prop-9of10-edge (FROZEN 2026-12-17)

- **Signal:** Player cleared prop line in ≥9 of last 10 games AND
  model_prob − DraftKings_implied_prob ≥ 0.05 AND disagreement ≤ 0.10
  AND team |luck z| ≤ 2.58.
- **Thresholds:** edge ≥ 0.05; disagreement ≤ 0.10; luck |z| ≤ 2.58; clear ≥ 9/10.
- **Universe:** NBA, NFL, NCAAF, NCAAB-M, NCAAB-W player props on upcoming slate.
- **Settlement rule:** Official league stats; DNP = void (no action); push = void.
  Settle only after verified final. Hash sealed before tip.
- **Stake:** Flat 1 unit per bet (paper). Kelly analysis reported, not used for sizing in v1.
- **First bet date:** TBD (live mode only). No bets before freeze — this file is the freeze.
- **Kill rule:** 20 consecutive losses or 30-bet log-loss worse than baseline → disable.
