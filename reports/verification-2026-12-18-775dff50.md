# Verification — arena/775dff50 (2026-12-18)

## Scope and evidence boundary

- Branch: `arena/775dff50-zencoryx3` (fixed Arena branch).
- Controlled comparison input snapshot: originally main `1cabaece2b1f4f4a72fda72847410ffc8c07fd44`; all replay inputs remain byte-identical through latest integrated main `4175c12cc9cc0cd7df3bde0a318d1e8af4e66b0b` (local merge `4cd7e39`). Actual fingerprint `e5a01fdc273034575c54e5a6c47388a7ba4303044f719bd84a7a233c8229bfd8`. The durable BEFORE report was generated with main's archived code; every derived value matches main's published report, with only generation timestamps and the fetch rate-limit note differing. Earlier fingerprints/checkpoints are historical only.
- **Local verification complete; GitHub integration pending:** the combined suite passes **1,008 tests and 15 subtests** on the candidate integrated through main `4175c12`. Latest integrated main and the actual assigned remote tip were merged locally without force-push. PR, hosted CI, merge, and Pages evidence are not yet claimed.
- This session used local Git/GitHub operations and offline computations only. It made no external sports/Kalshi fetches, no connected-app writes, no credential use, and no orders. Incoming main contains separately generated demo and research artifacts, including externally fetched candles from another session; their account/evidence claims were not independently validated or re-fetched here.
- No frozen signal, threshold, universe, spec file, settlement formula, or promotion threshold was changed. The report now reads bootstrap settings already present in the frozen specs; their current values are unchanged.
- The chat-supplied Kalshi private key was not read, reproduced, or persisted. It is exposed and must be rotated before any account use.
- The GitHub-only instruction conflicts with the requested Supabase/Vercel/Linear/Notion/Google connector suite. No connector writes were made; this needs explicit reconciliation rather than silent non-GitHub writes.

## Repairs implemented

1. **NBA freshness:** `pipeline/collectors/nba_cdn.py` measures schedule age at the schedule fetch's own `retrieved_at`, requires timezone-aware timestamps, accepts only ages 0–36 hours, and fails closed on future, naive, missing, malformed, or stale evidence. Main's newer injectable `now_fn` is preserved for deterministic `generated_at` only; it never substitutes for retrieval evidence or controls the age reference.
2. **NBA regression handoff:** main PR #165 added a stale fixture with both timestamps at 2000-01-01, and a later main fixture asserted 37 hours from a worker clock even though its retrieval timestamp equaled `meta.time` (age zero at retrieval). Both payloads were fresh *at retrieval* under the required contract. The fixtures now use explicit retrieval times that make the asserted 48- and 37-hour ages true and retain every fail-closed assertion. These are fixture corrections, not a production wall-clock gate or weakened tests; the semantic handoff is recorded in `COORDINATION.md`.
3. **Live console:** `scripts/build_live_console.py --check` rebuilds in memory, compares every derived field except its own generation timestamp, never writes in check mode, and fails on stale source hashes or values. The sports workflow rebuilds on every run because the demo summary, trades, and props board can change without a capture change, then runs the non-writing check before staging.
4. **Replay close guard:** `marketlab/replay.py` rejects a qualifying entry at or after a recorded close (`entry_ts >= close_time`), including equality. Invalid close evidence fails closed; missing close evidence remains explicitly unverified rather than being assumed valid.
5. **Settlement observation guard:** an explicit result observation at/before entry, or an unparsable observation timestamp, withholds grading and preserves the raw `observed_result` for review. Missing observation time is marked `UNVERIFIED_MISSING`; the independent audit cannot promote it. A resolution result cannot borrow a different snapshot result's timestamp.
6. **Frozen report configuration and input provenance:** `marketlab/report.py` now honors each spec's `min_bootstrap_n`, `bootstrap_resamples`, and `bootstrap_seed`. `marketlab.cli run --force` provides an explicit offline rebuild when code changes but input hashes do not; ordinary unchanged-input runs still skip and `--fetch` is never implied. Optional `--replay-out` preserves the complete replay from the same run as the truncated report. After `--fetch` backfill, the CLI recomputes `inputs_fingerprint`; previously it could label the post-backfill report with pre-backfill bytes. A regression proves the post-backfill value is published.
7. **Independent audit and publication:** `research_validation/cluster_audit.py` recomputes arithmetic and validity diagnostics independently. `scripts/build_cluster_audit_page_775dff50.py` publishes a standalone, source-linked **Flagged for Review** page and data copies with a non-writing `--check`. It rejects null/malformed or report-mismatched provenance, stale coverage totals, and hard-coded historical counts. Shared navigation and the existing shared flagged generator were not edited.

