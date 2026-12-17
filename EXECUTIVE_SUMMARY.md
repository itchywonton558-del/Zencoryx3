# Executive Summary — Zencoryx3

**Date:** 2026-12-17 · **Status:** System built end-to-end; running in SIMULATED mode in sandbox (see Limitations L-01). No live bets published.

## The bet in one sentence

Publish only player-prop bets where a **disagreement-checked model probability**
beats the **DraftKings implied probability** by a pre-registered edge, built
only from players who cleared the line in **9 of their last 10** games — and
prove it with hash-sealed, pre-registered, out-of-sample paper trades on the
Kalshi demo account before any real money is considered.

## What was built

- **Data pipeline** (`src/fetchers.py`, `src/scheduler.py`): refreshes official
  schedule, standings, three team-stat pages (traditional/opponent/advanced),
  injury PDFs (stored + diffed), and per-game results. Rebuild is gated on
  freshness (<24 h) + provenance (allowlisted official domain + hash match).
- **Two independent estimators** (`src/estimators.py`):
  - **A — Possessions × PPP:** pace × points-per-possession for totals and
    team scoring (never an average of scoring averages).
  - **B — Efficiency margin:** offensive minus defensive rating per 100 poss.
  - **Headline = disagreement |A − B|.** Blend underneath, weighted by
    measured out-of-sample log-loss. Market-anchored prior blends model line
    with closing line using the same weights.
  - **Home-court advantage pinned** to measured home-win rate:
    `HCA = logit(home_win_rate) × scale` — not freely fitted.
  - **Luck z-score** per team; strategies leaning on a team with |z| > 2.58
    are refused publication.
  - **Rest / back-to-back / 3-in-4** computed from the official schedule;
    **travel distance** from a sourced arena-coordinate table (haversine).
  - **Minutes redistribution:** top-8 shares + replacement shares when a
    player is out (proportional to remaining rotation, documented).
  - **Parlay pricing with measured ρ** (Gaussian-copula approximation) printed
    next to the naive product — never withheld.
- **Prop engine** (`src/strategy_engine.py`): 9/10 clear-rate filter → edge vs
  DraftKings → validation gates → picks for every upcoming slate across
  NBA / NFL / NCAAF / NCAAB-M / NCAAB-W. Rotation availability is its own
  column on the picks page.
- **Kalshi demo trading** (`src/kalshi_client.py`, `src/paper_trader.py`):
  Ed25519-signed REST client for `demo-api.kalshi.co`, automated simulated
  trades, tracked to resolution (YES/NO), portfolio P&L, trades categorized
  by strategy/type, leaderboard scoring (ROI, log-loss, Brier, hit rate).
- **Tamper-evident ledger** (`src/ledger.py`): SHA-256 hash chain; hash
  published before tip; verified after settlement from official finals;
  settlement stamp kept visible.
- **Live dashboard** (`src/dashboard_server.py`, `docs/`): price chart with
  time axis (seconds/minutes/hours selectable) × contract price, liquidity
  depth (contracts available per price), jump alerts ≥ $0.10 with linked
  context, topics separated, events grouped within topic, portfolio panel.
- **GitHub Pages site** (`docs/`): landing + subpages (Picks, Kalshi Live,
  Injuries, Results, Leaderboard, Ledger, Projection, Bet-gated, Flagged for
  Review, Suggestions, Executive, Questions, Limitations). Every table row
  has an official source link or is blank + flagged unverified.

## Three pre-registered strategies (frozen before first bet)

| ID | Name | Signal |
|----|------|--------|
| S1 | `prop-9of10-edge` | 9/10 clear-rate + edge ≥ 0.05 vs DraftKings |
| S2 | `parlay-rho-9of10` | 2–3 leg parlays from S1 pool, ρ-priced, edge ≥ 0.05 |
| S3 | `kalshi-momentum-jump` | Kalshi price jump ≥ $0.10 + disagreement < threshold |

Full specs: [PRE_REGISTRATIONS/](PRE_REGISTRATIONS/).

## Current performance (SIMULATED — not real)

Pipeline run in simulated mode generated `data/` outputs so the site and
tests are verifiable end-to-end. **These numbers are synthetic and must not
be used for decisions.** Real performance requires live mode outside the
sandbox (Kalshi + sports sites are TLS-blocked here — see LIMITATIONS.md).

## Top risks / blockers

