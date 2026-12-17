# Questions, Information Gaps & Answers

No numeric values below have been inferred. A blank/unknown field is not consent to a default.

| # | Decision-critical question | Information available now | Missing evidence / how to discover | Status |
|---|---|---|---|---|
| Q1 | Which precise markets are in scope: DraftKings player props, Kalshi event contracts, or both? | User requested both types. | Exact one-to-one market mapping, offer side, price meaning, availability and settlement text. | OPEN · blocks comparison |
| Q2 | Which authorized timestamped DraftKings odds source is allowed? | No odds feed or price archive in repo. | Identify a licensed/authorized source and obtain line/price snapshots with event/player IDs and timestamps. | OPEN · blocks bets |
| Q3 | Which official schedules, team stats, injury reports, logs and finals feeds provide stable data? | Candidate pages only; no source has been inspected. | Confirm official endpoints, fields, history, source revision times and corrections for each sport. | OPEN · blocks projections/settlement |
| Q4 | What are the bet sizing, maximum market exposure, daily loss, drawdown and stop controls? | No approved bankroll or limits are configured. | Define conservative demo-only caps and verify kill switch before paper orders. | OPEN · blocks orders |
| Q5 | What does a 9-of-10 player prop mean exactly? | A filter was requested. | Freeze eligible games, line snapshot time, voids/pushes, minimum minutes, season boundary and late-scratch handling before test. | OPEN · preregistration needed |
| Q6 | Which model evidence qualifies a strategy? | Validation protocol is documented. | Freeze holdout periods, minimum sample, confidence bound, multiple-testing correction, CLV requirement and promotion threshold. | OPEN · no strategy validated |
| Q7 | Who/what is authoritative for final scores and corrections? | A result schema exists; no feed exists. | Verify official result source per sport and finality/correction policy; retain quarter scores and settlement timestamps. | OPEN · blocks settlement |
| Q8 | Has the exposed Kalshi key been rotated/revoked? | Request included key material; it was not used or stored in repo. | Rotate/revoke in Kalshi and confirm safe server-side credential handling. | OPEN · urgent |
| Q9 | Which Kalshi demo host and API request schema are approved for orders? | User supplied candidate hosts. | Verify official docs and live demo behavior; confirm demo-only account, market mapping, idempotency and risk controls. | OPEN · order method disabled |
| Q10 | Which project systems should be connected beyond GitHub? | User asked for connections, but also said GitHub-only. | Decide if/when Vercel, Supabase, Linear, Notion and Google apps may be used; establish least-privilege scopes. | OPEN · not accessed in this pass |
| Q11 | Add Kalshi demo credentials as GitHub Actions secrets (so demo orders can run)? | Without them the account is not used. | Owner: repo Settings → Secrets → Actions. Then set `KALSHI_DEMO_TRADING=1` after the order shape is verified (F-12). | OPEN — ACTION REQUIRED |
| Q12 | Which route can the NBA results feed use from GitHub runners (cdn.nba.com returns 403)? | Settlement of NBA results is blocked. | Owner decision: self-hosted runner from an allowed network, or an alternative official source approved by owner. | OPEN |
| Q13 | Is a 30-min snapshot cadence acceptable for a jump strategy? | Shorter windows cannot be observed at this cadence. | Default: 30 min. Owner may request a faster cadence (costs repo growth; see L-14). | OPEN (default) |

## Information known vs. missing

- **Known from repository review:** static pages, local calculation scaffolds, mock tests, preregistration JSON, daily workflow and candidate source URLs exist.
- **Not established:** actual official data ingestion, current schedules/injuries/prices, live Kalshi access, DraftKings feed, account status, order/fill history, official settlement, independent calibrated estimators, measured correlations, or positive net performance.
