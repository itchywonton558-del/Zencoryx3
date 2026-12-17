# Coordination board

This repository was empty except for a one-line README at the start of this work. All work stays on Arena's fixed active branch `arena/3f1d5918-zencoryx3`; no other branch/worktree was created.

| Task | Status | Owning session | File scope |
| --- | --- | --- | --- |
| Create source-linked static research dashboard, document data/security limits and review questions, add conservative offline strategy evaluator and GitHub Pages workflow | done | arena/3f1d5918-zencoryx3 | `index.html`, `styles.css`, `app.js`, `tools/`, `tests/`, `.github/workflows/pages.yml`, `README.md`, `COORDINATION.md` |

## Verification and handoff log

- 2026-12-17: Initial repository inspection (`git status`, root listing, README and history). No existing dashboard, schedules, data, tests, or coordination board found.
- Source review on 2026-12-17: checked official Kalshi docs for market-data/orderbook fields, authenticated request requirements, and distinct demo/production REST/WebSocket endpoints; checked official NBA schedule, player statistics and injury-report portal; NFL schedule and player-stat references; NCAA FBS and FCS football scoreboard/stat pages; and NCAA men’s/women’s Division I basketball scoreboards/stat pages. Links are in the dashboard's source register and README. These were reviewed as references only; the site has not ingested or refreshed them.
- Verification performed: five Python unit tests pass; `python3 -m py_compile tools/evaluate_strategy.py`; `node --check app.js`; `git diff --check`; HTML tag-nesting and table-row source-link scan (no data row without an HTTPS source link; 16 official/source reference entries). `grep` scan confirms no pasted API-key material, localhost requests, or non-HTTPS hardcoded URLs are present in committed content.
- Scope/limitations flagged on site: no DraftKings odds source, no automated official feed ingestion, no stored game/injury/PDF/market snapshots, no event-level settlement verification, no live websocket/chart data, no authenticated demo balance/orders, no execution simulator/position ledger, and no deployment run verified yet. Strategy ideas are not picks and have no performance evidence.
- Security irregularity: a Kalshi private signing key was pasted into the task message. It was not used, copied, or sent in a request. Treat it as compromised and revoke/rotate before any future integration. GitHub Pages client-side code cannot safely hold private signing material.
- Site repository settings currently report GitHub Pages source `main`/root (legacy). Workflow is prepared to deploy only the static files with GitHub Actions on `main` and this branch; Pages/Actions deployment still needs to be verified after push/merge.
- Coordination note: this session owns all static dashboard, evaluator, workflow, docs and coordination files because no other tasks or board entries existed at inspection. Shared outputs were integrated in this branch; no other session claims were present.
