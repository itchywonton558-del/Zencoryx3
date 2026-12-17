# Strategy Profitability Analysis & Robustness Critique — 2026-12-17

Session `arena-06b99bf5` (task 41). Every number below is read from a committed
artifact; the artifact path is the source. Nothing is inferred, imputed, or
carried over from memory. **No strategy is promoted by this document** — the
gates decide, and right now the gates say no.

## 1. Evidence classes (what we actually have)

| Class | What it is | Where | Count |
|---|---|---|---|
| RECORDED-REPLAY | Real Kalshi demo prices (30-min snapshots + candlesticks), simulated fills at the recorded quote, settlement only from recorded official results | `data/marketlab/report.json`, `data/marketlab/candles/`, `data/marketlab/resolutions.json` | 8,046 series points (3,221 dropped for no reference price, never imputed), 2,239 tickers, **115 resolved tickers** |
| OBSERVED-LIVE | Real orders on the Kalshi demo exchange | `data/demo/summary.json`, `data/demo/trades.jsonl`, `data/demo/ledger.jsonl` | 9 orders attempted, **2 settled**, 7 rejected |
| OBSERVED-CAPTURE | Raw Kalshi public API + DraftKings renders fetched this session | `data/demo_exec/capture_*_2026-12-17T1553Z.*` | 3 event series + 2 DK page renders |
| DRY-RUN | Engine evaluation, no orders | `data/demo_exec/cycle_xvenue_dry_*.json`, `execute_execute-dry_*.json` | 4 runs (see §4) |

Replay ≠ track record. Replay fills assume the recorded quote with no adverse
selection beyond the displayed size; live fills proved that assumption can
break (one live rejection was `insufficient_shard_balance`, one jump-fade loss
filled 25.7 min after the jump). Treat replay ROI as an upper bound on
execution quality, not a forecast.

## 2. Headline: all four recorded strategies fail promotion gates

From `data/marketlab/report.json` (generated 2026-12-17T15:40:27Z):
**836 trades, 218 graded, net −1,422.92¢ on 14,139.9¢ staked (ROI −10.06%),
`promising: 0`, `robust: 0`.**

| Strategy (frozen) | Graded | Net ¢ | ROI | Win | G1 n≥30 | G2 PnL>0 | G3 bootstrap CI LB>0 | G4 chrono halves both ≥0 | G5 topic conc. | Bonferroni LB ¢ |
|---|---|---|---|---|---|---|---|---|---|---|
| `jump_fade_v1` (≥10¢ jump → fade) | 55 | −400.51 | −17.9% | 34.5% | pass | **fail** | **fail** [−1074.2, +271.5] | **fail** (+234.8 / −635.4) | pass | −1182.34 |
| `longshot_fade_v1` (≤15¢ longshot ask → buy favorite) | 60 | **+60.14** | **+1.1%** | 96.7% | pass | **pass** | **fail** [−239.7, +275.1] | **fail** (+102.8 / −42.7) | pass | −294.71 |
| `mean_reversion_v1` (≥15¢ overshoot → fade) | 43 | −191.31 | −11.0% | 37.2% | pass | **fail** | **fail** [−788.9, +434.7] | **fail** (+291.4 / −482.7) | pass | −879.60 |
| `momentum_v1` (≥5¢ move → follow) | 60 | −891.24 | −20.1% | 60.0% | pass | **fail** | **fail** [−1570.2, **−226.7**] | **fail** (−1032.9 / +141.7) | pass | −1668.21 |

Per-strategy critique:

- **`momentum_v1` is refuted, not merely unproven.** Its 95% bootstrap CI is
  negative end-to-end and the Bonferroni bound (k=4) stays negative. Following
  ≥5¢ moves at the ask pays the vig twice (entry + exit-to-fair). Kill or
  radically re-spec; do not trade it live.
- **`jump_fade_v1` is the live-traded strategy** (v2 is its live successor,
  §3) and its replay is negative with a sign-flip between chrono halves. The
  first half's profit came before fees dominated small-jump trades; the second
  half is the honest read. Live record agrees in sign (−$0.44 on 2 settled).
- **`longshot_fade_v1` is the only positive strategy** (+60.14¢, 58W/2L) and
  it *still* fails promotion: the CI straddles zero (a 2-loss sample of
  longshots is exactly the luck profile G3 exists to catch), and the second
  chrono half is negative. 423 of its 483 trades are open — most of its
  "profit" is unsettled book, not banked edge. **Do not promote; keep
  accumulating graded settlements under the frozen spec.**
