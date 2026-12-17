# Suggestions — For Review

## Making the site more live & interactive
1. **Server-sent events / WebSocket feed** from the Python client pushing price ticks to the dashboard (bypasses CORS, true streaming). Priority: high.
2. **Jump-alert news panel:** auto-attach the top news result (with link) to each ≥ $0.10 jump; mark jumps with no news as "unexplained" (H2 test data).
3. **Liquidity heatmap:** contracts available per price level as a 2-D heatmap next to the order book.
4. **One-click strategy compare:** overlay two strategies' equity curves on one chart.
5. **Topic filter chips** + "only live" toggle; keep events within a topic grouped (already done) and add per-topic P&L rollups.
6. **Keyboard shortcuts** (1–9 jump to topics, space pause live updates) for trader speed.
7. **Alert thresholds configurable** in the UI (jump size, window), persisted to localStorage.

## Data & strategy improvements
8. Add a licensed odds feed (e.g., Odds API) so DraftKings prices are verified, not manual.
9. Backfill 3 seasons of game logs to tighten rho estimates and luck z-scores.
10. Add calibration plots (predicted vs. observed) per strategy on the strategies page.
11. Sync results to Supabase + a Google Sheet for external review; mirror the ledger to Notion.
12. Deploy the dashboard to Vercel with a small serverless proxy for authenticated Kalshi reads (keeps key server-side).

## Process
13. Weekly robustness report: gate status per strategy, disagreement trend, luck z-scores.
14. Every suggestion implemented gets a row in COORDINATION.md with sources and verification.
