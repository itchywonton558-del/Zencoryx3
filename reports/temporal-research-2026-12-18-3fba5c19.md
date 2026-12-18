# Temporal price research — session arena/3fba5c19

**Disposition: blocked; no bet, no order, no profitability claim.** This work advances the evidence pipeline and freezes one falsifiable time/price hypothesis. It does not establish a profitable strategy.

## Frozen experiment

`PRE_REGISTRATIONS/S4-kalshi-preclose-momentum.md` defines one unchanging signal; its separate SHA-256 lock is checked by a regression test before evaluation: compare two-sided YES midpoints at 120 and 60 minutes before exchange close; a ≥$0.05 positive move buys YES at the observed ask, a ≤−$0.05 move buys NO at $1 minus the observed YES bid. Both quotes must be ≤5 minutes old, entry ≤$0.80, and only same-ticker finalized results settle. One contract; earliest 70% development, latest 30% held out. Fees and slippage are omitted from the gross arithmetic and therefore have a separate mandatory failing gate.

The protocol forbids interpolation, post-close data, missing outcomes, tuning on holdout, and filling missing source values. To graduate: ≥200 held-out trades, ≥100 independent event tickers, at least 25 trades in each of three leagues, positive event-cluster bootstrap lower 95% ROI bound, plus verified fee/execution costs that do not remove the edge. It remains paper research only and does not authorize orders.

## Current evidence snapshot

The checked-in public capture `docs/data/kalshi_sports.json` is labeled `LIVE` / `demo`, generated `2026-12-18T22:17:37Z`. Its recorded provenance includes HTTP 200 responses from the Kalshi demo exchange market and settled-market endpoints; the market record API URL and settlement-source URLs are retained in the capture. Source payload hash used by the derived report: `77a6aaa16e49408e13276360b0017dedae3c407c7744804d07eaa19200850b35`.

`docs/data/temporal_research.json` was reproducibly generated from that file. It reports 50 exchange resolution rows but **0 same-ticker captured price histories**, **0 eligible signals**, and **0 held-out trades**. One of six gates passes (input data class); sample-size, independent-event, league coverage, bootstrap, and verified-cost gates fail. Null ROI is reported as null, not as zero. This is not evidence for or against momentum; there is no matched sample.

The collector change preserves already-observed points for an open-market ticker after that ticker appears in the current bounded resolution feed, while evicting unrelated stale histories. This enables future same-ticker auditing without generating points. The automated capture workflow rebuilds the audit after a capture and commits it alongside the raw capture.

## Validation performed

- Focused research/capture/site tests: **40 passed** (`tests/test_temporal_research.py`, `tests/test_kalshi_sports.py`, `tests/test_site_contract.py`, `tests/test_site_secret_scan.py`). The preregistration SHA-256 sidecar is asserted by test.
- Full test attempt after rebasing to current main: 343 passed, 3 skipped, then failed because the pre-existing `docs/data/live_console.json` timestamp (`2026-12-18T06:13:04Z`) does not match the newer capture timestamp (`2026-12-18T22:17:37Z`). Its own builder `scripts/build_live_console.py` is owned by another coordination task; this session did not modify it. A second full-suite run excluding that file encountered `tests/test_nba_cdn.py::test_run_writes_verified_row` (expected one verified row, got zero). These failures are not concealed as green.
- `python3 -m pipeline.cli check-site`: OK; 33 pages, 29 JSON files parsed, 141 internal links checked, 0 secret-scan hits, preregistration verification OK.
- `python3 python/site_check.py`: validated 33 pages; public-only artifact staged.
- `node --check docs/assets/js/temporal_research.js`: passed.
- Focused tests prove the evaluator ignores post-close values, stale/incomplete/non-LIVE/non-final evidence, uses executable ask prices, and keeps unresolved decisions blocked.
- Direct sandbox network access to Kalshi is not used here; the derived audit is offline. GitHub Actions is the existing scheduled runner path for refresh. No account data, credentials, orders, or fills were accessed by this work.

## Sources and manual review

- Kalshi demo public Trade API capture base: <https://external-api.demo.kalshi.co/trade-api/v2>
- The exact market/resolution URLs and retrieval timestamps + SHA-256 request hashes are in `docs/data/kalshi_sports.json` → `provenance`, `resolutions`, and `markets`.
- Exchange-tracked resolution-source URLs (league sources named by the exchange) are preserved per resolution in that same file. The study uses the exchange’s own settled result for binary contract outcome, not a fabricated league score.
- Research dashboard: `docs/temporal-research.html`; parent live board: `docs/live-sports.html`.
- Frozen signal: `PRE_REGISTRATIONS/S4-kalshi-preclose-momentum.md`.

## Irregularities and limits requiring human review

1. The Kalshi private signing key pasted into chat is exposed. It was not copied into files, logs, URLs, or commands and was not used. Revoke/rotate it in Kalshi before any future account-level demo test. A replacement should be provided only through a secure secret manager, never chat.
2. No DraftKings player-prop feed appears in this evidence set, so the required `model > DraftKings price` comparison cannot be made. No picks are produced.
3. Histories are retained only for the collector’s selected markets and current bounded settled feed. This is biased, not a complete market universe; a static point archive also cannot prove order execution. Backfill is not inferred.
4. Fees, slippage, queue position, partial fills, and WebSocket/API order behavior remain unverified for the research pipeline. No demo order was placed.
5. This session used GitHub/repository sources only as directed. Supabase, Vercel, Linear, Notion, and Google connectors were not called; their status or capabilities are not claimed here.
6. Independent full-suite issue: stale live console derived file noted above; coordination request should go to the live-console owner to rebuild from current capture and couple that derived output to the refresh job.
