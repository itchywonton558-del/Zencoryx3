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
| L-09 | Sandbox bash cannot reach cdn.nba.com, kalshi APIs, DraftKings, or kalshi.com. Only GitHub, PyPI, npm are allowed. | Data fetches must run on GitHub-hosted runners (`daily.yml`). | Done by workflow. Agent-side spot checks use a separate fetch tool; they are not part of the pipeline. |
| L-10 | Kalshi create-order docs page could not be fetched; the order body shape in `place_demo_order` is UNVERIFIED. | Demo order placement could be rejected or mis-specified. | Disabled unless `KALSHI_DEMO_TRADING=1`. Must be verified against official docs before enabling (F-09). |
| L-11 | GitHub integration token returns 403 on `gh secret list` (no Actions-secrets scope). | Kalshi key cannot be stored as a repo secret by this session, so authenticated demo trading cannot run. | Owner must add `KALSHI_KEY_ID` / `KALSHI_PRIVATE_KEY` as Actions secrets (F-08). |
| L-12 | NBA CDN returns HTTP 403 to the GitHub runner's default client. | No NBA results rows can be verified by the scheduled job yet. | Flagged (F-10). Not circumvented: no browser user-agent spoofing. Needs an owner-approved route. |
| L-13 | DraftKings odds: no official API; not reachable. | "Beat the DK price" test cannot run; props picks stay empty. | Flagged (F-11). |
| L-14 | Git history stores every 30-minute tick change in `data/kalshi/`. | Repo growth. | Move tick store to Supabase (connected) — suggestion, not built. |
| L-15 | Kalshi markets listing is capped at 20 pages of 1000 (20,000 raw markets). | Snapshot may be incomplete if more exist. | Flag `snapshot_truncated` in paper_summary.json. |
| L-16 | Requested scope exceeds what one session can verify (player game logs, injury PDF diffs, team stats, arena coordinates, minutes model, two-estimator model, NCAA lines). | Most items are NOT built. | Listed as BACKLOG (task 15 in COORDINATION.md) with status "unclaimed". Nothing is marked done that is not implemented. |

## Issue log
- 2026-12-17 (session arena-745a368d): Scheduled run #1 on GitHub runner: Kalshi public snapshot OK (20,000 raw markets, 2,009 quoted non-combo). NBA CDN HTTP 403. Paper trades: 0 entries (first snapshot has no prior price to compare).
- 2026-12-17: L-01 confirmed (curl to demo-api.kalshi.co fails, exit 35). L-02 confirmed (key in chat). No other issues found during build.
