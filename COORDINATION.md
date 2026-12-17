# Coordination board

Session identifier: `arena/f314bed7-zencoryx3` (current Arena branch; no separate session ID was provided).

| Task | Status | Owner | File scope | Notes |
|---|---|---|---|---|
| Safe static research/dashboard foundation and integration | done (scaffold; deployment verification pending) | `arena/f314bed7-zencoryx3` | `COORDINATION.md`, `README.md`, `index.html`, `styles.css`, `app.js`, `.nojekyll`, `.github/workflows/pages.yml` | Repo had only an 11-byte README and no coordination board at claim time. No other claimed tasks were present. Current active branch is fixed by Arena; no alternate worktree/branch will be created. |

## Verification and source log

- Completed static site audit: `node --check app.js`; `git diff --check`; Python `HTMLParser` check found 13 unique IDs, no duplicate IDs, no broken in-page anchors, and all 14 `tbody` rows contain an HTTPS source link. A repository scan found none of the supplied private-key marker or key ID. These are local structural checks, not official data verification.
- Added an Actions-based GitHub Pages workflow and `.nojekyll`. Deployment still requires Pages to use GitHub Actions and a successful run from `main`; it is not yet confirmed.
- Official manual-review references in the site and README: [NBA team stats](https://www.nba.com/stats/teams/traditional), [NFL schedules](https://www.nfl.com/schedules/), [NFL injuries](https://www.nfl.com/injuries/), [NCAA men's basketball](https://www.ncaa.com/sports/basketball-men/d1), [NCAA women's basketball](https://www.ncaa.com/sports/basketball-women/d1), [NCAA football](https://www.ncaa.com/sports/football/fbs), [Kalshi API docs](https://docs.kalshi.com/), [Kalshi Pro Canvas](https://pro.kalshi.com/canvas), and [DraftKings Sportsbook](https://sportsbook.draftkings.com/). Links are candidate official references only; none could be fetched or verified in this session.
- No live odds, schedules, injuries, stats, game results, market prices, or trades are available. The dashboard intentionally leaves these values blank/unavailable; no strategy has been tested or shown profitable.
- The Kalshi private key was pasted into the request. It is treated as compromised and was not copied into repository files, logs, commits, browser code, or network requests. Revoke/rotate it in Kalshi before any future use. Demo API integration and paper orders cannot be verified or performed from this restricted environment.
- No connected-app integrations were performed. User asked for GitHub-only work; no other apps were accessed.
- Scope is a static, GitHub Pages-ready research interface and transparent limitations; no real-money or demo orders are sent. Historical inputs, actual model estimators, schedulers, immutable ledger, live graph data, and automated paper trading remain future work blocked by absent data/access and source verification.
- Push claim note: initial `git pull --rebase origin arena/f314bed7-zencoryx3` could not find a remote ref because the branch did not yet exist remotely; claim commit was then pushed to the same current branch with upstream tracking. No branch switch was made.
