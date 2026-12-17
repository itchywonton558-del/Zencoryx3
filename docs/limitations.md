# Limitations, questions, and manual-review log

## Current limitations

1. **Credential exposure:** the user pasted a Kalshi private signing key into chat. It was not copied, tested, sent, or committed. Treat it as compromised and revoke/rotate it before any further use. This project has no Kalshi credential configured.
2. **Network/source verification:** this session's outbound network is restricted to GitHub-related hosts and package registries. Official NBA, NFL, NCAA, DraftKings, and Kalshi pages/endpoints were not fetched. Source links are candidate official entry points or user-provided URLs, explicitly marked unverified; no current slate, result, injury, line, or market value is presented as verified.
3. **No live account operation:** no Kalshi API request, WebSocket session, demo order, or account-balance request was made. The API host/request schema and authentication signing flow were not verified. Demo orders need a newly rotated key supplied through a private backend secret manager and a verified signing implementation; never place keys in GitHub Pages JavaScript or source control.
4. **Static GitHub Pages boundary:** Pages can serve this UI, but it cannot safely hold a signing key, run a private persistent database, or guarantee CORS access to a third-party API. The event page only attempts unauthenticated, read-only demo REST requests from the browser when a user asks it to refresh; this may fail due to CORS, schema changes, connectivity, or host policy. Market history in a browser is local to that browser and is not an authoritative shared ledger.
5. **No data adapters:** official schedule/results/stats/injury feeds and DraftKings pricing are not integrated. Accordingly there is no automated rolling-slate refresh, official-score settlement, injury-PDF archive/diff, or verified player/rotation log in this checkout.
6. **NCAA scope:** current candidate scoreboard links point to Division I basketball and FBS football. Coverage of all NCAA divisions is not established. NCAA injury reporting is not represented here as a central feed; institution-specific official sources remain to be chosen.
7. **Strategy status:** preregistered thresholds and sample minima are research design choices. The arithmetic tests use synthetic fixtures only. No model was trained, calibrated, backtested on official data, or shown profitable. Sports outcomes include irreducible randomness; no method removes luck.
8. **Correlation risk:** the parlay price helper uses a Gaussian copula over a measured correlation matrix. It is not yet compared against empirical joint bootstrap or tail-sensitive alternatives. The helper refuses invalid matrices, but no rho has been estimated from real data.
9. **Price-jump attribution:** snapshots and verified news links are not connected. The page can label a measured move, but must not claim a cause from timing alone.
10. **Other connected apps:** this session used only the GitHub repository/branch, per the user's "Use only GitHub" instruction. Google Docs/Drive/Sheets/Slides, Linear, Notion, Supabase, and Vercel were not accessed or configured. Their status, schemas, credentials, and integrations were not tested.
11. **This branch's Pages deployment:** GitHub's Pages API reports legacy `main` root publishing; it returned `built` on an earlier pre-merge check and `building` on the latest check after PR #21. Neither confirms that this branch's Signal Desk has deployed; its inclusion still requires a merged change and successful GitHub Actions/Pages run. Record the post-merge result in `COORDINATION.md`.

## Questions that must be answered before a decision is reasonable

