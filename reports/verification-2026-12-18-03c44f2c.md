# Verification — `arena-03c44f2c` recorded-replay robustness

**Scope:** isolated offline diagnostics for `marketlab/` recorded replay, a
standalone review artifact, and coordination. **Decision: NO BET / NOT
CERTIFIED.** No strategy promotion, external market retrieval, credential use,
network API call, or order was performed by this evaluator. GitHub was the only
connected app used.

## Final local result

Final rebased branch base: `main` at `d4a5cb0ff0a898a24bbea7606a43cca7783f2c65`.
Final offline generation: `2026-12-18T22:47:29Z` on `3380b11`; the rebase to
`d4a5cb0` changed neither evaluator code nor marketlab inputs, so the
fingerprints below remain valid.

| Check | Command | Result |
|---|---|---|
| Python compilation | `.venv/bin/python -m compileall -q research_validation/arena_03c44f2c tests/test_03c44f2c_robustness.py` | Pass |
| Frozen protocol sidecar | `(cd research_validation/arena_03c44f2c && sha256sum -c protocol.json.sha256)` | `protocol.json: OK` |
| Scoped regressions | `.venv/bin/python -m pytest tests/test_03c44f2c_robustness.py -q` | **17 passed** |
| Full Python suites | `.venv/bin/python -m pytest tests/ python/tests/ -q` | **739 passed, 15 subtests passed** (no skips reported) |
| Signal Desk unittests | `.venv/bin/python -m unittest discover -s tests -v` | **67 passed** |
| Relay engine | `node --test relay/tests/engine.test.js` | **15 passed, 0 failed** |
| Pipeline site/data/ledger/secret check | `.venv/bin/python -m pipeline.cli check-site` | **ok=true**; 33 pages, 29/29 JSON, 137 internal links, 18 data links, 0 secret hits, 23 ledger entries, 10 preregistrations verified |
| Root link/JSON/private-key check | `node scripts/check-site.mjs` | **PASS**; 33 pages and tracked-file scan |
| Preregistration verification | `.venv/bin/python -m pipeline.cli prereg` | Seven listed strategies `kept`, all `ok=true` |
| Signal Desk static checks | `.venv/bin/python tools/check_site.py` | **11 pages passed**; external URLs explicitly not fetched |
| Public artifact links | `.venv/bin/python python/site_check.py` | **33 pages validated** |
| Signal Desk ledger | `.venv/bin/python tools/ledger.py verify` | Picks and settlements valid; both currently have zero entries |
| Compilation/syntax | `.venv/bin/python -m py_compile ...` and `node --check assets/site.js` | Pass |
| Quick falsification | `.venv/bin/python tools/falsify.py --quick --out /tmp/falsification_03c44f2c.json` | Pass; calibrated null accepted 0/2 seeds; power 0.802 at 960 bets, delta 0.04 |
| Signal Desk headless render | `node tools/smoke_signal_desk.mjs` | **11/11 pages clean** |
| Public headless render | `node tools/smoke_pages.mjs` | **33/33 pages clean** |
| Tracker assertions | `node tools/assert_kalshi_tracker.mjs` | Pass; REAL capture tier, 48 selector markets, chart/book and 19 cause-unverified jumps |
| Browser ledger | `node tools/verify_ledger_browser.mjs` | **23/23 hashes and chain links recomputed** |
| Standalone review HTML | Python `HTMLParser` plus local-target resolution | 17,430 bytes; **4 tables, 23 rows, 56 links, 0 missing local links** |
| Whitespace/error check | `git diff --cached --check` | Pass after renderer hard-break spaces were removed |

`jsdom` was installed locally with
`npm install --no-save --no-audit --no-fund --package-lock=false jsdom` solely to
run the browser checks. It is ignored and no manifest or lockfile was changed.
The first falsification attempt used system `python3` and stopped at missing
NumPy; the successful result above uses `.venv/bin/python`, matching the
repository dependency environment. Test-generated timestamp churn in
`docs/data/flagged.json`, `docs/data/sources.json`,
`docs/data/morning_props.json`, `data/morning/report-2026-12-17.json`, and
`artifacts/site_check.json` were restored and is not part of this change.

## Frozen evaluation identity

