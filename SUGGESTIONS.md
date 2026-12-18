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
