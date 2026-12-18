# Verification report — session 94ea7f95

**Date:** 2026-12-18 (UTC)  
**Branch:** `arena/94ea7f95-zencoryx3`  
**Purpose:** line-by-line review of the claimed core/Kalshi/simulation code and a requirement-to-implementation audit. This report distinguishes code that exists from data that is currently verified and publishable.

## Executive result

- Fixed a settlement provenance bypass in `pipeline/kalshi/paper_live.py`. Open positions are now resolved through a read-only GET to the Kalshi **demo** market endpoint, with the exact response's HTTP status, retrieval time, URL and SHA-256 carried into `PaperAccount.settle_trade`. Invalid, malformed, missing, or stale evidence leaves the trade open. Settlement evidence is attached to each trade and the existing hash-chain ledger receives the settlement entry.
- Added five regression tests in `tests/test_94ea7f95_paper_live_settlement.py`, including success, stale-evidence refusal, invalid HTTP response, wrong ticker, unrecognized result, and raw-response hash preservation.
- Verification: **625 passed, 15 subtests passed**; `pipeline.cli check-site` **ok** (30 pages, 26/26 data files parsed, 122 internal links, 0 secret hits, 23-entry ledger valid, 8 preregistrations verified, gate honesty true).
- This does **not** establish profitable trading or full five-league daily coverage. Published picks remain empty and gated; the current paper results are simulated, not actual account performance. See limitations and flagged gaps below.

## Code review record

### `pipeline/core/`

Read the implementation line-by-line and checked formulas/invariants against their definitions and local tests:

| Area | Review outcome | Review points |
|---|---|---|
| Stats / streaks | Correct in reviewed paths | Wilson interval, binomial survival, luck z-score, inverse-normal approximation; 9-of-10 window excludes DNPs and future observations; selection-noise/base-rate handling. |
| Parlay / estimators | Correct in reviewed paths | Gaussian-copula two-leg probability and simulation path, phi shrinkage, estimator disagreement, minutes-rate elasticity, context ridge model, log-loss blend. |
| Minutes / rest | Correct in reviewed paths | Core-absorption redistribution and rescaling; rest, back-to-back, 3-in-4, coordinate distance, and pinned home-court rate. |
| Gates / ledger / provenance / canonical | Correct in reviewed paths | G0–G8 outcomes, Wilson-vs-breakeven checks, hash-chain verification, freshness/provenance rejection, canonical JSON and Merkle hashing. |

One documentation-only nit remains: `MinutesRateModel.fit` describes a “per-36-minute scale” while the inspected implementation's `* 1.0` is a no-op. No behavior change was made for it.

### Kalshi and simulation code

Reviewed `pipeline/kalshi/{signing,fees,client,paper,events,paper_live}.py` and `pipeline/sim/{market_sim,strategy_lab}.py`.

- Signing uses Ed25519 over timestamp + method + path; query parameters are excluded. Demo mutations are gated by demo environment, explicit mutation permission, and `KALSHI_ENABLE_DEMO_ORDERS=1`.
- Paper fills are quote-size-capped and fee-aware. `PaperAccount.settle_trade` requires verified cells, a live source, and a fresh dataset, or an explicitly simulated settlement.
- The old `paper_live.py` resolution block directly changed trade state, payout, cash, and realized P&L, bypassing those checks and leaving settlement class/evidence null. The replacement fetches `GET https://demo-api.kalshi.co/trade-api/v2/markets/{ticker}` for each open trade and parses only a matching ticker with a YES/NO result. It uses the exact response hash from `pipeline.collectors.base.Fetch`; it does not manufacture a hash from a derived row. The new `kalshi_resolution` freshness window is seven days. `settle_trade` still rejects stale/future timestamps and failed provenance.
- Fetches are public read-only demo API calls; this change does not use credentials or place orders.
- The market-jump strategy, fee model coefficient, and any paper/simulation P&L remain research/simulation evidence, not proof of a robust edge. No threshold was tuned from observed results in this session.

## Requirement audit and current evidence

