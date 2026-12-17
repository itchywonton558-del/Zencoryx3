# Edge Ledger

A source-linked GitHub Pages research dashboard and an offline, fail-closed strategy evaluation utility for sports-market hypotheses.

**Current state:** The website deliberately displays no live events, DraftKings prices, injuries, model lines, picks, historical results, or demo account performance. None was available in the cloned repository at build time. Blank values are not inferred. No profitable strategy is claimed; no orders are placed.

## View locally

Open `index.html` in a browser or serve the repository root with any static HTTP server. The site has no build dependencies and no backend. The source filter and mobile navigation work locally. GitHub Pages deployment is configured in `.github/workflows/pages.yml` for pushes to this branch and manual dispatch; verify the repository Pages settings and Actions result after pushing.

## Strategy evaluation utility

`tools/evaluate_strategy.py` is an offline evaluator for a frozen JSON preregistration and settled JSONL observations. It validates required fields, timezone ordering, HTTPS provenance links, explicit win/loss/push/void settlement classifications and a SHA-256 preregistration match, then reports Brier score and log loss on decisive outcomes, closing-line value, net P&L/ROI across all positions and a date-clustered bootstrap interval. Default pass gates require at least 200 settled bets, 30 entry days spanning 180 days, model Brier and log loss better than the entry-market baseline, positive mean CLV, and a positive lower 95% clustered ROI bound. A failed gate returns exit code 2; invalid or absent evidence returns 3.

```sh
python3 -m unittest discover -s tests -v
python3 tools/evaluate_strategy.py --prereg frozen-registration.json --observations settled.jsonl
```

Each JSONL observation is one already-settled position. Required fields are `strategy_id`, `prereg_sha256`, `placed_at`, `event_start_at`, `settled_at` (timezone-aware ISO 8601), `event_id`, `sport`, `side` (`YES`/`NO`), `market_p_entry` and `market_p_close` (YES-side probabilities in `[0,1]`), `model_p` (probability for the selected side), `settlement` (`win`/`loss`/`push`/`void`), `outcome` (`1`/`0` for win/loss; `null` for push/void), positive `stake`, `net_profit` after all realized costs, and non-empty HTTPS `source_urls`. The registration must be timestamped before each entry. The `net_profit`/`stake` basis and source rule are part of the preregistration contract and must be consistent; the evaluator cannot independently inspect source links or verify reported fills.

This tool **does not** fetch or authenticate to Kalshi / DraftKings, place orders, simulate exchange fills, determine official settlement, or certify profitability. The input records must already be authorized, source-linked, settled, and include realized net P&L after actual costs. The date-cluster bootstrap is a research diagnostic, not a guarantee or complete correction for strategy selection. Do not mix DraftKings sportsbook prices with Kalshi contract quotes or settlement rules in a single evaluation cohort.

## Important security notice

The task supplied a Kalshi private signing key in chat. It was not used, copied into the repository, or sent in a request. Treat it as compromised and revoke/rotate it at Kalshi. Do not store a replacement private key in this static site, a public repository, browser storage, or client-side environment variables. Authenticated signing and demo trading require a protected server/runner and least-privilege secrets; that infrastructure is not present here.

## Reviewed primary references

- [Kalshi public market data / orderbook guide](https://docs.kalshi.com/getting_started/quick_start_market_data)
- [Kalshi authenticated requests guide](https://docs.kalshi.com/getting_started/quick_start_authenticated_requests)
- [Kalshi demo and production REST / WebSocket endpoints](https://docs.kalshi.com/getting_started/api_environments)
- [NBA official schedule](https://www.nba.com/schedule) and [player statistics](https://www.nba.com/stats/players/traditional)
- [NBA official injury-report portal](https://official.nba.com/nba-injury-report-2025-26-season/)
- [NFL official schedule](https://www.nfl.com/schedules/) and [player statistics](https://www.nfl.com/stats/player-stats/)
- [NFL official player statistics](https://www.nfl.com/stats/player-stats/)
- [NCAA football FBS schedule / scores](https://www.ncaa.com/scoreboard/football/fbs) and [statistics](https://www.ncaa.com/stats/football/fbs)
- [NCAA football FCS schedule / scores](https://www.ncaa.com/scoreboard/football/fcs) and [statistics](https://www.ncaa.com/stats/football/fcs)
- [NCAA men’s Division I basketball schedule / scores](https://www.ncaa.com/scoreboard/basketball-men/d1) and [statistics](https://www.ncaa.com/stats/basketball-men/d1)
- [NCAA women’s Division I basketball schedule / scores](https://www.ncaa.com/scoreboard/basketball-women/d1) and [statistics](https://www.ncaa.com/stats/basketball-women/d1)

A linked reference is not a feed ingested by this repository. Coverage of NCAA divisions, DraftKings odds, injury sources, official final scores, event-specific settlement rules, data licensing, and operational freshness remains an open review item. See the site's **Flagged for review** section and `COORDINATION.md`.
