# BA-4 read-only capture provenance audit — arena/ba55a393-zencoryx3

**Date:** 2026-12-18 (UTC)

**Status:** audit implemented and tested; committed-data drift and deployment integration remain blocked.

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
- Full local Python suites on the current branch after rebasing onto the then-current `main`:
  **756 passed, 15 subtests passed** (100.44s).
- Workflow YAML parser check: passed.
- Test-generated timestamp changes in `data/morning/report-2026-12-17.json`,
  `docs/data/flagged.json`, `docs/data/morning_props.json`, and `docs/data/sources.json` were
  reverted; they are not part of this change.

## Live committed-data result: FAIL CLOSED (expected drift detection)

Command: `python scripts/verify_capture_dependents.py`

Observed result: exit **1**, with exactly:

```text
live console source 'demo_summary' SHA-256 does not match data/demo/summary.json
```

At the inspected commits:

- `docs/data/live_console.json`: generated `2026-12-18T22:47:43Z`; its `demo_summary` source hash is
  `8b7a6ba0bea4e96f44771119da44801177031e098ee6d3c724f1d2911efc9d33`.
- `data/demo/summary.json`: generated `2026-12-18T22:53:24Z`; current SHA-256 is
  `972edae00cfd74579f9d707f9df37a22bf7a0a81d66999f9ed527d158a807c08`.
- The capture, props-board, and demo-trades source hashes matched; the demo-summary hash did not.
- The mismatch is caused by an independent demo-trades commit after the console refresh. The audit
  reports it rather than silently refreshing or weakening the gate.

**Required owner action:** the live-console and demo-writer owners must regenerate the console from
the exact committed demo summary/trades and ensure later demo-summary updates trigger the same
rebuild. Do not bypass the provenance check or publish picks from this stale state. No generated data
was changed by this branch to accomplish that owner-owned repair.

## Deployment status

GitHub Pages API reported `status: errored` during this check, with source `main` / `/`. The most
recent inspected Pages run, [50405437793](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50405437793),
was **cancelled**, not successful. Therefore this branch makes **no claim of a successful Pages
deployment or live-site probe**. PR #167's CI checks passed, but its Vercel status was the pre-existing
account build-rate-limit failure; that is not a Pages deployment confirmation.

## Safety limits

No orders, trades, credentials, DraftKings prices, picks, or profitability claims were added or
verified here. The demo evidence remains insufficient-sample evidence, not real-money performance.
The chat-exposed Kalshi private key remains unused, unstored, and must be rotated/revoked.
