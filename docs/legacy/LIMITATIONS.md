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

## Verification log

- Local mock tests only; no Kalshi API request or live trade was performed.
- Candidate official/source URLs are published as unverified references in `data/source-register.json` and `review.html`.
- A prior main-branch Pages deployment is recorded in `COORDINATION.md`; deployment for the current branch changes remains pending merge and workflow verification.
- Official-data captures linked from `official-data.html` were produced by a parallel session; this session did not re-fetch them. The capture page and audit disclose that provenance.
