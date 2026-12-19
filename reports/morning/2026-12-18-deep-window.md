# Morning player-props pass — 2026-12-18 (deep-window rerun) + 12/19–20 board inventory
Session `arena/cbc0651e` (CBC-3). Supersedes the 23:28Z 12/18 pass: the game-log archive
(`data/game_logs/nba/` — 55 daily files back to 2026-10-15, collector rows each with
source_url + source_sha256) replaces the 15-row manual windows, so the luck z-score gate can
finally compute. Run: `python3 scripts/morning_props.py --date 2026-12-18`
→ `data/morning/report-2026-12-18.json` (58 cells) + `docs/data/morning_props.json`.

## Windows (per player, from the archive — PTS-parity 141 rows, 0 failures)

| Player | Team | # | Games | luck-z status |
|---|---|---|---|---|
| Tre Jones | CHI | 30 | 24 | computable (n≥20) |
| Julian Champagnie | SAS | 30 | 27 | computable |
| Isaac Okoro | CHI | 35 | 23 | computable |
| Jalen Smith | CHI | 25 | 21 | computable |
| Patrick Williams | CHI | 44 | 17 | insufficient (<20) |
| Norman Powell | CHI | 24 | 15 | insufficient |
| Nic Claxton | CHI | 9 | 14 | insufficient |

## The posting decision — **0 bets posted.** (This is the system working.)

The brief: "Post only the bets where the numbers beat the price" and refuse streaks outside the
measured noise band. With real windows, the honest verdict on tonight's board (CHI@SAS 20:00 ET,
hash-seal contract requires posting ≥30 min before tip; nothing was posted):

| Cell | Blend prob | Ask | Edge (¢) | luck z | Verdict |
|---|---|---|---|---|---|
| **Tre Jones 5+ PTS** (10/10 L10) | .955 | 85¢ | +10.5 | **−4.03** (n=24) | **REFUSED — streak outside the noise band = treated as luck until evidence says otherwise** |
| Isaac Okoro 5+ PTS | .521 | 74¢ | −21.9 | −2.54 (n=23) | refused (no edge + outside band) |
| Tre Jones 10+ PTS | (E1 .65/E2 .54 earlier cell) | 58¢ | — | −4.03 | refused (luck band) |
| Nic Claxton 10+ PTS | .421 | 29¢ | +13.1 on NO | none (n=14) | conditional (window + side gate) |
| Patrick Williams 5+ PTS | .669 | 54¢ | +12.9 on NO | none (n=17) | conditional (window + side gate) |

The 23:28Z pass's "7 conditional" (TJones 15+, PWilliams 10+, Okoro 10+, Claxton 5+, Powell 25+,
etc.) came from 15-row windows that could NOT test luck. With 21–27 game windows the test says:
the eye-catching Tre Jones 10/10 clear-rate at 5+ PTS is **statistically indistinguishable from
luck** (z=−4.0). Per the brief's rule it is refused. Posting it would have been the
hallucination-shaped move. The board stands at 0 bets with every refusal reason machine-checked
and hash-verifiable in `data/morning/report-2026-12-18.json`.

## Parlays (S8, 9-of-10 rule) — 3 candidates, all below the strip gate

Champagnie 5+ (9/10) + Powell 10+ (9/10) naive 0.6948; Champagnie 5+ + Jones 5+ (10/10) naive
0.7697; Powell 10+ + Jones 5+ naive 0.8232. Measured-rho inputs are insufficient (E1/E2
dependence model needs ≥20 joint games — C8-FRAUD-PARLAY requires the ρ-priced number beside the
naive product; both are printed in the JSON with `rho_status=insufficient_dependence_model`).
Per-leg strip gate: two legs already refused by the luck band → the parlay strip does not clear.

## Cross-source verification (flagged for review, both rows kept)

The manual nba.com capture and the collector archive disagree on **2 of 141 shared rows**:
Okoro 2026-11-18 REB 3 (archive) vs 0 (manual); Claxton 2026-11-28 REB 2 (archive) vs 1 (manual).
Both rows are retained with both values and `status=unverified — sources disagree; neither
discarded` in `data/inputs/morning/2026-12-18/game_logs.json` and on
`claims-pending-verification.html`. Points/assists agree everywhere; PTS-parity passes 141/141.

## 12/19–20 board inventory (quoted at the 22:59Z snapshot)

* **NBA 12/18 tonight**: CHI@SAS (the board above) + LAL@MIN game markets in
  `docs/data/kalshi_sports.json` (KXNBAGAME-26DEC18LALMIN).
* **NCAAF 12/18–19**: Indiana–BYU (26DEC18) and Boise St.–Texas (26DEC19) game markets quoted
  (KXNCAAFGAME) — CFP first-round winners, settlement sources: governing league + ESPN.
* **NFL 12/19–20**: CHI@BUF (26DEC19) and Cincinnati–Carolina / Indianapolis–Tennessee /
  Jacksonville–Houston (26DEC20) — with **quoted player TD props** (KXNFLTD: Tahj Brooks 1+ 10¢,
  Pharaoh Brown 1+ 7¢, Quinn Ewers 1+ 6¢, plus 3+ TD longshots at 2¢). These are the 12/19–20
  morning targets; the routine (props_morning.yml cron 12:23Z) and `scripts/morning_props.py`
  will run them against the game-log archive as the days fill in.
* **DraftKings price parity**: still IRR-DK-ODDS (SPA/500) — every cell prices against the
  Kalshi quote and the DK gate blocks promotion, not posting, exactly as pre-registered.

## Handoff to the live board

The demo cycle run (dispatched 23:53Z) continues trading the frozen engines on the weather +
hourly-future perps — marked paths on `perps-time-price.html`, settled only on verified results
via `demo_trades settle` (the ledger verifies at 159 entries). Promotion gate S-54 stays shut
(settled n=4 « 200).
