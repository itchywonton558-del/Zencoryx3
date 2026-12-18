# Verification — arena/775dff50 (2026-12-18)

## Scope and evidence boundary

- Branch: `arena/775dff50-zencoryx3` (fixed Arena branch).
- Controlled comparison and final local integration base: main commit `e2e2db3a74972ae092789d22d1e497f2547e866b`. The legacy BEFORE report is byte-copied from this main commit and its replay totals were independently reproduced per strategy. Earlier `c291428` / `5cb9e622…` and `ba0923f` checkpoints are historical only.
- This session used local Git/GitHub operations and offline computations only. It made no external sports/Kalshi fetches, no connected-app writes, no credential use, and no orders. Incoming main contains separately generated demo artifacts; their account claims were not independently validated here.
- No frozen signal, threshold, universe, spec file, settlement formula, or promotion threshold was changed. The report now reads bootstrap settings already present in the frozen specs; their current values are unchanged.
- The chat-supplied Kalshi private key was not read, reproduced, or persisted. It is exposed and must be rotated before any account use.
- The GitHub-only instruction conflicts with the requested Supabase/Vercel/Linear/Notion/Google connector suite. No connector writes were made; this needs explicit reconciliation rather than silent non-GitHub writes.

## Repairs implemented

1. **NBA freshness:** `pipeline/collectors/nba_cdn.py` measures schedule age at the schedule fetch's own `retrieved_at`, requires timezone-aware timestamps, accepts only ages 0–36 hours, and fails closed on future, naive, missing, malformed, or stale evidence. Main's newer injectable `now_fn` is preserved for deterministic `generated_at` only; it never substitutes for retrieval evidence or controls the age reference.
2. **NBA regression handoff:** main PR #165 added a stale fixture with both timestamps at 2000-01-01, and a later main fixture asserted 37 hours from a worker clock even though its retrieval timestamp equaled `meta.time` (age zero at retrieval). Both payloads were fresh *at retrieval* under the required contract. The fixtures now use explicit retrieval times that make the asserted 48- and 37-hour ages true and retain every fail-closed assertion. These are fixture corrections, not a production wall-clock gate or weakened tests; the semantic handoff is recorded in `COORDINATION.md`.
3. **Live console:** `scripts/build_live_console.py --check` rebuilds in memory, compares every derived field except its own generation timestamp, never writes in check mode, and fails on stale source hashes or values. The sports workflow rebuilds on every run because the demo summary, trades, and props board can change without a capture change, then runs the non-writing check before staging.
4. **Replay close guard:** `marketlab/replay.py` rejects a qualifying entry at or after a recorded close (`entry_ts >= close_time`), including equality. Invalid close evidence fails closed; missing close evidence remains explicitly unverified rather than being assumed valid.
5. **Settlement observation guard:** an explicit result observation at/before entry, or an unparsable observation timestamp, withholds grading and preserves the raw `observed_result` for review. Missing observation time is marked `UNVERIFIED_MISSING`; the independent audit cannot promote it. A resolution result cannot borrow a different snapshot result's timestamp.
6. **Frozen report configuration:** `marketlab/report.py` now honors each spec's `min_bootstrap_n`, `bootstrap_resamples`, and `bootstrap_seed`. `marketlab.cli run --force` provides an explicit offline rebuild when code changes but input hashes do not; ordinary unchanged-input runs still skip and `--fetch` is never implied. Optional `--replay-out` preserves the complete replay from the same run as the truncated report.
7. **Independent audit and publication:** `research_validation/cluster_audit.py` recomputes arithmetic and validity diagnostics independently. `scripts/build_cluster_audit_page_775dff50.py` publishes a standalone, source-linked **Flagged for Review** page and data copies with a non-writing `--check`. It rejects null/malformed or report-mismatched provenance, stale coverage totals, and hard-coded historical counts. Shared navigation and the existing shared flagged generator were not edited.

## Controlled before/after comparison

Both sides use identical recorded inputs and resolutions. The legacy replay was executed from main's `marketlab/replay.py`; its totals were required to match main's published report before the evidence was accepted. The after side uses the guarded replay on the same inputs.

| Measure | Before (legacy main) | After (guards) | Interpretation |
|---|---:|---:|---|
| Input fingerprint | `4936532a001610391386c1586026b39a9c9d126b3edb108742560e23393bbb04` | same | Controlled comparison key |
| Recorded trades | 2,241 | 2,228 | 13 invalid entries removed |
| Graded rows | 278 | 265 | 13 invalid graded rows removed |
| Open rows | 1,963 | 1,963 | No open row was settled or deleted |
| Close-time violations | 13 | 0 | Equality and post-close entries rejected |
| Invalid graded PnL associated with close violations | −465.16¢ | 0¢ | Validity correction, not alpha |
| Open rows missing close evidence | 1,956 | 1,956 | Still flagged; pre-close execution is unproven |
| Graded rows with post-entry observation | 278 | 265 | All remaining graded rows pass this check |
| Missing/invalid/not-after observation rows | 0 | 0 | No observation defect in this recorded graded sample |
| Recorded net PnL after fees | −2,265.85¢ | −1,800.69¢ | Less negative only because invalid rows are excluded |
| Independent research passes | 0 | 0 | No strategy promoted |
| Trading authorizations / publishable bets | 0 / 0 | 0 / 0 | Unchanged fail-closed boundary |

