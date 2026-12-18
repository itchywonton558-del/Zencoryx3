# Kalshi public price/depth integrity review

- **Session:** `arena-862c6d26`
- **Code head reviewed:** `7253bdc09e681b412cb4e5820511a6b18c6c81f0`
- **Integration head at this update:** `8aae6c78b8f70af5d1dd9077325e74a904c33742`
- **Evidence generated:** 2026-12-18T23:28:12Z
- **Status:** implementation and local verification complete; the owner’s PR #200 hash repair is merged and the previously failing focused test now passes. Exact-head full CI, fresh live capture, integration, and Pages verification remain pending.

## Executive summary

The public collector and tracker no longer manufacture missing prices or depth. Official last trades, explicitly derived two-sided midpoints, observed zero depth, API no-quote sentinels, and missing/invalid fields are now distinct. Incomplete captures and malformed local history fail before replacing the prior live payload.

This is a data-integrity repair, not a strategy result. **No profitability, fill, settlement, or authenticated-performance claim is established. No orders were placed by this session.**

The existing `docs/data/live/markets.json` snapshot was **not** rewritten: raw official responses are needed to determine which legacy values were actual observations. It remains flagged `LEGACY-UNVERIFIED` until a fresh fail-closed GitHub-hosted capture regenerates it.

## Exact evidence counts

Machine-readable inputs, outputs, hashes, and limitations are in [`data/review/862c6d26/integrity-evidence.json`](../../data/review/862c6d26/integrity-evidence.json).

### Local arithmetic fixture — not live market evidence

Five official-shaped fixtures exercise 11 parsed fields per row (55 field statuses total).

| Classification | Count | Meaning |
|---|---:|---|
| Live-exchange-verified fields | **0** | No live endpoint was fetched in this session. |
| Locally observed fixture fields | **48** | Parsed from explicit test input; not live verification. |
| Missing fixture fields | **2** | Null and flagged unverified. |
| Invalid fixture fields | **2** | Null and flagged unverified. |
| API no-quote sentinels | **3** | Null with `no_quote`, not mislabeled as invalid. |
| Charted / uncharted fixture rows | **4 / 1** | The one-sided row without a trade is not charted. |
| Derived midpoints | **1** | Labeled `(yes_bid + yes_ask) / 2`; not a trade. |
| Incomplete books | **3** | Not totaled as zero liquidity. |

### Legacy published snapshot — read-only review flags

Audited file: `docs/data/live/markets.json`, generated `2026-12-17T23:59:27Z`, SHA-256 `e17094261af0e0d6c8205dbc01d0f59fd3f4f50c813c084cb5ca7bff03326f06`.

| Review measure | Count |
|---|---:|
| Legacy markets / price points | **200 / 200** |
| Markets missing a price-basis label | **200** |
| Points missing a price-basis label | **200** |
| Markets missing a row-level capture source | **200** |
| Markets missing an official market URL | **200** |
| Markets containing 100-contract values requiring raw-response review | **32** |
| Markets with equal best-bid/best-ask sizes requiring raw-response review | **200** |

A 100-contract or equal-size value is a **review flag, not proof by itself of fabrication**. The old implementation made those values suspect; only raw official responses can classify each historical value definitively.

## Changes

### Collector — `pipeline/collectors/kalshi_live.py`

- Parses official `_dollars` and `_size_fp` fields with `observed`, `missing`, `invalid`, and `no_quote` statuses.
- Preserves numeric zero depth as zero; never substitutes 100 contracts or reuses ask size as bid size.
- Keeps official last trades separate from derived midpoints. One-sided quotes without a last trade remain in state/history but are not charted.
- Rejects pre-schema-v2 state for chart/jump reuse and suppresses jumps across different price bases.
- Emits row-level capture sources, official market-review URLs, field statuses, and quality counts.
- Records provenance for every page and fails closed on incomplete pagination, empty captures, duplicate tickers, malformed JSONL/state, or absence of a defensible reference price.

### Tracker — `docs/assets/js/live.js`

- Displays missing depth and incomplete liquidity as `—`, while true zero depth remains `0` / `$0`.
- Labels last trades, derived midpoints, snapshot asks, and simulated prices distinctly.
- Filters invalid points and creates jump markers only between matching price bases.
- Shows unverified fields and an official market-record manual-review link.
- Applies depth-only polling updates and does not inherit stale provenance/basis when new fields are absent.

### Tests — `tests/test_kalshi_live.py`, `tools/assert_kalshi_tracker.mjs`

