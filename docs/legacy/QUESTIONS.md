# Questions, Information Gaps & Answers

## Questions that must be answered before decisions can be made
| # | Question | Why it matters | How to discover the answer | Status |
|---|----------|---------------|---------------------------|--------|
| Q1 | Which DraftKings props feed (licensed API, affiliate, or manual CSV) will supply prices? | No verified price = no bet. | Choose a provider; wire it into `python/props_engine.py` odds input. | OPEN |
| Q2 | What is the bankroll and max daily risk for demo trading? | Sets position sizing and kill-switch. | Owner decision. Default in code: $1,000 demo bankroll, 2% max per bet. | OPEN (defaults in code) |
| Q3 | Which Kalshi markets count as "live events" for the dashboard (sports only, or all)? | Scopes the tracker. | Default: all open markets grouped by topic; filter in UI. | ANSWERED (default) |
| Q4 | What margin over the DraftKings price counts as "beating the price"? | Defines selectivity. | Default: ≥ 3 percentage points after fees; tune from OOS log-loss. | OPEN (default) |
| Q5 | Should NCAA lines be originated for all games or only ranked matchups? | Data cost vs. edge. | Default: all games; gate by disagreement. | OPEN (default) |
| Q6 | Who verifies official finals before settlement? | Settlement integrity. | Automated: two-source agreement required in pipeline. | ANSWERED (design) |
| Q7 | Where should the ledger be published (repo, Notion, both)? | Tamper-evidence visibility. | Default: repo + site; Notion mirror suggested. | OPEN |
| Q8 | Is the pasted Kalshi key rotated? | Security. | Owner must rotate in Kalshi dashboard. | OPEN — ACTION REQUIRED |

## Information we have vs. do not have
- **Have:** full system design, Kalshi demo API client (mock-tested), strategy gates, ledger, dashboard, pipeline code.
- **Do not have (yet):** live Kalshi access from this sandbox, any verified odds feed, any real game data, any settled trades. Everything downstream of those is implemented but empty by design (no hallucinations).
