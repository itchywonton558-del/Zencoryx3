# Coordination

Current work remains on the fixed Arena branch `arena/fb508545-zencoryx3`; do not switch branches or create worktrees in this session. A prior Arena session's PR (#1) landed on `main` while this branch was active. Its implementation was retained and merged into this branch; conflicts were resolved by integrating, not discarding, files.

## Task board

| Task | Status | Owner | File scope |
|---|---|---|---|
| Review existing repo implementation and add integrated evidence-first dashboard, source/review pages, test and Pages workflow | done; deployment and data feeds need review | current Arena session (`arena/fb508545-zencoryx3`) | `index.html`, new category pages, `assets/app.js`, `assets/styles.css`, `data/*.json`, `docs/validation-protocol.md`, `scripts/`, `.github/workflows/pages.yml`, README, coordination |
| Kalshi API client, props engine, pipeline, strategy/ledger scaffolds from earlier merged PR #1 | inherited; code-reviewed, further validation needed | prior session `arena-84a5db28`; source branch merged to `main` | `python/`, legacy pages, `.github/workflows/daily.yml`, `assets/kalshi.js`, older docs/data |

## Log and evidence

- 2026-12-17: Initial checkout had only README at the branch base. A coordination claim was committed/pushed. While work proceeded, upstream `main` advanced with PR #1; this session fetched and merged that commit onto the fixed current branch to resolve PR conflicts. No branch switch was made.
- 2026-12-17: Integrated a multi-page dashboard, review register, suggestions, empty data contracts, validation protocol and Pages checks. Added links to the inherited dashboard, pick, injury and results pages rather than removing them.
- Local verification: `./.venv/bin/python python/tests/test_all.py` passes signing, strict demo-host allowlist/order fail-closed, ledger integrity, prop freshness gates, two-leg rho, and artifact provenance/hash/freshness tests; `node scripts/check-site.mjs` passes 18 pages/local links/data/credential scan; both JS files pass `node --check`; all JSON fixtures parse; `git diff --check` passes.
- Safety hardening in this pass: demo API client now rejects hosts outside the exact demo allowlist; all order placement is disabled pending official schema/mapping review; stale/missing sportsbook snapshots and unverified upstream inputs block props output; strategy registry hashes are recorded and hypothesis-only settlement rules keep pre-registration gate closed; daily runner now requires a complete source manifest rather than implying it fetches sports data.
- Candidate official/source URLs (not fetched/verified in this GitHub-only pass): Kalshi demo API `https://external-api.demo.kalshi.co/trade-api/v2`; Kalshi Pro Canvas `https://pro.kalshi.com/canvas`; NBA stats `https://www.nba.com/stats/teams/traditional`; NFL stats `https://www.nfl.com/stats/players/`; NCAA football `https://www.ncaa.com/stats/football/fbs/current/individual/`; NCAA men's basketball `https://www.ncaa.com/stats/basketball-men/d1/current/individual/`; NCAA women's basketball `https://www.ncaa.com/stats/basketball-women/d1/current/individual/`. Each remains labeled a candidate, not verified input.

## Irregularities and review items

- A private signing key was included in the request. It was not written to any file or used. Treat it as compromised and revoke/rotate before future integration.
- Inherited Python code provides scaffolding but is not an official-data ingestion system: `run_daily.py` reads local `data/inputs/*.json`; the data pipeline only stores artifacts/results/logs and checks manifests; no fetchers for official schedules, standings, team-stat pages, injury PDFs or DraftKings prices were present. Therefore the scheduled job cannot refresh those inputs yet.
- Kalshi API routes, signatures, response field names and browser CORS are unverified in this environment. No demo account request or order was made. Do not interpret mock tests as a live API verification.
- Inherited strategy calculations need further statistical review before use: the nominal estimators share game-log inputs; the rho adjustment is a heuristic rather than a validated joint distribution; minimum history may map to luck z=0; signal direction/market edge handling, slippage/fees and strategy gate implementation require adversarial tests. No strategy is validated and no trades are claimed.
- GitHub Pages is static. It cannot securely hold signing keys or run a durable scheduler. GitHub Actions can run scheduled workflows only after appropriate public sources and secure secret configuration are provided.
- DraftKings sportsbook player props and Kalshi event contracts are distinct products. Mapping, market depth, odds, fees and settlement equivalence are unresolved.
- Other connected apps (Vercel, Supabase, Linear, Notion, Google Docs/Sheets/Slides) were not accessed; this was a GitHub-only pass. No integrations or secrets were configured.
- All data fixtures remain empty. Source citations on the site are candidate references for manual review, not claims about current schedules, prices, results or injury status.

## PR / deployment

- PR #4: https://github.com/itchywonton558-del/Zencoryx3/pull/4 (open; integrate current branch with latest main before merge).
- GitHub Pages is configured to deploy on main after validation. Deployment success remains unconfirmed until the merged workflow runs and Pages settings permit deployment.
