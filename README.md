# Edgebook — Sports Market Research

A static, GitHub Pages research prototype for investigating sports-market signals. It is intentionally **not** a live odds dashboard, sportsbook, trading bot, or source-verified sports database. It currently displays no live prices, events, picks, injury statuses, predictions, or performance records.

## What is here

- `index.html` — research status overview, blank slate monitor, clearly empty price-history panel, and the projection/bet separation.
- `pages/strategy-method.html` — strategy hypotheses and a rigorous pre-registration, backtest, calibration, multiple-testing, and robustness protocol.
- `pages/data-provenance.html` — candidate official source register and required freshness, provenance, result, and injury archive fields. Links are starting points only; no feeds were fetched or verified in this build.
- `pages/flagged-review.html` — limitations, questions, security review, and suggested improvements.
- `COORDINATION.md` — task claim, repository review, verification record, and open irregularities.

## Run locally

Open `index.html` in a browser, or serve the repository root using any static file server. No package installation or secrets are needed.

## Deploy

The GitHub Actions workflow in `.github/workflows/pages.yml` checks internal page links. GitHub Pages is already configured to publish from the `main` branch root (legacy publishing), so changes publish after they land on `main`. Confirm the Pages build/deployment status and public URL in repository Actions and Pages settings; a committed change is not proof of a successful deployment.

## Safety and current limitations

- No API credentials are stored, and no Kalshi API request or order was made.
- A private signing key was pasted into the user's request. Treat it as compromised and rotate/revoke it before any future API integration. Never commit a private key; use a secret manager.
- Kalshi demo trading and DraftKings player-prop wagering are separate products. A demo prediction-market order does not execute a DraftKings bet.
- A static Pages site cannot safely host secrets, perform scheduled authenticated ingestion by itself, persist a portfolio ledger, or reliably stream live prices. Those require a backend, data store, scheduled worker, auth controls, monitoring, and a verified API/data-access plan.
- Every source URL is an official-domain candidate for manual review, not a claim that a feed was accessed, is current, covers all requested leagues, permits use, or is suitable for settlement.
- No picks, profitable strategy, ROI, historical result, price, liquidity, player statistic, injury status, schedule item, or trade is asserted by this prototype.

## Proposed development order

1. Rotate the disclosed credential and determine whether it was exposed to any additional parties.
2. Resolve venue and market scope, official settlement rules, data rights, and legal/access constraints.
3. Obtain timestamped authorized data and create immutable raw-source archives.
4. Pre-register one narrow strategy before testing; build an auditable, chronological, no-order backtest with a final untouched holdout.
5. Independently critique calibration, selection bias, correlation, fees, liquidity, robustness, and risk controls.
6. Only after passing gates, implement demo-only execution with least-privilege secrets, order caps, reconciliation, and a kill switch.
