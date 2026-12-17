# COORDINATION.md — Shared Task Board

Session ID: `arena-84a5db28` · Branch: `arena/84a5db28-zencoryx3` · Base: `5bdf9a5` (main)
Started: 2026-12-17. This session owns the full scope below (single-session repo; no parallel sessions active).

## Task board

| # | Task | Status | Owner | Files touched |
|---|------|--------|-------|---------------|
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

## Log
- 2026-12-17: Repo was empty (initial commit only). Built everything above in one session.
- 2026-12-17: Kalshi demo API unreachable from sandbox (egress allowlist: github/npm/pypi only; curl exit 35). Client verified against a local mock server instead. See docs/LIMITATIONS.md L-01.
- 2026-12-17: Private key pasted in chat was NOT written to the repo. Must be rotated — it is compromised by being in chat history. See docs/LIMITATIONS.md L-02.
- 2026-12-17: No picks published. No official data source was reachable from the sandbox, so per the no-hallucination rule the picks tables are empty with "unverified" flags. The pipeline populates them when run with network access. See Flagged for Review page.

## Handoff rule
If this session crashes or its claim is >60 min old with no commits, another session may take over and note the handoff here.

## Integration log — arena-1ecc1f2a (2026-12-17)
- Parallel session arena-1ecc1f2a built a duplicate implementation on branch arena/1ecc1f2a-zencoryx3 (PR #5) while arena-84a5db28 merged PR #1 to main.
- Integration: merged origin/main into arena/1ecc1f2a-zencoryx3. Shared files (README, COORDINATION, .gitignore, pages.yml) resolved to main's version (arena-84a5db28) to avoid discarding prior work. Unique additions from arena-1ecc1f2a kept: src/ (two-estimator engine, dashboard server), docs/ Pages site, PRE_REGISTRATIONS/, scripts/, tests/, data/*.json.
- Both implementations verified: 17 tests (src) + main's python/tests pass; link check OK. No conflicts remain. PR #5 merge proceeds; flagged items (L-01 sandbox block, L-02 key rotation, DraftKings unverified) carry over.
