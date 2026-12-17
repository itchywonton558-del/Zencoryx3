# Session review — residual demo-trading path

**Date:** 2026-12-17 (UTC)  
**Branch:** `arena/99c01f94-zencoryx3`  
**Scope:** scheduled workflow and legacy `src/paper/trader` path. This is a code-path audit, not an external sports-data or Kalshi API verification.

## Executive summary

A merged safety change blocks `scripts/run_pipeline.py --mode live` from using its synthetic player data (PR [#29](https://github.com/itchywonton558-del/Zencoryx3/pull/29)). A separate path remained: `src.paper.trader.run_pass` constructed its slate using `src.data.fixtures` in every mode, while `execute` could call the API client's order method. The scheduled `daily.yml` supplied secrets and invoked that trader. I made the residual path fail closed and changed the schedule to a credential-free local rehearsal. No real Kalshi request or order was made in this session.

## Findings and evidence

| Finding | Verified observation | Source |
|---|---|---|
| Synthetic inputs were not mode-separated in the legacy trader | At the audited base commit, `run_pass` created both historical and current rows with `fixtures.generate`; it did not switch to an official feed for `LIVE_DEMO`. | [Trader at audited base `94c7ab3`](https://github.com/itchywonton558-del/Zencoryx3/blob/94c7ab3/src/paper/trader.py) |
| Order placement was reachable from that path | Before this change, `execute` reached `client.place_order` after reading a market and book; the data-mode label did not itself prevent the call. | [Trader at audited base `94c7ab3`](https://github.com/itchywonton558-del/Zencoryx3/blob/94c7ab3/src/paper/trader.py) |
| Scheduled workflow carried credentials into the fixture-backed command | The prior `daily.yml` bound repository secrets and invoked `python -m src.paper.trader`; its key-id variable name did not match the trader's `KALSHI_KEY_ID` lookup. It also referred to absent `scripts/run_backtest.py`. This audit did not claim that the scheduled workflow had run successfully or sent orders. | [Daily workflow at audited base `94c7ab3`](https://github.com/itchywonton558-del/Zencoryx3/blob/94c7ab3/.github/workflows/daily.yml) · [scripts directory at audited base `94c7ab3`](https://github.com/itchywonton558-del/Zencoryx3/tree/94c7ab3/scripts) |
| Live-demo evidence is still missing | No official sports payload, verified DraftKings quote, Kalshi API acceptance, or account fill was tested in this session. | [Project limitations](https://github.com/itchywonton558-del/Zencoryx3/blob/main/LIMITATIONS.md) |
| Credential rotation remains outstanding | A private key was disclosed in the conversation history. It is not copied into this report or the code change; rotate/revoke it before future credentialed use. | [Flagged-for-review source](https://github.com/itchywonton558-del/Zencoryx3/blob/main/pipeline/build/build_site.py) |

## Changes made

- `src/paper/trader.py` rejects `LIVE_DEMO` before client construction or key reads because this code path still uses synthetic fixtures.
- `SIMULATED` execution is restricted to literal loopback targets (`localhost`, `127.0.0.1`, or `::1`). The guard also runs inside `execute`, protecting direct callers that bypass `run_pass`.
- `.github/workflows/daily.yml` now runs preregistration checks, the local simulated lab/paper rehearsal, and site checks only. It has read-only repository permissions, receives no exchange secrets, does not call the order-capable legacy trader, and uploads evidence as a GitHub Actions artifact instead of pushing directly to `main`.
- Regression tests cover live-mode refusal before client creation/key reads, remote-target refusal in simulated mode, the direct-execution guard, loopback parsing, and the workflow's no-secrets/no-remote-trader contract.

## Verification performed

| Check | Result | Source / evidence |
|---|---|---|
| Focused trader/safety tests | 9 passed, including the workflow static-contract test. | [Tests](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/99c01f94-zencoryx3/tests/test_paper_trader.py) |
| Full Python suite (`pytest tests/ python/tests -q`) | 258 passed. | [CI workflow](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/99c01f94-zencoryx3/.github/workflows/ci.yml) |
| CLI remote-target refusal (`SIMULATED` with the demo host as target) | Exited 2 with the explicit loopback-only error; no API call. | [Trader guard](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/99c01f94-zencoryx3/src/paper/trader.py) |
| Workflow YAML + static safety assertions | YAML parsed; no `secrets.*`, `src.paper.trader`, `scripts/run_backtest.py`, or `git push`. A permanent test enforces the contract. | [Daily workflow](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/99c01f94-zencoryx3/.github/workflows/daily.yml) · [Test](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/99c01f94-zencoryx3/tests/test_paper_trader.py) |
| Pipeline rehearsal | preregistration check, simulated lab, simulated paper run, evidence-gated build, `check-site`, `python/site_check.py`, and `python/tests/test_all.py` passed. Rehearsal outputs were restored rather than committed as fresh sports data. | [CLI](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/99c01f94-zencoryx3/pipeline/cli.py) · [Site checker](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/99c01f94-zencoryx3/python/site_check.py) |
| External verification / demo trading | Not performed. No external data is claimed verified; no Kalshi request or order was sent. | [Limitations record](https://github.com/itchywonton558-del/Zencoryx3/blob/main/LIMITATIONS.md) |

## Manual review / remaining gates

1. Revoke/rotate the exposed demo key and store any replacement only in GitHub Actions secrets or another approved secret store. Do not restore it to the legacy daily workflow.
2. Implement an official-source adapter that supplies fresh schedules, injury reports, player logs, finals, and licensed DraftKings prices with retrieval time, payload hash, and provenance. Keep picks empty until the gates pass.
3. Keep `LIVE_DEMO` disabled in this legacy trader until the input source is verified end-to-end, settlement rules are checked, and a separately reviewed demo-only execution path is accepted by Kalshi.
4. The current site already records missing verified sources, the disclosed-key issue, and parallel implementations. The final integration session should add a direct flag for this specific legacy execution path if it remains useful after the fail-closed fix; this session did not edit shared generated site data or navigation.
