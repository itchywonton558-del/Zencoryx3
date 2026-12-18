# DB-05 — Demo execution dispatch records (session arena/db44294e, 2026-12-18)

Existing cycles only — no new workflows, no key material in any dispatch input
(standing rule L-02; chat-exposed Kalshi key untouched). Each record is verbatim
from the Actions run; failures are recorded as-is (fail-closed).

| # | Workflow | Dispatch inputs | Run ID | Conclusion | Result commit on main |
|---|---|---|---|---|---|
| 1 | `demo_trades.yml` | `mode=observe` | [50409999203](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409999203) | **success** | `5d08842` `demo trades: 2026-12-18T23:26Z pass [skip ci]` |
| 2 | `demo_cycle.yml` | `engine=jumpfade`, `mode=dry` | [50410002878](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410002878) | **failure** (step 8 "Commit outputs") | none — fail-closed, nothing pushed |
| 3 | `marketlab.yml` | (none — workflow has no inputs) | [50410006743](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410006743) | **success** | `9c190dc` `data: marketlab replay 2026-12-18T23:26Z [skip ci]` |

## Verbatim outputs

### 1. demo_trades — observe (keyless public pass)
```
- mode=observe { "observed_at": "2026-12-18T23:25:42Z", "rows": 2023, "changed": 37, "truncated": true}
```
Steps: all success (Install → Offline unit tests (fail closed) → Run demo trade pass → Commit outputs).
Commit `5d08842` touched `data/demo/portfolio.json`, `data/demo/probe.json`.

### 2. demo_cycle — jumpfade dry (fail-closed failure)
```
X Process completed with exit code 1.
X rebase conflict; local outputs preserved, nothing pushed
```
Failing step: **8 "Commit outputs"**. The dry-run computation itself completed; the
cycle could not rebase its outputs onto main (contention: main advanced ~1 commit/min
across parallel sessions) and correctly pushed nothing. Local outputs preserved on the
runner; nothing corrupted upstream. **Not a strategy signal** — an infrastructure
contention failure, flagged for retry.

### 3. marketlab — recorded-market replay (read-only GETs)
Steps all success, including:
```
Frozen specs still verify (tamper check)
Testbed tests (offline, synthetic fixtures)
Backfill public history + replay + report (read-only GETs)
Commit refreshed report (no loops, no credentials)
```
Commit `9c190dc` refreshed `data/marketlab/backfill_status.json` + candlestick JSONLs.

## Manual review queue (DB-05)
- Retry `demo_cycle` jumpfade-dry when push contention is lower; record as a second
  attempt under this namespace (do not overwrite the failure record).
- The failure pattern (rebase conflict at "Commit outputs") is recurring repo-wide
  under parallel-session load — consider `pull --rebase --autostash` style retries in
  the workflow itself (workflow edit is NOT this session's scope; log a request instead).
