# Executive decision: keep jump reversion in research

[Snapshot](https://github.com/itchywonton558-del/Zencoryx3/tree/1f3fe29/data/demo) · [Kalshi demo orders endpoint](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) (authenticated; exchange confirmation unavailable).

Four internally reconciled single-contract settlements netted $0.14 using recorded prices and fees. Removing the largest winner leaves −$0.40. This sensitivity test is not an estimate of expected returns. The sample spans different markets and does not validate a DraftKings prop edge.

Run `python scripts/demo_reconcile.py` at the snapshot with this script. It excludes adopted positions and no-fills. Local chain integrity cannot prove pre-tip publication or actual execution prices.

## Flagged for review

- Are reported costs actual fills? Obtain authenticated fills and fee records before accepting portfolio returns. The snapshot reports failed authentication and no portfolio.
- Is the edge repeatable? Keep the 200-settlement minimum, then evaluate held-out days by topic with event-clustered intervals and adverse execution costs. Do not promote on sample size alone.
- Were signals public before entry? Compare each first public GitHub timestamp with exchange order time and game start.
