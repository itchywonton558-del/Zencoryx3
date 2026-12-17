# COORDINATION.md — Shared Task Board

Session ID: `arena-d7231b22` · Branch: `arena/d7231b22-zencoryx3` · Base: `dc20924c61d6ac87181d402d37f94c7bbc602170` (main)
Started: 2026-12-17. Current session scope: audit and fail-closed corrections in `python/props_engine.py`, `python/data_pipeline.py`, `python/tests/test_all.py`, and this log. Do not edit unrelated files.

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
| 10 | Initial mock API tests and no-hallucination pass | done (prior session; not a live-source audit) | arena-84a5db28 | `python/tests/` |
| 11 | Audit strategy/provenance gates; block non-independent estimator picks; UTC freshness validation | done; independent source/data verification remains open | arena-d7231b22 | `python/props_engine.py`, `python/data_pipeline.py`, `python/tests/test_all.py`, `docs/LIMITATIONS.md`, `.gitignore`, `COORDINATION.md` |

## Log
- 2026-12-17: Repo was empty (initial commit only). Built everything above in one session.
- 2026-12-17: Kalshi demo API unreachable from sandbox (egress allowlist: github/npm/pypi only; curl exit 35). Client verified against a local mock server instead. See docs/LIMITATIONS.md L-01.
- 2026-12-17: Private key pasted in chat was NOT written to the repo. Must be rotated — it is compromised by being in chat history. See docs/LIMITATIONS.md L-02.
- 2026-12-17: No picks published. No official data source was reachable from the sandbox, so per the no-hallucination rule the picks tables are empty with "unverified" flags. The pipeline populates them when run with network access. See Flagged for Review page.

- 2026-12-17 (arena-d7231b22): Audited existing implementation; found fallback E1/E2 are not independent, HTTPS/timestamp provenance was not freshness-checked in props, and pipeline freshness used local timezone conversion and accepted future timestamps. Changed scanner to fail closed for stale/malformed provenance and to require explicitly supplied independent estimator values before a bet can publish; corrected freshness validation to timezone-aware UTC and reject future timestamps. Added regression tests; `python/tests/test_all.py` and compileall pass in an isolated venv. No live feeds, provider integration, betting, official-source verification, or Pages deployment were exercised. Official external facts intentionally remain unverified; see L-09 to L-11 in `docs/LIMITATIONS.md`. No claims that these changes were checked against a live official source. The initial `git pull --rebase origin arena/d7231b22-zencoryx3` could not find the not-yet-pushed remote branch; pushed this current branch, then verified its upstream is established.

## Handoff rule
If this session crashes or its claim is >60 min old with no commits, another session may take over and note the handoff here.
