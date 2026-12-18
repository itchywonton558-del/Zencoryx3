# NCAA line-origin research — v2 player-rotation estimator

**As of:** 2026-12-18T22:47:39Z · **Decision:** NO_BET · **Class:** OBSERVED_HISTORICAL_REPLAY_EXPLORATORY

> This is an exploratory historical replay after v1 was inspected. It does not constitute an untouched confirmation holdout, a current slate, a DraftKings edge, a profitable strategy, or a recommendation.

- Frozen registration: [`ncaab_game_lines_v2.json`](../ncaab_lab/specs/ncaab_game_lines_v2.json), SHA-256 `5863cbf946b1a8a085a8b49b4b2b9da694240c058ecab156f06244fa38ff1508`, frozen `2026-12-18T22:39:09Z` before v2 replay.
- Official result artifact SHA-256: `f85474ca01486885be17ceac6a7a67700d839cca00d383d54459ba51f93cba6e`. Player-log artifact SHA-256: `53091051cdc073cfbe6c203e3621391c6c675d64ab8cdc10be0b9880682aabbc`.
- Men and women are scored separately. Every published historical prediction row contains official NCAA scoreboard, gamecenter and boxscore links plus source hashes.
- Bet and reward gates remain blocked: no authorized timestamped DraftKings quotes, fees, or exact executable market price history are present.

## Coverage and row integrity

| League | Verified final games | Clean full player boxscores | OOS predictions | Source |
|---|---:|---:|---:|---|
| NCAA Division I men's basketball | 2260 | 1896 | 1133 | [Official NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I women's basketball | 2247 | 2245 | 1369 | [Official NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |

Player logs scanned: 95 files and 96857 rows; 96857 rows matched their verified game boxscore URL/hash. Rejection reasons by row/game are in [`report_v2.json`](../ncaab_lab/report_v2.json). A team-game enters the rotation model only when player points sum exactly to both official final scores.

## Home-rate input: descriptive, not an identified venue effect

| League | Verified finals | Full-archive home-designated win rate | Full-archive mean margin | First OOS mapped offset | Prior-only mapped offset range (OOS) | Venue/neutral fields | Interpretation | Official source |
|---|---:|---:|---:|---:|---:|---|---|---|
| NCAA Division I men's basketball | 2260 | 0.757 | 15.831 | 22.169 | 14.803 to 22.169 | none in input schema | UNIDENTIFIED venue effect; full-archive summary is descriptive only | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I women's basketball | 2247 | 0.705 | 15.148 | 22.532 | 13.223 to 22.872 | none in input schema | UNIDENTIFIED venue effect; full-archive summary is descriptive only | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |

The frozen prior-only home-rate mapping is retained without post-hoc tuning. However, the result archive has no neutral-site indicator, and home/away designation is confounded by opponent and schedule selection. The table reports the first OOS cutoff's mapped prior offset and the full OOS range; these model outputs are not causal home-court advantage. The full-archive descriptive rate is not used in predictions. See `home_court_audit` in the JSON.

## Research leaderboard — predictive skill, not profit

MAE improvement is the preregistered home-rate-only baseline MAE minus model MAE; positive is better. The prior home-designated win-rate mapping is not a causal venue estimate (see the audit above). Weekly-block bootstrap confidence intervals are exploratory because the archive spans fewer than the preregistered 20 week blocks. No reward rank is assigned unless all skill gates pass.

| League | Estimator | OOS games | MAE | Baseline MAE | Improvement | Familywise LCB | Weeks | Luck outliers | Skill gate | Profit/reward status | Source |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| NCAA Division I men's basketball | Opponent-adjusted margin rating | 1133 | 15.760 | 15.884 | 0.124 | -0.355 | 6 | 2 | fail | NOT EVALUABLE — no DraftKings prices | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I men's basketball | Player rotation production (minutes × points/minute) | 1133 | 16.716 | 15.884 | -0.833 | -1.893 | 6 | 7 | fail | NOT EVALUABLE — no DraftKings prices | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I women's basketball | Opponent-adjusted margin rating | 1369 | 16.650 | 19.287 | 2.638 | 1.541 | 6 | 6 | fail | NOT EVALUABLE — no DraftKings prices | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |
| NCAA Division I women's basketball | Player rotation production (minutes × points/minute) | 1369 | 17.587 | 19.287 | 1.700 | 0.724 | 6 | 5 | fail | NOT EVALUABLE — no DraftKings prices | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |

## Estimator disagreement and correlation

| League | OOS residual correlation | Mean disagreement (points) | Median disagreement (points) | Independence statement | Official source |
|---|---:|---:|---:|---|---|
| NCAA Division I men's basketball | 0.830 | 7.962 | 6.482 | separate feature paths; shared outcomes, not assumed independent | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| NCAA Division I women's basketball | 0.840 | 8.469 | 7.126 | separate feature paths; shared outcomes, not assumed independent | [NCAA scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |

## Rotation and total-model gates

| Item | Status | Reason | Official source |
|---|---|---|---|
| Future projections | BLOCKED | upcoming provenance audit accepted=0; rejected=74; current availability not sourced | [NCAA men's scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) / [NCAA women's scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |
| Rotation availability | UNVERIFIED | historical minutes do not identify injury status; no official NCAA injury report was supplied | [NCAA men's stats](https://www.ncaa.com/stats/basketball-men/d1/current) / [NCAA women's stats](https://www.ncaa.com/stats/basketball-women/d1/current) |
| Game totals | BLOCKED | formula is possessions × (home PPP + away PPP); explicit verified fields: possessions=[], PPP=[] | [NCAA men's stats](https://www.ncaa.com/stats/basketball-men/d1/current) / [NCAA women's stats](https://www.ncaa.com/stats/basketball-women/d1/current) |
| DraftKings edge / ROI | NOT EVALUABLE | no quote input; no prices, fees, or settled market bets | [DraftKings Sportsbook](https://sportsbook.draftkings.com/) |
| Parlay rho | BLOCKED | no joint market quote history; don't multiply marginals as a parlay price | [DraftKings Sportsbook](https://sportsbook.draftkings.com/) |

## Review notes

- v1's score-only estimators had OOS residual correlation of 1.000 in each league, so their disagreement was not a useful independent confidence signal. v2 changes estimator B to a player-level rotation/minutes feature path; correlation still must be measured, and shared result outcomes remain.
- The preregistered prior-only home-rate-to-offset mapping is not an identified venue effect. The archive has no neutral-site indicator; early mapped offsets exceed 20 points and the raw rate also reflects opponent/schedule selection. This limitation was not tuned away after scoring; see the dedicated audit above.
- Men's player logs include rows whose player points do not sum to the official team final. Those team-game rows are rejected from model B; no gaps are imputed. Women's row coverage is not assumed to be equivalent merely because a few checked rows match.
- Player minutes are only historical rotation evidence. Missing player rows do not establish injury or availability. The availability field is explicitly unverified.
- No current pick, bet, parlay or future line is emitted. Strategy rank and rewards remain false until every preregistered validation gate and the market-price profitability gates pass.
- Manual review links point to official NCAA and DraftKings pages but were not fetched in this sandbox.
