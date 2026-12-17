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
| L-09 | The scheduled workflow invokes `run_daily.py`, but the checked-in code does not implement any official schedule / injury / stats / results fetcher or populate `data/inputs/`. | Scheduled runs can produce empty picks and a Kalshi snapshot; they cannot refresh the official sports inputs described in the UI/docs. | Confirmed by inspecting `.github/workflows/daily.yml` and `python/run_daily.py`; source ingestion remains unimplemented. Do not describe the sports data pipeline as operational. |
| L-10 | The daily workflow now commits generated site data and deploys Pages, but the job consumes only existing `data/inputs/*.json`; it does not acquire or validate official feeds. | Publishing automation is active, but its published sports data remains empty/unverified unless valid inputs are provided. The workflow has write/deploy permissions and must be reviewed before adding any order-capable steps. | Confirmed by inspecting `.github/workflows/daily.yml`; publication mechanics exist, official source ingestion does not. |

## Issue log
- 2026-12-17: L-01 confirmed (curl to demo-api.kalshi.co fails, exit 35). L-02 confirmed (key in chat). No other issues found during build.

## Integration audit — release status

This release is a research scaffold, not an operational betting system. The scheduled workflow uploads an artifact; it does not refresh the public site. The daily runner reads prepared inputs and requests a public demo snapshot. It does not fetch and verify five leagues' inputs, settle bets, or submit orders. Network access alone does not enable those features. No verified prices, profitability results, or account fills are available. Browser polling, order-book compatibility, and resolution tracking are not verified against Kalshi. In particular, polling open markets is not a durable history of resolved events.

GitHub is the only deployment and source of truth. Supabase, Vercel, Linear, and Notion resources were inventoried read-only; no integration writes or relay reuse were performed. Google Docs, Drive, and Sheets were enabled according to session settings, but no synchronization or data access was verified. Before connecting any service, verify account scope, retention and credentials; publish only sanitized data.

Official review references: [Kalshi API](https://docs.kalshi.com/), [NBA traditional](https://www.nba.com/stats/teams/traditional), [NBA opponent](https://www.nba.com/stats/teams/opponent), [NBA advanced](https://www.nba.com/stats/teams/advanced), [NFL stats](https://www.nfl.com/stats/), [NCAA stats](https://www.ncaa.com/stats), [DraftKings Sportsbook](https://sportsbook.draftkings.com/). These links identify sources; they do not establish that a feed was ingested or validated.
