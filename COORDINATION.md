# Coordination

Shared task board. Current Arena session must remain on `arena/fb508545-zencoryx3` (the session branch is fixed by the workspace; no alternate branches/worktrees are used here).

| Task | Status | Owner | File scope |
|---|---|---|---|
| Create a source-conscious static dashboard, methods, review register, and GitHub Pages workflow from the blank repository | done (scaffold; operational feeds need review) | current Arena session (branch `arena/fb508545-zencoryx3`) | `index.html`, `assets/`, `data/`, `docs/`, `.github/workflows/`, `scripts/`, page HTML, `README.md`, `COORDINATION.md` |

## Claim log

- 2026-12-17: Claimed the only existing task after confirming the repository contains only `README.md` and has no prior coordination board. The repository-level task is implemented directly on the required active session branch; the user's request for a separate integration branch is superseded by the workspace instruction to remain on the fixed current branch.

## Sources, verification, irregularities

- Site source candidates are catalogued in `data/source-register.json` and linked on the **Flagged for Review** page: Kalshi demo API (`https://external-api.demo.kalshi.co/trade-api/v2`), Kalshi Pro Canvas (`https://pro.kalshi.com/canvas`), NBA stats (`https://www.nba.com/stats/teams/traditional`), NFL stats (`https://www.nfl.com/stats/players/`), NCAA football stats (`https://www.ncaa.com/stats/football/fbs/current/individual/`), NCAA men's basketball stats (`https://www.ncaa.com/stats/basketball-men/d1/current/individual/`), NCAA women's basketball stats (`https://www.ncaa.com/stats/basketball-women/d1/current/individual/`). They are explicitly marked candidate/unverified; no external source was checked in this GitHub-only pass.
- Verification performed locally: `node scripts/check-site.mjs` (8 HTML pages, local links/assets, JSON fixtures, private-key pattern scan); `node --check assets/app.js`; parse all `data/*.json` using Python's JSON parser; `git diff --check`. No game data or market values are present to verify.
- Irregularities / review: request included a private signing key; not persisted or used and must be rotated/revoked. No existing scheduled job, official data feed, app integrations, deployment secrets, models, player props feed, Kalshi account connection, demo trade history or result archive existed in the initial checkout. GitHub Pages is static and cannot securely sign trades or host the scheduler. The candidate endpoints and source page fields are untested; no profitability or live-data claim is made. DraftKings player props vs Kalshi event contracts remain an unresolved product/settlement mismatch.
- Site is a fail-closed static dashboard only; all data fixture arrays remain empty. Strategy specification is in `docs/validation-protocol.md`. Deployment workflow validates PRs and deploys on `main`; successful deployment depends on GitHub Pages being enabled in repository settings.