Adversarial cases cover the former ±$0.01 substitution, 100-contract default, ask-size reuse, zero-versus-null handling, invalid numbers, legacy-history reuse, cross-basis jumps, pagination truncation, malformed history, empty/duplicate captures, and depth-only ticks. The headless browser fixture exercises the actual page JavaScript.

## Verification

| Check | Result |
|---|---|
| Collector tests | **22 passed** |
| Current-head focused collector + tracker Python tests | **32 passed** |
| Capture regression tests | **7 passed** |
| Full Python suites on the pre-rebase, code-identical worktree | **881 passed; 15 subtests passed** |
| Previous integration head `818ff71`, unmodified full suite | **897 passed; 1 skipped; 15 subtests passed; 1 external-scope failure** |
| Same previous head with only the known external hash assertion deselected | **897 passed; 1 skipped; 1 deselected; 15 subtests passed** |
| Rebased head `8aae6c7`, previously failing test + claimed focused suites | **33 passed**; full unmodified suite and CI pending |
| Remaining local CI battery | **Passed**: relay, preregistrations, builds, falsification, 112 unittest tests, compile/ledger/site checks, 37/37 pages, tracker, and browser ledger |
| Headless tracker integrity guard | **Return 0; 59 `ok` assertions** |
| Site check | **36 pages; 153 internal links; 31/31 JSON; 0 secret hits; 23 ledger entries; 10 preregistrations verified** |
| Kalshi page smoke | **Rendered cleanly** |
| JavaScript syntax / Python compile / `git diff --check` | **Passed** |
| Current-head GitHub CI | Previous heads failed on REQ-862-01; the rebased `8aae6c7` head is **pending** |

Generated timestamp drift outside the claimed scope was reverted. Full current-head CI remains required before integration; neither the earlier full-suite result nor the one-assertion diagnostic is represented as green CI.

### Cross-scope integration blocker

On the exact integration head and current `main`, `docs/data/time_price_robustness.json` expects `data/marketlab/resolutions.json` SHA-256 `2abf4ebc270d926fe536f5fe76d75de78b699e262773be5b5d5cffe30c25b590`, while the committed resolutions file hashes to `477b84c4bd88ce7eb487bbd2356aa9ecf6df37b99425c01a96a080f744382c62`. The failing assertion is owned by `arena/68a699b8`; PR #193 owns the rebuilt JSON. Those owners were active, so this session logged REQ-862-01 and did not edit their files.

PR #193's required check subsequently passed, and its rebuilt document was independently hash-checked here: both tick and resolutions fingerprints match. The owning session then merged **PR #200** at merge commit `3d9acd6e4896c67cac8771e0c2c199442a0ac6d8`; its required check passed in [run 50411343814](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50411343814). Current `main` now matches both input hashes. PR #197 was rebased onto that repair, and the previously failing assertion plus the claimed focused suites pass **33/33**. Exact-head full CI is still required.

## Sources and manual-review register

- [Official public demo markets endpoint](https://demo-api.kalshi.co/trade-api/v2/markets?status=open) — manual-review link; **not fetched this session**.
- [Official demo API base used by the existing sports capture](https://external-api.demo.kalshi.co/trade-api/v2) — manual-review link; **not fetched this session**.
- [`docs/data/kalshi_sports.json`](../../docs/data/kalshi_sports.json) — existing point-in-time repository capture; not regenerated here.
- [`docs/data/live/markets.json`](../../docs/data/live/markets.json) — legacy snapshot audited read-only; not regenerated here.

No official league, DraftKings, or other external value was imported or inferred for this repair.

## Connected-tool limitations

Under the standing **GitHub-only** instruction, Google Docs, Drive, Sheets, Slides, Linear, Notion, Supabase, and Vercel were not used. No values were imported from those apps. Official endpoints and any future cross-platform publishing remain manual-review/GitHub-hosted work, not silently connected-tool claims.

## Authentication and trading boundary

- **Authentication outcome: succeeded** in protected read-only [run 50410598299](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50410598299).
- **Orders placed by this session: 0.**

## Flagged for review / remaining gates

1. Regenerate the legacy feed from a fresh, complete, provenance-stamped public capture; do not hand-edit historical values.
2. Review the 32 legacy 100-contract flags and 200 equal-size flags against raw responses before reclassifying them.
3. Require current-head CI, integration checks, and verified Pages deployment before calling the repair published.
4. Keep simulated, local-arithmetic, and any future authenticated demo results separate. This review establishes none of their profitability.
