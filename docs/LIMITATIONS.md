# Limitations of Connected Tools — Manual Review Log

| ID | Limitation | Impact | Status / workaround |
|----|-----------|--------|---------------------|
| L-01 | Sandbox egress allowlist (github/npm/pypi only) blocks Kalshi, DraftKings, NBA/NFL/NCAA. | No live data could be fetched during build; no picks published. | Client mock-tested. Run `python/run_daily.py` with normal network access. |
| L-02 | Kalshi private key was pasted in chat → compromised by exposure. | Key must be treated as burned. | NOT committed to repo. **Rotate in Kalshi dashboard**, use env vars / GitHub secrets only. |
| L-03 | Kalshi demo API requires Ed25519 signing; browser CORS blocks direct dashboard→API calls. | Dashboard cannot call the API from the browser in all environments. | Dashboard tries direct fetch, falls back to `data/kalshi_snapshot.json` produced by the Python client. |
| L-04 | DraftKings odds have no free official API. | Props scan needs a licensed/authorized odds feed. | Engine accepts any odds CSV/JSON input with source URL + timestamp; unverified prices are flagged, never invented. |
| L-05 | NCAA (NCAAB M/W, NCAAF) official stats require scraping official pages; no single API. | Pipeline depends on page structure stability. | Provenance gate fails loudly (no rebuild) if a source changes shape. |
| L-06 | GitHub Pages is static — no server-side secrets. | Private key must never ship to the browser. | All authenticated calls run in Python (local/CI secrets), never in JS. |
| L-07 | Kalshi demo ≠ live market: demo liquidity and fills differ from production. | Demo P&L overstates real-world fill quality. | Treat demo as strategy measurement, not profit proof. Documented in executive summary. |
| L-08 | Connected apps (Notion, Sheets, Linear, Supabase, Vercel, Google Docs) were not needed for this build and were not modified. | — | Repo is the single source of truth; sync is a future task (see SUGGESTIONS.md). |

## Implementation status / audit notes
- The repository contains a prototype and mock-tested components, not an operational data collection or trading service. `python/run_daily.py` reads local `data/inputs/*.json`; it does not fetch official schedules, stats, injury PDFs, DraftKings prices, or game logs. The scheduled workflow therefore cannot produce verified picks from an empty checkout.
- Kalshi order placement exists behind a demo-host guard, but the daily job only attempts a market snapshot. It does not place paper orders or track fills, bankroll, fees, or realized performance. Do not interpret this as automated trading.
- The props estimators are exploratory: E1 is a historical hit-frequency baseline and E2 is a logistic transform of a short-window sample mean. Neither is the requested possessions/minutes/PPP structural estimator. No trained calibration, independent estimator validation, closing-line blend, or walk-forward validation is implemented. No current pick is evidence of positive expected value.
- Pairwise correlation alone cannot determine a multi-leg joint probability. The earlier rho-based price adjustment was an arbitrary heuristic and has been removed; a rho-adjusted field remains blank unless an empirical paired joint outcome rate is supplied.
- `data_pipeline.check_gates` now parses timezone-aware timestamps in UTC and rejects missing, malformed, or future retrieval times. This is code-level validation only; it does not verify that an upstream source is official or that its data is correct.

## Issue log
- 2026-12-17: L-01 confirmed (curl to demo-api.kalshi.co fails, exit 35). L-02 confirmed (key in chat). No live data or demo orders were fetched or placed in this session.
- 2026-12-17: Audit found implementation claims in older docs exceed the code's current capabilities. Corrections and remaining work are listed above; treat all historical performance and strategy claims as hypotheses, not verified outcomes.
