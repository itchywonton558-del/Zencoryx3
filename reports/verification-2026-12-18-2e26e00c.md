# Verification report — arena/2e26e00c-zencoryx3 (2026-12-18)

## Scope and status

This session repaired the props evidence pipeline and the derived live-console publication
path. The implementation covers tasks 2E-1 through 2E-4 and the deterministic NBA fixture
fix (2E-6). Task 2E-5 is this report. The branch initially used `main` commit
`12293012372c2f924d61cffe1bd3315cf276dfb4`; `origin/main` commit `202d608` was merged into the
fixed branch before this checkpoint, and the complete suite was rerun green afterward.

**Integration status at the time of this report: implementation verified locally; PR, merge,
and GitHub Pages deployment are not yet claimed.** No new market API request, order,
settlement, or profitability claim was made.

## Changes delivered

- `pipeline/core/streaks.py`: the observed 9-of-10 window, league base-rate diagnostic, and
  Estimator A training now use only games strictly before the market date. Missing or
  unparseable market dates fail closed instead of silently using the whole log. Training
  metadata records the cutoff, prior-only flag, training-row count, and excluded rows.
- `scripts/build_props_board.py`: added `--check-committed`, which validates the written
  board against the exact capture timestamp, data class, and SHA-256 bytes. `--check` still
  builds and validates in memory.
- `docs/assets/js/props_board.js`: projection/observed/unverified badges no longer imply an
  account-verified pick or a simulated result. The browser compares the board's capture
  metadata with the current capture and withholds rows when they differ.
- `.github/workflows/kalshi_sports.yml` and `.github/workflows/props_board.yml`: the two
  writers share a non-cancelling concurrency group. Each capture/props transaction rebuilds
  and validates the props board and live console, runs the focused tests and row audit, and
  commits capture, board, and console together. Pages render smoke checks include the console.
- `tests/test_streaks.py`, `tests/test_props_board.py`: regression coverage for slate-day and
  future exclusion, missing-date refusal, estimator cutoff, and committed capture freshness.
- `tests/test_nba_cdn.py`: the NBA fixture now uses a fixed clock; a companion test proves a
  37-hour-old schedule is still rejected. The production 36-hour freshness rule is unchanged.
- `docs/data/props_board.json` and `docs/data/live_console.json`: regenerated from the same
  committed capture and props snapshot using the existing builders.

## Committed snapshot (not a fresh fetch by this session)

- Input capture: `docs/data/kalshi_sports.json`, `data_class: LIVE`, generated
  `2026-12-18T22:17:37Z`; SHA-256
  `77a6aaa16e49408e13276360b0017dedae3c407c7744804d07eaa19200850b35`.
  The capture records 48 markets, 32 published props, 4,230 history points, 19 jumps, and
  50 resolutions; 188 of 193 recorded requests succeeded. Request errors remain in the
  capture rather than being hidden.
- Props board: `docs/data/props_board.json`, generated `2026-12-18T22:27:42Z`, surface
  `projection`; SHA-256
  `678ea5cc6d92ec4829be8d93d3832184d855f5a26c0bd43d026e41b90404a3fc`.
- Board counts: 32 rows (27 NBA, 5 NFL), 4 projection candidates, 22 below-9/10 rows, 6
  insufficient-evidence rows, 6 parlay cards, and 0 unmatched markets. All candidate rows
  have market source URLs and per-game official box-score source URLs in their evidence.
- The four candidates are Julian Champagnie 5+ points (9/10), Tre Jones 5+ points (10/10),
  Tre Jones 10+ points (10/10), and Norman Powell 10+ points (10/10). These are selection
  filters, not bets. The board's Bonferroni diagnostic currently marks two of them `fail`
  and two `pass`; a failing diagnostic is published as a flag and does not change the frozen
  S1 candidate rule.
- Live console: `docs/data/live_console.json`, generated `2026-12-18T22:28:47Z`, capture
  timestamp `2026-12-18T22:17:37Z`; it carries the same props-board timestamp and counts.
  Its source records match the capture and board SHA-256 values. It contains 48 markets,
  4,230 history points, 19 jumps, and 50 resolved markets grouped into 4 league/event topics.
  Fifteen jump/history crosschecks match and four are unavailable; no cause is inferred.

