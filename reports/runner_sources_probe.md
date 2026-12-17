# Runner source reachability probe

Probed at **2026-12-17T15:43:41Z** from GitHub Actions runner `GitHub Actions 1000006290` (run `50091807153`, sha `ba7c6c704a75`).

Profiles: [`browser`](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/User-Agent) (desktop UA + Accept-Language), `research` (the collector UA), `json` (urllib defaults).

`ok` means HTTP 200 with a non-empty body. Failure rows are measurements, kept on purpose.

| Group | Endpoint | browser | research | json |
|---|---|---|---|---|
| NBA | [NBA CDN schedule (collector source)](https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json) | 403 | 403 | 403 |
| NBA | [NBA CDN today's scoreboard (public JSON)](https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json) | 403 | 403 | 403 |
| NBA | [NBA CDN boxscore 0022600368 (public JSON)](https://cdn.nba.com/static/json/liveData/boxscore/boxscore_0022600368.json) | 403 | 403 | 403 |
| NBA | [NBA.com games page (HTML scoreboard)](https://www.nba.com/games) | 200 · 200000 B | 403 | 403 |
| NBA | [NBA.com schedule page](https://www.nba.com/schedule) | 200 · 200000 B | 403 | 403 |
| NBA | [NBA.com standings page](https://www.nba.com/standings) | 200 · 200000 B | 403 | 403 |
| NBA | [NBA.com team stats traditional (HTML shell)](https://www.nba.com/stats/teams/traditional) | 200 · 200000 B | 403 | 403 |
| NBA | [stats.nba.com team stats traditional (JSON API)](https://stats.nba.com/stats/leaguedashteamstats?Conference=&DateFrom=&DateTo=&Division=&GameScope=&GameSegment=&Height=&LastNGames=0&LeagueID=00&Location=&MeasureType=Base&Month=0&OpponentTeamID=0&Outcome=&PORound=0&PaceAdjust=N&PerMode=PerGame&Period=0&PlayerExperience=&PlayerPosition=&PlusMinus=N&Rank=N&Season=2026-27&SeasonSegment=&SeasonType=Regular+Season&ShotClockRange=&StarterBench=&TeamID=0&VsConference=&VsDivision=&Weight=) | err | err | err |
| NBA | [official.nba.com injury report hub](https://official.nba.com/nba-injury-report-2026-27-season) | 200 · 200000 B | 403 | 403 |
| NBA | [NBA.com players injury-report page](https://www.nba.com/players/injury-report) | 200 · 200000 B | 403 | 403 |
| NBA | [ak-static injury PDF (2026-12-16 10:15 PM ET)](https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-16_10_15PM.pdf) | 200 · 108340 B | 200 · 108340 B | 200 · 108340 B |
| NBA | [NBA.com box score page for 0022600368](https://www.nba.com/game/was-vs-bos-0022600368/box-score) | 200 · 200000 B | 403 | 403 |
| NFL | [NFL.com standings](https://www.nfl.com/standings/) | 200 · 200000 B | 200 · 200000 B | 200 · 200000 B |
| NFL | [NFL.com injuries](https://www.nfl.com/injuries/) | 200 · 200000 B | 200 · 200000 B | 200 · 200000 B |
| NCAA | [NCAA men's basketball scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) | 200 · 113154 B | 200 · 113154 B | 200 · 113112 B |
| NCAA | [NCAA women's basketball scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) | 200 · 130134 B | 200 · 130134 B | 200 · 130092 B |
| NCAA | [NCAA FCS/FBS football scoreboard](https://www.ncaa.com/scoreboard/football/fbs) | 200 · 136991 B | 200 · 136991 B | 200 · 136949 B |
| Kalshi | [Kalshi demo exchange status (public)](https://external-api.demo.kalshi.co/trade-api/v2/exchange/status) | 200 · 768 B | 200 · 768 B | 200 · 768 B |
| Kalshi | [Kalshi demo open markets page 1 (public)](https://external-api.demo.kalshi.co/trade-api/v2/markets?status=open&limit=5) | 200 · 13449 B | 200 · 13449 B | 200 · 13449 B |
| Kalshi | [Kalshi demo events (public)](https://external-api.demo.kalshi.co/trade-api/v2/events?status=open&limit=5) | 200 · 5459 B | 200 · 5459 B | 200 · 5459 B |
| DraftKings | [DraftKings sportsbook NBA league page](https://sportsbook.draftkings.com/leagues/basketball/nba) | 403 | 200 · 200000 B | 200 · 200000 B |
| DraftKings | [DraftKings public eventgroups API (NBA group 42648)](https://sportsbook.draftkings.com/sites/US-SB/api/v5/eventgroups/42648?format=json) | 403 | 403 | 403 |

Endpoints answering 200 under at least one profile: **17 of 22** (66 requests total).

Raw rows (status, content type, bytes, SHA-256 of the bytes read): `data/verification/runner_sources_probe.json`.
