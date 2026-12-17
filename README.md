# Zencoryx Sports Markets Lab

An evidence-first static dashboard scaffold for NCAA basketball projections and sports-market research. The site deliberately publishes no picks, lines, odds, results, balances, market depth, injury status, or performance claims until a trusted source feed is connected and its data passes validation.

## Run locally

This is a zero-dependency static site. Serve the repository root over HTTP (for example, `python3 -m http.server 8000 --bind 0.0.0.0`) and open `/`. GitHub Pages deployment is configured in `.github/workflows/pages.yml`.

## Current operational status

- **Projection surface:** methodology and required-data gates only; no official schedule/stat/injury feeds have been ingested.
- **Bet surface:** disabled. No picks or orders are published or sent.
- **Event monitor:** awaits a public market snapshot/time-series adapter. The supplied Kalshi demo credentials are not stored or used; a private key was included in the request and should be rotated/revoked.
- **Portfolio / ledger:** no account connection, trades, settlements, or balances are asserted.
- **Sources:** candidate official links and unverified gaps are listed at `review.html`.

Kalshi event contracts and sportsbook player-prop markets are distinct products. A Kalshi demo account cannot be presumed to offer DraftKings player props or equivalent execution. Any future adapter must prove exact market mapping and settlement semantics before paper execution.

## Pages

- `index.html` — executive dashboard
- `projection.html` — safe-to-publish projections surface
- `bet.html` — gated pick surface
- `events.html` — live-event and price-history monitor
- `strategies.html` — hypotheses, validation and robustness protocol
- `portfolio.html` — paper portfolio / sealed ledger status
- `review.html` — source register and flagged items
- `suggestions.html` — decision-support improvements

## Safety and evidence policy

Never put API private keys in source, browser code, commits, issues, or logs. A future server-side integration must use deployment secrets, least privilege, an explicit demo-only environment, idempotent order intents, strict position limits, audit logs, and a kill switch. This static site does not execute trades. No real-money execution is implemented or enabled.

Empty or missing fields are intentional: do not infer them. Each record intended for publication must carry a source URL, retrieval timestamp, source timestamp, provenance, and validation status. Do not treat the sample schema in `data/` as evidence of a live feed.
