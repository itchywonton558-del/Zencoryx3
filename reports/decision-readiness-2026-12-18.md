# Decision readiness audit — 2026-12-18

**Decision: NO_BET** — no sports player-prop bet is supported by the committed evidence.

## Executive readout

| Item | Observed value | Evidence | Official manual-review source |
|---|---|---|---|
| Bet surface | publishable=false, picks=0, snapshot=2026-12-17T23:59:53Z, current=false | `docs/data/picks.json` | [DraftKings Sportsbook](https://sportsbook.draftkings.com/)
| DraftKings comparison | unavailable per artifact | `docs/data/picks.json` | [DraftKings Sportsbook](https://sportsbook.draftkings.com/) 
| Kalshi replay | 1169 trades; 263 graded; 906 open | `data/marketlab/report.json` | [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2)
| Replay result | net -1819.77¢; ROI -0.109599; robust strategies=0 | `data/marketlab/report.json` | [Kalshi fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf)
| Snapshot age | generated 2026-12-17T22:28:48Z; current for 2026-12-18=false | `data/marketlab/report.json` | [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2)
| NBA injury report times | revision=2026-12-17 12:45 PM ET; retrieval=2026-12-17T20:40:15Z | `docs/data/injuries.json` | [NBA injury report](https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-17_12_45PM.pdf)

The replay summary is separate from player-prop performance: these are Kalshi market replay strategies, not DraftKings props. The available sports BET artifact is empty and explicitly non-publishable. No new pick or profitability claim is made.

## Replay strategy results

All values below are copied from the committed report artifact. Confidence intervals and gate states are replay outputs, not independent validation by this audit.

| Strategy | Graded | Net P&L (¢) | ROI | 95% bootstrap CI (¢) | Bonferroni LB (¢) | Failed gates | Promising | Robust | Official source |
|---|---:|---:|---:|---:|---:|---|---|---|---|
| `jump_fade_v1` | 63 | -937.77 | -0.412751 | [-1590.11, -281.0] | -1682.2 | G2_positive_pnl, G3_bootstrap_ci, G4_chrono_split | false | false | [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |
| `longshot_fade_v1` | 77 | 197.78 | 0.027187 | [-105.21, 421.24] | -162.19 | G3_bootstrap_ci, G4_chrono_split | false | false | [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |
| `mean_reversion_v1` | 49 | -689.24 | -0.396799 | [-1284.22, -84.97] | -1368.06 | G2_positive_pnl, G3_bootstrap_ci, G4_chrono_split | false | false | [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |
| `momentum_v1` | 74 | -390.54 | -0.07341 | [-1167.28, 340.35] | -1275.39 | G2_positive_pnl, G3_bootstrap_ci, G4_chrono_split | false | false | [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |

## Official slate inputs — snapshot status

Status is copied from the local gated artifact; it does not mean the source was freshly reached in this session.

| Dataset | Status | Reason | Artifact | Official source |
|---|---|---|---|---|
| schedule | UNVERIFIED | no payload parsed | `docs/data/slate.json` | [https://www.nba.com/schedule](https://www.nba.com/schedule) |
| standings | UNVERIFIED | no payload parsed | `docs/data/slate.json` | [https://www.nba.com/standings](https://www.nba.com/standings) |
| team_stats_traditional | UNVERIFIED | no payload parsed | `docs/data/slate.json` | [https://www.nba.com/stats/teams/traditional](https://www.nba.com/stats/teams/traditional) |
| team_stats_opponent | UNVERIFIED | source URL not validated: https://www.nba.com/stats/teams/opponent; never retrieved in this run (retrieved_at is null); last HTTP status None (need 200); payload hash missing (nothing parsed); age unknown | `docs/data/slate.json` | [https://www.nba.com/stats/teams/opponent](https://www.nba.com/stats/teams/opponent) |
| team_stats_advanced | UNVERIFIED | source URL not validated: https://www.nba.com/stats/teams/advanced; never retrieved in this run (retrieved_at is null); last HTTP status None (need 200); payload hash missing (nothing parsed); age unknown | `docs/data/slate.json` | [https://www.nba.com/stats/teams/advanced](https://www.nba.com/stats/teams/advanced) |
| injury_report | UNVERIFIED | source URL not validated: https://official.nba.com/; never retrieved in this run (retrieved_at is null); last HTTP status None (need 200); payload hash missing (nothing parsed); age unknown | `docs/data/slate.json` | [https://official.nba.com/](https://official.nba.com/) |
| player_game_log | UNVERIFIED | source URL not validated: https://www.nba.com/stats/players/boxscores; never retrieved in this run (retrieved_at is null); last HTTP status None (need 200); payload hash missing (nothing parsed); age unknown | `docs/data/slate.json` | [https://www.nba.com/stats/players/boxscores](https://www.nba.com/stats/players/boxscores) |
| game_results | VERIFIED |  | `docs/data/slate.json` | [https://www.ncaa.com/scoreboard/basketball-men/d1](https://www.ncaa.com/scoreboard/basketball-men/d1) |

## Questions that block a reasonable decision

### 1. Can we obtain a permitted, timestamped DraftKings player-prop feed for each supported league?
- **Known:** The committed BET artifact says the DraftKings comparison is unavailable.
- **Needed:** A licensed/authorized feed, player/market identifiers, capture timestamp, price and settlement terms.
- **How to discover:** Confirm feed access and terms, then archive raw quote snapshots with retrieval timestamps and hashes.
- **Artifact:** `docs/data/picks.json`
- **Official manual-review link:** [https://sportsbook.draftkings.com/](https://sportsbook.draftkings.com/)

### 2. Are all claimed schedule, statistics and injury inputs fresh and source-verified for the slate?
- **Known:** 7 slate input rows are not marked VERIFIED in the committed snapshot.
- **Needed:** Successful retrieval, parsed payload hash, source timestamp, and official-source validation for each row.
- **How to discover:** Repair the source adapters and require freshness plus provenance gates to pass before model execution.
- **Artifact:** `docs/data/slate.json`
- **Official manual-review link:** [https://www.nba.com/stats/teams/traditional](https://www.nba.com/stats/teams/traditional)

### 3. Are model estimates independent and calibrated on chronological out-of-sample player-prop outcomes?
- **Known:** The props engine labels its simple local estimators as correlated proxies and requires upstream validation before eligibility.
- **Needed:** Frozen features/model versions, settled historical lines, market prices, calibration, walk-forward holdout and confidence intervals.
- **How to discover:** Use purged chronological folds, retain all rejected/void/open observations, and compare against fee-inclusive market baselines.
- **Artifact:** `python/props_engine.py`
- **Official manual-review link:** [https://www.nba.com/stats/players/boxscores](https://www.nba.com/stats/players/boxscores)

### 4. Can demo execution use a rotated credential safely and can order fills be reconciled without enabling live-money execution?
- **Known:** A private key was disclosed in conversation; repository limitations mark it compromised and advise rotation. This session did not use it.
- **Needed:** Owner-rotated demo-only key stored as a GitHub Actions secret, least privilege, kill switch, idempotency and order reconciliation tests.
- **How to discover:** Rotate/revoke the exposed key outside chat; then use only the repository's secret-backed, demo-scoped workflow after paper gates pass.
- **Artifact:** `LIMITATIONS.md`
- **Official manual-review link:** [https://demo-api.kalshi.co/trade-api/v2](https://demo-api.kalshi.co/trade-api/v2)

## Limitations and review flags

- This is a local-file audit; no external official page was fetched during this run.
- Kalshi replay strategies are not NBA/NFL/NCAA player-prop strategies and do not establish DraftKings value.
- Replay fills use simulated execution assumptions; this report is not a live account statement.
- A source URL is a manual-review pointer, not proof that the linked page was reachable or that its contents match a snapshot.
- No credentials or connector services were used; no orders were placed.

**Security flag:** the private key pasted in the request must be treated as compromised and rotated/revoked. It is not reproduced, stored, or used here. No credential material is required in this repository or report.

**Next safe action:** keep all picks blocked until a timestamped, licensed DraftKings feed and independently validated out-of-sample player-prop data exist. Continue read-only or paper-only testing after an owner rotates the demo key and stores the replacement only as a GitHub Actions secret.