The PnL change is **not** evidence that a strategy improved or became profitable. It is the arithmetic consequence of removing 13 invalid recorded rows. Open rows remain excluded from PnL.

### Evidence hashes

| Artifact | SHA-256 |
|---|---|
| Legacy `marketlab/replay.py` from main | `8902672fc5940b0839e5a94e1bbe241def758d6cd0aebdf324026c715588407e` |
| Durable legacy replay `data/review/marketlab_replay_before_775dff50.json` | `8af47870072e839ac5b237b42c47bbb6cf497c965b77934664360dfee05965cb` |
| Durable legacy report `data/review/marketlab_report_before_775dff50.json` | `70c9a2db82da6018c0e0918e122ed40046189cdecbda983e751a29f4d7a28fa0` |
| Before audit `data/review/cluster_audit_775dff50_before.json` | `52ce31c1faf3eac1de2e563d62f96b73d3b661c582866a87de2b61580cc8abe7` |
| Durable guarded replay `data/review/marketlab_replay_after_775dff50.json` | `24c6516d66a046eab53e3857b9b2476a0beef9e214a17316dc4468970a6c3898` |
| After audit `data/review/cluster_audit_775dff50_after.json` | `9245bbe0f100ae0216b05c64e738b79c2f421c2257ae084a1b83982b69f53b71` |
| Guarded `marketlab/replay.py` | `9c5f69c9df6d11f6a914f4c60aa09ecb7d2de96ef4cf6ca727e14be54e3fbb01` |
| Regenerated `data/marketlab/report.json` and `docs/data/market_lab.json` | `d4c7d6ec7f0264f594ec1cc8a15998bcdd3683ff3bfa3c0629588a0744ebc224` |
| Recorded resolutions input | `2abf4ebc270d926fe536f5fe76d75de78b699e262773be5b5d5cffe30c25b590` |
| Refreshed `docs/data/live_console.json` | `7d8db8252345e9abcbf816362efafcd25ded9e381bf6a98bba398a3b53676ad3` |

Both complete replay documents are byte-preserved. The after replay and report have the same `replayed_at` (`2026-12-18T23:22:58Z`); the after audit's report hash equals the regenerated report bytes, and both audits carry the same explicit 64-hex input fingerprint and validated code hashes. The page summary carries hashes for its published evidence copies.

## After-guard strategy diagnostics

All four strategies remain **FAIL** in the independent audit. “Fully verified” below requires both recorded ask depth ≥1 and post-entry settlement observation; it is a small subset, not a corrected track record.

| Strategy | Trades | Graded | Open | Fully verified | Depth-unverified graded | Recorded net | Verified-subset net |
|---|---:|---:|---:|---:|---:|---:|---:|
| `jump_fade_v1` | 268 | 59 | 209 | 12 | 47 | −334.88¢ | +112.22¢ |
| `longshot_fade_v1` | 1,392 | 87 | 1,305 | 1 | 86 | −587.32¢ | +0.09¢ |
| `mean_reversion_v1` | 223 | 44 | 179 | 10 | 34 | −211.86¢ | +66.31¢ |
| `momentum_v1` | 345 | 75 | 270 | 17 | 58 | −666.63¢ | −227.70¢ |
| **Total** | **2,228** | **265** | **1,963** | **40** | **225** | **−1,800.69¢** | **not a portfolio total** |

Positive verified-subset values in three small samples do not establish an edge. Sample-size, cluster-confidence, provenance, concentration, chronological, and multiple-testing checks remain independently gated; subset values must not be added together or presented as realized returns.

### Audit methods and limits

- Recomputes one-contract binary PnL and rejects malformed/inconsistent rows.
- Checks close time, observation order, official-host provenance, and recorded ask depth separately.
- Bootstraps whole UTC-entry-day clusters (5,000 resamples) and reports Bonferroni lower bounds across four strategies; this does not prove event-level independence.
- Reports a market-null luck diagnostic (purchased-side ask as the null probability), chronological splits, concentration, and pairwise ticker/UTC-day correlations.
- Team luck remains `None` / `UNVERIFIED`: no verified team mapping is present, so no team z-score or causal attribution is inferred.
- The original published report displays only 500 of 2,228 trades (`trades_truncated=true`); the independent audit uses the complete replay. Its G5 concentration denominator is positive topic net PnL, not gross absolute PnL; this is flagged as a methodology limitation, not silently rewritten.

## Live derived console

