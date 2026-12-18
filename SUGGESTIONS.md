# Suggestions — Site & Strategy Improvements (for review)

> Dedicated review section. Each suggestion has status: `proposed` / `done` /
> `rejected`. Implemented items are marked done with the file that implements them.

## Site / dashboard

| # | Suggestion | Status | Implemented in |
|---|------------|--------|----------------|
| D1 | Price chart: time axis selectable seconds/minutes/hours, price on Y, liquidity depth bars | done | docs/kalshi.html, docs/assets/app.js |
| D2 | Jump alerts ≥ $0.10 with linked context (market title + external search link) | done | docs/assets/app.js (`detectJumps`) |
| D3 | Topics separated; events grouped within topic (NBA/NFL/NCAAF/NCAAB-M/NCAAB-W) | done | docs/kalshi.html |
| D4 | Simplified charts: one main price line + depth strip, no clutter | done | docs/assets/app.js |
| D5 | Projection vs Bet split pages, never mixed | done | docs/projection.html, docs/bet.html |
| D6 | Injury banner shows revision time + retrieval time | done | docs/injuries.html |
| D7 | Settlement stamp visible on ledger + results | done | docs/ledger.html, docs/results.html |
| D8 | Rotation availability as its own column on picks | done | docs/picks.html |
| D9 | Disagreement headline, blend underneath (never single blended headline) | done | docs/picks.html, src/estimators.py |
| D10 | Parlay price: ρ-adjusted next to naive product | done | docs/picks.html, src/estimators.py |
| D11 | Live WebSocket feed (wss) with polling fallback | proposed | src/kalshi_client.py (WS stub; polling live) |
| D12 | News/event correlation feed for jumps (RSS → auto-link) | proposed | — (needs live mode + RSS source) |
| D13 | Mobile-first layout + keyboard shortcuts for trader (e.g., `1-5` topics) | proposed | — |
| D14 | Dark/light toggle + reduced-motion respect | proposed | — |
| D15 | Export picks/ledger to CSV/JSON for external review | proposed | data/*.json already exportable |

## Strategy / modeling

| # | Suggestion | Status | Implemented in |
|---|------------|--------|----------------|
| M1 | Two independent estimators; disagreement = confidence | done | src/estimators.py |
| M2 | HCA pinned to measured home-win rate | done | src/estimators.py |
| M3 | Luck z-score gate (refuse outside noise band) | done | src/estimators.py, src/strategy_engine.py |
| M4 | Rest/B2B/3-in-4 from schedule + travel from arena coords | done | src/estimators.py, data/arena_coords.json |
| M5 | Minutes redistribution (top-8 + replacement shares) | done | src/estimators.py |
| M6 | Market-anchored prior weighted by OOS log-loss | done | src/estimators.py |
| M7 | Total = possessions × PPP | done | src/estimators.py |
| M8 | Per-player game logs for injury-report players | done | src/fetchers.py, data/game_logs.json |
| M9 | Game-flow analysis (pace, fouls, FT rate) per matchup | proposed | — (needs live play-by-play) |
| M10 | Correlation matrix per parlay leg pair (not single ρ) | proposed | src/estimators.py (single-ρ v1) |
| M11 | Calibration curve per strategy (reliability diagram) | proposed | — |
| M12 | Walk-forward OOS evaluation with embargo | done | src/strategy_engine.py |
| M13 | Leaderboard with luck-adjusted ROI (shrinkage) | done | src/strategy_engine.py |
| M14 | Originate NCAAB lines in-house; validate vs closing lines only | done | src/strategy_engine.py |

## Process

| # | Suggestion | Status |
|---|------------|--------|
| P1 | Pre-registration frozen before first bet per strategy | done (PRE_REGISTRATIONS/) |
| P2 | Hash published before tip, verified after settle | done (src/ledger.py) |
| P3 | Freshness + provenance gates before rebuild | done (src/scheduler.py) |
| P4 | Flagged for Review page for unverified/irregular items | done (docs/flagged.html) |
| P5 | Weekly robustness critique (bootstrap, sensitivity) | proposed — see STRATEGY_HYPOTHESIS.md §6 |

### Additions — session `arena-0beb8db7` (2026-12-17)

| # | Suggestion | Status | Implemented in |
|---|------------|--------|----------------|
| D16 | Show snapshot age / cadence badge on the dashboard so a trader can see how stale the book is | proposed | — (watchdog prints `age_min` in Actions logs) |
| D17 | Surface `paper_summary.json` (entries/settled/gate status) directly on the root dashboard card | proposed | data exists at `data/site/paper_summary.json` |
| M15 | Pre-register a v3 jump spec (threshold/quote definition) BEFORE any v3 bet; never tune v2 post-hoc | proposed | see QUESTIONS Q13 |
| M16 | Replay harness over `ticks.jsonl` to measure jump frequency per cadence before choosing a v3 threshold | proposed | ad-hoc analysis done in COORDINATION B03 log; harness not built |
| P6 | Push-triggered snapshot watchdog while the GitHub scheduler never fires | done | `.github/workflows/snapshot_watchdog.yml`, `tests/test_snapshot_watchdog.py` |
| P7 | Backtest accepts an explicit trades file (paper trades live in a different ledger than strategy trades) | done | `python/backtest.py` (`python python/backtest.py <id> <path>`) |
| P8 | Gate evaluation fails closed on missing/malformed trade fields instead of raising KeyError | done | `python/strategies.py` (`_all_have`, spec_error path) |
| P9 | Results feed keeps exactly one row per game (upsert, later verified retrieval wins) | done | `python/data_pipeline.py` (`record_result`) |
| P10 | Daily props runner publishes its blocked status every refresh cycle instead of going stale | done | `python/run_daily.py` step in `.github/workflows/data_refresh.yml` |

### Additions — session `arena/51ae92d1` (2026-12-17)

| # | Suggestion | Status | Implemented in |
|---|------------|--------|----------------|
| D18 | Live board: capture-age badge, 30s auto-poll with pause/resume, fail-soft WebSocket probe badge, open-events strip with countdowns, jump rows linked to Canvas + news-search candidates, order-book depth totals | done | docs/live-sports.html, docs/assets/js/live_sports.js, docs/assets/css/site.css |
| D19 | Daily props & parlays page: per-league morning board (NBA/NFL/NCAAF/NCAAB-M/NCAAB-W), model-prob / DK-price / edge cells left blank and flagged until each is sourced, bet-table gate status, 9-of-10 parlay card with ρ-vs-product pricing rule | done | docs/props.html, docs/assets/js/props.js |
| D20 | Front-door cards for the props board and the live board; nav entry "Daily props & parlays" | done | docs/index.html, docs/assets/js/site.js |
| M17 | Publish per-player game logs (date, opponent, minutes, points, rebounds, assists, pre-game line, cleared flag) to docs/data/game_logs.json so the 9-of-10 club becomes computable instead of a rule | done (NBA; NFL/NCAA still blank+flagged — see Q15) | `scripts/morning_props_check.py` → `docs/data/game_logs.json` (session arena-531ef79b); logs from `data/game_logs/nba/*.jsonl` (official box scores, per-row URL + SHA-256) |
| P11 | Keep the "beats the price" comparison against DraftKings literal: never substitute another book's price into it; hold the bet table empty (F-06) until a licensed feed is connected | done | docs/props.html (posting rule), docs/picks.html §F-06 |
| P12 | Auto-poll never overwrites a fresher capture and holds the last good document on failure (fail-soft, not fail-silent) | done | docs/assets/js/live_sports.js (`pollOnce`) |

### Additions — session `arena-06b99bf5` (2026-12-17)

| # | Suggestion | Status | Implemented in |
|---|------------|--------|----------------|
| D21 | Dashboard: sub-minute chart windows (30s/1m/5m), a board of recent ≥10¢ moves across ALL markets (not just the selected one), and a live demo-account portfolio read-out from `data/demo/summary.json` | done | `dashboard.html`, `assets/kalshi.js` |
| D22 | Evidence capture on a schedule that survives GitHub cron starvation: hourly cron + re-arm on completed `ci` runs with a 45-minute minimum interval (prevents jina flood) | done | `.github/workflows/relay_capture.yml` |
| M18 | Every XVENUE cycle report labels which DK channel produced the price (`full_table_v1` / `compact_row_v1` / `week_page_v1`) so a future de-vig bias audit can be per-channel | done | `relay/api/dk.js`, `supabase/functions/zencoryx3-demo/index.ts` (attempt records) |
| M19 | A DraftKings **player-props** odds channel — the flagship 9-of-10 parlay hypothesis stays untestable until one exists (game moneylines only today; direct fetch 403, reader works) | proposed | — (blocked: F-06 / M19) |
| P13 | Map-row pipeline: pair Kalshi event tickers with DK event URLs from committed captures only, fail-closed on 0 or >1 matches, propose to a review file — never infer an id | done | `scripts/dk_map_pair.py` → `data/demo_exec/map_proposal_*.json` (2 rows proposed & applied this session) |
| P14 | Owner sets `KALSHI_KEY_ID`/`KALSHI_PRIVATE_KEY` as repo Actions secrets (one `gh secret set` command; integrations get 403) so signed demo cycles keep running after this session without dispatch inputs | proposed | — (see COORDINATION session-06b99bf5 credential note) |

### Additions — session `arena/531ef79b` (2026-12-18)

| # | Suggestion | Status | Implemented in |
|---|------------|--------|----------------|
| D23 | Props board: "Cleared in last 10" column with 9-of-10 badges, two-estimator model probabilities with disagreement as the headline, edge vs the Kalshi ask (labelled — DK stays F-06 blank), and every parlay quote printed as naive product beside the ρ-priced number | done | `docs/assets/js/props.js`, `docs/data/props_9of10.json` |
| D24 | Price-context gate: refuse to project an edge against a quote captured at/after tip (`occurrence_datetime`), publishing the refusal reason instead of a stale "edge" | done | `scripts/morning_props_check.py` (Q16 asks for policy confirmation) |
| M20 | Wire `scripts/morning_props_check.py` into the daily workflow as the morning props pass (append-only pass history `data/site/props_passes.jsonl` already records every run's counts, validation Brier and notable rows with source URLs) | proposed | — (daily.yml owner) |
| M21 | Extend verified game logs to NFL (official nfl.com box scores) and NCAA (ncaa.com) so the engine's blank+flagged KXNFL*/KXNCAAB*/KXNCAAWB* prop rows become computable with no code change | proposed | — (blocked on Q15 source decision) |
| P15 | Weekly calibration report generated from `data/site/props_passes.jsonl`: model Brier vs base rate over the growing settled-market sample, and the S7 paper ledger ROI beside the marketlab replay — three data classes kept separate (Q17) | proposed | — (cheap script once passes accumulate) |
| P16 | Keep the promotion gate counting only hash-chained paper settlements from pre-registered strategies; never let RECORDED-REPLAY graded rows or demo fills count toward the 200 | proposed | — (rule stated in `reports/strategy_lab_531ef79b.md` §6, needs owner ruling Q17) |
## 2026-12-17 — Morning props run (arena-4a4ab24f)

