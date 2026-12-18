# Verification — arena/775dff50 (2026-12-18)

## Scope and evidence boundary

- Branch: `arena/775dff50-zencoryx3` (fixed Arena branch).
- Controlled comparison base: main commit `c2914288cfd6139873b5ed779408c1c2c7d60547`.
- This session used local Git/GitHub operations and offline computations only. It made no external sports/Kalshi fetches, no connected-app writes, no credential use, and no orders. Incoming main contains separately generated demo artifacts; their account claims were not independently validated here.
- No frozen signal, threshold, universe, spec file, settlement formula, or promotion threshold was changed. The report now reads bootstrap settings already present in the frozen specs; their current values are unchanged.
- The chat-supplied Kalshi private key was not read, reproduced, or persisted. It is exposed and must be rotated before any account use.
- The GitHub-only instruction conflicts with the requested Supabase/Vercel/Linear/Notion/Google connector suite. No connector writes were made; this needs explicit reconciliation rather than silent non-GitHub writes.

## Repairs implemented

1. **NBA freshness:** `pipeline/collectors/nba_cdn.py` measures schedule age at the schedule fetch's own `retrieved_at`, requires timezone-aware timestamps, accepts only ages 0–36 hours, and fails closed on future, naive, missing, malformed, or stale evidence. It does not use a later worker's wall clock as the age reference.
2. **NBA regression handoff:** main PR #165 added a stale fixture with both timestamps at 2000-01-01. That payload is fresh *at retrieval* under the required contract. The fixture now retrieves at 2000-01-03, asserts a 48-hour age, and retains all fail-closed assertions. This is a fixture correction, not a production wall-clock gate or a weakened test; the semantic handoff is recorded in `COORDINATION.md`.
3. **Live console:** `scripts/build_live_console.py --check` rebuilds in memory, compares every derived field except its own generation timestamp, never writes in check mode, and fails on stale source hashes or values. The sports workflow rebuilds on every run because the demo summary, trades, and props board can change without a capture change, then runs the non-writing check before staging.
4. **Replay close guard:** `marketlab/replay.py` rejects a qualifying entry at or after a recorded close (`entry_ts >= close_time`), including equality. Invalid close evidence fails closed; missing close evidence remains explicitly unverified rather than being assumed valid.
5. **Settlement observation guard:** an explicit result observation at/before entry, or an unparsable observation timestamp, withholds grading and preserves the raw `observed_result` for review. Missing observation time is marked `UNVERIFIED_MISSING`; the independent audit cannot promote it. A resolution result cannot borrow a different snapshot result's timestamp.
6. **Frozen report configuration:** `marketlab/report.py` now honors each spec's `min_bootstrap_n`, `bootstrap_resamples`, and `bootstrap_seed`. `marketlab.cli run --force` provides an explicit offline rebuild when code changes but input hashes do not; ordinary unchanged-input runs still skip and `--fetch` is never implied.
7. **Independent audit and publication:** `research_validation/cluster_audit.py` recomputes arithmetic and validity diagnostics independently. `scripts/build_cluster_audit_page_775dff50.py` publishes a standalone, source-linked **Flagged for Review** page and data copies with a non-writing `--check`. Shared navigation and the existing shared flagged generator were not edited.

## Controlled before/after comparison

Both sides use identical recorded inputs and resolutions. The legacy replay was executed from main's `marketlab/replay.py`; its totals were required to match main's published report before the evidence was accepted. The after side uses the guarded replay on the same inputs.

| Measure | Before (legacy main) | After (guards) | Interpretation |
|---|---:|---:|---|
| Input fingerprint | `5cb9e622e483909d18357e3f99fc92432ffa128cf4cdebb6944efdefd889a08a` | same | Controlled comparison key |
| Recorded trades | 2,227 | 2,214 | 13 invalid entries removed |
| Graded rows | 278 | 265 | 13 invalid graded rows removed |
| Open rows | 1,949 | 1,949 | No open row was settled or deleted |
| Close-time violations | 13 | 0 | Equality and post-close entries rejected |
| Invalid graded PnL associated with close violations | −465.16¢ | 0¢ | Validity correction, not alpha |
| Rows missing close evidence | 1,942 | 1,942 | Still flagged; pre-close execution is unproven |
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
| Durable legacy replay `data/review/marketlab_replay_before_775dff50.json` | `1fc878c9940032624fca28b07e1d763a1e38d1d5471cdc8aad832f3c2c986f28` |
| Durable legacy report `data/review/marketlab_report_before_775dff50.json` | `123e40ec7aed912af8999d7521a378e16cec3c3586483e63423ca64c8823069a` |
| Before audit `data/review/cluster_audit_775dff50_before.json` | `5a95c0d4ea8dd99e7e0005e02b9b23c6deeda477ab03437b82ac246ac62c38c2` |
| After audit `data/review/cluster_audit_775dff50_after.json` | `8224774a137e14d3dc637e82503481726dda5853160f15b5092c33da5276d593` |
| Guarded `marketlab/replay.py` | `9c5f69c9df6d11f6a914f4c60aa09ecb7d2de96ef4cf6ca727e14be54e3fbb01` |
| Regenerated `data/marketlab/report.json` and `docs/data/market_lab.json` | `1ca227ba4891fc64075352502889ab4ea2e832f30785b9b41c9beb9ded64a796` |
| Recorded resolutions input | `2abf4ebc270d926fe536f5fe76d75de78b699e262773be5b5d5cffe30c25b590` |
| Refreshed `docs/data/live_console.json` | `3bbc39d8a8fb10875bd3424f7c1d2b461a175a2edad18c29ae8c8b6a06ce21ee` |

