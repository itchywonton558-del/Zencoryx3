# Limitations and verification log

Date: 2026-12-17 UTC. The initial repository contained only a README. No existing implementation or dataset was available to verify line by line.

| Item | Finding | Source / verification |
| --- | --- | --- |
| Secret exposure | A demo private key was provided in conversation. Treat it as compromised and revoke/rotate it. It is not stored or used here. | [Kalshi authentication guide](https://docs.kalshi.com/getting_started/quick_start_authenticated_requests) was read. |
| Demo access | No requests, orders or trades were made; the runtime's outbound network policy excludes Kalshi and the supplied key is exposed. Portfolio, execution, performance and settlement are unverified. | [Kalshi environments](https://docs.kalshi.com/getting_started/api_environments) is a reference; endpoint connectivity was not verified. |
| Static hosting | GitHub Pages serves static files. The site cannot securely hold a private key or execute a scheduled backend merely by being published. | [GitHub Pages documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) was read. |
| NCAA source | Men's statistics landing page was read, but no values were imported or audited. Women's statistics are linked but not reviewed. | [Men](https://www.ncaa.com/stats/basketball-men/d1), [women](https://www.ncaa.com/stats/basketball-women/d1). |
| NBA source | Injury report page fetch failed. No report revision, retrieval timestamp, PDF or diff exists. | [NBA injury report](https://www.nba.com/injuryreport). |
| Odds | DraftKings price access, coverage and historical terms have not been verified; no claim of positive expected value can be made. | [DraftKings sportsbook](https://sportsbook.draftkings.com/). |
| Integrations | The request limits this session to GitHub. Vercel, Supabase, Linear, Notion, Google Docs, Sheets and Slides were not accessed; their actual connection state, permissions and usefulness were not assessed. | [GitHub Pages documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages). |
| Chart and controls | Interval buttons only change the selected display state. No samples, axes data, depth, alerts or causal attribution exist. | [Kalshi API docs](https://docs.kalshi.com/getting_started/quick_start_authenticated_requests). |
| Project scope | No automated official feeds, injury archives, odds collection, statistics processing, validated estimators, ledger, strategy runner, game settlement, demo account connection or scheduled trading has been implemented. | [NCAA statistics](https://www.ncaa.com/stats/basketball-men/d1), [Kalshi API](https://docs.kalshi.com/getting_started/quick_start_authenticated_requests). |
