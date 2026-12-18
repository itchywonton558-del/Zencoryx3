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

## Session update — 2026-12-17 15:34Z dispatch → 15:45Z (`arena-f9fdb0c7`, T20)

- **Scheduler now fires.** Earlier "0 schedule events ever" (F-19) is obsolete:
  `Data refresh` (schedule, run 50065642848), `Kalshi sports capture` and
  `marketlab` scheduled runs succeeded on main today. Four fresh dispatches by
  this session all succeeded: data_refresh 50090120730, kalshi_sports
  50090126596, marketlab 50090132172, refresh 50090138071 (dry-run probe).
- **Fresh live capture 15:35Z** (`docs/data/kalshi_sports.json`, sha-provenance
  per request, 0 errors): 20 markets published (12 games + 8 props), 50
  resolutions, 14 ≥10¢ jumps, 2,949 history points. Dec 17 NBA props present
  (DAL@PHI, POR@IND, ATL@DEN) but demo books are degenerate (e.g. yes bid
  0.03¢ / ask 90¢) — **flagged, not traded**: demo liquidity is not a price.
- **Paper P&L is negative and honest.** `kalshi_jump_reversion_v2`: 10/10
  settled, 1 win, net **−242.57¢** (incl. fees). MarketLab replay on recorded
  demo candles: 825 trades, 218 graded, net **−1,422.92¢**, ROI −10.1%,
  **0 strategies promoted** (jump_fade −400.51¢, momentum −891.24¢,
  mean_reversion −191.31¢, longshot_fade +60.14¢ on small n). Gates refuse —
  this is the falsification machinery working, not a profitability claim.
- **Dec 17 verified addendum** (`docs/data/verified_addendum_2026_12_17.json`,
  input sha256 in file): NBA standings re-captured post-Dec-16-finals
  (30 teams, pinned HCA home-win rate **203/394 = 51.52%**; DEN/IND neutral
  games explain the +1 sync delta); NBA Dec 17 slate 3 games (IND and DAL on
  back-to-backs); NCAA D1 slates **18 men's / 35 women's** games from
  ncaa.com scoreboards — pairings only, scores null (unplayed at capture).
- **Bet surface: still 0 picks.** DraftKings prop prices remain UNVERIFIED
  (no sourced snapshot exists), results feed rows empty at last check, and no
  strategy has ≥200 settled OOS bets. Publishing a pick now would violate the
  no-hallucination rule. Projection surface unchanged.
- **Demo execution still blocked by credentials, verified not assumed:**
  latest `Live demo trading (v2)` schedule run 50063505057 succeeded but
  committed no live-demo evidence (blocked path), `gh secret list` → HTTP 403
  for this token, and no `reports/live_demo/` exists on main. The Ed25519 key
  pasted in chat was never used or written to the repo; it must be rotated by
  the account owner and set as `KALSHI_KEY_ID`/`KALSHI_PRIVATE_KEY` repo
  secrets before any demo order can be placed (LIMITATIONS L-02/F-21).
- **Verification:** `pytest tests/ python/tests` **446 passed**;
  `pipeline.cli check-site` ok (25 pages, 20 data files, 94 links, 0 secret
  hits, ledger 23 entries ok, gate_honesty true); `python/site_check.py` ok
  (22 pages validated).

