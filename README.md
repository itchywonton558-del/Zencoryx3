# Linewatch — sports research & Kalshi demo monitoring

An evidence-first, static GitHub Pages dashboard scaffold for keeping sports projections/player-prop research separate from Kalshi event-market monitoring. It is designed to surface provenance, uncertainty, validation gates, and missing information rather than invent live values.

## Current state

- The dashboard is a static front end in `index.html` and `assets/`; it has **no connected data feeds, server, database, scheduled ingestion, order execution, or trade ledger**.
- Empty rows and em dashes are intentional. There are no current picks, prices, events, injuries, official results, market positions, or claims of profitability.
- Kalshi event contracts and sportsbook player props are different products and must use separate schemas, pricing, order routing, and settlement rules.
- A demo private key was disclosed in the original task. It is intentionally not included in this repository. Treat it as compromised and revoke/rotate it before any use. Never put a signing key in GitHub Pages, source code, browser storage, or a commit.
- The dashboard's source links are primary-source starting points; no current source values were fetched or independently verified in this scaffold. See `COORDINATION.md` and the Flagged for Review section.

## Run locally

This is dependency-free static HTML/CSS/JavaScript. From the repository root:

```sh
python3 -m http.server 8000 --bind 0.0.0.0
```

Open `http://localhost:8000`. Navigation and chart-range controls work; refresh and topic selectors truthfully report that feeds are disconnected. No synthetic market data is displayed.

## Check locally

Run the dependency-free structural audit and JavaScript syntax check:

```sh
node --check assets/app.js
python3 scripts/check_site.py
```

## Publish

A GitHub Actions workflow in `.github/workflows/pages.yml` deploys the static site to GitHub Pages when changes land on `main` and when run manually. In repository settings, configure Pages to use **GitHub Actions** as its source. Deployment has not been confirmed from this branch.

## Research principles

1. Preserve source URL, source publication/revision time, retrieval time, raw response/PDF, parser version, and a content hash for every input.
2. Keep a projection-only surface distinct from gated bet recommendations and live/demo market monitoring.
3. Freeze each strategy's signal, thresholds, universe, sizing, cutoff, and exact settlement rule before its first bet.
4. Use chronological, leakage-safe evaluation and untouched forward tests; compare against a market baseline and simple baselines.
5. Evaluate calibration, log loss, net returns after price/fees/slippage, confidence intervals, drawdown, subgroup robustness, and multiple-testing risk. A 9/10 recent hit record is not itself evidence of edge.
6. Estimate and publish disagreement between independent estimators as the primary confidence signal. Show any blend secondarily and disclose its out-of-sample weights.
7. Settle only from official final results under the frozen contract rule. Keep immutable revisions and visible settlement timestamps.
8. Keep demo credentials server-side; use idempotency, risk limits, stale-price checks, reconciliation, and a kill switch before even demo execution.

See the dashboard's **Flagged for review** section for limitations and missing decisions.
