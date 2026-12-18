# Strategy lab report — session arena-531ef79b (2026-12-18)

**Data classes used in this report:** OBSERVED (official NBA box scores, Kalshi demo public
market capture, recorded market resolutions) · RECORDED-REPLAY (marketlab fills at recorded
quotes) · SIMULATED (paper stakes, market_sim fixtures) · MODEL (estimates — never observed
values). Nothing here is betting advice; every number names its class.

## 1. Hypotheses under test

| ID | Hypothesis | Frozen before bets? | Status |
|---|---|---|---|
| S1_nine_of_ten | A player prop is +EV when the player cleared the line in 9 of the last 10 and the model edge clears the fee-aware threshold | yes (`prereg/S1_nine_of_ten.json`, hash `9fc046f5…`) | ranked #1 in the lab (edge est. 0.11, 8/9 gates); blocked only by G0 (needs observed inputs) |
| S7_props_two_estimator | Buy YES only when min(Wilson-low(E1), E2) beats the Kalshi ask by ≥ 5¢, the estimators disagree by ≤ 0.15, and ≥ 10 verified games exist | yes (`prereg/S7_props_two_estimator.json`, hash `30880318…`, frozen 2026-12-18T01:37:44Z **before any bet**) | first live pass 2026-12-18: 0 qualifying → 0 bets (correct abstention) |
| S7-parlay variant | 2-leg9-of-10 pairs, every quote printing P_naive beside P_ρ (measured ρ, G6_rho_priced) | same file (pricing section) | 0 pairs qualified (pool empty) |

The full lab board (7 strategies, 9 gates, seeded SIMULATED markets): `artifacts/lab.json`.
Gate calibration on that run: the S0 null control was rejected by the edge gate
(`null_control_rejected_by_edge_gate: true`), 0 false positives, 2 honest false negatives —
the gates invent nothing but are underpowered at small n (falsification verdict in
`docs/data/falsification.json`: *"gates invented nothing on a calibrated null, but they detect
a real planted edge less than half the time"*).

## 2. Out-of-sample evidence on OBSERVED resolutions (this session)

Every settled Kalshi player-prop market in the capture was scored with the model fitted only on
games **strictly before** the market's game date (two passes over different resolution sets as
the capture refreshed):

| Pass (capture time) | Markets scored | Model Brier (mean) | Base-rate benchmark | Verdict |
|---|---|---|---|---|
| 2026-12-18T01:21Z (capture 2026-12-17T15:35Z) | 46 | **0.1744** | 0.2117 | model beats the naive frequency benchmark |
| 2026-12-18T01:46Z (capture 2026-12-18T01:44Z) | 32 | **0.1864** | 0.2344 | same direction |

Source rows: `data/site/props_model_validation.json` (each row carries its market URL).
Caveat, stated once and not softened: these are small samples from one exchange's demo book on
one league; the improvement is real *on these rows* and not yet a claim about future edges. The
pass history (`data/site/props_passes.jsonl`) accumulates every future pass so this table can
only grow honestly.

## 3. The 9-of-10 club on the real slate (pre-rotation pass, commit `1755a0d`)

