# Edgeboard — Sports Market Research

A GitHub Pages-ready, provenance-first dashboard scaffold for evaluating sports-market hypotheses. It deliberately publishes no picks, odds, player data, injury status, market prices, game results, performance metrics, or trade outcomes unless a verified source record is actually available.

## Executive summary

- The repository started as an 11-byte README with no application, data, source records, or coordination board.
- The site now separates an informational/projection surface from a gated bet surface, lists four preregisterable strategy hypotheses, and documents validation, settlement, audit, missing-data, and improvement requirements.
- The current dashboard is **offline**: no official feeds, DraftKings quote history, Kalshi demo API credentials, or verified event data are configured. All performance and market values remain blank; no picks or trades were generated.
- The recent-form “9 of 10” idea is presented as an untested hypothesis, not as evidence of predictive skill. Backtests need time-matched prices, explicit fees/slippage, leakage controls, calibrated probabilities, and locked out-of-sample evaluation.
- The user-provided Kalshi private key must be treated as compromised. It was not copied into files or used. Revoke it through Kalshi before any future integration; never place a replacement key in the browser or Git.
- Project scope is constrained to GitHub in this session. Third-party league and Kalshi endpoints could not be fetched from the environment, so official links in the dashboard are candidate manual-review references, not claims that values were verified.

## Browse the site locally

Open `index.html` directly, or serve the repository root with any static HTTP server. The interface uses plain HTML, CSS, and JavaScript; no build or package install is required. The time-window, sport, section navigation, and refresh controls are present, but refresh will not invent data or make a network request while feeds are unconfigured.

## GitHub Pages

A Pages workflow is included at `.github/workflows/pages.yml`. In repository Settings → Pages, select **GitHub Actions** as the build/deploy source; then deploy from the default `main` branch or run the workflow after merging. Deployment has not been confirmed in this session. The current working branch is not `main`, and this workflow is intentionally triggered only for pushes to `main` or manual dispatch.

## Research plan

1. Select and document official, permitted sources and a data-use approach for each league, DraftKings prices, and Kalshi event markets.
2. Archive raw snapshots with source URL, retrieved/revision timestamps, artifact hash, parser version, and verification state.
3. Freeze a strategy registration before its first paper trade: signal, thresholds, universe, stake, market/payout mapping, and exact settlement rule.
4. Evaluate chronologically with a locked holdout. Compare against simple baselines and price-implied probabilities; include vig, fees, spread, slippage, fill availability, and rejected orders.
5. Measure calibration and uncertainty; validate two independent estimators and report their disagreement. Estimate parlay joint probability and correlation separately from the naive product.
6. Run robustness checks by season, team, market/price bands, role/injury regime, and time. Do not present leaderboard rewards or profitability as established without official rules and replicated out-of-sample evidence.
7. Only after all gates pass, connect a server-side demo-only execution process with hard endpoint allowlists, capped order sizes, audit logs, a kill switch, and verified settlement reconciliation.

## Official review references

Candidate official references, not fetched or verified in this session:

- [NBA team traditional statistics](https://www.nba.com/stats/teams/traditional), [opponent statistics](https://www.nba.com/stats/teams/opponent), and [advanced statistics](https://www.nba.com/stats/teams/advanced)
- [NFL schedules](https://www.nfl.com/schedules/) and [injuries](https://www.nfl.com/injuries/)
- [NCAA men's basketball](https://www.ncaa.com/sports/basketball-men/d1), [women's basketball](https://www.ncaa.com/sports/basketball-women/d1), and [football](https://www.ncaa.com/sports/football/fbs)
- [Kalshi API documentation](https://docs.kalshi.com/) and [Kalshi Pro Canvas](https://pro.kalshi.com/canvas)
- [DraftKings Sportsbook](https://sportsbook.draftkings.com/)

The site’s **Sources & provenance** and **Flagged for review** sections list what is needed to validate each feed and the unresolved decisions. No linked source should be interpreted as a confirmed data point.