| Requirement area | Implementation evidence reviewed | Current status / caveat |
|---|---|---|
| Kalshi live chart, time windows, price axis, liquidity ladder | `docs/assets/js/{live,chart}.js`; `docs/data/live/markets.json`; official demo API source is `https://demo-api.kalshi.co/trade-api/v2/` | Implemented for captured markets. The page polls a generated snapshot; it is not a continuous exchange WebSocket feed. |
| Price jumps ≥ $0.10 and possible causes | `pipeline/collectors/kalshi_live.py`, `docs/assets/js/live.js` | Jump detection exists. A causal news item is not established automatically; `cause_status` remains unverified absent sourced evidence. |
| Topics and event grouping / YES-NO result | `pipeline/kalshi/events.py`, `docs/data/events.json`, live dashboard code | State model and result fields exist. The new paper settlement path fetches the individual market result directly and fails closed. |
| DraftKings price comparison and daily player props across NBA, NFL, NCAA football, NCAA men's and women's basketball | `docs/data/picks.json`, `docs/data/props_board.json`, `docs/data/props_9of10.json`; related pipeline builders | The table schemas and gates exist, but the current picks payload reports **0 publishable picks**. Verified official DraftKings prices and complete daily source coverage for all five leagues were not established by this audit. No picks should be represented as recommendations. |
| 9-of-last-10 picks / parlay validation, two estimators and disagreement headline | `pipeline/core/{streaks,parlay,estimators,gates}.py`, picks/props JSON | Logic and gates exist. Current 9-of-10 output is projection/unverified and not publishable; empty results are the honest outcome. |
| Official refresh: schedule, standings, stats, injuries, game results and player logs | `.github/workflows/{daily,data_refresh,nba_web_collect}.yml`; `pipeline/collectors/nba_web.py` | NBA official-web collector verifies finals against two pages and parses scores/periods, player logs and timestamped injury-report revisions. `daily.yml` explicitly says it does not ingest official sports data; no equivalent verified collectors for NFL, NCAA football, or NCAA basketball were confirmed here. Full all-league refresh requirement remains incomplete. |
| Injury PDF retention and diff | `pipeline/collectors/nba_web.py`; `data/injuries/nba/` outputs | Revision manifest, hashes, timestamps, parsed report and consecutive-revision status diff are implemented. The collector stores extracted `.txt` rather than original binary PDF files; literal PDF archival remains incomplete. |
| Rotation, availability, game-flow and injury redistribution | picks/rotation schemas and `pipeline/core/minutes.py` | Column/model support exists, but live, verified, per-player inputs are not populated for all requested leagues; do not treat blank/gated rows as validated game analysis. |
| Pre-registration, sealed ledger, publication hash before event, settlement stamp | `prereg/`, `PRE_REGISTRATIONS/`, `pipeline/core/{ledger,gates}.py`, `docs/data/ledger.json` | Eight preregistrations verify and the 23-entry ledger verifies. New paper-live settlements now store evidence/class. This audit did not independently establish a verified, settled real demo-account trade. |
| Market-anchored prior, HCA, luck, travel, total model, rho-priced parlays | `pipeline/core/{estimators,rest,parlay,minutes}.py`; strategy data | Reviewed implementation exists. Sparse/unverified source inputs keep strategies gated; no claim of validated out-of-sample advantage. |
| Flagging and official links | `pipeline/build/build_site.py`, `docs/data/flagged.json`, `docs/flagged.html` | Site gate audit passed. Unverified values must stay blank and flagged; the flagged page is non-blocking. |
| Connected-tool suite | `LIMITATIONS.md` | This session followed the GitHub-only instruction and made no connector calls. Vercel, Supabase, Linear, Notion, and Google Docs/Sheets deployment/state were not independently verified here; existing limitations and issue log remain the manual-review record. |

## Manual-review links

- Kalshi demo REST API base: <https://demo-api.kalshi.co/trade-api/v2/>
- Kalshi market lookup used for settlement: <https://demo-api.kalshi.co/trade-api/v2/markets/{ticker}> (replace `{ticker}` with an actual market ticker when manually reviewing; this report includes no private data)
- Official NBA injury-report hub referenced by the collector: <https://www.nba.com/players/injury-report>
- Kalshi API reference: <https://docs.kalshi.com/api-reference/markets/get-market>
- Implementation paths in this repository: `pipeline/kalshi/paper_live.py`, `pipeline/core/provenance.py`, `pipeline/collectors/nba_web.py`, `pipeline/collectors/kalshi_live.py`, `docs/assets/js/live.js`, `docs/assets/js/chart.js`.

## Irregularities / blockers

1. **No publishable player-prop picks now.** Current data is gated or empty; there is no basis to recommend bets or claim an edge over DraftKings.
2. **Coverage gap:** official NBA data collection is more complete than the other requested leagues. NFL and NCAA men's/women's basketball and NCAA men's football official daily schedule/stat/injury/game-log ingestion remains unverified or absent.
3. **PDF archive gap:** NBA injury revisions are represented by extracted text plus metadata/hash; source PDFs themselves are not retained as binary files.
4. **Demo performance not proven:** the portfolio figures in the site are `SIMULATED`. No actual accepted demo order, settled exchange account history, or profitable strategy was verified by this session. The compromised chat-pasted key remains unusable and must be rotated by an operator; no credentials were read or used.
5. **External project state:** PR #120 merged after this review began; this session did not edit its file scope. REQ-94-01 is closed in `COORDINATION.md`.
6. **External services/connectors:** this GitHub-only session made no Vercel or other connector calls. The Vercel PR status failed with the known `build-rate-limit` account limit; GitHub Pages deployment and live-site probe were separately verified below.

## Integration result

- PR [#145](https://github.com/itchywonton558-del/Zencoryx3/pull/145) merged to `main` at `2026-12-18T03:13:33Z`; merge commit `4c7871bcd614bd707b86d1bb1f52284b4cfae0f2`.
- Required GitHub CI passed; PR's Vercel status remained a non-required failure (`upgradeToPro=build-rate-limit`).
- GitHub Pages deploy run [50215534331](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50215534331) completed successfully. The GitHub Pages API reported `status=built` for <https://itchywonton558-del.github.io/Zencoryx3/>.
- Live-site probe [50215913201](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50215913201) passed: **185/185 files served correctly, 2/2 content markers**.
- The first deploy attempt immediately after the merge was cancelled by deployment concurrency while newer main pushes were queued. The subsequent deploy succeeded; no failed build was left as the final state.
