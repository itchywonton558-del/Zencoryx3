# c115ff0d — read-only Kalshi demo authentication evidence

> **Result: AUTHENTICATION DID NOT SUCCEED.** The GitHub-hosted signed balance step failed. The failure cause is **not determined** from the retrievable evidence. No order-capable workflow was dispatched and this session placed no orders. This is not evidence of profitability, strategy promotion, or a verified account ledger.

## Runner result

| Item | Verified result | Source |
|---|---|---|
| Workflow | `Kalshi demo auth check (read-only)`, manually dispatched | [GitHub Actions run 50409955332](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332) |
| Executed head | `20277571c66381eba4776405c3dc884c7d0df887` (pre-rebase claim head) | [Run metadata](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332) |
| Timing | Created `2026-12-18T23:24:20Z`; completed `2026-12-18T23:25:05Z` | [Run metadata](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332) |
| Outcome | `completed` / `failure`; job `155533655903` failed at **Read-only authentication check** | [GitHub job](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332/job/155533655903) |
| Authentication | **Did not succeed** | [Failed authentication step](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332/job/155533655903) |
| Failure cause | **Not determined.** Artifact and raw-log storage downloads ended with transport `EOF`; missing secrets, invalid credentials, and network failure are not distinguished. | [Status artifact metadata](https://api.github.com/repos/itchywonton558-del/Zencoryx3/actions/artifacts/17276797805) |
| Request contract | One signed Ed25519 demo `GET /trade-api/v2/portfolio/balance`; no order endpoint appears in the reused script | [Workflow](https://github.com/itchywonton558-del/Zencoryx3/blob/20277571c66381eba4776405c3dc884c7d0df887/.github/workflows/kalshi_auth_check.yml) · [script](https://github.com/itchywonton558-del/Zencoryx3/blob/20277571c66381eba4776405c3dc884c7d0df887/scripts/kalshi_auth_check.py) |
| Orders | No order-capable workflow dispatched by c115; zero orders placed by c115. No independent shared-account ledger audit was performed. | [GET-only script](https://github.com/itchywonton558-del/Zencoryx3/blob/20277571c66381eba4776405c3dc884c7d0df887/scripts/kalshi_auth_check.py) |

The first dispatch attempt was rejected by GitHub's shared Actions rate limit and ran nothing. The accepted run above was the only c115 workflow execution; a delayed duplicate dispatcher was stopped before it could fire.

## Credential and scope controls

- Only the repository Actions secrets named `KALSHI_KEY_ID` and `KALSHI_PRIVATE_KEY` were referenced by the existing runner. No secret value was read into chat, printed, saved, committed, logged, placed in a URL, or supplied as a dispatch input.
- The workflow and script were reused unchanged. No trade cycle, order mode, production host, or non-GitHub connected app was used.
- Official references supplied by the existing script are [Kalshi API keys/signing](https://docs.kalshi.com/getting_started/api_keys) and [Get Balance](https://docs.kalshi.com/api-reference/portfolio/get-balance). They were **not independently refetched** in this session; no new official-value claim is based on them.

## Local fail-closed checks — not a remote diagnosis

On the executed head, static AST inspection found only `requests.get`; the workflow referenced the two named secrets, had no dispatch credential inputs, and contained no demo-order opt-in. With both secrets absent in a temporary directory, the script exited `1`, wrote `auth_ok=false` and `orders_placed=0`, and made no network attempt. These checks validate fail-closed behavior only; they do **not** explain the hosted failure.

The pre-rebase full local suite on `2027757` passed **854 tests, 4 skipped, and 15 subtests**. On rebased code head `f47dbcc4753213e56d9a3efc6c055958d62eed8a` with only the c115 evidence/board edits added, the full local suite passed **868 tests, 4 skipped, and 15 subtests**. `python -m pipeline.cli check-site` returned `ok=true`: **37 pages, 32/32 data files parsed, 160 internal links, 18 data links, 0 secret-scan hits, 23 ledger entries, 10 verified preregistrations, and gate honesty true**. Test-generated changes to shared files were restored and not committed. Fresh GitHub Checks on the final pushed head remain the release gate.

## Strategy gate and decision

The current authoritative artifacts remain **NO BET / NOT CERTIFIED**: `trading_authorized=false`, `publishable_as_bet=false`, `strategy_promotion=not_implemented`, and `certification=not_certified`. The recorded replay contains 4 strategies, 2,241 simulated positions, 278 graded and 1,963 open positions, net **-2,265.85¢**, ROI **-0.120186**, with zero promising or robust strategies. Sources: [recorded replay](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/marketlab/report.json) and [robustness decision](https://github.com/itchywonton558-del/Zencoryx3/blob/main/research_validation/arena_03c44f2c/results/robustness.json).

These are simulated fills on recorded demo prices, not an executable track record. Together with this session's failed authentication, they block any c115 demo order. No fill, execution P&L, or profitability is claimed.

## Flagged for review / manual review links

1. **Authentication failure:** a repository administrator can inspect the [run](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409955332), its status artifact, and [Actions secret configuration](https://github.com/itchywonton558-del/Zencoryx3/settings/secrets/actions). This session does not request or receive secret values.
2. **Exposed-key rotation:** the previously chat-exposed key remains flagged for rotation. No exposed value is reproduced here.
3. **Evidence retrieval limitation:** artifact/log storage redirects returned `EOF`; the precise remote failure reason remains unknown rather than inferred.
4. **Order gate:** do not dispatch an order-capable workflow unless authentication succeeds in a fresh read-only run and the applicable frozen strategy, settlement, provenance, and robustness gates independently pass.
5. **Publication boundary:** this evidence is a GitHub report/JSON artifact. Shared site navigation, generated tables, and the shared Flagged for Review feed were not edited under this session's non-overlap claim.

Machine-readable evidence: [`data/demo_exec/c115ff0d_auth_check.json`](../data/demo_exec/c115ff0d_auth_check.json).
