# Verification — `arena-03c44f2c` recorded-replay robustness

**Scope:** isolated offline diagnostics for `marketlab/` recorded replay, a
standalone review artifact, and coordination. **Decision: NO BET / NOT
CERTIFIED.** No strategy promotion, external market retrieval, credential use,
market API call, or order was performed by this evaluator. GitHub was the only
connected app used.

## Final post-merge local revalidation

Evaluation base: `main` at `678173171440de8ac9437cc8ea544c9cc177412e` (includes
PR #179 and newer automated data). Final offline generation:
`2026-12-18T23:02:05Z`.

This run **supersedes the fingerprint merged in PR #175** after 14 additional
open positions arrived. Graded outcomes and observed net PnL are unchanged;
open counts, coverage, overlap ratios, and settlement-scenario bounds changed.
The old and new fingerprints are kept distinct below.

| Check | Command | Current result |
|---|---|---|
| Python compilation | `.venv/bin/python -m compileall -q research_validation/arena_03c44f2c tests/test_03c44f2c_robustness.py` | Pass |
| Frozen protocol sidecar | `(cd research_validation/arena_03c44f2c && sha256sum -c protocol.json.sha256)` | `protocol.json: OK` |
| Scoped regressions | `.venv/bin/python -m pytest tests/test_03c44f2c_robustness.py -q` | **17 passed** |
| Full Python suites | `.venv/bin/python -m pytest tests/ python/tests/ -q` | **796 passed, 15 subtests passed** (no skips reported) |
| Unittest discovery | `.venv/bin/python -m unittest discover -s tests -v` | **105 passed** |
| Relay engine | `node --test relay/tests/engine.test.js` | **15 passed, 0 failed** |
| Pipeline site/data/ledger/secret check | `.venv/bin/python -m pipeline.cli check-site` | **ok=true**; 34 pages, 30/30 JSON, 144 internal links, 18 data links, 0 secret hits, 23 ledger entries, 10 preregistrations verified |
| Root link/JSON/private-key check | `node scripts/check-site.mjs` | **PASS**; 33 root pages and tracked-file scan |
| Signal Desk static checks | `.venv/bin/python tools/check_site.py` | **11 pages passed**; external URLs explicitly not fetched |
| Public artifact links | `.venv/bin/python python/site_check.py` | **33 pages validated** |
| Deployed-file probe contract | `.venv/bin/python tools/pages_probe.py --self-test` | **193 expected files**; explicitly includes `site/arena-03c44f2c-review.html` |
| Signal Desk ledger | `.venv/bin/python tools/ledger.py verify` | Picks and settlements valid; both currently have zero entries |
| Compilation/syntax | `.venv/bin/python -m py_compile ...` and `node --check assets/site.js` | Pass |
| Quick falsification | `.venv/bin/python tools/falsify.py --quick --out /tmp/falsification_03c44f2c_final.json` | Pass; calibrated null accepted 0/2 seeds; power 0.802 at 960 bets, delta 0.04 |
| Signal Desk headless render | `node tools/smoke_signal_desk.mjs` | **11/11 pages clean** |
| Public headless render | `node tools/smoke_pages.mjs` | **34/34 pages clean** |
| Tracker assertions | `node tools/assert_kalshi_tracker.mjs` | Pass; REAL capture tier, 48 selector markets, chart/book and 19 cause-unverified jumps |
| Browser ledger | `node tools/verify_ledger_browser.mjs` | **23/23 hashes and chain links recomputed** |
| Standalone review HTML | Python `HTMLParser` plus local-target resolution | 17,430 bytes; **4 tables, 23 rows, 56 links, 0 missing local links** |

`jsdom` was installed locally with
`npm install --no-save --no-audit --no-fund --package-lock=false jsdom` solely to
run browser checks. It is ignored; no manifest or lockfile changed. An earlier
falsification attempt with system `python3` stopped at missing NumPy; all quoted
successful results use `.venv/bin/python`.

Test-generated changes in `data/marketlab/time_price_stats.json`,
`data/morning/report-2026-12-17.json`, `docs/data/flagged.json`,
`docs/data/morning_props.json`, `docs/data/sources.json`, and
`artifacts/site_check.json` were restored and are not part of this change. No
file in the evaluator's 389-file input manifest changed during testing.

## Current frozen evaluation identity

- Protocol SHA-256:
  `d094b2f5c0cc1323b7981d026080f7021d5541b60a334afc82c0b8cdfa20295a`.
  Thresholds were not changed after the first run; prior summaries had been
  inspected, so this is not prospective pre-registration.
- **Current input manifest:**
  `991deb44a0c652c3cd614fa92d4585cbd75a11994c911fe8629c123dee2b5727`
  across 389 files.
- Evaluator code manifest (unchanged):
  `64c8d0c1ee9eace2599357a02e9eb9a3189c15507294c97a5ea6be914811b8aa`.
- **Current totals:** **4 strategies / 2,241 simulated positions / 278 graded /
  1,963 open / 12.4052% aggregate row coverage / 0 all-diagnostic-gates-pass**.
- Current graded/open counts: jump 65/209 (23.7226%), longshot 87/1,305
  (6.2500%), mean reversion 49/179 (21.4912%), momentum 77/270 (22.1902%).
- Every strategy passes only G1; G2/G3/G5/G6 fail and G4 is not evaluable.
  Outputs enforce `trading_authorized=false`, `publishable_as_bet=false`,
  `strategy_promotion=not_implemented`, and `certification=not_certified`.
- All 278 graded rows have settlement-observation timestamps. All six shared-day
  Pearson estimates remain blank below five shared days; blank is not zero.
  Moving-block familywise bounds are null with only 2–3 entry days. Team luck
  z-scores are not computed without verified mappings/ex-ante probabilities.
- The published display has 500 rows but only 66 graded rows versus 278 in
  total. The harness uses a fresh full replay's complete `results[].trades`, not
  that truncated display.

Artifacts: [JSON](../research_validation/arena_03c44f2c/results/robustness.json),
[Markdown](../research_validation/arena_03c44f2c/results/robustness.md),
[standalone HTML](../site/arena-03c44f2c-review.html), and
[manual review](../reviews/arena-03c44f2c-robustness.md). The superseded
[first-run JSON](../research_validation/arena_03c44f2c/results/robustness.first-run.json)
is correction evidence only.

### Fingerprint history — do not mix metrics

| Run | Input SHA-256 | Totals | Status |
|---|---|---|---|
| PR #175 generation, `2026-12-18T22:47:29Z` | `f393e529629dcf804c6c25098d17b6e2a97e5697bc8712c55ed553b001682aa8` | 2,227 / 278 graded / 1,949 open / 12.4832% | Merged then superseded by newer input |
| Current post-merge generation, `2026-12-18T23:02:05Z` | `991deb44a0c652c3cd614fa92d4585cbd75a11994c911fe8629c123dee2b5727` | 2,241 / 278 graded / 1,963 open / 12.4052% | Current close-out artifact |

The first diagnostic run's equal-length moving-block and entry-time drawdown
defects were corrected without threshold changes. Its complete JSON remains
preserved and explicitly superseded; generated Markdown hard-break whitespace
was fixed in the renderer.

## Baseline failures and resolution — kept distinct

1. Original base `a8af2f9`: **694 passed, 3 skipped, 2 failed**. The stale
   live-console/capture mismatch and time-dependent NBA freshness fixture were
   reproduced independently. PR #163 merged those repairs; this session did not
   edit either owner's files.
2. Intermediate rebase `ec89f9f`: **713 passed, 3 skipped, 1 failed**. A stale
   assertion expected `probe.auth_ok=false`. PR #165 merged a conditional
   authenticated-reconciliation assertion before this session edited the test.
   This session withdrew its duplicate handoff and made **no edit** to
   `tests/test_a8bcc84c_demo_safety.py`.
3. Consolidated `3380b11`: **715 passed, 3 skipped, 15 subtests passed**.
4. Rebased `d4a5cb0`: **739 passed, 15 subtests passed** (no skips reported).
5. Current post-merge `6781731`: **796 passed, 15 subtests passed** (no skips
   reported). Later green runs do not erase the historical failures above.

An artifact's `auth_ok=true` is not proof that the chat-exposed private key was
rotated. No private key was read, copied, logged, committed, or sent as a
workflow input here. Rotation and public-key comparison remain credential-owner
actions; see review finding 03-F09.

## Rebase and leased-push record

Five pre-push rebases stopped only at shared `COORDINATION.md` append points.
Each was union-resolved and logged, preserving incoming session entries and this
claim; one obsolete NCAAB “pending” line was superseded by its newer merge
record. To avoid replaying stale board history, the branch was consolidated onto
`3380b11`, with only assigned paths restored from saved implementation commit
`2ee1d35`. No incoming work was discarded.

The assigned branch was rewritten only with exact-SHA leases: remote
`24bb1b6f…` → `c358b5f`, then `c358b5ff8776e3e689603b55951a91b2df657cd8` →
`fed1713117783a9061b9a6b53b54b872ef17e02d`. No other branch was pushed.

## PR #175 merge and Pages evidence

- **PR:** [#175](https://github.com/itchywonton558-del/Zencoryx3/pull/175),
  head `fed1713117783a9061b9a6b53b54b872ef17e02d`.
- **Merge:** `d59ffa7c2f44a4c7e249ef47aa6cc436ceaeddbc` at
  `2026-12-18T22:58:05Z`; parents `ba0923f` and `fed1713`.
- **PR-head CI:** runs
  [50405879951](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50405879951)
  and
  [50405888755](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50405888755)
  both succeeded. Merge-commit CI run
  [50406172478](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50406172478)
  also succeeded.
- **Exact-merge Pages deploy:** run
  [50406172486](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50406172486)
  succeeded for `d59ffa7` in 1m39s, including fail-closed tests, both site
  builds, artifact gate, and `deploy-pages`.
- **Live content probe:** dispatched run
  [50406572213](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50406572213)
  succeeded in 21s. The workflow's latest-successful-deploy query still returned
  exact merge run `50406172486` / `d59ffa7`; the newer action deploy was still in
  progress, so the dispatch resolved this merge under the workflow's documented
  logic. The probe includes every file under `site/`; the merged tree's 193-file
  expected set explicitly contains the new review HTML.
- **Review URL:**
  https://itchywonton558-del.github.io/Zencoryx3/site/arena-03c44f2c-review.html
- Vercel displayed `upgradeToPro=build-rate-limit`; GitHub nevertheless reported
  the PR mergeable with both GitHub checks green. Branch-protection readback was
  HTTP 403 for the integration token, so no stronger protection claim is made.

Later automated main builds continued to change the **global latest** Pages
status. The evidence above is for the exact PR merge and its content probe; it is
not a claim that every later automated deployment was green.

## Close-out status and limitations

The current `991deb44…` artifacts and `796`-test/`34`-page results are this
post-merge close-out change. Its own follow-up PR identifier is not prefilled or
inferred. Shared navigation/data remain for the designated final integrator;
this change does not claim shared navigation was updated.

The sandbox could not directly fetch `github.io` or download Actions logs /
artifacts because egress attempts ended in EOF. Deployed-content verification
therefore relies on the successful GitHub-hosted probe, its inspected expected-
file contract, and GitHub API run/commit metadata—not on a claimed local fetch.
No external sports value was inferred; official links remain manual-review
pointers and unconfirmed values remain blank/`UNVERIFIED`.
