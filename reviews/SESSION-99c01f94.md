# Session review — direct legacy demo-trading path

**Date:** 2026-12-17 (UTC)

**Branch:** `arena/99c01f94-zencoryx3`

**Scope:** direct execution guard in `src/paper/trader.py` and regression tests. No external sports, DraftKings, or Kalshi API verification was performed.

## Executive summary

PR [#29](https://github.com/itchywonton558-del/Zencoryx3/pull/29) already blocked `scripts/run_pipeline.py --mode live` from using its synthetic player data. While this session was active, PR [#33](https://github.com/itchywonton558-del/Zencoryx3/pull/33) independently replaced the credential-bearing scheduled workflow with read-only research checks. Those upstream changes are retained; this session did not re-edit `.github/workflows/daily.yml`.

A separate direct path remained in `src.paper.trader`: `run_pass` creates its slate using `src.data.fixtures` in every mode, and `execute` can call the client's order method. I added a fail-closed execution boundary for that legacy path. Main also merged PR [#47](https://github.com/itchywonton558-del/Zencoryx3/pull/47), which hardens a separate `pipeline/kalshi` demo-live path but does not modify this legacy module. No real Kalshi request or order was made in this session.

## Findings and evidence

| Finding | Verified observation | Source |
|---|---|---|
| Synthetic inputs were not mode-separated in the legacy trader | At the audited base commit, `run_pass` created both historical and current rows with `fixtures.generate`; it did not switch to an official feed for `LIVE_DEMO`. | [Trader at audited base `94c7ab3`](https://github.com/itchywonton558-del/Zencoryx3/blob/94c7ab3/src/paper/trader.py) |
| Order placement was reachable from that path | Before this change, `execute` reached `client.place_order` after reading a market and book; the data-mode label did not itself prevent that call. | [Trader at audited base `94c7ab3`](https://github.com/itchywonton558-del/Zencoryx3/blob/94c7ab3/src/paper/trader.py) |
| Scheduled workflow risk was addressed upstream | PR #33 removed workflow secrets, the order-capable legacy trader, write permission, and direct pushes. This session preserved that version and added no workflow edits. | [Merged PR #33](https://github.com/itchywonton558-del/Zencoryx3/pull/33) · [Current daily workflow](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/daily.yml) |
| Legacy injury collector does not preserve the raw payload | In `fetch_injury_report`, the response bytes are written to the timestamped path and then `write_dataset` writes JSON to that same path. The raw PDF/report is therefore overwritten. This old collector is not used by the current daily workflow; do not rely on it for the requested PDF archive. | [Legacy fetcher at `6d29aae`](https://github.com/itchywonton558-del/Zencoryx3/blob/6d29aae/src/data/fetchers.py) |
| Legacy source-tier / cross-check metadata is inconsistent | `data/sources.json` labels several ESPN API endpoints `official`; `fetch_espn_scoreboard` labels them partner, while `refresh_slate` writes the registry tier. `verify_finals` also cross-checks against an ESPN endpoint, not the official landing page described in its comment. This is a code-level provenance issue, not an externally verified source claim. | [Source registry at `6d29aae`](https://github.com/itchywonton558-del/Zencoryx3/blob/6d29aae/data/sources.json) · [Legacy fetcher at `6d29aae`](https://github.com/itchywonton558-del/Zencoryx3/blob/6d29aae/src/data/fetchers.py) |
| Live-demo evidence and key rotation remain outstanding | No official sports payload, verified DraftKings quote, Kalshi API acceptance, or account fill was tested in this session. The private key disclosed in conversation history must be revoked/rotated before future credentialed use; it is not repeated here. | [Project limitations](https://github.com/itchywonton558-del/Zencoryx3/blob/main/LIMITATIONS.md) · [Existing key flag](https://github.com/itchywonton558-del/Zencoryx3/blob/main/pipeline/build/build_site.py) |

## Changes made in this session

- `src/paper/trader.py` rejects `LIVE_DEMO` before client construction, data reads, or key-file reads because that path still uses synthetic fixtures.
- `SIMULATED` execution is restricted to explicit loopback hosts: `localhost` or an IP address that Python's `ipaddress` module recognizes as loopback (tests cover `localhost`, `127.0.0.1`, and `::1`). The guard is repeated in `execute` so direct callers cannot bypass the check and send fixture-derived orders to a remote target.
- Regression tests cover the refusal before client construction, refusal before key-file access, remote-target refusal, the direct-execution guard, and literal loopback parsing.
- No workflow or generated site data was edited by this session. PR #33 already fixed the scheduled credential-bearing workflow; this session's contribution is the direct code-level guard. During final integration, I also corrected the merged v2-schema regression expectations so an explicit `allow_synthetic_signals` flag cannot override the direct trader's unconditional `LIVE_DEMO` refusal; no credential, account call, or order was used. The test adjustment is limited to asserting the stronger fail-closed behavior and no-client-construction guarantee.

## Verification performed

| Check | Result | Source / evidence |
|---|---|---|
| Focused trader/workflow/legacy-runner tests | 10 passed. | [Trader tests](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/99c01f94-zencoryx3/tests/test_paper_trader.py) · [Upstream workflow tests](https://github.com/itchywonton558-del/Zencoryx3/blob/main/tests/test_workflow_safety.py) · [PR #29 regression test](https://github.com/itchywonton558-del/Zencoryx3/blob/main/tests/test_run_pipeline_safety.py) |
| Full Python suite (`pytest tests/ python/tests -q`) | 459 passed after rebasing onto `1188c46`; intervening PR #91–#94 changes affected coordination and public demo snapshots, not these code paths. | [CI workflow](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/ci.yml) |
| CLI `LIVE_DEMO` refusal | Exited 2 before key-file access. | [Trader guard](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/99c01f94-zencoryx3/src/paper/trader.py) |
| CLI remote-target refusal in `SIMULATED` mode | Exited 2 with the loopback-only error before client construction. | [Trader guard](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/99c01f94-zencoryx3/src/paper/trader.py) |
| Site contract and preregistration integrity | `check-site`: 26 pages, 104 internal links, 20/20 JSON files parse, 18 data links, zero secret-scan hits, 23-entry ledger verifies, 7 preregistrations verify, gate honesty passes. | [Site checker](https://github.com/itchywonton558-del/Zencoryx3/blob/main/pipeline/cli.py) |
| PR #84 intent-path boundary | The new intent helpers require a gate-passing strategy and real ticker, but this session did not independently validate intent-source provenance or model probability. The legacy `LIVE_DEMO` path therefore remains blocked before client construction until those gates are verified. | [Intent-path merge](https://github.com/itchywonton558-del/Zencoryx3/pull/84) |
| Headless rendering | CI run `50094884300` rendered the current 26-page site; local `node scripts/check-site.mjs` passed credential scanning. Earlier populated-board assertions passed with a labeled synthetic fixture, restored after testing. These test rendering/security checks, not market data truth. | [Smoke test](https://github.com/itchywonton558-del/Zencoryx3/blob/main/tools/smoke_pages.mjs) · [Render guard](https://github.com/itchywonton558-del/Zencoryx3/blob/main/tools/assert_live_sports.mjs) · [Tracked-secret scan](https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/check-site.mjs) |
| External verification / demo trading | This session made no external sports/DraftKings/Kalshi request and sent no order. | [Project limitations](https://github.com/itchywonton558-del/Zencoryx3/blob/main/LIMITATIONS.md) |
| PR/merge/deploy outcome | PR #53 has clean passing GitHub Actions checks but remains open because repeated `gh pr merge` calls returned GitHub internal GraphQL errors. No merge-triggered Pages deployment occurred; post-merge deployment remains unverified. | [PR #53](https://github.com/itchywonton558-del/Zencoryx3/pull/53) |

## Data-source and connector limitations

Following the explicit GitHub-only constraint, this review used repository files and GitHub PR/workflow metadata for project research. Operational deviation: I inadvertently invoked one Google Drive listing connector despite that constraint; it returned unrelated listing data, which was not used, copied into the repository, or used for any project decision. A subsequent attempted Linear tool call returned an invalid-tool error and no data. I stopped all connector calls. The implementation findings below are code-level observations, not live verification of schedules, injuries, finals, DraftKings prices, or Kalshi market/API behavior. In particular, the legacy ESPN/NFL/NCAA final-score path is not independently verified; its registry tier and same-provider cross-check must be corrected before its results can be called verified. Main also now includes a live-sports capture surface and `docs/data/kalshi_sports.json`; the schema/site checks passed after that data-only update, but I did not query its source endpoints or independently audit those captured rows.

## Manual review / remaining gates

1. Revoke/rotate the exposed demo key before future credentialed use. Do not put the old key in the repo or restore it to a scheduled workflow.
2. Keep the direct legacy trader disabled for `LIVE_DEMO` until fresh official sources, licensed DraftKings prices, settlement rules, and independent validation gates are implemented and verified.
3. The old `src/data` fetcher has two issues documented above: it overwrites raw injury bytes and can overstate source independence/tier. The current scheduled workflow does not call it. The final integration session should either fix those parts with tests or retire the old path; do not treat its outputs as official results.
4. The current Flagged-for-Review surface already includes missing verified sources, the disclosed-key issue, and parallel implementations. A final integration change may add a specific legacy-trader flag; this session did not edit generated site data or navigation under the shared-output rule.
