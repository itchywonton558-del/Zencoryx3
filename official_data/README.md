# Official data captures (arena-4fcedff8)

Every value in these files was copied from a page or API response that was fetched
on **2026-12-17** through the fetch tool (the sandbox shell cannot reach these hosts).
Each row carries its own `source_url`. A cell that could not be read from the capture
is **left blank** and the row's `status_note` says why. Nothing was inferred or filled in.

| File | What it is | Official source |
|------|-----------|-----------------|
| `nba_team_traditional_2026-12-17.csv` | NBA team traditional stats (6 of 30 teams captured; rest not yet captured) | https://www.nba.com/stats/teams/traditional |
| `kalshi_demo_markets_2026-12-17.csv` | First open markets returned by the Kalshi demo REST API (4 rows; one partially captured) | https://external-api.demo.kalshi.co/trade-api/v2/markets?status=open&limit=8 |
| `kalshi_demo_exchange_status_2026-12-17.json` | Kalshi demo exchange status (200 response) | https://external-api.demo.kalshi.co/trade-api/v2/exchange/status |
| `draftkings_nba_matchups_2026-12-17.csv` | DraftKings NBA game list (matchups + times as shown). **No prices captured.** | https://sportsbook.draftkings.com/leagues/basketball/nba |

Rules: a blank numeric cell is UNVERIFIED. `verify_official_data.py` fails the build if a row
has a value but no https source, or a blank with no explanation, or a source host outside the allowlist.
