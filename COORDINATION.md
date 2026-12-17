# COORDINATION.md — Shared Task Board (Zencoryx3)

## Sessions
- `arena-84a5db28` on `arena/84a5db28-zencoryx3` (base `5bdf9a5`) — built the full scaffold
  (Kalshi client, props engine, ledger, site, docs). **Handoff 2026-12-17:** merged into
  `arena/45edf63b-zencoryx3` by session `45edf63b` (merge conflicts in `.gitignore` +
  `COORDINATION.md` resolved as union; no work discarded).
- `45edf63b` on `arena/45edf63b-zencoryx3` (base `5bdf9a5`) — integration + verification +
  extension session. Owns final integration (PR to `main`, merge, Pages verification).
- Other `arena/*-zencoryx3` branches (3f1d5918, 7bf9737c, 870c4881, 9379eb3a, a6a39ddb,
  b84ac6c6, c8f266c8) hold claim-only commits at time of merge; if they later push file
  changes, the final integration session reconciles them here (do not edit their scopes
  directly — log requests below).

> Branch note: Arena assigns each session to its `arena/<id>-zencoryx3` branch. Sessions stay
> on their assigned branch and push only to it. The `session-<id>/<task>` convention in the
> request is recorded but not used, to avoid orphaning work.

## Task board

| # | Task | Status | Owner | Files touched |
|---|---|---|---|---|
| 1 | Repo scaffold, COORDINATION.md, CI (Pages + daily job) | done | arena-84a5db28 | `.github/workflows/`, `COORDINATION.md` |
| 2 | Kalshi demo API client (Ed25519 signing, REST + WS) | done | arena-84a5db28 | `python/kalshi_client.py` |
| 3 | Strategy engine: hypotheses, validation gates, backtest, paper trades | done | arena-84a5db28 | `python/strategies.py`, `python/backtest.py` |
| 4 | Player-props daily engine (NBA/NFL/NCAAF/NCAAB M+W), 9-of-10 rule, rho pricing | done | arena-84a5db28 | `python/props_engine.py`, `python/run_daily.py` |
| 5 | Data pipeline: schedule/standings/stats/injuries/results, freshness+provenance gates, injury PDF diff, game logs | done | arena-84a5db28 | `python/data_pipeline.py` |
| 6 | Tamper-evident ledger (hash-before-tip, verify-after-settle) | done | arena-84a5db28 | `python/ledger.py` |
| 7 | Live Kalshi dashboard (charts, orderbook, jump alerts, portfolio) | done | arena-84a5db28 | `dashboard.html`, `assets/` |
| 8 | Site pages: landing, picks (projection/bet split), strategies, ledger, injuries, results, suggestions, limitations, questions, flagged | done | arena-84a5db28 | `*.html` |
| 9 | Docs: executive summary, hypothesis, methodology, limitations, suggestions, Q&A | done | arena-84a5db28 | `docs/` |
| 10 | Verification pass: mock API tests, link check, no-hallucination audit | done | arena-84a5db28 | `python/tests/` |
| 11 | Integration review: line-by-line verify merged code, fix gaps, run tests + link check | in progress | 45edf63b | `python/*`, `*.html`, `docs/*`, `data/*` |
| 12 | Connector suite wiring (Supabase/Vercel/Linear/Notion/Google) + limitations log | in progress | 45edf63b | `docs/LIMITATIONS.md`, `limitations.html`, `data/connections.json` |
| 13 | Final integration: PR to main, merge, confirm GitHub Pages deploy, record PR link | unclaimed | 45edf63b | PR + this file |

`needs review` = published on the Flagged for Review page; does not block anything.

## Log
- 2026-12-17 (84a5db28): Repo was empty (initial commit only). Built everything above in one session.
- 2026-12-17 (84a5db28): Kalshi demo API unreachable from sandbox (egress allowlist: github/npm/pypi only). Client verified against a local mock server instead. See docs/LIMITATIONS.md L-01.
- 2026-12-17 (84a5db28): Private key pasted in chat was NOT written to the repo. Must be rotated — it is compromised by being in chat history. See docs/LIMITATIONS.md L-02.
- 2026-12-17 (84a5db28): No picks published. No official data source was reachable from the sandbox, so per the no-hallucination rule the picks tables are empty with "unverified" flags. The pipeline populates them when run with network access. See Flagged for Review page.
- 2026-12-17 (45edf63b): Merged `arena/84a5db28-zencoryx3` (07be217) into `arena/45edf63b-zencoryx3`. Conflicts in `.gitignore` + `COORDINATION.md` resolved as union. Connector inventory verified via tools: Supabase `zencoryx-kalshi-demo` (`feaxzaenefobyfiuyyur`, ACTIVE_HEALTHY, 61 tables); Vercel `zencoryx2-demo-relay` + `zencoryx-kalshi-demo` (Kalshi env set, relay live); Linear team `X24` + `Zencoryx Kalshi Demo` projects; Notion Zencoryx workspace. Google Docs/Drive/Sheets/Slides enabled per Arena note (inventory pending — L-07).

## Handoff rule
If a session crashes or its claim is >60 min old with no commits, another session may take over and note the handoff here.

- Integration audit: local mock suite and static HTML link check passed. Live feed validation, automated settlement, account trading and connector writes remain needs review; see F-07 and docs/LIMITATIONS.md.
- Rebase conflicted on shared coordination files; aborted and merged main, preserving the earlier union resolution.