| Question | What is known now | Missing information / resolution | Official review link |
|---|---|---|---|
| Which NCAA football divisions are in scope? | The candidate link points to FBS only. | Select FBS, FCS, or specified divisions; verify schedule/result coverage for every included division. | [NCAA FBS scoreboard](https://www.ncaa.com/scoreboard/football/fbs) |
| Does NCAA basketball mean Division I only or every division? | Pre-registrations currently pin Division I as a narrow test universe. | Confirm desired scope and source completeness for each division before adding it. | [NCAA men's basketball scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) · [women's](https://www.ncaa.com/scoreboard/basketball-women/d1) |
| Which sportsbook markets and jurisdictions are allowed? | DraftKings is named, but no quote or rule source is connected. | Define jurisdiction, eligible wager types, stat definitions, odds format, line cutoff, and permissible licensed data access. | [DraftKings Sportsbook](https://sportsbook.draftkings.com/) |
| Is the 9/10 filter a display or a hard signal? | It is pre-registered as descriptive only; it is not a sufficient edge. | Keep it descriptive unless prospective, locked evidence justifies a new registration. | [NCAA statistics portal](https://stats.ncaa.org/) |
| Which official injury source covers each team/league? | NBA/NFL candidate links exist; no NCAA central feed is verified. | Identify exact report URLs per team, revision timestamps, retrieval policy, archival rights, and how stale/unknown statuses block bets. | [NFL injury reports](https://www.nfl.com/playerhealthandsafety/health-and-wellness/injury-reports/) · [NCAA schools directory](https://www.ncaa.com/schools) |
| What is the official final-result authority and correction policy? | Empty one-row-per-game schema is present. | Verify official game IDs, final/period-score fields, overtime and correction semantics for each league. | [NBA schedule](https://www.nba.com/schedule) · [NFL schedule](https://www.nfl.com/schedules/) · [NCAA scoreboards](https://www.ncaa.com/) |
| What is the permitted DraftKings odds feed? | Only the official public website is linked. | Confirm authorized API/vendor or manual capture process, refresh frequency, geo restrictions, timestamp precision, and retention terms. | [DraftKings Sportsbook](https://sportsbook.draftkings.com/) |
| What is the Kalshi demo API contract? | Two demo REST base URLs and Canvas were provided. | Verify current official API docs, request paths, WebSocket auth, pagination/rate limits, demo account isolation, and exact market rules; rotate the exposed key first. | [Kalshi Demo REST URL A](https://external-api.demo.kalshi.co/trade-api/v2) · [URL B](https://demo-api.kalshi.co/trade-api/v2) · [Canvas](https://pro.kalshi.com/canvas) |
| What bankroll and exposure controls should paper/demo trading use? | Initial paper-only caps are frozen in the registration files. | Confirm those are suitable; compare worst-case drawdown and clustered exposure before enabling demo orders. | [Kalshi Demo REST](https://demo-api.kalshi.co/trade-api/v2) |
| Can arena travel distances be sourced? | No coordinates are populated. | Select an official venue/arena coordinate source and exact team-to-venue mapping; validate neutral-site and venue changes. | [NBA teams directory](https://www.nba.com/teams) · [NCAA schools](https://www.ncaa.com/schools) |
| Which private runtime is approved for signing, persistent storage, and scheduled refresh? | GitHub Pages is static; no backend is present. | Approve a server-side secret store, database, scheduled runner, access controls, and retention/audit policy. No non-GitHub connector was accessed in this session. | [GitHub repository](https://github.com/itchywonton558-del/Zencoryx3) |

## Suggestions for the next implementation phase

1. Rotate the exposed demo key, then provision only the replacement through a private backend secret manager. Never put it in the browser, repo, issue, log, or Pages artifact.
2. Confirm source permissions and exact APIs before adding ingestion. Create adapters that save raw response bytes, headers/ETags where permitted, retrieval time, source revision time, SHA-256, and normalized rows.
3. Host a small server-side collector and ledger writer separate from GitHub Pages; use the static site as a read-only client. Add authentication and rate limiting before portfolio/account data is exposed.
4. Implement official schedules/results first, then injury PDFs and team/player stats, then sportsbook quotes, then Kalshi market snapshots. Keep every source independently testable.
5. Add a daily freshness gate that refuses to publish if any official report/stat/price is stale or missing; surface the failed gate and source link rather than substituting a value.
6. Run paper tests through at least the preregistered seasons and sample counts; publish the complete leaderboard and failed variants, not just winners.
7. Add browser-visible timestamped order-book charts with accessible tables; persist snapshots centrally, not only in local storage. Keep jump attribution explicitly non-causal unless a verified source says otherwise.
8. Before demo orders, test authentication, cancel/replace, partial fills, fees, rejected orders, market closure, and idempotency on a non-production demo account with very small size and auditable client order IDs.

## Session audit

- Repository inspected: initial branch contained only a README; no existing ingestion, scheduled job, page, or coordination board was present.
- Coordination claim: `COORDINATION.md` created and pushed on the active branch before implementation.
- External official-source fetches and live API tests: not performed.
- Credential handling: exposed key not copied or used; rotation required.
- Data rows / picks / trades created: none.