The board remains a **projection surface**. DraftKings price and edge cells are blank because
there is no verified DraftKings feed. Estimator B, the disagreement headline, and team-luck
inputs remain blank when their verified feeds are unavailable. `publishable_as_bet` is
`false`; this report does not assert a profitable strategy.

## Verification performed

- `.venv/bin/python -m pytest tests/ python/tests -q` → **704 passed, 15 subtests passed**.
- `.venv/bin/python -m pytest tests/test_streaks.py tests/test_props_board.py tests/test_live_console.py tests/test_nba_cdn.py -q` → **48 passed**.
- `python3 scripts/build_props_board.py --check-committed` → passed for 32 rows and capture
  `2026-12-18T22:17:37Z` / `77a6aaa16e49…`.
- Independent `scripts/verify_session_83f3916d.py::audit_rows()` → `missing: 0`;
  `sourced: 2449`, `sourced_nonallowlist: 9`, `flagged: 29` (11 inherited), `derived: 3368`.
- `node tools/smoke_pages.mjs` → all **32 pages rendered cleanly**. The affected pages were
  `props-board.html` (4 tables, 306 rows), `props.html` (3 tables, 46 rows), and
  `live-console.html` (17 tables, 87 rows).
- `python -m pipeline.cli check-site` → `ok: true`, 32 pages, 28 data files parsed, 134
  internal links, 0 secret-scan hits, 23 ledger entries (head `d61719966ac0176f…`), 8
  preregistrations verified, and gate honesty true.
- `python -m pipeline.cli prereg` → all listed frozen registrations kept.
- Relay engine tests → **15 passed**; Kalshi tracker assertions passed; browser ledger
  recomputation passed; static source/link checks and `python/site_check.py` passed.
- `tools/falsify.py --quick` completed. Its output is synthetic harness evidence only; no ROI
  or profitability conclusion is drawn from it.
- JavaScript syntax, Python compilation, workflow YAML parsing, and `git diff --check` were
  checked locally. Test-run timestamp/count side effects in `docs/data/flagged.json`,
  `docs/data/sources.json`, and `artifacts/site_check.json` were restored and are not part of
  this change.

## Sources and limitations

- The market and game-log source URLs are inherited from the committed provenance-stamped
  artifacts. This session did not fetch external league pages or the Kalshi API, so it does
  not claim fresh independent source reachability or authority verification.
- Only NBA and NFL rows have enough captured player logs to compute the board's streak
  evidence. NCAA football and men's/women's NCAA basketball remain explicit coverage limits;
  six rows are `insufficient_evidence`, not fabricated candidates.
- Four jump/history crosschecks are unavailable. Price-jump causes remain unverified/null;
  no news or injury cause is asserted without a sourced cause.
- The capture's five unsuccessful recorded requests are an irregularity to review, not a
  reason to invent replacement values.
- The Kalshi private key exposed in the prompt is compromised, was not persisted or used by
  this session, and still requires rotation through approved secret handling. Do not reuse it.
- **Concurrent-work conflicts:** open PR [#163](https://github.com/itchywonton558-del/Zencoryx3/pull/163)
  independently claims the console refresh in `.github/workflows/kalshi_sports.yml`,
  `docs/data/live_console.json`, and the NBA fixture test. PR [#165](https://github.com/itchywonton558-del/Zencoryx3/pull/165)
  independently owns the NBA fixture repair and explicitly leaves the console to #163. PR
  [#166](https://github.com/itchywonton558-del/Zencoryx3/pull/166) also edits the sports capture
  workflow for a separate temporal-research feature. This branch preserves remote claim history
  and does not merge or close those PRs. Final integration must deduplicate the overlapping
  console/workflow/test changes; this branch's broader atomic props/console transaction is the
  intended consolidated implementation, while #166's separate research scope must be integrated
  by its owner rather than discarded.
- No line-by-line repository audit, secret rotation, live deployment, or profitability
  verification is claimed by this report.

## Integration record

PR [#167](https://github.com/itchywonton558-del/Zencoryx3/pull/167) was opened from this fixed
branch. GitHub CI run [50403194888](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50403194888)
passed `tests + site checks` on implementation head `f55339c`. The run emitted the repository's
non-fatal “clean rebuild changed tracked files” warning and Node deprecation annotation; its
site checks still passed. Log download returned EOF in this sandbox, so no more detailed log
claim is made. A documentation-only checkpoint will trigger one final CI run; merge and Pages
deployment remain pending until that run and the post-merge deployment are observed.
