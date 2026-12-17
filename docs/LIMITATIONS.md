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
| L-09 | Existing E1 fallback is a recent hit rate and E2 is a small-sample logistic transform, not two independently validated estimators. The previous scanner could consequently treat correlated calculations as independent evidence. | Any apparent edge from those fallbacks is not a valid betting signal. | Bet publication now requires explicitly supplied, independent E1/E2 probabilities. Until a provenance-tested possessions×PPP model exists, candidates remain projection-only. |
| L-10 | The earlier freshness gate accepted any non-empty URL and used host-local timestamp conversion; it did not check future timestamps. The props scanner did not enforce freshness. | Old or misrepresented inputs could have passed a gate. | UTC-aware 24-hour freshness, HTTPS URL syntax, and future-date checks added. HTTPS alone does not authenticate that a source is official; source allowlisting and content-level verification remain outstanding. |
| L-11 | Parlay rho adjustment is a simple heuristic, not a fitted joint distribution or validated copula. | Its adjusted probability is not a defensible price. | Keep it exploratory only; no parlay bet is eligible until rho is estimated on aligned historical outcomes and validated out of sample. |

## Issue log
- 2026-12-17: L-01 confirmed (curl to demo-api.kalshi.co fails, exit 35). L-02 confirmed (key in chat). No other issues found during build.