- **`mean_reversion_v1` overlaps `jump_fade_v1`** (any ≥15¢ overshoot is also
  a ≥10¢ jump; shared legs show identical topic PnL, e.g. NBA3PT +159.10¢ in
  both). Treating them as independent evidence would double-count — one more
  reason the multiple-testing correction (k=4) is the right lens.
- **Topic concentration (G5) passes everywhere, but note the dependence:**
  jump/mean-reversion profits lean on NBA3PT + NBAPTS; longshot spreads across
  16 positive topics (KXNBAPTS +27.06¢, ITFMATCH +23.45¢,
  ATPCHALLENGERMATCH +20.62¢ are its top three).

## 3. Live demo account (OBSERVED, real orders)

`data/demo/summary.json` (generated 2026-12-17T11:56:21Z):

- Strategy: `kalshi_jump_reversion_v2` (frozen `data/strategies/kalshi_jump_reversion_v2.json`,
  ≥10¢ jump ≤35 min, fade at the ask, 1 contract, hold to settlement).
- 9 trades total: **2 settled (1 win, 1 loss), net −$0.44**, fees $0.03.
  7 rejected — reasons recorded per row in `data/demo/trades.jsonl`
  (including `insufficient_shard_balance` on a KXITFWMATCH market: the account
  has no balance on that exchange shard; game markets on shard 0 work).
- Ledger verifies: 20 entries, head `d617bcd4ada5b783465503991d81105ffd67bd3d34ba9a31dd483c03b28e5f25`.
- Gate status: `insufficient sample (2/200)` — the pre-registered promotion
  gate needs 200 settled bets. Nothing is claimed at n=2.

## 4. XVENUE_ML_v1 — the DraftKings-vs-Kalshi pricing strategy (0 orders so far)

Pre-registration: `strategies/demo_lab/xvenue_ml_v1.json` @ sha256
`5c65dcd5bd8892eb7b25776188a81bf3bb98308af3e0862aed9a257d6ea345e1`
(**frozen, untouched this session**). Signal: de-vigged DraftKings moneyline
vs Kalshi ask, buy only when **net edge ≥ 5¢ after the official taker fee**
(`https://kalshi.com/docs/kalshi-fee-schedule.pdf`), ≤10 contracts, ≤$10,
pre-game, one order per event per day.

**Profit thesis.** This is the only strategy whose premise is literally
"the number beats the price DraftKings is offering": it never bets a negative
edge, so its expectancy per bet is ≥ +5¢ − fee only when the DK de-vig is
well calibrated. Its risk is not losing every bet — it is *channel risk*:
stale/absent DK renders and de-vig bias can manufacture a fake edge.

**Channel findings this session (all observed, raw files committed):**

1. Direct DraftKings fetches from datacenter IPs: HTTP 403 on all 5 probed
   endpoints (`data/strategy_lab/dk_probe.json`, re-confirmed 15:46Z).
2. `r.jina.ai` reader works from GitHub runners (both captures landed).
3. NFL **event** pages render without odds values — execute-dry 15:54Z:
   `dk_render:KXNFLGAME-26DEC19SEAPHI` / `CHIBUF`, attempts `parsed:false` ×3.
4. The NFL **week-15 league page DOES carry moneylines** for every mapped
   game, in glued layout: SEA −650 / PHI +475, CHI +137 / BUF −163
   (raw: `data/demo_exec/capture_dk_nfl_2026-12-17T1553Z.md`).
5. The NBA league page carries odds only for the games it lists (today's
   3); Kalshi's open NBA slate starts Dec 18 (12 games, raw:
   `capture_kxnbagame_2026-12-17T1553Z.json`) and those events are **not yet
   in the DK event map** because their DK event ids were never observed —
   `dk_date_probe.yml` is running to observe them; map rows will only be
   added when both sides are seen.

**Offline edge check on the observed pair** (devig of the captured week-page
prices vs captured Kalshi asks, fee = 0.07·P·(1−P)):

| Game | DK devig | Kalshi ask | Best net edge |
|---|---|---|---|
| SEA@PHI | SEA 83.3% / PHI 16.7% (vig 4.1%) | SEA YES 0.85, PHI YES 0.16 | **−0.23¢** (PHI YES) |
| CHI@BUF | CHI 40.5% / BUF 59.5% (vig 4.2%) | BUF YES 0.60, CHI YES 0.41 | **−2.2¢** (CHI YES) |

