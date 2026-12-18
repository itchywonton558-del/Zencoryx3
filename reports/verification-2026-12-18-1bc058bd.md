# Verification and regression repair — `arena/1bc058bd-zencoryx3`

**Date:** 2026-12-18 (UTC)
**Session:** `arena-1bc058bd`
**Final follow-up scope:** an additional stale-schedule fail-closed regression plus the evidence/coordination record.
**Decision:** keep the production freshness gate intact; do not publish or trade on the basis of this test repair alone.

## Executive summary

| Finding | Action taken | Evidence / manual-review source |
|---|---|---|
| The NBA CDN regression test used a schedule timestamp from 2026-12-17 while the production collector correctly applies a 36-hour wall-clock freshness gate. The test failed after the calendar advanced. | PR #163 pinned the mocked fixture clock without changing production freshness checks and merged as `3d883bcfbe43a9f4650551f2310fe5e43fcee45f`. This follow-up adds a separate test proving that a stale schedule writes no result row. | [NBA official schedule CDN](https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json) · [collector](pipeline/collectors/nba_cdn.py) · [regression tests](tests/test_nba_cdn.py) · [PR #163](https://github.com/itchywonton558-del/Zencoryx3/pull/163) |
| The committed live console did not match the committed Kalshi capture. The baseline test reported console capture time `2026-12-18T06:13:04Z` versus capture time `2026-12-18T22:17:37Z`. | PR #163 rebuilt the console and made the capture workflow refresh and verify it before publication. It merged with green CI; Pages deployment run `50402908574` succeeded and the Pages API reported `built`. | [Kalshi demo Trade API](https://external-api.demo.kalshi.co/trade-api/v2) · [Kalshi Pro Canvas](https://pro.kalshi.com/canvas) · [console builder](scripts/build_live_console.py) · [workflow](.github/workflows/kalshi_sports.yml) · [Pages run](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50402908574) |
| Two independent draft repairs initially formed a circular full-suite dependency. | The console owner combined both fixes in PR #163. This session reset its local draft to the latest main and retained only the additional stale-input regression and evidence, avoiding a competing console implementation. | [PR #163](https://github.com/itchywonton558-del/Zencoryx3/pull/163) · [follow-up PR #165](https://github.com/itchywonton558-del/Zencoryx3/pull/165) |

No strategy threshold, pre-registration, settlement rule, credential, relay, or order-execution path is changed by the retained follow-up. No demo order was placed by this session.

## Verification performed

| Check | Result |
|---|---|
| Baseline full suite before the repairs | **2 failed, 694 passed, 3 skipped, 15 subtests passed**: stale console and time-dependent NBA fixture. |
| PR #163 GitHub CI run `50402492629` | **PASS**, including both Python suites, relay tests, site checks, falsification, page rendering, tracker, and browser ledger checks. |
| PR #163 Pages deployment run `50402908574` | **PASS**; subsequent Pages API status `built`. |
| Focused follow-up test: `.venv/bin/python -m pytest tests/test_nba_cdn.py -q` | **Pending final run after the cleanup**; the stale-schedule regression is included in this branch. |
| Full-suite verification on the final follow-up | **Pending**; the base now contains the merged console and NBA fixture repairs. |

Timestamp-only changes to `artifacts/site_check.json`, `docs/data/flagged.json`, and `docs/data/sources.json` produced by local checks were restored and are not part of this change.

## Flagged for review / remaining limitations

1. **No fresh external verification in this sandbox.** Outbound access is limited to GitHub and package registries. Official URLs are manual-review pointers; this session did not fetch or certify current NBA values. Tests use explicitly mocked schedule/boxscore payloads, not live results.
2. **Bet surface remains closed.** No player-prop pick is asserted. `docs/data/picks.json` was not changed by this follow-up and remains `publishable=false`; a shared integration owner must refresh it only after the relevant source gates pass.
3. **Demo performance is not profitability evidence.** The committed demo summary reports only 4 settled trades against its 200-settlement gate and `auth_ok=false` on its latest public probe. No profit claim is made. The chat-exposed private key was not read, stored, or used and must be revoked/rotated through the account owner.
4. **Connected tools were not called.** This session followed the GitHub-only constraint; Vercel, Supabase, Linear, Notion, and Google services were not used or re-verified. Vercel's account build-rate-limit is an external limitation, not a GitHub test failure.
5. **Publication ownership:** the capture workflow must continue to rebuild and verify the console in the same commit as a capture update. Any concurrent writer must preserve both artifacts and rerun `tests/test_live_console.py` before deployment.

## Suggestions for the next review

- Add a scheduled freshness/coverage check for NBA, NFL, NCAAF, NCAAB men, and NCAAB women using official league feeds, with explicit source hashes and retrieval times.
- Keep the BET surface empty until a verified timestamped price, independent estimator disagreement, rotation availability, measured parlay correlation, and settlement provenance are present for the same slate.
- Continue the existing falsification and chronological-holdout work; do not promote a strategy from a small demo sample or from synthetic fixture output.

## PR / deployment record

- **Combined repair:** PR #163 — https://github.com/itchywonton558-del/Zencoryx3/pull/163 — merged as `3d883bcfbe43a9f4650551f2310fe5e43fcee45f` at 2026-12-18T22:35:48Z.
- **Combined Pages deploy:** [run 50402908574](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50402908574) — succeeded; Pages API subsequently reported `built`.
- **Follow-up:** PR #165 — https://github.com/itchywonton558-del/Zencoryx3/pull/165 — pending final CI, merge, and Pages verification; append the actual result here.
