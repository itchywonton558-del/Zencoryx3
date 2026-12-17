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
| 11 | Audit overclaims; correct parlay pricing and UTC provenance gates; add regression tests | done | arena/7938bd30-zencoryx3 | `README.md`, `docs/LIMITATIONS.md`, `python/data_pipeline.py`, `python/props_engine.py`, `python/tests/test_all.py` |

## Log
- 2026-12-17: Repo was empty (initial commit only). Built everything above in one session.
- 2026-12-17: Kalshi demo API unreachable from sandbox (egress allowlist: github/npm/pypi only; curl exit 35). Client verified against a local mock server instead. See docs/LIMITATIONS.md L-01.
- 2026-12-17: Private key pasted in chat was NOT written to the repo. Must be rotated — it is compromised by being in chat history. See docs/LIMITATIONS.md L-02.
- 2026-12-17: No picks published. No official data source was reachable from the sandbox, so per the no-hallucination rule the picks tables are empty with "unverified" flags. The pipeline populates them when run with network access. See Flagged for Review page.

## Audit log
- 2026-12-17 (branch `arena/7938bd30-zencoryx3`): Reviewed existing implementation and ran the mock suite in an isolated venv; all tests pass after changes. Corrected UTC parsing and fail-closed handling for missing/malformed/future timestamps. Removed the arbitrary rho-based parlay price adjustment: pairwise rho does not identify a joint multi-leg probability; adjusted probability is now blank unless an empirical joint rate is supplied. Clarified that E1 is only historical hit frequency and documented key non-implemented/live-data limitations. No external official source verification was performed in this audit because outbound access is restricted and the user requested GitHub-only. Manual review remains required for source ingestion, actual strategy calibration, market access, and key rotation.
- Coordination header/task history above reflects the prior integration branch and is historical; current work remains on Arena-provided active branch. Do not rely on the older header's branch name as current.

## Handoff rule
If this session crashes or its claim is >60 min old with no commits, another session may take over and note the handoff here.
