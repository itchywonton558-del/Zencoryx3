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

---

## Session arena-4fcedff8 (branch `arena/4fcedff8-zencoryx3`, base `dc20924`)
Started 2026-12-17. Previous session (arena-84a5db28) tasks 1–10 are all `done`; this session does not re-open them. This session is the sole active session, so it also acts as the final integration session for its own outputs.

| # | Task | Status | Owner | Files touched |
|---|------|--------|-------|---------------|
| 11 | Repo review: line-by-line irregularity log with official links | in progress | arena-4fcedff8 | `docs/REVIEW.md` |
| 12 | Kalshi client: migrate orders to V2 endpoint; fix `*_dollars`/`*_fp` field mapping in snapshot + dashboard | in progress | arena-4fcedff8 | `python/kalshi_client.py`, `assets/kalshi.js`, `python/tests/test_all.py` |
| 13 | Official data snapshots with per-row source URL + retrieval date (NBA team traditional, Kalshi demo markets, Kalshi exchange status, DraftKings NBA matchups) | in progress | arena-4fcedff8 | `data/official/*.csv`, `data/official/*.json` |
| 14 | Site: "Official Data" page with source link per row, Flagged page update, nav update | in progress | arena-4fcedff8 | `official-data.html`, `flagged.html`, `*.html` nav |
| 15 | Site verification: local link check + every data row has https source or is marked unverified | in progress | arena-4fcedff8 | `python/tests/check_site.py` |
| 16 | Docs: limitations, questions, executive summary, suggestions | in progress | arena-4fcedff8 | `docs/*.md` |
| 17 | Integration: PR to main, merge, confirm GitHub Pages deploy | unclaimed | arena-4fcedff8 | `COORDINATION.md` |

Claimed at commit time of this entry. Each task is marked `done` in its own commit when finished.