## Controlled before/after comparison

Both sides use identical recorded inputs and resolutions. The legacy replay was executed from main's `marketlab/replay.py`; its totals were required to match main's published report before the evidence was accepted. The after side uses the guarded replay on the same inputs.

| Measure | Before (legacy main) | After (guards) | Interpretation |
|---|---:|---:|---|
| Input fingerprint | `e5a01fdc273034575c54e5a6c47388a7ba4303044f719bd84a7a233c8229bfd8` | same | Controlled comparison key |
| Recorded trades | 2,245 | 2,233 | 12 invalid entries removed |
| Graded rows | 274 | 262 | 12 invalid graded rows removed |
| Open rows | 1,971 | 1,971 | No open row was settled or deleted |
| Close-time violations | 12 | 0 | Equality and post-close entries rejected |
| Invalid graded PnL associated with close violations | −366.09¢ | 0¢ | Validity correction, not alpha |
| Open rows missing close evidence | 1,958 | 1,958 | Still flagged; pre-close execution is unproven |
| Graded rows with post-entry observation | 274 | 262 | All remaining graded rows pass this check |
| Missing/invalid/not-after observation rows | 0 | 0 | No observation defect in this recorded graded sample |
| Recorded net PnL after fees | −2,124.09¢ | −1,758.00¢ | Less negative only because invalid rows are excluded |
| Independent research passes | 0 | 0 | No strategy promoted |
| Trading authorizations / publishable bets | 0 / 0 | 0 / 0 | Unchanged fail-closed boundary |

The PnL change is **not** evidence that a strategy improved or became profitable. It is the arithmetic consequence of removing 12 invalid recorded rows. Open rows remain excluded from PnL.

### Evidence hashes

| Artifact | SHA-256 |
|---|---|
| Legacy `marketlab/replay.py` from main | `8902672fc5940b0839e5a94e1bbe241def758d6cd0aebdf324026c715588407e` |
| Durable legacy replay `data/review/marketlab_replay_before_775dff50.json` | `f1d5473061c01d9b85a5baac9c63fef2f8f758f40559f44f93be88c0b41eeea4` |
| Durable legacy report `data/review/marketlab_report_before_775dff50.json` | `efbe709a8c4b610c0dbd135873dcffc3fe2ea86c0ffaefd288bec41529831b95` |
| Before audit `data/review/cluster_audit_775dff50_before.json` | `512fa9a153657da054e559094a610ac07bcc9b55aed669afcd4cc44a8ac64871` |
| Durable guarded replay `data/review/marketlab_replay_after_775dff50.json` | `3305e5d2a8da2d21469fc35397a574733b9219f1ead55df942eee81c373afec7` |
| After audit `data/review/cluster_audit_775dff50_after.json` | `8696717c74fb0613a83b754bec4ce331c875594b07ccc38a1ad72bb7275061fb` |
| Guarded `marketlab/replay.py` | `9c5f69c9df6d11f6a914f4c60aa09ecb7d2de96ef4cf6ca727e14be54e3fbb01` |
| Regenerated `data/marketlab/report.json` and `docs/data/market_lab.json` | `74d5f881ff21184e7f52e0a6d1a273a5bbad2b7f635a6ddd865079ac89f5bd75` |
| Recorded resolutions input | `477b84c4bd88ce7eb487bbd2356aa9ecf6df37b99425c01a96a080f744382c62` |
| Refreshed `docs/data/live_console.json` | `a9c749dcbf62f54b0c152ef58ee6b383db5c912fac1f9d7873ee231f94a65678` |
| Main/PR #200 `docs/data/time_price_robustness.json`, retained exactly | `22fda59591c402cffb747059aad265fe57a72ef88e046174c74c5eba778690d7` |
| Inherited main `docs/data/time_price.json` at `4175c12` | `bb37ae9204c28ca61af4ac81817034becc04a1bb15735bf8bcebbdec15630656` |

