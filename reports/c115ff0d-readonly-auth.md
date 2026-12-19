# c115ff0d — read-only Kalshi demo authentication evidence

> **c115 branch result: AUTHENTICATION DID NOT SUCCEED.** The GitHub-hosted signed balance step failed; its cause is **not determined** from the retrievable evidence. A later independent read-only run on `main` **succeeded** with byte-identical workflow/script content. Both outcomes are preserved and the discrepancy is unresolved. No order-capable workflow was dispatched and this session placed no orders. This is not evidence of profitability, strategy promotion, or a verified account ledger.

## Runner result

| Item | Verified result | Source |
|---|---|---|
| Workflow | `Kalshi demo auth check (read-only)`, manually dispatched | [GitHub Actions run 50409955332](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332) |
| Executed head | `20277571c66381eba4776405c3dc884c7d0df887` (pre-rebase claim head) | [Run metadata](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332) |
| Timing | Created `2026-12-18T23:24:20Z`; completed `2026-12-18T23:25:05Z` | [Run metadata](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332) |
| Outcome | `completed` / `failure`; job `155533655903` failed at **Read-only authentication check** | [GitHub job](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332/job/155533655903) |
| c115 authentication | **Did not succeed** | [Failed authentication step](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332/job/155533655903) |
| Later independent observation | Run `50410219610` on `main` head `816c369dd8ddfadb6f64bb5d25226c0ceeacd3f8` completed **success** at `2026-12-18T23:26:34Z`; this is that run's result, not a retroactive c115 pass. | [Successful main run](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410219610) |
| Code comparison | Workflow SHA-256 `6f49021f…e9c37` and script SHA-256 `78ef3591…1531` are byte-identical at both executed heads; the discrepancy is not explained by different file content. | [c115 script revision](https://github.com/itchywonton558-del/Zencoryx3/blob/20277571c66381eba4776405c3dc884c7d0df887/scripts/kalshi_auth_check.py) · [main script revision](https://github.com/itchywonton558-del/Zencoryx3/blob/816c369dd8ddfadb6f64bb5d25226c0ceeacd3f8/scripts/kalshi_auth_check.py) |
| c115 failure cause | **Not determined.** Artifact and raw-log storage downloads ended with transport `EOF`; missing secrets, invalid credentials, and network failure are not distinguished. | [Status artifact metadata](https://api.github.com/repos/itchywonton558-del/Zencoryx3/actions/artifacts/17276797805) |
| Request contract | One signed Ed25519 demo `GET /trade-api/v2/portfolio/balance`; no order endpoint appears in the reused script | [Workflow](https://github.com/itchywonton558-del/Zencoryx3/blob/20277571c66381eba4776405c3dc884c7d0df887/.github/workflows/kalshi_auth_check.yml) · [script](https://github.com/itchywonton558-del/Zencoryx3/blob/20277571c66381eba4776405c3dc884c7d0df887/scripts/kalshi_auth_check.py) |
| Orders | No order-capable workflow dispatched by c115; zero orders placed by c115. No independent shared-account ledger audit was performed. | [GET-only script](https://github.com/itchywonton558-del/Zencoryx3/blob/20277571c66381eba4776405c3dc884c7d0df887/scripts/kalshi_auth_check.py) |

The first dispatch attempt was rejected by GitHub's shared Actions rate limit and ran nothing. The accepted run above was the only c115 workflow execution; a delayed duplicate dispatcher was stopped before it could fire.

## Credential and scope controls

- Only the repository Actions secrets named `KALSHI_KEY_ID` and `KALSHI_PRIVATE_KEY` were referenced by the existing runner. No secret value was read into chat, printed, saved, committed, logged, placed in a URL, or supplied as a dispatch input.
- The workflow and script were reused unchanged. No trade cycle, order mode, production host, or non-GitHub connected app was used.
- Official references supplied by the existing script are [Kalshi API keys/signing](https://docs.kalshi.com/getting_started/api_keys) and [Get Balance](https://docs.kalshi.com/api-reference/portfolio/get-balance). They were **not independently refetched** in this session; no new official-value claim is based on them.

## Local fail-closed checks — not a remote diagnosis

On the executed head, static AST inspection found only `requests.get`; the workflow referenced the two named secrets, had no dispatch credential inputs, and contained no demo-order opt-in. With both secrets absent in a temporary directory, the script exited `1`, wrote `auth_ok=false` and `orders_placed=0`, and made no network attempt. These checks validate fail-closed behavior only; they do **not** explain the hosted failure.

The pre-rebase full local suite on `2027757` passed **854 tests, 4 skipped, and 15 subtests**. On earlier rebased code head `f47dbcc4753213e56d9a3efc6c055958d62eed8a` with only the c115 evidence/board edits added, it passed **868 tests, 4 skipped, and 15 subtests**, and `check-site` returned `ok=true` (**37 pages, 32/32 data files, 160 internal links, 18 data links, 0 secret hits, 23 ledger entries, 10 preregistrations, gate honesty true**). Those are historical point-in-time results, not a green result for the final head.

On the exact then-pushed head `435b309938059ba52348791e7fc77d13890db77b`, the reproduced result was **878 passed, 5 skipped, 1 failed, 15 subtests passed**. The failure was `tests/test_time_price_robustness.py::test_document_declares_its_data_class_and_inputs`: `docs/data/time_price_robustness.json` pinned `data/marketlab/resolutions.json` at SHA-256 `2abf4ebc…c25b590`, while the committed input was `477b84c4…4382c62`. Remote push run [50410540785](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410540785) and pull-request run [50410543401](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410543401) both failed in the unit-test step. This input/document pair belonged to the time–price owners; c115 did not overwrite it, and PR #188 remained unmerged at that point.

**Owner-fix resolution:** [PR #200](https://github.com/itchywonton558-del/Zencoryx3/pull/200) merged the robustness rebuild at commit [`890b856`](https://github.com/itchywonton558-del/Zencoryx3/commit/890b856000310975122e900c6e194651660e5cd8). After rebasing c115 onto current `main`, the formerly failing test passes and both input hashes match. Rebased code head `5a42879` passed **899 tests, 4 skipped, and 15 subtests**; `check-site` returned `ok=true` with **38 pages, 33/33 data files, 162 internal links, 18 data links, 0 secret hits, 23 ledger entries, 10 preregistrations, and gate honesty true**. Exact-pushed-head GitHub Checks were the merge gate; the confirmed result is recorded below.

## Merge close-out

Tested head `0b8138b647a1dbea973a09c665a78b63a1046b2d` passed both required GitHub runs: [push 50412993730](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50412993730) and [pull request 50412997649](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50412997649). PR #188 merged at `2026-12-18T23:51:02Z` as [`e9a0371f2b5602b258cb834d13692a55b8c6a570`](https://github.com/itchywonton558-del/Zencoryx3/commit/e9a0371f2b5602b258cb834d13692a55b8c6a570). Sources: [PR #188](https://github.com/itchywonton558-del/Zencoryx3/pull/188) · [merge commit](https://github.com/itchywonton558-del/Zencoryx3/commit/e9a0371f2b5602b258cb834d13692a55b8c6a570).

The exact merge Pages run [50413523467](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50413523467) was cancelled by higher-priority Pages concurrency, not by a test failure. Descendant run [50413666230](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50413666230) for `d69464b9570d092167f1347a5c4ba7664dccb9b7` contains the merge but was queued when this close-out was written. **Deployment and live content are not yet verified for this merge.** The merge did not authorize orders or strategy promotion.

## Strategy gate and decision

The current authoritative artifacts remain **NO BET / NOT CERTIFIED**: `trading_authorized=false`, `publishable_as_bet=false`, `strategy_promotion=not_implemented`, and `certification=not_certified`. The recorded replay contains 4 strategies, 2,241 simulated positions, 278 graded and 1,963 open positions, net **-2,265.85¢**, ROI **-0.120186**, with zero promising or robust strategies. Sources: [recorded replay](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/marketlab/report.json) and [robustness decision](https://github.com/itchywonton558-del/Zencoryx3/blob/main/research_validation/arena_03c44f2c/results/robustness.json).

These are simulated fills on recorded demo prices, not an executable track record. The c115 branch authentication failure and these strategy gates block any c115 demo order. The later successful `main` auth run does not satisfy or promote any strategy gate. No fill, execution P&L, or profitability is claimed.

## Point-in-time GitHub Pages evidence

- The exact PR #183 Pages run `50407876585` was previously cancelled. Descendant run [50408087971](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50408087971) for `9b50ba101fe96cf709d64657b841016254912457` later succeeded.
- A later Pages run [50410186326](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410186326) for `816c369dd8ddfadb6f64bb5d25226c0ceeacd3f8` passed tests, build, and its first deploy step. GitHub deployment `8677382013` for that SHA reached **success** at `2026-12-18T23:28:09Z`, then **inactive** at `23:29:32Z` when superseded. Sources: [Pages run](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410186326) · [deployment status API](https://api.github.com/repos/itchywonton558-del/Zencoryx3/deployments/8677382013/statuses).
- Hosted probe [50410471264](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410471264) started immediately after that Pages run and completed **success** at `23:28:27Z`. The workflow checks out `github.event.workflow_run.head_sha`; the probe run's **own** `head_sha=720c06b…` is not treated as deployed-SHA proof. The trigger timeline and checkout rule bind this observation to the successful `816c369` Pages run; the raw step log was unavailable.
- An offline archive of `816c369` passes `tools/pages_probe.py` self-test with **200 expected files**, including `site/arena-03c44f2c-review.html`. The hosted probe's exit-0 contract requires no file/marker failures and at least 50 files. Thus the earlier close-out review was covered by a successful point-in-time live-content probe. The artifact/raw log still ended in storage `EOF`, so no per-file artifact was independently inspected and no artifact totals are invented.
- This is **not current-content or all-deployers-green proof**. The `816c369` deployment is inactive; separate deployment `8677414170` for non-triggering `720c06b` reports `error`; and later Pages run [50410552461](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410552461) failed at **Tests (fail closed — no deploy on red)** with all deploy steps skipped. Current live content remains unverified.

## Flagged for review / manual review links

1. **Authentication failure:** a repository administrator can inspect the [run](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332), its status artifact, and [Actions secret configuration](https://github.com/itchywonton558-del/Zencoryx3/settings/secrets/actions). This session does not request or receive secret values.
2. **Conflicting auth outcomes:** c115 run `50409955332` failed on its branch; later main run `50410219610` succeeded with identical workflow/script hashes. Review runner/secret/environment/network evidence without exposing credentials; no cause is inferred and c115 did not dispatch a duplicate retry after PR #198 claimed the same auth-check area.
3. **Exposed-key rotation:** the previously chat-exposed key remains flagged for rotation. No exposed value is reproduced here.
4. **Evidence retrieval limitation:** artifact/log storage redirects returned `EOF`; the precise c115 remote failure reason remains unknown rather than inferred.
5. **CI blocker and resolution:** the historical time–price fingerprint mismatch was resolved by owner PR #200. Exact-head GitHub push/PR checks then passed and PR #188 merged; neither the resolution nor the merge authorizes orders or strategy promotion. Merge deployment/content verification is tracked separately above.
6. **Order gate:** do not dispatch an order-capable workflow unless authentication succeeds in a fresh read-only run and the applicable frozen strategy, settlement, provenance, and robustness gates independently pass.
7. **Pages irregularity/currentness:** the successful `816c369` deployment is now inactive, a separate `720c06b` deployment reports `error`, and the later Pages run failed closed at tests. Only the point-in-time hosted probe above is claimed; current content and every deployer remain unverified.
8. **Publication boundary:** this evidence is a GitHub report/JSON artifact. Shared site navigation, generated tables, and the shared Flagged for Review feed were not edited under this session's non-overlap claim.

Machine-readable evidence: [`data/demo_exec/c115ff0d_auth_check.json`](../data/demo_exec/c115ff0d_auth_check.json).