1. **No live data in sandbox** — Kalshi demo + official sports sites blocked.
   Live trading cannot be verified until run outside sandbox / in GitHub Actions.
2. **DraftKings odds feed is not an official documented API** — prices need a
   sourced snapshot process; until then DraftKings columns stay unverified.
3. **Kalshi private key was pasted in chat** — rotate it; supply via env only.
4. **NCAA lines are originated in-house** — no market to beat; validation is
   purely out-of-sample log-loss vs closing lines. Treat as leaderboard, not edge.

## Recommendation

Approve live-mode run in GitHub Actions (secrets via env), 30-day paper-trade
evaluation against pre-registered gates, then review Flagged for Review page
before any real-money discussion. No manual input is required from the owner
beyond rotating the Kalshi key and reviewing flagged items.

## Session update — 2026-12-17 04:10–05:05Z (`arena-0beb8db7`)

- **Picks: still 0, by design.** `python/run_daily.py` now runs in every scheduled refresh and
  publishes `publication: blocked` with the exact missing artifacts (schedule, standings, stats,
  injuries, results). No value is inferred; the props maths (9-of-10, ρ-priced parlays, luck-z)
  is unit-tested against synthetic fixtures only.
- **Kalshi paper strategy v2: 7 real snapshots → 10 paper entries, 1 settled, −99.07¢.**
  Spec-frozen signals only (fades on ≥10¢ jumps within ≤35 min). The one settled trade
  (demo-BTC hourly, YES@99¢) resolved **no** and lost 99.07¢ including fee; 9 game-prop
  entries are open with server-owned close times (8 on 2026-12-19, 1 on 2026-12-24;
  MTM −6¢ at last bid).
  Gate: insufficient sample (1/200). Full table: `reports/b03_paper_strategy_status.md`.
  **No profitability claim — the only settled trade lost.**
- **The repository's scheduler is dead.** 431 Actions runs, **0** `schedule` events (F-19).
  A push-triggered snapshot watchdog keeps data fresh while merges are active; fixing the
  scheduler is an owner action (QUESTIONS Q11).
- **No demo order was placed by this session.** Demo hosts are TLS-blocked from the sandbox and
  the token cannot write Actions secrets (F-21). Execution is claimed by session `arena-ad1e66d8`.
  The chat-exposed key is still not in the repo and still needs rotation.
- **Code review (tasks 4/5 takeover) shipped 9 fixes** with regression tests: one-row-per-game
  results, fail-closed gates on malformed trades, estimator divisor, ledger outcome validation,
  legacy snapshot removal (REQ-A), backtest trades-path argument. Test suites: 266 + 24 passing.

## Session update — 2026-12-17 15:35–15:50Z (`arena/51ae92d1`) — props system + live board

- **Daily props board shipped** (`docs/props.html`): the morning board for the NBA, NFL, NCAAF,
  NCAAB-M and NCAAB-W, built from the 15:35Z demo capture (8 player props with strikes and books).
  The posting rule is literal — post only where the numbers beat the price DraftKings is offering —
  so the model-probability, DK-price and edge cells render **blank with an unverified badge** and
  the bet table stays empty until both a model number and a sourced DK price exist (F-06). A day
  with nothing posted is the designed result, not a defect.
- **9-of-10 parlay card is a rule, not a number.** A player enters the daily card only with a
  10-game log showing the line cleared ≥9 times. Per-player game logs have not been published
  (`data/game_logs/` is empty), so the card renders its evidence requirement and stays empty;
  candidates are never inferred. When logs land, every card prints naive product **and** the
  measured-ρ price (pipeline/core/parlay.py) — a product-only quote is refused (G6).
- **Live sports board is now actually live**: 30s auto-poll of the capture with pause/resume,
  capture-age badge (45-min staleness flips the dot), fail-soft WebSocket probe badge, an
  open-events strip with close countdowns, jump rows linked to Canvas + news-search candidates
  (explicitly labeled starting points, never claimed causes), and order-book depth totals per side.
- **Verified before publishing**: 421/421 tests pass; `pipeline.cli check-site` ok
  (26 pages, 101 internal links, 0 secret hits, ledger 23 entries ok, 7 pre-registrations verified);
  jsdom smoke test renders all 26 pages cleanly including the two touched pages.
- **Still 0 picks published, still by design.** No profitability claim anywhere. The chat-exposed
  Kalshi private key remains outside the repo and must be rotated by the owner (Q14).