Both complete replay documents are byte-preserved. The after replay and report have the same `replayed_at` (`2026-12-18T23:28:21Z`); the after audit's report hash equals the regenerated report bytes, and both audits carry the same explicit 64-hex input fingerprint and validated code hashes. The page summary carries hashes for its published evidence copies.

## After-guard strategy diagnostics

All four strategies remain **FAIL** in the independent audit. “Fully verified” below requires both recorded ask depth ≥1 and post-entry settlement observation; it is a small subset, not a corrected track record.

| Strategy | Trades | Graded | Open | Fully verified | Depth-unverified graded | Recorded net | Verified-subset net |
|---|---:|---:|---:|---:|---:|---:|---:|
| `jump_fade_v1` | 270 | 59 | 211 | 11 | 48 | −309.81¢ | +135.43¢ |
| `longshot_fade_v1` | 1,393 | 86 | 1,307 | 1 | 85 | −588.25¢ | +0.09¢ |
| `mean_reversion_v1` | 224 | 43 | 181 | 9 | 34 | −188.65¢ | +89.52¢ |
| `momentum_v1` | 346 | 74 | 272 | 17 | 57 | −671.29¢ | −227.70¢ |
| **Total** | **2,233** | **262** | **1,971** | **38** | **224** | **−1,758.00¢** | **not a portfolio total** |

Positive verified-subset values in three small samples do not establish an edge. Sample-size, cluster-confidence, provenance, concentration, chronological, and multiple-testing checks remain independently gated; subset values must not be added together or presented as realized returns.

### Audit methods and limits

- Recomputes one-contract binary PnL and rejects malformed/inconsistent rows.
- Checks close time, observation order, official-host provenance, and recorded ask depth separately.
- Bootstraps whole UTC-entry-day clusters (5,000 resamples) and reports Bonferroni lower bounds across four strategies; this does not prove event-level independence.
- Reports a market-null luck diagnostic (purchased-side ask as the null probability), chronological splits, concentration, and pairwise ticker/UTC-day correlations.
- Team luck remains `None` / `UNVERIFIED`: no verified team mapping is present, so no team z-score or causal attribution is inferred.
- The original published report displays only 500 of 2,233 trades (`trades_truncated=true`); the independent audit uses the complete replay. Its G5 concentration denominator is positive topic net PnL, not gross absolute PnL; this is flagged as a methodology limitation, not silently rewritten.

## Live derived console

The console was rebuilt only from existing committed inputs; no live evidence was fetched to make a test pass. Newer demo summaries from main PR #199 and the subsequent combined-main merge each triggered the all-input staleness check, and the existing offline builder refreshed the source hash/timestamps. The freshness check now passes. The current derived document was generated at `2026-12-18T23:47:22Z` and records capture `2026-12-18T22:17:37Z`, incoming demo summary `2026-12-18T23:42:32Z`, 48 markets, 4,230 history points, 19 recorded jumps, 50 resolutions, and 84 demo-trade rows. Four jump-history crosschecks remain unavailable; no causal attribution is made. The incoming demo summary's small-sample account claims are reproduced as sourced data, not independently authenticated or treated as profitability evidence by this session.

## Verification executed

