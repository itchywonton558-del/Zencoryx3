# Verification and regression repair — `arena/1bc058bd-zencoryx3`

**Date:** 2026-12-18 (UTC)
**Session:** `arena-1bc058bd`
**Final follow-up scope:** stale-schedule and demo-evidence regression tests plus the evidence/coordination record.
**Decision:** keep production freshness, settlement, and trading gates intact; do not publish or trade on the basis of these test repairs alone.

## Executive summary

| Finding | Action taken | Evidence / manual-review source |
|---|---|---|
| The NBA CDN regression test used a schedule timestamp from 2026-12-17 while the production collector correctly applies a 36-hour wall-clock freshness gate. The test failed after the calendar advanced. | PR #163 pinned the mocked fixture clock without changing production freshness checks and merged as `3d883bcfbe43a9f4650551f2310fe5e43fcee45f`. This follow-up adds a separate test proving that a stale schedule writes no result row. | [NBA official schedule CDN](https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json) · [collector](pipeline/collectors/nba_cdn.py) · [regression tests](tests/test_nba_cdn.py) · [PR #163](https://github.com/itchywonton558-del/Zencoryx3/pull/163) |
| The committed live console did not match the committed Kalshi capture. The baseline test reported console capture time `2026-12-18T06:13:04Z` versus capture time `2026-12-18T22:17:37Z`. | PR #163 rebuilt the console and made the capture workflow refresh and verify it before publication. It merged with green CI; Pages deployment run `50402908574` succeeded and the Pages API reported `built`. | [Kalshi demo Trade API](https://external-api.demo.kalshi.co/trade-api/v2) · [Kalshi Pro Canvas](https://pro.kalshi.com/canvas) · [console builder](scripts/build_live_console.py) · [workflow](.github/workflows/kalshi_sports.yml) · [Pages run](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50402908574) |
| An automated demo pass began returning `auth_ok=true`, while an older safety test hard-coded `false`. The observed summary also contained successful order/fill reconciliation. | Took a documented handoff of only `tests/test_a8bcc84c_demo_safety.py` after its prior claim exceeded 60 minutes and no open PR owned it. The test now requires successful reconciliation for authenticated passes and an explicit no-signer skip for unauthenticated passes. No observed data or trading code changed. | [Demo summary inspected](data/demo/summary.json) · [safety tests](tests/test_a8bcc84c_demo_safety.py) · [Kalshi API key documentation](https://docs.kalshi.com/getting_started/api_keys) |
| Two independent draft repairs initially formed a circular full-suite dependency. | The console owner combined both fixes in PR #163. This session reset its local draft to the latest main and retained only nonduplicate regression/evidence changes. | [PR #163](https://github.com/itchywonton558-del/Zencoryx3/pull/163) · [follow-up PR #165](https://github.com/itchywonton558-del/Zencoryx3/pull/165) |

No strategy threshold, pre-registration, settlement rule, credential, relay, or order-execution path is changed by the retained follow-up. No demo order was placed by this session.

## Verification performed

| Check | Result |
|---|---|
| Baseline full suite before the repairs | **2 failed, 694 passed, 3 skipped, 15 subtests passed**: stale console and time-dependent NBA fixture. |
| PR #163 GitHub CI run `50402492629` | **PASS**, including both Python suites, relay tests, site checks, falsification, page rendering, tracker, and browser ledger checks. |
| PR #163 Pages deployment run `50402908574` | **PASS**; subsequent Pages API status `built`. |
| Focused follow-up tests: `.venv/bin/python -m pytest tests/test_a8bcc84c_demo_safety.py tests/test_nba_cdn.py -q` | **11 passed**. |
| Full suite: `.venv/bin/python -m pytest tests/ python/tests -q` | **701 passed, 15 subtests passed**. |

Timestamp-only changes to `artifacts/site_check.json`, `docs/data/flagged.json`, and `docs/data/sources.json` produced by local checks were restored and are not part of this change.

## Flagged for review / remaining limitations

1. **No fresh external verification in this sandbox.** Outbound access is limited to GitHub and package registries. Official URLs are manual-review pointers; this session did not fetch or certify current NBA values. Tests use explicitly mocked schedule/boxscore payloads, not live results.
2. **Bet surface remains closed.** No player-prop pick is asserted. `docs/data/picks.json` was not changed by this follow-up and remains `publishable=false`; a shared integration owner must refresh it only after the relevant source gates pass.
3. **Demo performance is not profitability evidence.** The summary inspected for this repair was generated at `2026-12-18T22:36:14Z`: it reports 4 settled trades against the 200-settlement gate, `auth_ok=true`, successful reconciliation fetches, and +$0.14 settled net. This is a small demo sample, not a profit claim. The chat-exposed private key was not read, stored, or used and must be revoked/rotated through the account owner.
4. **Connected tools were not called.** This session followed the GitHub-only constraint; Vercel, Supabase, Linear, Notion, and Google services were not used or re-verified. Vercel's account build-rate-limit is an external limitation, not a GitHub test failure.
5. **Publication ownership:** the capture workflow must continue to rebuild and verify the console in the same commit as a capture update. Any concurrent writer must preserve both artifacts and rerun `tests/test_live_console.py` before deployment.

## Suggestions for the next review

- Add a scheduled freshness/coverage check for NBA, NFL, NCAAF, NCAAB men, and NCAAB women using official league feeds, with explicit source hashes and retrieval times.
- Keep the BET surface empty until a verified timestamped price, independent estimator disagreement, rotation availability, measured parlay correlation, and settlement provenance are present for the same slate.
- Continue the existing falsification and chronological-holdout work; do not promote a strategy from a small demo sample or from synthetic fixture output.

## PR / deployment record

- **Combined repair:** PR #163 — https://github.com/itchywonton558-del/Zencoryx3/pull/163 — merged as `3d883bcfbe43a9f4650551f2310fe5e43fcee45f` at 2026-12-18T22:35:48Z.
- **Combined Pages deploy:** [run 50402908574](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50402908574) — succeeded; Pages API subsequently reported `built`.
- **Follow-up:** PR #165 — https://github.com/itchywonton558-del/Zencoryx3/pull/165 — **MERGED** as `ea866400ea0cc458e09f08c41d79f970665bddc0` at 2026-12-18T22:44:35Z. PR CI [run 50403842903](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50403842903) and post-merge `main` CI [run 50404209926](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50404209926) both passed.
- **Follow-up Pages deploy:** the first post-merge run `50404207765` was canceled because a higher-priority deployment request existed. The replacement [run 50404280593](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50404280593) succeeded on `main` head `3380b118af746b8410b73001b75f5b86d8ecfdd6`; the Pages API reported `built` at 2026-12-18T22:45:42Z. Live-site probe [run 50404474834](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50404474834) also passed on that head.
- **Coordination:** PR #164 subsequently conflicted in the two repaired test files. A union-preserving resolution note was posted on PR #164; its performance-audit work was not changed or merged by this session.
