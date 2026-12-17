# Executive Summary — Zencoryx3

**Date:** 2026-12-17 · **Status:** System built and mock-tested; no live picks published yet (see why below).

## What was built
1. **Live Kalshi dashboard** (`dashboard.html`): polls the Kalshi demo API for trending/live events, draws price charts (canvas, x=time with seconds/minutes/hours windows, y=contract price), shows order-book liquidity (contracts available per price), flags price jumps ≥ $0.10 with linked news, groups events by topic, and tracks demo portfolio (balance, positions, fills, P&L).
2. **Strategy lab** (`python/strategies.py`, `python/backtest.py`): every strategy is a frozen pre-registration (signal, thresholds, universe, settlement rule) that must pass validation gates (out-of-sample log-loss, walk-forward, multiple-testing correction, luck z-score) before it can place demo trades. Paper/simulated trades run against the Kalshi demo account and are categorized by strategy, market type, and outcome.
3. **Daily player-props engine** (`python/props_engine.py`): scans NBA, NFL, NCAAF (men's), NCAAB men's and women's slates each morning; surfaces only players who cleared the line in 9 of their last 10 games AND whose model probability beats the DraftKings price; prices parlays with measured correlation (rho) next to the naive product.
4. **Data pipeline scaffolding** (`python/data_pipeline.py`): defines artifact provenance/freshness checks, injury text diffing, and result/game-log record helpers. It does not include official source acquisition adapters; these capabilities are not operational. See L-09.
5. **Tamper-evident ledger** (`python/ledger.py`): SHA-256 hash of every published pick, published before tip, verified after settlement from official finals.
6. **Site** (GitHub Pages): landing + subpages (dashboard, picks, strategies, ledger, injuries, results, suggestions, limitations, questions, flagged-for-review).

## Why no picks are published yet
The sandbox that built this system can only reach github.com, npm, and PyPI — not Kalshi, DraftKings, NBA, NFL, or NCAA sources. Per the no-hallucination rule, the site publishes **zero picks** rather than invented ones. The runner reads only prepared `data/inputs/*.json`; verified feed adapters and end-to-end settlement are not operational. The scheduled workflow now commits generated site data and deploys Pages, but inputs remain only the pre-existing JSON files; it does not fetch/verify official sources. See the integration audit in LIMITATIONS.md and the Flagged for Review page.

## Security action required
The Kalshi private key pasted in chat is **compromised by exposure** and was deliberately not committed. **Rotate it in the Kalshi dashboard before first use**, then set `KALSHI_KEY_ID` / `KALSHI_PRIVATE_KEY` as environment variables / GitHub secrets. See docs/LIMITATIONS.md.

## How profit is pursued (honestly)
No strategy is claimed profitable. The system exists to *test* whether any strategy beats the market out-of-sample, with gates designed to kill luck-driven strategies. Demo trades are the measurement instrument, not a promise of profit.
