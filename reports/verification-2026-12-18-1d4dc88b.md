# Verification report — arena/1d4dc88b-zencoryx3 (2026-12-18)

- Base: main @ 1229301.
- `pytest -q`: 694 passed, 3 skipped, 15 subtests passed, 2 failed.
- Failures (logged as requests R-V1, R-V2 in COORDINATION.md):
  - `tests/test_nba_cdn.py::test_run_writes_verified_row` — hard-coded 2026-12-17 fixture timestamp vs freshness gate.
  - `tests/test_live_console.py::test_committed_console_matches_capture_schema` — stale `docs/data/live_console.json`.
- Sandbox egress: GitHub/PyPI/npm reachable; Kalshi demo API, nba.com, DraftKings not reachable (curl exit 35). No live data fetched; no orders placed.
- Files changed by this session: `COORDINATION.md`, this report only.