With the Dec-17 NBA props still open (capture 2026-12-17T15:35Z), the club computed from the
official game logs (line = each market's own strike applied to the last 10 games):

| Player | Line | Clears / 10 | E1 (shrunk) | E2 (NB) | Disagreement | Ask at capture | Beat the ask? |
|---|---|---|---|---|---|---|---|
| Caleb Martin (REB) | 2+ | 10 / 10 | 0.868 | 0.789 | 0.080 | $0.90 | no → no bet |
| Kingston Flemings (REB) | 2+ | 9 / 10 | 0.818 | 0.808 | 0.010 | $0.90 | no → no bet |
| Cameron Johnson (REB) | 2+ | 9 / 10 | 0.818 | 0.851 | 0.033 | $0.85 | no → no bet |

The posting rule is conjunctive on purpose: a hot streak is **not** a bet when the market
already prices it higher than the model. None of the three cleared the 5¢ bar over the ask
(they were also in-game quotes by capture time — the price-context gate refuses those anyway).
The other props on the board (Camara 4+ AST 0/10, Okongwu 4+ AST 2/10, Embiid 6+ AST 4/10)
failed the streak and the edge test — listed here so the abstention record is complete.

## 4. Simulated-trade performance (categorised)

| Loop | Data class | Trades | Settled | Net | ROI | Categories tracked |
|---|---|---|---|---|---|---|
| S7 forward paper pass (this session) | SIMULATED stakes at OBSERVED asks | 0 sealed (0 qualified) | 0 | $0.00 | — | per-stat (points/rebounds/assists/threes/pra) in `data/paper/props_edge_ledger.jsonl` |
| Marketlab replay (`data/marketlab/report.json`) | RECORDED-REPLAY | 1,169 | 263 graded | −1,819.77¢ on 16,603.9¢ staked | **−10.96%** | 4 strategy families; 0 promising, 0 robust |
| `pipeline.cli paper` (seeded demo) | SIMULATED | 17 | 7 events | equity $993.07 (start $1,000) | −0.69% | per strategy_id + market_type; ledger head `d6171996…` verified |
| Kalshi demo account (real orders, prior sessions) | DEMO | 9 | 2 | −$0.44 | sample 2/200 | gate refuses promotion |

**The honest headline: no strategy has made money yet.** The marketlab replay loses 10.96%
after the documented fee model — which is what a fair book plus fees should do to a model with
no proven edge. That negative result is the strongest robustness evidence in the project: the
machinery does not manufacture profit where none exists. The S7 loop is now armed to record
real qualifying picks the moment a slate offers one, and its ledger is hash-chained and
settles only from official box scores.

## 5. Robustness critique (what would kill these results)

1. **Sample size.** 46 + 32 settled prop markets is far under the frozen `min_bets: 150`.
   Until the ledger crosses 200 settlements, nothing may be promoted and no demo order may be
   placed (promotion gate; audit item E2E-01 tracks its enforcement at the order boundary).
2. **In-game price contamination.** Caught live this session: three "9-of-10" legs were priced
   with in-game quotes that no pre-game model can beat. The price-context gate now refuses any
   quote captured at/after tip (`occurrence_datetime` check) and the refusal reason is published.
3. **Line-definition risk.** The 9-of-10 rule uses tonight's own line applied to past games
   because no historical bookmaker line feed exists in this repo (F-06). If a DK line feed is
   added, the rule must be re-frozen (new strategy id), not silently changed — the freeze hash
   makes a silent change impossible.
4. **Estimator dependence.** E1 and E2 share the same game logs (they are method-independent,
   not data-independent). True independence would need a second data source (e.g. tracking
   data). Disagreement is therefore a *lower bound* on model uncertainty.
5. **Multiple looks.** Each pass publishes its counts. The pass history is append-only precisely
   so future "we tried 40 variants" overfitting is visible; the frozen `min_edge`/`luck_band_z`
   thresholds cannot be moved without a new pre-registration.
6. **Luck.** The lab's luck-band gate (z ≤ 2.0) and the falsification runs exist to catch
   streak-chasing; S7's Wilson lower bound is the per-pick version of the same discipline.
7. **Fee model.** `pipeline/kalshi/fees.py` labels its coefficient UNVERIFIED against Kalshi's
   published schedule; every EV in this report inherits that label.

## 6. What the next session should run (no manual input needed)

1. `python3 scripts/morning_props_check.py` on each new slate (the pass history and paper loop
   are append-only; wire it into `.github/workflows/daily.yml` when the schedule owner picks it up).
2. Keep the promotion gate closed until `props_edge_ledger.jsonl` shows 200 settlements — and
   report the ledger's own ROI beside the marketlab replay each week.
3. When NFL/NCAA game logs land (F-22 adapters), the same engine covers KXNFL*/KXNCAAB*
   props with no code change (rows already emitted blank+flagged for those series).
4. If the Brier gap (model vs base rate) survives 200+ settled markets, S7 graduates from
   projection to the demo-order path **with the frozen thresholds unchanged**.

*Prepared by session arena-531ef79b. Sources: `docs/data/kalshi_sports.json` (capture
provenance rows), `data/game_logs/nba/*.jsonl` (per-row box-score URLs + SHA-256),
`data/site/props_model_validation.json`, `data/site/props_passes.jsonl`, `artifacts/lab.json`,
`data/marketlab/report.json`, `prereg/LOCKFILE.json`.*