The after audit's replay-document hash is computed from the canonical in-memory replay and includes its replay timestamp; the durable before document is byte-preserved. The page summary carries canonical hashes for its published evidence copies.

## After-guard strategy diagnostics

All four strategies remain **FAIL** in the independent audit. “Fully verified” below requires both recorded ask depth ≥1 and post-entry settlement observation; it is a small subset, not a corrected track record.

| Strategy | Trades | Graded | Open | Fully verified | Depth-unverified graded | Recorded net | Verified-subset net |
|---|---:|---:|---:|---:|---:|---:|---:|
| `jump_fade_v1` | 266 | 59 | 207 | 12 | 47 | −334.88¢ | +112.22¢ |
| `longshot_fade_v1` | 1,382 | 87 | 1,295 | 1 | 86 | −587.32¢ | +0.09¢ |
| `mean_reversion_v1` | 222 | 44 | 178 | 10 | 34 | −211.86¢ | +66.31¢ |
| `momentum_v1` | 344 | 75 | 269 | 17 | 58 | −666.63¢ | −227.70¢ |
| **Total** | **2,214** | **265** | **1,949** | **40** | **225** | **−1,800.69¢** | **not a portfolio total** |

Positive verified-subset values in three small samples do not establish an edge. Sample-size, cluster-confidence, provenance, concentration, chronological, and multiple-testing checks remain independently gated; subset values must not be added together or presented as realized returns.

### Audit methods and limits

- Recomputes one-contract binary PnL and rejects malformed/inconsistent rows.
- Checks close time, observation order, official-host provenance, and recorded ask depth separately.
- Bootstraps whole UTC-entry-day clusters (5,000 resamples) and reports Bonferroni lower bounds across four strategies; this does not prove event-level independence.
- Reports a market-null luck diagnostic (purchased-side ask as the null probability), chronological splits, concentration, and pairwise ticker/UTC-day correlations.
- Team luck remains `None` / `UNVERIFIED`: no verified team mapping is present, so no team z-score or causal attribution is inferred.
- The original published report displays only 500 of 2,214 trades (`trades_truncated=true`); the independent audit uses the complete replay. Its G5 concentration denominator is positive topic net PnL, not gross absolute PnL; this is flagged as a methodology limitation, not silently rewritten.

## Live derived console

The console was rebuilt only from existing committed inputs; no live evidence was fetched to make a test pass. The freshness check passes. The current derived document records capture `2026-12-18T22:17:37Z`, demo summary `2026-12-18T22:45:03Z`, 48 markets, 4,230 history points, 19 recorded jumps, 50 resolutions, and 75 demo-trade rows. Four jump-history crosschecks remain unavailable; no causal attribution is made.

## Verification executed

| Check | Result |
|---|---|
| `.venv/bin/python -m pytest tests/ python/tests -q` | **743 passed, 3 skipped, 15 subtests passed** |
| Focused NBA/regression tests after fixture reconciliation | **27 passed** |
| `node tools/smoke_pages.mjs` | **34/34 pages rendered cleanly**; new audit page: 8 tables, 46 rows |
| `node tools/smoke_signal_desk.mjs` | **11/11 pages rendered cleanly** |
| `node --test relay/tests/engine.test.js` | **15/15 passed** |
| Tracker and browser ledger checks | Passed; 23 ledger entries recomputed and matched |
| `.venv/bin/python -m unittest discover -s tests -v` | **67 tests passed** |
| `.venv/bin/python -m pipeline.cli check-site` | **34 pages, 32/32 JSON, 143 internal links, 0 secret hits, 10 preregistrations, gate honesty true** |
| Independent `verify_session_83f3916d.py` row audit | **0 missing provenance rows**; 2,270 sourced, 23 flagged, 11 inherited-flagged, 3,368 derived |
| `scripts/build_live_console.py --check` | Passed, non-writing |
| `scripts/build_cluster_audit_page_775dff50.py --check` | Passed, non-writing |
| `.venv/bin/python -m marketlab.cli verify-specs` | All four frozen specs verified |
| `.venv/bin/python -m pipeline.cli build` and `.venv/bin/python scripts/build_site.py` | Both completed; unrelated generated timestamp/content churn was reverted after inspection |
| `.venv/bin/python tools/falsify.py --quick --out /tmp/falsification_775dff50_ci.json` | Completed; calibrated-null arm accepted 0 strategies. Planted/generator arms are synthetic and are not real profitability evidence |
| Static compilation, ledger, Signal Desk and legacy site checks | Passed |

The full-suite result above was obtained after the NBA fixture reconciliation and before documentation-only finalization. No test was removed or weakened to obtain it.

## Flagged for Review / missing-information register

The standalone page is `docs/cluster-audit-775dff50.html`; its machine-readable summary and complete before/after copies are under `docs/data/cluster_audit_775dff50_*.json`.

1. **CLOSE-002 (high):** 1,942 open rows lack close evidence. Do not call their entries proven pre-close fills.
2. **Liquidity flags:** 225 of 265 graded rows lack verified ask depth; only 40 are fully verified with observation evidence. Missing depth is not zero depth and is not silently treated as executable liquidity.
3. **Provenance flags:** entry retrieval timestamps and other source fields remain incomplete on recorded rows; official URLs in the audit identify evidence, not a new fetch performed by this session.
4. **REPORT-001:** the published market-lab table is a 500-row sample of 2,214 trades; use the complete replay for calculations.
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
