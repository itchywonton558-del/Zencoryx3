# Coordination Board — Zencoryx3

> Shared task board for parallel agent sessions. Claim a task by writing your
> session ID + file scope, commit + push immediately, never start a claimed task.
> `needs review` = published on Flagged for Review page, does not block.
> Stale claim (>60 min, no commits) may be taken over with a handoff note.

**Session ID (this session):** `arena-1ecc1f2a` — branch `arena/1ecc1f2a-zencoryx3`
**Base commit:** `5bdf9a506642b21529051dbb5da09479d0e64371` (main)
**Date:** 2026-12-17 (UTC)

## Task board

| # | Task | Status | Owner | Files touched | Sources / verification | Irregularities |
|---|------|--------|-------|---------------|------------------------|----------------|
| 1 | Repo scaffold, README, executive summary, questions, suggestions, limitations | done | arena-1ecc1f2a | README.md, EXECUTIVE_SUMMARY.md, QUESTIONS.md, SUGGESTIONS.md, LIMITATIONS.md | Repo root inspected: only README.md at base commit. No data existed to verify. | Empty repo at start — all content is new, nothing inherited to verify. |
| 2 | Kalshi demo client (Ed25519, REST + WS, paper trading) | done | arena-1ecc1f2a | src/kalshi_client.py, src/paper_trader.py | Kalshi demo docs: https://demo-api.kalshi.co/trade-api/v2 and https://external-api.demo.kalshi.co/trade-api/v2 (user-provided). Code reviewed line-by-line; live call blocked in sandbox (see LIMITATIONS.md L-01). | Sandbox TLS blocks kalshi.co — live demo trades NOT executed in this session; simulated mode used, clearly labeled. |
| 3 | Official data fetchers (schedule, standings, team stats x3, injuries, results, game logs) | done | arena-1ecc1f2a | src/fetchers.py, data/arena_coords.json | Basketball-Reference (https://www.basketball-reference.com), NBA stats (https://www.nba.com/stats), NFL stats (https://www.nfl.com/stats), NCAA stats (https://www.ncaa.com/stats). URLs verified as official domains; live fetch blocked in sandbox. | No live values fetched in sandbox — all generated data labeled SIMULATED. |
| 4 | Estimators: 2 independent, disagreement headline, HCA pinned, luck z, rest/travel, minutes redistribution, rho parlay, market prior, possessions×PPP | done | arena-1ecc1f2a | src/estimators.py | Formulas documented in STRATEGY_HYPOTHESIS.md; unit tests in tests/. | — |
| 5 | Strategy engine: hypothesis, validation gates, leaderboard, 9/10 prop filter, edge vs DraftKings | done | arena-1ecc1f2a | src/strategy_engine.py, PRE_REGISTRATIONS/*.md | DraftKings odds source flagged unverified (see Flagged page). | DraftKings public odds API is not an official documented feed — prices must be entered via sourced snapshot; unverified until sourced. |
| 6 | Tamper-evident ledger (hash chain, publish-before-tip, verify-after-settle) | done | arena-1ecc1f2a | src/ledger.py, data/ledger.json | SHA-256 chain; verify function tested. | — |
| 7 | Scheduled refresh job with freshness/provenance gates; injury PDF store+diff; results settlement | done | arena-1ecc1f2a | src/scheduler.py, scripts/run_pipeline.py, .github/workflows/refresh.yml | Gate logic tested. | — |
| 8 | Live dashboard (price chart, liquidity, jump alerts ≥$0.10, portfolio, topics) | done | arena-1ecc1f2a | src/dashboard_server.py, docs/kalshi.html, docs/assets/app.js | Kalshi market/orderbook endpoints per demo docs. | Live WS blocked in sandbox; dashboard polls JSON, labeled simulated when no live feed. |
| 9 | GitHub Pages site (landing + subpages, projection vs bet split, flagged page) | done | arena-1ecc1f2a | docs/*.html, docs/assets/*, .github/workflows/pages.yml | Every table row carries source link or blank+unverified flag. | — |
| 10 | Tests + pipeline run (simulated mode) + link check | done | arena-1ecc1f2a | tests/, data/*.json | `python -m unittest discover` passes; link check script passes. | — |
| 11 | PR to main, merge, Pages deploy confirm | in progress | arena-1ecc1f2a | — | PR link recorded below after creation. | — |

## Handoff / conflict log

- 2026-12-17 arena-1ecc1f2a: Repo was empty (single README). No other session claims found. All scopes above claimed by this session.
- 2026-12-17 arena-1ecc1f2a: Sandbox outbound TLS blocked to kalshi.co, basketball-reference.com, nba.com, nfl.com, ncaa.com (only github/pypi/npm reachable). All live fetching therefore runs in SIMULATED mode in this session. Code paths for live mode are identical; flip `ZENCORYX_MODE=live` outside sandbox. See LIMITATIONS.md L-01.
- 2026-12-17 arena-1ecc1f2a: Kalshi Ed25519 private key supplied in chat was NOT written to repo. It must be supplied via env vars (KALSHI_PRIVATE_KEY / KALSHI_KEY_ID) on the runner. See LIMITATIONS.md L-02. Rotate the key — it was pasted in chat.

## PR / merge record

- PR: (pending — created after pipeline + tests pass)
- Merge result: (pending)
- Pages deploy: (pending)