| Check | Result |
|---|---|
| Previous full suite at `e2e2db3` | **906 passed, 15 subtests passed; no skips reported** (historical checkpoint) |
| Previous merged candidate through main `3d9acd6` | **925 passed, 15 subtests passed** (historical checkpoint) |
| Previous merged candidate through main `7d47386` | **929 passed, 15 subtests passed** (historical checkpoint) |
| Full combined suite on the exact candidate through main `4175c12`: `.venv/bin/python -m pytest tests/ python/tests -q` | **1,008 passed, 15 subtests passed; no skips reported** |
| Combined-main overlapping NBA/console/Kalshi selection | **64 passed**, including the corrected retrieval-time fixture and main's null/depth integrity tests |
| `node tools/smoke_pages.mjs` | **41/41 pages rendered cleanly**; new audit page: 8 tables, 46 rows |
| `node tools/smoke_signal_desk.mjs` | **11/11 pages rendered cleanly** |
| `node --test relay/tests/*.test.js` | **27/27 passed** |
| Tracker and browser ledger checks | Passed; 48 capture markets rendered, synthetic data refused, and 23 ledger entries recomputed and matched |
| `.venv/bin/python -m unittest discover -s tests -v` | **112 tests passed** |
| `.venv/bin/python -m pipeline.cli check-site` | **41 pages, 38/38 JSON parsed, 177 internal links, 18 data links, 0 secret hits, 10 preregistrations, gate honesty true** |
| `tools/check_site.py` and `python/site_check.py` | Static checks passed; public-only artifact validated 33 pages |
| Independent `verify_session_83f3916d.py` row audit | **0 missing provenance rows**; 2,941 sourced (9 non-allowlist), 30 flagged, 150 inherited-flagged, 3,368 derived |
| `scripts/build_live_console.py --check` | Passed after the offline rebuild, non-writing |
| `scripts/build_cluster_audit_page_775dff50.py --check` | Passed, non-writing |
| `scripts/time_price_robustness.py --check` | Passed, non-writing; fresh build has 19,728 observations, 12,623 markets, 25 waves, and 125/150 resolved/eligible |
| `.venv/bin/python -m marketlab.cli verify-specs` | All four frozen specs verified |
| `.venv/bin/python tools/falsify.py --quick --out /tmp/final3_falsification_775.json` | Completed; calibrated-null arm accepted **0/0** strategies per seed and Monte-Carlo power was **0.802** at the stated 960-bet check. All arms are synthetic, not real profitability evidence |
| Static compilation, ledger, Signal Desk and legacy site checks | Passed |

The 1,008-test result followed the NBA clock/fixture reconciliations, durable-provenance/publisher corrections, post-backfill fingerprint fix, and generated-document reconciliation. No test was removed or weakened. PR #200 produced a derived-value-identical robustness document and merged as `3d9acd6e4896c67cac8771e0c2c199442a0ac6d8`; the merge retained main's exact bytes. The final combined-main merge preserved PRs #194/#196/#197/#202, both coordination records, main's external-output-path behavior, and this session's all-input check. Main's added injected-clock NBA fixture was corrected to make its own retrieval evidence 37 hours old; its stale/no-boxscore assertions and the production retrieval-time gate remain intact. Newer demo summaries correctly triggered offline console rebuilds without changing recorded counts. Test-only generated timestamp/content churn was restored after inspection.

## Flagged for Review / missing-information register

The standalone page is `docs/cluster-audit-775dff50.html`; its machine-readable summary and complete before/after copies are under `docs/data/cluster_audit_775dff50_*.json`.

1. **CLOSE-002 (high):** 1,958 open rows lack close evidence. Do not call their entries proven pre-close fills.
2. **Liquidity flags:** 224 of 262 graded rows lack verified ask depth; only 38 are fully verified with observation evidence. Missing depth is not zero depth and is not silently treated as executable liquidity.
3. **Provenance flags:** entry retrieval timestamps and other source fields remain incomplete on recorded rows; official URLs in the audit identify evidence, not a new fetch performed by this session.
4. **REPORT-001:** the published market-lab table is a 500-row sample of 2,233 trades; use the complete replay for calculations.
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

Local integration through main `4175c12cc9cc0cd7df3bde0a318d1e8af4e66b0b` (merge `4cd7e39`) and assigned remote tip `24bba228121cf8a9452903e11a87ff932c635b07` is complete by normal merges; at that checkpoint the branch was zero commits behind each fetched remote ref. Hosted PR/CI, PR merge, and Pages deployment remain pending. Append their actual numbers, run links, commits, and timestamps only after those operations complete; no hosted merge or deployment success is claimed in this version.
