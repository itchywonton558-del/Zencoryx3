# Northstar — Market & Strategy Desk

An evidence-first static dashboard scaffold for Kalshi market monitoring and sports-prop research. It is deliberately **read-only and paper-only**: the repository starts without a data pipeline, historical data, backend, or verified account connection. The interface leaves unknown values blank instead of manufacturing schedules, prices, injuries, picks, liquidity, settlements, or performance.

## Current capabilities

- Single-page dashboard with distinct sections for Kalshi markets, safe-to-publish projections, gated bet research, strategy validation, a picks/settlement ledger, provenance, review questions, and product suggestions.
- Responsive tables and a price-chart shell with seconds/minutes/hours and time-window controls. No fabricated chart points are drawn.
- Publishing gates and explicit no-data status; no client-side credentials, order placement, or external runtime dependencies.
- Candidate strategies are hypotheses only. Nothing in this app is a tested or profitable strategy.
- Official source entry points are linked in the Sources page, clearly marked as not fetched/verified in this session.

## Run locally

Open `index.html` directly, or serve the repository root with any static HTTP server. No build step or package install is required. Use the navigation to inspect each section. The refresh control refreshes only local presentation state; it does not call any APIs.

## Deploy to GitHub Pages

GitHub Pages is already enabled for this repository with the legacy **main branch / root** source (`https://itchywonton558-del.github.io/Zencoryx3/`). The static site files in the repository root are therefore the Pages artifact; publishing occurs when the PR is merged and Pages rebuilds from `main`. The current connection did not have permission to change the repository Pages build source, so no Actions deployment workflow is added. Confirm the Pages status after merge.

## Safety and current limitations

- A Kalshi private key was pasted into the request. It is not present in this repository and was not used. Treat it as compromised: revoke it and rotate credentials before any connection attempt. Never put a private key in browser JavaScript, Git, issues, or logs.
- No Kalshi REST or WebSocket requests, demo account access, order placement, DraftKings odds collection, league data collection, or trade simulation has been performed. A static GitHub Pages site cannot safely hold an Ed25519 signing key; authenticated account functions need a separate server-side service and secret store.
- The pasted host strings and endpoints have not been tested. Confirm current official API docs, demo/live host separation, account permissions, authentication signing requirements, rate limits, schemas, and settlement behavior before implementing an integration.
- Source URLs are official-looking reference entry points, not claims that every source or particular endpoint has been verified here. No source pages were retrieved in this session. Validate all league/stat, injury, schedule, result, sportsbook-price and market links, definitions, licensing, and freshness before using any data.
- DraftKings official/authorized odds access is not mapped. Without contemporaneous executable quotes, odds, lines, and limits, price edge cannot be calculated. Hit-rate signals such as 9-of-10 are not evidence of profitable edge.
- There are no game logs, odds histories, injury PDFs, team stats, schedules, market snapshots, strategy registrations, market correlation estimates, official finals, fills, or portfolio history. Accordingly all performance, confidence, liquidity, price, and result values remain blank.
- No demo credentials were used, therefore end-to-end API paper trading, reconciliation, and settlement cannot be claimed. Do not use real money or treat this scaffold as a recommendation.
- Automated schedule/stat/injury refresh, PDF archiving and diff, independent model estimators, minutes redistribution, measured home-court prior, team luck z-scores, correlation-aware parlay pricing, pre-tip hash publication, and official result settlement remain future backend/data work.
- GitHub API inspection showed Pages enabled in legacy mode from `main` / root, with `status: built`. A request to change the Pages build mode to Actions was denied (HTTP 403); the existing repository-level deployment is retained. Confirm the rebuilt status and published content after merge.

## Research/validation principles

1. Freeze a strategy registration before the evaluation window: signal, thresholds, universe, source versions, exclusions, and exact settlement rules.
2. Time-order train/tune/test periods, preserve an untouched holdout, prevent future injury/news/closing-price leakage, and evaluate every eligible selection to reduce selection bias.
3. Compare with market-implied and simple baselines. Report calibration, log loss/Brier score, sample size, net ROI with uncertainty, drawdown, turnover, limits, fees, slippage, and stability by sport/season/team/market family. Correct for repeated strategy searches.
4. Estimate parlay dependence only from historical out-of-sample joint outcomes and with sufficient effective sample size. Show the naive product and adjusted price together; withhold both if unsupported.
5. Keep projection and bet outputs separate; display estimator disagreement as the primary model-uncertainty signal. Suppress publishing when freshness, provenance, sample size, integrity, or risk gates fail.
6. Settle from authoritative official finals, retain corrections as append-only events, and make the settlement time visible.

See [COORDINATION.md](COORDINATION.md) for task ownership, verification notes, and irregularities. The site's **Flagged for review** section provides the decision questions and missing-source queue.
