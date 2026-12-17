# Coordination board

This repository is a minimal scaffold. Work is coordinated on the active Arena branch `arena/a6a39ddb-zencoryx3` (session `a6a39ddb`). At initial inspection, no coordination file or other task claims existed. This session owns the initial static dashboard and GitHub Pages scaffold on the required active branch; no other branches or external-app connectors were used.

| Task | Status | Owner | File scope |
|---|---|---|---|
| Initial repository review; evidence-first dashboard, strategy research plan, source/provenance warnings, and GitHub Pages workflow | needs review | `a6a39ddb` | `COORDINATION.md`, `README.md`, `index.html`, `assets/**`, `docs/**`, `.github/**` |
| Live sports / Kalshi ingestion, secure demo execution, durable trade ledger, verified settlement and strategy backtests | unclaimed | — | Requires separate backend, secret storage, data-provider decisions, and deployment; not implemented here |

## Sources and verification log

**Primary-source references shown on the site (not fetched during this GitHub-only session):**

- Kalshi developer documentation: <https://docs.kalshi.com/>
- NBA statistics: <https://www.nba.com/stats>
- NFL statistics: <https://www.nfl.com/stats/>
- NCAA FBS football statistics: <https://www.ncaa.com/stats/football/fbs>
- NCAA Division I men's basketball statistics: <https://www.ncaa.com/stats/basketball-men/d1>
- NCAA Division I women's basketball statistics: <https://www.ncaa.com/stats/basketball-women/d1>
- Repository: <https://github.com/itchywonton558-del/Zencoryx3>

The links above are intended as official-source starting points. Per the instruction to use GitHub only, their current content, URL availability, and the API endpoints supplied in the task were **not fetched or independently verified**. The UI therefore publishes no current schedules, prices, odds, injuries, results, picks, or performance values; unverified data cells remain blank.

**Local verification performed:**

- `node --check assets/app.js` and `python3 scripts/check_site.py` passed (12 IDs, 48 references, 35 table rows).
- A Python HTML audit found no broken in-page navigation targets and no data table rows without an inline source link.
- Confirmed static assets and Pages workflow exist.
- Served with Python's static HTTP server on `0.0.0.0:8000`; root page returned successfully with the expected title.
- GitHub Actions workflow run, deployment, and external source links have not yet been verified in GitHub's deployment environment. GitHub API reports Pages currently configured as a legacy `main`-branch build at <https://itchywonton558-del.github.io/Zencoryx3/>; switching/validating Actions-based deployment remains pending.

## Irregularities / review items

- Original repository contained only an 11-byte README; there was no application, test suite, data source registry, scheduled job, backend, database, or coordination board.
- A Kalshi demo private key was disclosed in the task message. It was not copied to the repository, commands, logs, or commits. Treat it as compromised; revoke/rotate it before use. No order was submitted.
- GitHub Pages is static and cannot securely sign Kalshi API requests. The current implementation is a research UI scaffold only; no live feed, simulated trading, scheduled refresh, market graph, order book, or settlement automation is connected.
- Sportsbook player props and Kalshi event contracts are different instruments and need separate schemas, prices, execution and settlement.
- The task explicitly limited this session to GitHub, so Google Drive/Docs/Sheets/Slides, Linear, Notion, Supabase, and Vercel were not accessed or integrated. This is recorded on the site's Flagged for Review page.
- No current official values were verified or published. External primary-source link content and current API schema require manual/future verification.
- GitHub Pages is publicly configured to legacy `main` branch (`https://itchywonton558-del.github.io/Zencoryx3/`); successful site content and Actions-based deployment remain unconfirmed.

## Handoff / completion

- Static dashboard and research plan are complete as a clearly labeled, non-live scaffold; external verification and all live-system requirements remain needs-review/unclaimed work.
- Pull request, merge, and Pages deployment: pending GitHub Actions and repository Pages configuration verification.
