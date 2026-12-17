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

## Issue log
- 2026-12-17: L-01 confirmed (curl to demo-api.kalshi.co fails, exit 35). L-02 confirmed (key in chat). No other issues found during build.