- Protocol SHA-256:
  `d094b2f5c0cc1323b7981d026080f7021d5541b60a334afc82c0b8cdfa20295a`.
  The sidecar verifies from the module directory. Thresholds were not changed
  after the first run; prior summaries had been inspected, so this is not
  prospective pre-registration.
- Input manifest:
  `f393e529629dcf804c6c25098d17b6e2a97e5697bc8712c55ed553b001682aa8`
  across 389 files.
- Evaluator code manifest:
  `64c8d0c1ee9eace2599357a02e9eb9a3189c15507294c97a5ea6be914811b8aa`.
- Final totals: **4 strategies / 2,227 simulated positions / 278 graded / 1,949
  open / 12.4832% aggregate row coverage / 0 all-diagnostic-gates-pass**.
- Every strategy passes only G1; G2/G3/G5/G6 fail and G4 is not evaluable.
  Outputs enforce `trading_authorized=false`, `publishable_as_bet=false`,
  `strategy_promotion=not_implemented`, and `certification=not_certified`.
- All 278 graded rows have settlement-observation timestamps. All six shared-day
  Pearson estimates remain blank because no pair reaches five shared days;
  blank is not zero correlation. Moving-block familywise bounds are null with
  only 2–3 entry days. Team luck z-scores are not computed without verified
  mappings and ex-ante probabilities.
- The current published display has 500 rows but only 66 graded rows versus 278
  in total. The harness therefore uses a fresh full replay's complete
  `results[].trades`, not the truncated display.

Artifacts: [JSON](../research_validation/arena_03c44f2c/results/robustness.json),
[Markdown](../research_validation/arena_03c44f2c/results/robustness.md),
[standalone HTML](../site/arena-03c44f2c-review.html), and
[manual review](../reviews/arena-03c44f2c-robustness.md). The superseded
[first-run JSON](../research_validation/arena_03c44f2c/results/robustness.first-run.json)
is preserved for correction evidence only.

## Baseline failures and resolution — kept distinct

1. Original base `a8af2f9`: **694 passed, 3 skipped, 2 failed**. The stale
   live-console/capture mismatch and time-dependent NBA freshness fixture were
   reproduced independently. PR #163 subsequently merged those repairs; this
   session did not edit either owner's files.
2. Intermediate rebase `ec89f9f` with this module: **713 passed, 3 skipped, 1
   failed**. The remaining stale assertion expected `probe.auth_ok=false` while
   the newer committed artifact had authenticated read-back. PR #165 merged a
   conditional reconciliation assertion before this session edited the test.
   This session withdrew its duplicate handoff and made **no edit** to
   `tests/test_a8bcc84c_demo_safety.py`.
3. Consolidated tree `3380b11` with this module: **715 passed, 3 skipped, 15
   subtests passed**.
4. Final rebased tree `d4a5cb0` with this module and the incoming
   morning-props/NCAAB work: **739 passed, 15 subtests passed** (no skips
   reported). This supersedes the intermediate red runs for the final local
   tree; it does not erase the historical failures above.

An artifact's `auth_ok=true` is not proof that the chat-exposed private key was
rotated. No private key was read, copied, logged, committed, or sent as a
workflow input here. Rotation and public-key comparison remain a credential-owner
action; see review finding 03-F09.

## Rebase/consolidation record

Four pre-push rebases stopped only at shared `COORDINATION.md` append points.
Each was resolved as a union and logged, preserving incoming session entries and
this claim. Main then advanced through PRs #165/#168 and newer demo artifacts.
To avoid replaying stale board history, the branch was consolidated onto
`3380b11`; only this session's assigned paths were restored from saved
implementation commit `2ee1d35`. Incoming work was not discarded. A final
rebase onto `d4a5cb0` union-preserved the incoming morning-props/NCAAB board
entries and changed no marketlab input. The original claim had been committed and pushed before implementation; the consolidated
rewrite requires an exact-SHA `--force-with-lease` limited to
`arena/03c44f2c-zencoryx3`.

## Remote integration verification

Pending at the time of this local record: branch push, pull-request CI, merge,
GitHub Pages deployment, and deployed-content verification. Actual PR/run/merge
identifiers will be appended only after GitHub returns them; none is inferred.
Shared navigation/data remain for the designated final integrator. This change
adds a standalone page and does not claim that shared navigation has been
updated.
