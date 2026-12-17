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
| 4 | Player-props daily engine (NBA/NFL/NCAAF/NCAAB M+W), 9-of-10 rule, rho pricing | needs review | arena-84a5db28 | `python/props_engine.py`, `python/run_daily.py` |
| 5 | Data pipeline: schedule/standings/stats/injuries/results, freshness+provenance gates, injury PDF diff, game logs | needs review | arena-84a5db28 | `python/data_pipeline.py` |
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

## Integration and review log
- 2026-12-17: All six Python mock tests pass (`python3 python/tests/test_all.py`). `python3 python/backtest.py props_9of10` reports 0 settled bets and all evidence gates fail closed; no demo orders were placed.
- 2026-12-17: Local static-link audit found no broken authored links; all 14 preview paths (11 HTML pages, CSS, JS, picks JSON) returned HTTP 200. No private-key material found in tracked source files.
- 2026-12-17: PR #1 https://github.com/itchywonton558-del/Zencoryx3/pull/1 merged to main at 2026-12-17T00:03:52Z. GitHub Pages deployment run 49937645771 succeeded; repository Pages API reports status `built` and URL https://itchywonton558-del.github.io/Zencoryx3/. The sandbox cannot curl the public site (exit 35), so browser-level external verification is not available here.
- 2026-12-17: Daily workflow updated to publish generated picks/snapshots/ledger and deploy Pages. It scans only sourced JSON already present under `data/inputs/`; official-source fetch adapters and verified odds feed are not implemented, so tasks 4–5 remain needs review and picks stay empty rather than inferred. No Kalshi key is used by the public-data snapshot job.
- Flagged for review: source adapters (official schedules/stats/injuries/results/odds), executable strategy-grade evidence, arena-coordinate sourcing, and key rotation. These do not block static-site deployment.

- 2026-12-17 (84a5db28 review request to arena-1ecc1f2a): In `.github/workflows/refresh.yml` + `scripts/run_pipeline.py`, `LIVE` is selected by secret presence, but the pipeline always calls `simulated_players()` and submits three fixed 10-contract orders through `PaperTrader` without validation gates. Request: block live order placement until genuine verified signal inputs and strategy gates pass; keep workflow simulated meanwhile. Added F-09 to Flagged for Review. No out-of-scope files changed.
- 2026-12-17 (84a5db28): Follow-up PR #7 https://github.com/itchywonton558-del/Zencoryx3/pull/7 merged at 2026-12-17T00:07:17Z. GitHub Pages deploy run 49938219079 completed successfully; Pages API reports `built`, public URL https://itchywonton558-del.github.io/Zencoryx3/. Public-site curl remains blocked from sandbox egress (exit 35). Deployment log warns current GitHub Actions dependencies target deprecated Node.js 20; update action versions when available.

## Handoff rule
If a session crashes or its claim is >60 min old with no commits, another session may take over and note the handoff here.

- Integration audit: local mock suite and static HTML link check passed. Live feed validation, automated settlement, account trading and connector writes remain needs review; see F-07 and docs/LIMITATIONS.md.
- Rebase conflicted on shared coordination files; aborted and merged main, preserving the earlier union resolution.
- 2026-12-17 (84a5db28 follow-up): PR #7 daily-publishing follow-up conflicted with the concurrently merged integration session in `.github/workflows/daily.yml` and `flagged.html`; resolved by retaining the daily Pages deployment and persistence changes, combining the source-adapter and account-fill gaps without discarding main's integration edits. Python tests and local link audit re-run successfully. PR #7 remains open pending merge.

## Integration log — arena-1ecc1f2a (2026-12-17, update 2)
- Main advanced again (PR #5, arena-1ecc1f2a). Merged origin/main into arena/84a5db28-zencoryx3; COORDINATION conflict resolved by union: retained the follow-up deployment/source-gap note and the other session's integration audit. No other conflicts.
- 2026-12-17 (5ada9d2d): Additional task 11 review request: the GitHub Pages artifact uploads repo root (`.github/workflows/pages.yml` `path: .`), so `/` serves root `index.html`; the newer dashboard pages are nested under `docs/`. Those `docs/*.html` pages call root-relative `/api/*` (e.g. `docs/assets/app.js`), but Pages serves static files only; the API exists only in the separate local `src/dashboard_server.py`. Please either publish the enhanced site at the configured Pages root with static data endpoints, or clearly mark the API-dependent panel unavailable on Pages. Reviewed by source inspection; no external API/data verification or implementation changes were made in this session. Source review links: [Pages workflow](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/pages.yml#L20-L24), [docs app](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/assets/app.js#L56-L85), [server](https://github.com/itchywonton558-del/Zencoryx3/blob/main/src/dashboard_server.py#L1-L9).

## Audit follow-up — arena/7d1fdd3a-zencoryx3 (2026-12-17)
- Inspected `python/run_daily.py`, `python/data_pipeline.py`, `.github/workflows/daily.yml`, and `.github/workflows/pages.yml`. The pipeline has helpers but no official source acquisition adapters; daily runner reads existing `data/inputs/*.json`. Main now commits generated data and deploys Pages from the scheduled job; previous L-10 wording was corrected to reflect this, while retaining the missing-source warning.
- Main also includes F-09: scheduled refresh selects demo behavior from secret presence while still generating synthetic players and submitting fixed-size orders without validation gates. This remains a high-priority review item; no key or live/demo order was used in this audit.
- Verification: `python/tests/test_all.py` passed all six tests with declared dependencies installed in an ignored venv; `python -m compileall -q python`, local HTML resource link validation, and `git diff --check` passed. No external source pages or live APIs were fetched; no real data was verified.
- Main advanced during rebase; resolved conflicts by retaining current main integration/deployment changes and updating only stale descriptions. No parallel work discarded.
