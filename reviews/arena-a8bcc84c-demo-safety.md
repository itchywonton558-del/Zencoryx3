# Demo-trading safety and evidence audit — 2026-12-18

**Decision: keep sports picks blocked; do not enable another order cycle until the credential and evidence gates are satisfied.** This is a repository/code and GitHub-metadata review, not an external account audit. No Kalshi API request, secret read, credential use, or order dispatch was performed in this session.

## Executive findings

| Finding | Observed evidence | Status | Manual-review source |
|---|---|---|---|
| Latest `Demo trades (Kalshi demo exchange)` run reviewed | GitHub run `50214228491`, event `push`, branch `main`, concluded `success`; all listed job steps succeeded. | Verified from GitHub run metadata; the runner log endpoint could not be fetched in this sandbox. A push run defaults to settlement, so success is not evidence of a new order. | [Run 50214228491](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50214228491) |
| What that automation mode does | `.github/workflows/demo_trades.yml` defaults missing `inputs.mode` to `settle`; push and hourly schedule runs therefore call settle, not the order-entry `cycle`. `cycle` is available only as a manual dispatch choice in this workflow. | Verified from committed workflow text. | [Workflow source](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/demo_trades.yml) |
| Latest committed run summary at final review | `generated_at=2026-12-18T03:04:23Z`; `data_class=OBSERVED`; public probe says reachable / HTTP 200 but `auth_ok=false`; 72 trades in the report, 4 settled, 3 won, 10 rejected, 0 open, net settled P&L `$0.14`; gate says `insufficient sample (4/200)`. | Values copied from the committed summary, not independently re-queried from Kalshi. The account balance and authenticated reconciliation are absent from this summary. | [Committed summary](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/demo/summary.json) · [Demo report](https://github.com/itchywonton558-del/Zencoryx3/blob/main/reports/demo/README.md) |
| Strategy/scope mismatch | `kalshi_jump_reversion_v2` fades a 10¢ last-trade move on Kalshi markets. It is not a DraftKings player-prop price comparison, and the recorded Kalshi topics are not an audited NBA/NFL/NCAA prop portfolio. | Confirmed from the frozen strategy file and runner source; do not present these results as sports-prop performance. | [Frozen strategy](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/strategies/kalshi_jump_reversion_v2.json) |
| Current live-entry boundary | The workflow sources credentials from GitHub Actions secrets; its `cycle` path requires a private key and enables the mutation flag. The Python runner additionally requires both key ID and private key, a signer, and an explicit non-dry cycle. | Source-level behavior reviewed. Secret values were not inspected, and this session did not dispatch a live cycle. | [Workflow source](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/demo_trades.yml) · [Runner source](https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/demo_trade_run.py) |
| Separate relay dry-run | Run `50212894894` (`workflow_dispatch`, mode `dry`) returned HTTP 200. Its committed output reports the demo relay had credentials configured, balance/positions/orders reads returned 200, `signal_present=false`, `candidates=[]`, `ordered=null`, and `orders_tracked=0`; all three DraftKings event fetch attempts returned HTTP 429. | The dry-run artifact is recorded, not independently re-queried. It placed no order and did not verify DraftKings prices. | [Run 50212894894](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50212894894) · [Captured output](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/demo_exec/e6a93597_dispatch_50212894894.json) |
| Exposed credential | The private key supplied in the project request is compromised by disclosure. It was not used or copied into this audit. | Requires owner-side revocation/rotation. No replacement secret was requested or provisioned. | [Kalshi API key documentation](https://docs.kalshi.com/getting_started/api_keys) |

## Verification performed

1. Read the current branch's workflow `.github/workflows/demo_trades.yml`, the runner entrypoint in `scripts/demo_trade_run.py`, existing credential regression tests, the frozen strategy JSON, and the committed demo summary/report.
2. Queried GitHub run metadata for `50214228491`; confirmed `push` event, `main`, `success`, and the listed job steps. The artifact now present in the repository is timestamped `2026-12-18T03:04:23Z`. Attempted `gh run view 50213287560 --log`; GitHub's runner-log download host returned EOF in this sandbox, so no runner log or runner-side output was independently read.
3. Compared source-level mode behavior with the run trigger: on a push/schedule the expression resolves to `settle`; there is no basis to describe that run as an order-entry cycle.
4. Added static regression tests to pin the automatic-settlement/manual-cycle distinction and its credential/mutation guard. These tests inspect repository text only and never read credentials or contact the exchange.
5. Did not claim any official sports schedule, DraftKings line, Kalshi fill, or settlement was independently re-verified in this session. The listed public documentation links are manual-review references, not proof of current endpoint behavior.

## Risks and gaps that remain

- **No autonomous entry loop:** the automated push/hourly path is settlement-only. A separate manually dispatched cycle is the order-entry path; it can place demo orders if the required secrets and switches are configured. This is an intentional safer posture, not a verified end-to-end automated betting system.
- **No validated sports-prop edge:** there are no current verified DraftKings player prices and no eligible prop picks. Kalshi exchange-price movement cannot substitute for a DK player-prop line.
- **Tiny, mixed-scope account evidence:** the latest artifact's own gate requires 200 settled observations and records four; the `$0.14` figure is a very small reported demo result, not a robust profit signal. It is not a confidence interval, a strategy leaderboard win, or a forecast.
- **Current authentication gap:** the snapshot says `auth_ok=false`, so current account balance/positions are not confirmed by the latest recorded run. Historical order IDs in a committed report are not sufficient for independent fill verification.
- **Secret incident:** do not reuse the pasted private key. Revoke it in Kalshi and only then provision a new demo-only key through a protected GitHub secret or private backend. Never store a replacement in Git, a workflow input, or the public Pages site.
- **External verification boundary:** outbound access in this environment permits GitHub/package hosts only. No Kalshi, DraftKings, league, or NCAA endpoint was fetched by this audit.

## Recommended next gates

1. Keep the BET/picks surface at zero until official schedules/results, player logs, injuries, and authorized DraftKings quotes have provenance, timestamps, hashes, and freshness checks.
2. Rotate the exposed credential outside this repository, then confirm the account is demo-only and least-privileged. Keep automatic live-entry disabled until key rotation and order/fill reconciliation are independently verified.
3. If a future demo-cycle is run, archive the dispatch input mode and runner output, reconcile orders/fills/positions through authenticated read endpoints, and retain idempotency and exposure caps. Treat all results as demo-only.
4. Evaluate only a preregistered strategy with real timestamped market inputs, fee/slippage-aware execution, chronological holdouts, and robustness against multiple testing. Do not optimize on this 4-settlement sample.

## Primary repository paths

- `.github/workflows/demo_trades.yml` — schedule, dispatch modes, secret mapping, and commit logic.
- `scripts/demo_trade_run.py` — client construction, required credentials, and cycle execution.
- `data/demo/summary.json` — latest committed aggregate report.
- `reports/demo/README.md` — trade-level report.
- `data/strategies/kalshi_jump_reversion_v2.json` — frozen strategy specification.