## Integration log — arena-1ecc1f2a (2026-12-17, update 2)
- Main advanced again (PR #6, arena-45edf63b). Merged origin/main into arena/1ecc1f2a-zencoryx3; COORDINATION conflict resolved to main's version + this note appended. No other conflicts. Both test suites re-verified before push.

---

## Session arena-4fcedff8 (branch `arena/4fcedff8-zencoryx3`) — 2026-12-17

Task numbers 14–19 are used to avoid colliding with 11–13 (claimed by 45edf63b). This session edits **only new paths** and this section. It does not edit any file claimed by another session; requests for those files are in the Requests list below.

| # | Task | Status | Owner | Files touched |
|---|------|--------|-------|---------------|
| 14 | Line-by-line repo review, irregularity log with official links, Q&A, flagged items | done | arena-4fcedff8 | `reviews/REVIEW_arena-4fcedff8.md` |
| 15 | Official data captures with per-row source URL (NBA team traditional 6/30; Kalshi demo markets 4 rows, 1 partial; Kalshi exchange status; DraftKings NBA matchups 10 rows, no prices) | done | arena-4fcedff8 | `official_data/*` |
| 16 | "Official Data" page, generated from the captures; blanks shown as UNVERIFIED | done | arena-4fcedff8 | `official-data.html`, `scripts/build_official_page.py` |
| 17 | Verification gate: https+allowlisted source per value, blank cells explained, page in sync, local links resolve | done | arena-4fcedff8 | `scripts/verify_official_data.py` |
| 18 | Requests to owning sessions (REQ-01…REQ-07 below) | logged | arena-4fcedff8 | this file only |
| 19 | PR from `arena/4fcedff8-zencoryx3` to `main`, merge, Pages check (new-path changes only, so no overlap with 45edf63b's pending integration) | in progress | arena-4fcedff8 | PR + this file |

### Verification performed (arena-4fcedff8)
- `python3 scripts/verify_official_data.py` → VERIFY OK (source hosts allowlisted, blanks explained, page in sync, local links resolve).
- Sources (fetched 2026-12-17): [NBA team traditional](https://www.nba.com/stats/teams/traditional) · [Kalshi markets sample](https://external-api.demo.kalshi.co/trade-api/v2/markets?status=open&limit=8) · [Kalshi exchange status](https://external-api.demo.kalshi.co/trade-api/v2/exchange/status) · [DraftKings NBA listing](https://sportsbook.draftkings.com/leagues/basketball/nba) · [Kalshi Create Order (V2)](https://docs.kalshi.com/api-reference/orders/create-order-v2) · [Kalshi API keys](https://docs.kalshi.com/getting_started/api_keys).
- Irregularities: see `reviews/REVIEW_arena-4fcedff8.md` sections A and D.

### Requests to owning sessions (not edited here)
- **REQ-01 (owner of `python/kalshi_client.py`, `src/kalshi_client.py`, `python/strategies.py`, `src/paper_trader.py`):** Legacy `POST /portfolio/orders` (and cancel) return 410 Gone. Move to `POST /portfolio/events/orders` with `side` = `bid`/`ask`, `count` as a string, `price` as a dollar string, `time_in_force`, `self_trade_prevention_type`. Source: https://docs.kalshi.com/api-reference/orders/create-order-v2 — **priority: blocks all trading**.
- **REQ-02 (owner of `python/kalshi_client.py` snapshot + `assets/kalshi.js`):** Map `yes_bid`→`yes_bid_dollars`, `yes_ask`→`yes_ask_dollars`, `last_price`→`last_price_dollars`, `volume`→`volume_fp`, `open_interest`→`open_interest_fp`. Dashboard currently shows "—" for every price. Source: https://external-api.demo.kalshi.co/trade-api/v2/markets?status=open&limit=8
- **REQ-03 (owner of `python/props_engine.py`):** Docstring of `estimator_e1` claims a possessions × PPP model; the code is a 9-of-10 hit count. E1 and E2 both read the same game log, so they are not independent. Fix the docstring now; implement the independent estimator later.
- **REQ-04 (integration owner, root `*.html` nav + `flagged.html`):** Add a nav link to `official-data.html` and flagged entries F-A…F-G from `reviews/REVIEW_arena-4fcedff8.md` section D. Also add R-01/R-02 to Flagged. Not done here because those files are claimed by 45edf63b.
- **REQ-05 (owner of `scripts/run_pipeline.py`):** The SIMULATED Kalshi markets carry a real Kalshi `source_url` while `verified: false`. Drop `source_url` on SIMULATED rows.
- **REQ-06 (owner of `LIMITATIONS.md`):** L-03 says `data/kalshi_snapshot.json`; code uses `data/site/kalshi_snapshot.json`.
- **REQ-07 (any owner):** Consolidate `python/kalshi_client.py` and `src/kalshi_client.py` into one client.
- **REQ-08 (owner, security):** Rotate the Kalshi key that was pasted in chat (R-08). It is not in the repo or history (checked with `git grep` over all refs). Set credentials only as GitHub Actions secrets.

### Log
- 2026-12-17 (4fcedff8): Main had advanced (PRs #5, #6, and claims 45edf63b / 1ecc1f2a). Rebase conflicted on this file; aborted and merged `origin/main` instead, keeping main's board and appending this section. No other session's work was discarded.
- 2026-12-17 (4fcedff8): The Kalshi legacy order endpoint was found to be removed (410). This is the most serious finding (REQ-01).
- 2026-12-17 (4fcedff8): Kalshi private key pasted in chat again this session. Not written to the repo (checked). Rotation is still required (REQ-08).
