# Limitations of Connected Tools — Manual Review Log

| ID | Limitation / irregularity | Impact | Current status / next step |
|---|---|---|---|
| L-01 | Sandbox outbound access is restricted to GitHub, npm and PyPI; official league/sportsbook/Kalshi endpoints were not fetched in this pass. | No current slate or price can be independently verified here. | Candidate links are in `data/source-register.json`; manually verify source fields and coverage. |
| L-02 | A Kalshi private key was pasted in the request. | Treat it as compromised; never store or reuse. | Rotate/revoke before any future API connection. It was not copied or used. |
| L-03 | The inherited Kalshi API client/browser monitor has not been checked against live official API responses or CORS behavior. | Market list, history, order-book and portfolio features may not function; field assumptions are unverified. | Mock tests cover signing/guards only. Order placement is now disabled. |
| L-04 | There is no DraftKings odds integration or verified historical odds archive. | Cannot compare a model with the price offered at decision time or account for closing-line movement. | Require a lawful/authorized timestamped odds source and exact market rules. |
| L-05 | `python/run_daily.py` reads local `data/inputs/*.json`; no schedule, standings, team-stat, injury-PDF or player-log fetcher exists. | The scheduled Action does not perform the requested official-data refresh; freshness gates alone cannot create data. | Implement and test source-specific adapters before claiming daily slate operation. |
| L-06 | GitHub Pages is static and has no secret storage/backend. | Cannot safely sign trades or run a durable authenticated service from browser JavaScript. | Keep key server-side; use a secure backend only after review. |
| L-07 | Current estimator functions use related recent-game-log inputs; historical calibration, independent model validation and sample adequacy are missing. | No valid disagreement confidence, luck filter or skill edge is established. | Bet surface remains empty; build independent estimators and prospective validation. |
| L-08 | Current rho/trade/ledger helpers are research scaffolds; contract settlement mapping, official final verification, costs and true immutable publication are not operational. | No strategy, parlay price, demo fill or P&L can be represented as verified. | Keep trade placement disabled; require reviewed schema, aligned outcomes, exact rules and reconciliation. |
| L-09 | This session used GitHub only. Earlier integration notes record read-only inventory of some connected apps, but no app sync or data writes were implemented or verified here. | No cross-app project/task/data sync is established. | Respect GitHub-only scope; revisit integrations only in an explicitly authorized pass. |
| L-10 | Kalshi event contracts and DraftKings player props are different product types. | Market price/settlement comparison may be invalid without exact mapping. | Treat this as a blocking question, not an assumed equivalence. |
| L-11 | Sandbox bash cannot reach cdn.nba.com, kalshi APIs, DraftKings, or kalshi.com. Only GitHub, PyPI, npm are allowed. | Data fetches must run on GitHub-hosted runners (`daily.yml`). | Done by workflow. Agent-side spot checks use a separate fetch tool; they are not part of the pipeline. |
| L-12 | Kalshi create-order docs page could not be fetched; the order body shape in `place_demo_order` is UNVERIFIED. | Demo order placement could be rejected or mis-specified. | Disabled unless `KALSHI_DEMO_TRADING=1`. Must be verified against official docs before enabling (F-12). |
| L-13 | GitHub integration token returns 403 on `gh secret list` (no Actions-secrets scope). | Kalshi key cannot be stored as a repo secret by this session, so authenticated demo trading cannot run. | Owner must add `KALSHI_KEY_ID` / `KALSHI_PRIVATE_KEY` as Actions secrets (F-11). |
| L-14 | NBA CDN returns HTTP 403 to the GitHub runner's default client. | No NBA results rows can be verified by the scheduled job yet. | Flagged (F-13). Not circumvented: no browser user-agent spoofing. Needs an owner-approved route. |
| L-15 | DraftKings odds: no official API; not reachable. | "Beat the DK price" test cannot run; props picks stay empty. | Flagged (F-14). |
| L-16 | Git history stores every 30-minute tick change in `data/kalshi/`. | Repo growth. | Move tick store to Supabase (connected) — suggestion, not built. |
| L-17 | Kalshi markets listing is capped at 20 pages of 1000 (20,000 raw markets). | Snapshot may be incomplete if more exist. | Flag `snapshot_truncated` in paper_summary.json. |
| L-18 | Requested scope exceeds what one session can verify (player game logs, injury PDF diffs, team stats, arena coordinates, minutes model, two-estimator model, NCAA lines). | Most items are NOT built. | Listed as BACKLOG (task 15 in COORDINATION.md) with status "unclaimed". Nothing is marked done that is not implemented. |

## Verification log

- Local mock tests only; no Kalshi API request or live trade was performed.
- Candidate official/source URLs are published as unverified references in `data/source-register.json` and `review.html`.
- A prior main-branch Pages deployment is recorded in `COORDINATION.md`; deployment for the current branch changes remains pending merge and workflow verification.
- Official-data captures linked from `official-data.html` were produced by a parallel session; this session did not re-fetch them. The capture page and audit disclose that provenance.
- 2026-12-17 (session arena-745a368d): Scheduled run #1 on GitHub runner: Kalshi public snapshot OK (20,000 raw markets, 2,009 quoted non-combo). NBA CDN HTTP 403. Paper trades: 0 entries (first snapshot has no prior price to compare).
