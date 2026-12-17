# Paper trading performance

- Source: `reports/trades.jsonl`
- Settled: **200** | Open: 0 | Combo legs: 0
- Total staked: $9968.72 | PnL: **$2965.28** | ROI: 0.2975
- Hit rate: 0.64 | avg fill edge: 0.0741 | Brier(model): 0.2364 | max DD: $312.06

## By strategy
| strategy | n | settled | pnl | roi | hit |
|---|---:|---:|---:|---:|---:|
| market_anchored_blend | 28 | 28 | $782.54 | 0.5604 | 0.75 |
| minutes_redistribution | 57 | 57 | $449.33 | 0.1582 | 0.5965 |
| rest_travel | 115 | 115 | $1733.41 | 0.3024 | 0.6348 |

## By league
| league | n | settled | pnl | roi | hit |
|---|---:|---:|---:|---:|---:|
| NBA | 200 | 200 | $2965.28 | 0.2975 | 0.64 |

## By edge bucket
| edge | n | settled | pnl | roi |
|---|---:|---:|---:|---:|
| 3-6c | 36 | 36 | $629.48 | 0.3508 |
| 6-10c | 127 | 127 | $1488.7 | 0.2351 |
| >=10c | 37 | 37 | $847.1 | 0.4599 |

## Data modes
| mode | n | settled | pnl |
|---|---:|---:|---:|
| SIMULATED | 200 | 200 | $2965.28 |