Both books are currently aligned: **no qualifying signal exists right now,
and the engine correctly refuses.** The week-page fallback (this session's
`parseWeekPage` in `relay/api/dk.js`, tests in `relay/tests/engine.test.js`)
is readiness for divergence, not a signal change — thresholds are frozen.

**Dry-run log:** 15:54Z refused on `dk_render` (pre-fallback); 16:37Z
refused on `gate_trades_or_credentials` (workflow passed `ENABLE_DEMO_TRADES=0`
for dry — fixed, dry now evaluates with the switch on and `dry_run` as the
ordering switch, matching the relay deployments); subsequent run in progress
at publish time.

## 5. What would change our mind (pre-registered next steps)

1. **`longshot_fade_v1`**: promote only if, at ≥100 graded, G3's CI lower
   bound clears 0 and both chrono halves stay ≥0. Until then it accumulates
   settlements silently.
2. **`XVENUE_ML_v1`**: first live order requires an observed ≥5¢ net edge.
   Expect a low trade count by construction (that is the point). Track every
   refusal reason (`refusals[]` in the cycle reports) — a strategy that never
   fires is informative, a strategy that fires on bad renders is dangerous.
   The `week_page_v1` layout label on every report lets us audit which
   channel produced each price.
3. **`jump_fade` live**: continues at 1 contract for evidence only; replay
   and live both lean negative, so it is capped at one open position per
   ticker and will not scale without passing G2/G3/G4 on ≥200 settled.
4. **9-of-10 player-prop parlays** (`STRATEGY_HYPOTHESIS.md` §1–§3): still
   untestable — no DraftKings *player-props* odds channel exists (the probe
   above covers game moneylines only). Picks stay empty rather than inferred;
   this remains the top missing-information item (see `QUESTIONS.md`).

## 6. Robustness checklist (applies to every future promotion)

- [ ] Frozen spec + sha256 before first bet; amendments recorded pre-bet only.
- [ ] G1 sample, G2 positive net after fees, G3 bootstrap CI (10k, seed fixed)
      with Bonferroni over the number of strategies tried.
- [ ] G4 chronological split — both halves ≥0 (catches regime change and
      lookahead).
- [ ] G5 topic concentration ≤80% (catches one-league luck).
- [ ] Two-estimator disagreement published as the headline confidence; no
      single blended rating promoted.
- [ ] Execution audit: fill price vs displayed ask, shard funding, fee line
      item per trade (`fee_usd` in every `data/demo/trades.jsonl` row).
- [ ] Live-vs-replay drift reported (replay assumes displayed-ask fills).

## 7. Irregularities flagged by this analysis

| ID | Item |
|---|---|
| A-1 | Replay drops 3,221/8,046 points for missing reference price (1,514+ are dead one-sided dust rows) — dropped-and-counted, never imputed; displayed on the marketlab page. |
| A-2 | `insufficient_shard_balance` rejections: the demo account is not funded on every exchange index; universe should stay on funded shards or the runner should transfer first (needs a signed `POST /portfolio/intra_exchang…` — not implemented). |
| A-3 | Supabase relay `zencoryx3-demo` is at v9 = diagnostic wrapper after a failed source-pinned redeploploy attempt (remote module import hangs in that runtime). Public/private relay actions are degraded until restored from `supabase/functions/zencoryx3-demo/bundle.ts`. The GH-runner path (`demo_cycle.yml`) does not depend on it. |
| A-4 | No DK player-props odds channel ⇒ the flagship 9-of-10 parlay hypothesis cannot be tested at all yet. |

---
Sources: `data/marketlab/report.json` · `data/marketlab/backfill_status.json` ·
`data/demo/summary.json` · `data/demo/trades.jsonl` ·
`data/demo_exec/capture_*_2026-12-17T1553Z.*` ·
`data/demo_exec/execute_execute-dry_2026-12-17T1554Z.json` ·
`data/strategy_lab/dk_probe.json` ·
`strategies/demo_lab/xvenue_ml_v1.json` (sha256 5c65dcd5…) ·
`https://kalshi.com/docs/kalshi-fee-schedule.pdf` ·
`https://docs.kalshi.com/getting_started/api_keys`.