- **S-91: Two-sided quotes or no bet.** Every tonight market was one-sided (ask-only, no resting
  bids) at 10-lot size. Two-sided depth or signed liquidity on the demo book would make the NO side
  executable and roughly double the live decision surface.
- **S-92: Same-day afternoon injury feed.** The 10:00 AM report left DAL/IND as NOT YET SUBMITTED,
  which gates every DAL/IND prop. A 5:00 PM ET capture (already the league's next revision) in the
  runner would turn conditional rows into decisions the same evening.
- **S-93: Publish estimator disagreement as a first-class price.** Flagg 4+ STOCK carried +12.4¢
  of model-vs-market gap while Gafford 2+ STOCK's 9/10 run carried 0.21 disagreement + luck z 4.08.
  A "disagreement-adjusted confidence" column (or stake multiplier) would monetize exactly the cases
  the veto currently just rejects.
- **S-94: DK parlay price capture.** With SGP legs captured but prices unrecoverable (IRR-DK-ODDS),
  the 6-pair parlay board can never convert to bets. A licensed odds feed or a working DK capture
  path is the single biggest unlock for the 9-of-10 product.

## 2026-12-18 — Live & interactive site improvements (arena-4a4ab24f)

- **S-95: Auto-refreshing price tape with s/m/h granularity.** The Time × price study and the live
  tracker share a clock — one chart component with second/minute/hour buttons and ≥10¢ jump pins
  (each pin links the event page + any captured news URL) would make the dashboard decision-ready.
  Data contract: reuse `data/site/kalshi/ticks.jsonl` (ts, book, close_time) + candles.
- **S-96: Live positions strip on the picks page.** Open demo orders/fills (data/demo/trades.jsonl
  + data/demo_exec/) as a sticky strip: position, entry price, current mark, time-to-close — the
  trader sees P&L and decay (time-to-close is the dominant volatility covariate per the study) in
  one place instead of across three pages.
- **S-97: Depth ladder widget.** "How many contracts are available at a given price?" — the tick
  records carry yes_ask_size/no_ask_size; a compact ladder (price → size) per selected market,
  refreshed with the tape, answers the liquidity question the brief asks.
- **S-98: Jump-annotation feed tied to the falsification log.** Every ≥10¢ move on tracked markets
  gets a row: timestamp, before/after price, suspected cause (game clock event, injury wire,
  resolution window) with a link or blank+flag. Feeds both the dashboard and the reversion research.


---

## Status updates & new live/interactivity ideas — 2026-12-18T23:55Z (`arena-1b496f4e`)

| # | Suggestion | Status | Implemented / detail |
|---|---|---|---|
| D13 | Keyboard shortcuts for trader navigation (`1`–`6`) | done (partial; mobile responsive polish still open) | `docs/assets/js/command_center.js` (`1` Dashboard, `2` Live tracker, `3` Live sports, `4` Morning props, `5` Trade analytics, `6` Flagged) |
| D15 | Export datasets to JSON for external review | done (JSON links; CSV button still proposed) | `docs/index.html` Data exports section |
| D16 | Snapshot age / cadence badge on the dashboard | done | `scripts/build_command_center.py` + `docs/data/command_center.json` + `docs/index.html` (`fresh` / `aging` / `stale` / `missing`) |
| D17 | Surface `paper_summary.json` directly on root dashboard card (alongside separate observed demo card) | done | `docs/index.html` + `docs/assets/js/command_center.js` |
| D18 | Automated Supabase CLI deploy workflow (`SUPABASE_ACCESS_TOKEN`) for `zencoryx3-demo` with post-deploy health + 405/401 contract probe | proposed | Eliminates MCP 90 KB inline-paste risk for E6-2 |
| D19 | Live WebSocket / Supabase Realtime ticker stream feeding `kalshi.html` without page reload | proposed | Reuses existing `wss://external-api-ws.demo.kalshi.co/trade-api/ws/v2` spec |
| D20 | Jump-to-news RSS & official injury diff auto-linker on ≥ `$0.10` move pins | proposed | Turns "cause unverified" jump pins into sourced timestamps |
| D21 | Nightly auto-mirror from `docs/data/command_center.json` to Notion & Google Sheets | proposed | Replaces hand-maintained snapshots so mirrors never drift from git |
| D22 | Add the 7 `index-linked` pages into shared `docs/assets/js/site.js` `NAV` + wire `build_command_center.py` into `pages.yml` after PR #205 merges | proposed | Logged as cross-scope request in `COORDINATION.md` |
