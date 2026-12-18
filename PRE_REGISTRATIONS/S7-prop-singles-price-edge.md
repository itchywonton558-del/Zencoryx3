# Pre-Registration S7 — prop-singles-price-edge (FROZEN 2026-12-17)

Frozen BEFORE first live evaluation on 2026-12-17 morning board. Companion to S1
(9-of-10 parlay legs). S7 covers SINGLE player-prop bets on verified market
prices (Kalshi demo when quoted, DraftKings when odds are actually captured).

- **Signal:** model prob vs executable market price, two estimators must agree.
- **Universe:** NBA player props (PTS, REB, AST, STL, BLK, STOCK, PRA, 3PM) with
  at least one verified quoted price on the morning board; official NBA.com
  game log of ≥ 20 games for the player; team injury report submitted or player
  verified active.
- **Entry rules (ALL required):**
  1. `hit_rate(line) ≥ 0.30` over last 10 games (sanity floor only — a threshold
     prop legitimately clears under half the time; the 9-of-10 rule stays a
     parlay-only rule per S1/S8);
  2. `|E1 − E2| ≤ 0.15` (estimator agreement gate; disagreement is the headline confidence signal);
  3. `edge = model_blend − best_executable_price ≥ 0.05` where model_blend = (E1+E2)/2 and best_executable_price uses the resting side of the book (yes_ask for YES, 100−no_bid implied cross side); if no resting side exists the bet is `unquoted`, never priced;
  4. `luck |z| ≤ 2` with ≥ 20-game log (per-stat z comparing recent-10 mean to earlier-window mean);
  5. rotation availability verified (official report submitted & player not Out/Doubtful, or verified active); team report `NOT YET SUBMITTED` = gate FAILS;
  6. market price fresh (≤ 60 min at run time) and from `data/site/kalshi/state.json` snapshot (recorded public Kalshi demo prices) or a captured odds value;
  7. `official_source_verified` for the game log (NBA.com), `market_source_verified` for the price.
- **Sides:** YES or NO; the executable YES price is the resting `yes_ask`; the
  executable NO price exists only when a resting `yes_bid`/`no_ask` is in the
  book. A one-sided book (yes_ask only) does NOT make the NO side executable —
  record the side as unexecutable, never invent the opposite side.
- **Stake:** flat 1 unit (paper/demonstration), never Kelly-sized in v1.
- **Settlement:** official NBA box score; DNP = void; push = void; settle only after verified final. Hash sealed into `data/ledger.jsonl` before tip.
- **Kill rule:** 20 consecutive losses or 30-bet log-loss worse than 0.693 (coin flip) → strategy disabled and reported on the falsification log.
- **NOT entry signals (guards):** team win/loss momentum, opponent record, "real matchup", venue, jersey color, or any single-game narrative stat. Opponent context enters only through the pre-specified second estimator E2 (team pace/defense context) and only via its calibrated probability.