### Correction (post-merge of origin/main 07768d0, same day)
- A parallel session's `demo_trades.yml` passes at 15:37Z/15:39Z committed
  `data/demo/summary.json`: 9 trades, 2 settled (1 won), net **−$0.44** incl.
  $0.03 fees, 7 rejected, gate insufficient sample (2/200). Its own probe says
  `auth_ok: false` / "no signer", which sits uneasily with its "real orders"
  disclaimer — flagged for review (F-21 addendum in COORDINATION log), not
  counted as authenticated execution. The credential-transport audit
  (PR #79, `reports/audit-2026-12-17-session-259925ea.md`) removed dispatch-input
  keys entirely; secrets-only from now on. My earlier "no live_demo evidence"
  referred specifically to `demo_live.yml`/`reports/live_demo/`, which remains absent.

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

## Session update — 2026-12-18 01:15–02:00Z (`arena/531ef79b`) — morning props engine + strategy evidence

- **The 9-of-10 club is now computable, not a rule.** `scripts/morning_props_check.py` reads the
  official NBA game logs (10,109 rows, each with its box-score URL + payload SHA-256) and
  publishes `docs/data/game_logs.json` in the contract the props page consumes: one row per
  player per game with the line and a cleared flag. **Line definition (stated on every row):**
  the market's own strike applied to recent games — "cleared tonight's line in 9 of his last 10" —
  because no historical bookmaker line feed exists in this repo (F-06) and none is invented.
- **First real club + first real abstention (capture 2026-12-17T15:35Z):** Caleb Martin 2+ REB
  (10/10), Kingston Flemings 2+ REB (9/10), Cameron Johnson 2+ REB (9/10) — and **zero bets**,
  because the conservative two-estimator probability did not beat the ask by the frozen 5¢ bar
  (and the quotes were already in-game; the new price-context gate refuses those). A hot streak
  is not a bet when the market prices it higher than the model. The posting rule held.
- **Two independent estimators, disagreement as the headline** (per the research brief):
  E1 = empirical-Bayes clear rate with a 90% Wilson lower bound; E2 = method-of-moments negative
  binomial season survival. `conservative_p = min(Wilson-low(E1), E2)`; |E1−E2| is published as
  the primary confidence signal and anything above 0.15 refuses publication.
- **Out-of-sample validation on real settled Kalshi props:** model Brier **0.174 vs 0.212**
  base-rate (46 markets, capture 15:35Z) and **0.186 vs 0.234** (32 markets, capture 01:44Z) —
  fitted only on games strictly before each market's game date. Small samples; reported as such
  (`data/site/props_model_validation.json`, per-row market URLs).
- **Strategy pre-registration before any bet:** `prereg/S7_props_two_estimator.json` frozen
  2026-12-18T01:37:44Z (hash `30880318…`) — signal, thresholds (edge ≥ 5¢, disagreement ≤ 0.15,
  ≥ 10 games), universe, fee model, settlement rule. The forward paper loop seals qualifying
  picks into a hash-chained ledger (`data/paper/props_edge_ledger.jsonl`) and settles **only**
  from official box scores; tonight: 0 qualified → 0 sealed (ledger verified).
- **Honest performance state:** no strategy has made money yet. Marketlab RECORDED-REPLAY:
  1,169 trades, 263 graded, −10.96% ROI after fees — the machinery does not invent profit where
  none exists. Promotion gate stays closed at 200 settlements. Full critique (in-game quote
  contamination, estimator dependence, line-definition risk, multiple looks):
  `reports/strategy_lab_531ef79b.md`.
- **CI defect found and fixed:** `tools/assert_kalshi_tracker.mjs` required the SIMULATED tier
  whenever a synthetic fixture replaced the capture — an invariant that predates the LIVE
  workflow snapshot (`docs/data/live/markets.json`). It was failing the Kalshi capture workflow
  on any tree containing a live snapshot. Fixed to accept a labelled lower tier (SIMULATED or
  LIVE demo feed) while keeping the strict half: a fixture is never labelled REAL. Capture
  workflow green afterwards (run 50203556550).
- **Verification:** 510/510 tests pass (9 new contract tests incl. a seal→settle→PnL round trip);
  `pipeline.cli check-site` ok (28 pages, 8 pre-registrations verified, ledger 23 entries,
  gate_honesty true); jsdom smoke renders props.html (3 tables, 19 rows) with the new model
  columns, the 9-of-10 badges and the ρ-vs-naive parlay quotes.
- **Still required from the owner:** rotate the chat-exposed Kalshi key (F-03/Q14). It is in no
  file, log, workflow or page. No authenticated Kalshi call was made this session.


---

## Live Status Update — 2026-12-18T23:55Z (`arena-1b496f4e`)

> **Why this section matters:** Earlier sections above capture the 2026-12-17 / early 2026-12-18
> state (when Kalshi auth was unverified and only NBA logs existed). The numbers below are read
> verbatim from committed repository artifacts via `scripts/build_command_center.py` →
> `docs/data/command_center.json` (`0` errors, `17 fresh / 2 aging / 0 stale / 0 missing`).

### Current headline metrics (strictly separated by evidence class)

| Surface / Class | Metric | Value (UTC timestamp) | Source artifact |
|---|---|---|---|
| **OBSERVED · Kalshi Demo** | Auth probe | `HTTP 200`, `auth_ok: true`, `external-api.demo.kalshi.co` (`2026-12-18T23:43:19Z`) | `data/demo/probe.json` |
| **OBSERVED · Kalshi Demo** | Account balance / positions | `$4,979.9658` cash, `$14.12` portfolio value, `18` exchange positions | `data/demo/portfolio.json` |
| **OBSERVED · Kalshi Demo** | Runner settled P&L / gate | `+$0.42` net settled (`$0.16` fees), `10` filled/open, `12` rejected, `insufficient sample (5/200)` (`23:54:38Z`) | `data/demo/summary.json` |
| **OBSERVED · Kalshi Demo** | Hash-chained demo ledger | `168` entries, `verifies: true` (head `9ec2220661de…`) | `data/demo/summary.json` |
| **OBSERVED · Trade analytics** | Demo-runner rows | `84` rows (`53` no-fill, `13` resting, `12` rejected-observe, `4` settled-verified, `2` filled-unsettled) | `docs/data/trade_analytics.json` |
| **SIMULATED · Paper tracker** | Continuous jump-reversion v2 | `1,542` markets seen, `16` entries (`15` settled, `1` open), `-216.25¢` (`-$2.16`) settled (`23:46:40Z`) | `data/site/paper_summary.json` |
| **SIMULATED · Baseline fixture** | Pipeline fixture portfolio | `$964.52` equity, `17` trades (`0` graded), ledger `23` entries verified | `docs/data/paper.json`, `docs/data/ledger.json` |
| **RECORDED-REPLAY · Market lab** | After-fee strategy replays | `2,358` trades (`274` graded), `-11.4%` ROI, `0` promising, `0` robust (`23:48:46Z`) | `docs/data/market_lab.json` |
| **RECORDED-REPLAY · Time × price** | Series / resolved sample | `8,085` tickers, `22,264` pts, `144` resolved mkts (`783` obs, `23:48:08Z`) | `docs/data/time_price.json` |
| **OBSERVED · Game logs** | Five-league log rows | `107,542` rows (`NBA 10,185 · NFL 427 · NCAAF 73 · NCAAB-M 49,216 · NCAAB-W 47,641`) | `docs/data/game_logs.json` |
| **PROJECTION · Props** | 9-of-10 / Morning props | `32` scanned (`4` hit 9/10, `2` parlay pool); `23` morning rows, `0` bets, `1` cond, `5` parlays | `docs/data/props_9of10.json`, `docs/data/morning_props.json` |
| **LIVE · Public capture** | Kalshi sports capture | `48` markets, `19` jumps ≥ `$0.10`, `trading_active: true` (`22:17:37Z`) | `docs/data/kalshi_sports.json` |
| **GATED · Bets** | Published picks | `0` (`dk_odds_captured: false` on `main`; PR #206 pending for DK feed) | `docs/data/picks.json` |
| **GOVERNANCE · Sources / Flags** | Registry & review queue | `12/23` validated; `33` flagged (`4` high, `23` medium, `6` low) | `docs/data/sources.json`, `docs/data/flagged.json` |

### What changed this session (`arena-1b496f4e`)
- **Command Center landing page (`docs/index.html`)** rebuilt on top of a deterministic, zero-inference aggregator (`scripts/build_command_center.py` → `docs/data/command_center.json` + `docs/assets/js/command_center.js`): dataset freshness/cadence badges (`D16`), live observed demo card separated from simulated paper & replay cards (`D17`), 5-league coverage matrix, complete **41/41 page directory** (including `docs/timeprice.html` from PR #205 and the 7 pages not yet in `site.js` nav), JSON exports (`D15`), and trader keyboard shortcuts `1–6` (`D13`).
- **Connected-apps live audit & security check (E6-2):** verified committed `supabase/functions/zencoryx3-demo/bundle.ts` is byte-identical (`90,382 B`, `sha256: 718a96ec…5c756d`) to `scripts/build_edge_function.mjs`, confirmed live Supabase `zencoryx3-demo` is still v16 (pre-hardening), and documented why an inline 90 KB MCP paste without post-upload SHA verification was refused in favor of CLI deployment (`supabase functions deploy zencoryx3-demo --no-verify-jwt --project-ref feaxzaenefobyfiuyyur`). Also synced factual status to Linear (`X24-39`, `X24-42`) and Notion.
- **No profitability claim:** neither recorded replays (`-11.4%` ROI, `0` robust) nor the `4/200` demo sample (`+$0.14`) establishes a profitable edge. Promotion gates remain closed.
- **Still needed from owner:** rotate the chat-exposed Ed25519 key (`X24-37`), deploy hardened `zencoryx3-demo` v17 via Supabase CLI, decide official DraftKings feed acceptance (`X24-40` / PR #206), and answer `X24-44` (`z7_ticks` export) / Q17–Q18.
