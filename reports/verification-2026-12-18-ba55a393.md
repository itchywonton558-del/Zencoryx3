# BA-4 read-only capture provenance audit — arena/ba55a393-zencoryx3

**Date:** 2026-12-18 (UTC)

**Status:** draft PR [#180](https://github.com/itchywonton558-del/Zencoryx3/pull/180); audit implemented and CI-tested; committed-data drift and deployment integration remain blocked.

## Scope and non-overlap

This branch adds only a standalone, manual, read-only drift audit:

- `scripts/verify_capture_dependents.py`
- `tests/test_capture_dependents.py`
- `.github/workflows/capture_dependents_audit.yml`
- this report and the BA-4 section of `COORDINATION.md`

It does **not** edit the capture or props-board writer workflows, generated JSON, strategy rules,
preregistration, prices, picks, credentials, orders, or trading behavior. The audit workflow has no
schedule and `contents: read`; it never commits or deploys. Projection and bet surfaces remain
separate.

Merged PR [#167](https://github.com/itchywonton558-del/Zencoryx3/pull/167) already owns the atomic
capture + props board + live console writer transaction. This branch does not duplicate that writer.
The earlier branch-only run `50404737736` succeeded, but it predates subsequent `main` integration and
is not evidence that the current committed documents are aligned.

## Verification performed

- Focused audit tests: **6 passed**.
- Full local Python suites at inspected base `722e1ce`, before the final rebase:
  **756 passed, 15 subtests passed** (100.44s).
- GitHub CI for code commit `9d88cc6`: runs [50406024003](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50406024003)
  and [50406042826](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50406042826) both
  **succeeded**. Documentation commit `419bc50`: run [50406457314](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50406457314)
  also **succeeded** in 2m8s. GitHub emitted a clean-rebuild annotation on the earlier run; the
  required CI job nevertheless exited successfully. The separate Vercel status remains the known
  account build-rate-limit failure.
- Workflow YAML parser check: passed.
- Test-generated timestamp changes in `data/morning/report-2026-12-17.json`,
  `docs/data/flagged.json`, `docs/data/morning_props.json`, and `docs/data/sources.json` were
  reverted; they are not part of this change.

## Live committed-data result: FAIL CLOSED (expected drift detection)

Command: `python scripts/verify_capture_dependents.py`

Observed result: exit **1**. At inspected base `ba0923f`, the reported problem was:

```text
live console source 'demo_summary' SHA-256 does not match data/demo/summary.json
```

At branch commit `491eb56`, after the later merges of PRs #164 and #179, the validator additionally
reported:

```text
live console source 'demo_trades' SHA-256 does not match data/demo/trades.jsonl
```

These are point-in-time observations; later automated demo commits can change either source.

- `docs/data/live_console.json` at the inspected snapshots: generated `2026-12-18T22:47:43Z`; its
  `demo_summary` source hash was `8b7a6ba0bea4e96f44771119da44801177031e098ee6d3c724f1d2911efc9d33`.
- `data/demo/summary.json` at inspected base `ba0923f`: generated `2026-12-18T22:54:25Z`; SHA-256
  was `be6abb19f3d642d88095731bec25bd5826fcf09396af071920ee2efea995ba4d`.
- The capture and props-board hashes matched at the inspected snapshots. The demo inputs drifted
  after the console refresh; the audit reports this rather than silently refreshing or weakening
  the gate.

**Required owner action:** the live-console and demo-writer owners must regenerate the console from
the exact committed demo summary/trades and ensure later demo-summary updates trigger the same
rebuild. Do not bypass the provenance check or publish picks from this stale state. No generated data
was changed by this branch to accomplish that owner-owned repair.

## Deployment status

During this pass the GitHub Pages API first reported `status: errored`, then later `built`, with source
`main` / `/`. The inspected run [50405437793](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50405437793)
was **cancelled**. At the `2026-12-18T22:59:38Z` observation, newer main Pages runs
[50406221103](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50406221103)
(pending) and [50406172486](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50406172486)
(in progress) had not completed. A later check showed `50406172486` succeeding while `50406221103`
was still in progress. These are point-in-time observations, not a current deployment attestation.
Therefore this branch makes **no claim of a successful final Pages deployment or live-site probe**. PR #167's CI checks passed, but its Vercel status was the pre-existing
account build-rate-limit failure; that is not a Pages deployment confirmation.

## Safety limits

No orders, trades, credentials, DraftKings prices, picks, or profitability claims were added or
verified here. The demo evidence remains insufficient-sample evidence, not real-money performance.
The chat-exposed Kalshi private key remains unused, unstored, and must be rotated/revoked.