The console was rebuilt only from existing committed inputs; no live evidence was fetched to make a test pass. The freshness check passes. The current derived document records capture `2026-12-18T22:17:37Z`, incoming demo summary `2026-12-18T23:18:20Z`, 48 markets, 4,230 history points, 19 recorded jumps, 50 resolutions, and 84 demo-trade rows. Four jump-history crosschecks remain unavailable; no causal attribution is made. The incoming demo summary's small-sample account claims are reproduced as sourced data, not independently authenticated or treated as profitability evidence by this session.

## Verification executed

| Check | Result |
|---|---|
| `.venv/bin/python -m pytest tests/ python/tests -q` | **906 passed, 15 subtests passed; no skips reported** on the final post-`e2e2db3` code/evidence tree |
| Focused NBA/regression/independent-audit tests after integration | **55 passed** |
| `node tools/smoke_pages.mjs` | **37/37 pages rendered cleanly**; new audit page: 8 tables, 46 rows |
| `node tools/smoke_signal_desk.mjs` | **11/11 pages rendered cleanly** |
| `node --test relay/tests/engine.test.js` | **15/15 passed** |
| Tracker and browser ledger checks | Passed; 48 capture markets rendered, synthetic data refused, and 23 ledger entries recomputed and matched |
| `.venv/bin/python -m unittest discover -s tests -v` | **112 tests passed** |
| `.venv/bin/python -m pipeline.cli check-site` | **37 pages, 34/34 JSON, 159 internal links, 0 secret hits, 10 preregistrations, gate honesty true** |
| Independent `verify_session_83f3916d.py` row audit | **0 missing provenance rows**; 2,557 sourced, 29 flagged, 11 inherited-flagged, 3,368 derived |
| `scripts/build_live_console.py --check` | Passed, non-writing |
| `scripts/build_cluster_audit_page_775dff50.py --check` | Passed, non-writing |
| `.venv/bin/python -m marketlab.cli verify-specs` | All four frozen specs verified |
| `.venv/bin/python -m pipeline.cli build` and `.venv/bin/python scripts/build_site.py` | Both completed; unrelated generated timestamp/content churn was reverted after inspection |
| `.venv/bin/python tools/falsify.py --quick --out /tmp/falsification_775dff50_e2e2db3.json` | Completed on the final tree; calibrated-null arm accepted 0 strategies. Planted/generator arms are synthetic and are not real profitability evidence |
| Static compilation, ledger, Signal Desk and legacy site checks | Passed |

The full-suite result above was obtained after the NBA clock/fixture reconciliations, durable-provenance/publisher corrections, and final combined-input regeneration. No test was removed or weakened to obtain it. The two CI-style site builders also passed at the earlier `c291428` checkpoint; the final `e2e2db3` tree was checked with the full suite, quick falsification harness, non-writing generators, site checker, and browser suites listed above.

## Flagged for Review / missing-information register

The standalone page is `docs/cluster-audit-775dff50.html`; its machine-readable summary and complete before/after copies are under `docs/data/cluster_audit_775dff50_*.json`.

1. **CLOSE-002 (high):** 1,956 open rows lack close evidence. Do not call their entries proven pre-close fills.
2. **Liquidity flags:** 225 of 265 graded rows lack verified ask depth; only 40 are fully verified with observation evidence. Missing depth is not zero depth and is not silently treated as executable liquidity.
3. **Provenance flags:** entry retrieval timestamps and other source fields remain incomplete on recorded rows; official URLs in the audit identify evidence, not a new fetch performed by this session.
4. **REPORT-001:** the published market-lab table is a 500-row sample of 2,228 trades; use the complete replay for calculations.
5. **REPORT-002:** G5's positive-topic-net denominator must not be described as gross absolute PnL.
6. **Team/model evidence:** verified team mappings, home-court measurements, independent estimator validation, DraftKings prices, and realizable sportsbook fills remain missing where the repository does not supply them.
7. **Connector conflict:** GitHub-only versus the requested external connector suite is unresolved; no external connector writes were made.
8. **Credential safety:** rotate the exposed Kalshi key before any account use. No key material is included in this report or the published page.
9. **Navigation handoff:** shared navigation was intentionally not edited under this session's non-overlap claim. The final shared integrator must add the standalone page to the categorized navigation and rerun link/browser checks.

## Official/reference links (recorded, not re-fetched here)

- Kalshi demo markets: <https://demo-api.kalshi.co/trade-api/v2/markets>
- Kalshi demo API host used by recorded captures: <https://external-api.demo.kalshi.co/trade-api/v2>
- Kalshi fee schedule: <https://kalshi.com/docs/kalshi-fee-schedule.pdf>
- NBA schedule CDN: <https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json>
- Repository evidence: <https://github.com/itchywonton558-del/Zencoryx3>

## Integration record

Pending at this checkpoint. Append the actual PR number, CI run, merge commit, Pages workflow/deployment evidence, and any post-merge rebase only after those operations complete. No merge or deployment success is claimed in this version.
