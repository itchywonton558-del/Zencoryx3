# Methodology

## Daily props scan (NBA, NFL, NCAAF men's, NCAAB men's & women's)
1. Refresh official schedule, standings, team stats (traditional / opponent / advanced), injury PDFs.
2. Freshness + provenance gates: every input must have a source URL, retrieval timestamp, and be < 24h old (injuries < 12h). Fail = no rebuild, yesterday's output stays, flag raised.
3. For each player prop on the slate: compute hit rate over last 10 games. **Only players clearing in 9 of 10 advance.**
4. Two independent estimators (E1: possessions×PPP team model → player share; E2: player game-log regression) produce probabilities. Headline = **disagreement**; blend underneath.
5. Market-anchored prior: blend model line with closing line, weight by measured OOS log-loss.
6. Bet only if model probability − implied probability (DraftKings price) > margin AND estimators agree AND luck z-score in noise band.
7. Parlays: price with measured rho; print naive product beside it.
8. Hash the pick (SHA-256), publish hash before tip, settle from official finals after verification.

## Minutes redistribution
Per team: top-8 minutes shares from game logs; when a player is out, replacement shares = proportional reallocation to the next players in the rotation, validated against historical games where that player sat.

## Rest / travel
Rest days, back-to-backs, 3-in-4 computed from official schedule. Travel distance from `data/arena_coords.csv` (sourced arena coordinates; rows without a source are left blank and flagged unverified).

## Kalshi strategy testing
Strategies place demo orders via `python/kalshi_client.py` against `https://demo-api.kalshi.co/trade-api/v2`. Every fill is logged with strategy id, category, entry/exit, fees, and settlement outcome (YES/NO). Portfolio performance is tracked in the dashboard and in `data/trades.jsonl`.

## Site surfaces
- **Projection** (safe to publish now): model lines, disagreement, hit rates, rotation availability.
- **Bet** (gated): only picks that passed all gates. The two surfaces are never mixed; the picks page has a visible toggle and separate tables.
