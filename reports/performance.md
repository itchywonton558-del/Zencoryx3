# Paper trading performance

- Source: `reports/trades.jsonl`
- Settled: **200** | Open: 167 | Combo legs: 0
- Total staked: $18291.01 | PnL: **$2965.28** | ROI: 0.1621
- Hit rate: 0.64 | avg fill edge: 0.0729 | Brier(model): 0.2364 | max DD: $312.06

## By strategy
| strategy | n | settled | pnl | roi | hit |
|---|---:|---:|---:|---:|---:|
| market_anchored_blend | 51 | 28 | $782.54 | 0.3077 | 0.75 |
| minutes_redistribution | 106 | 57 | $449.33 | 0.0851 | 0.5965 |
| rest_travel | 204 | 115 | $1733.41 | 0.1705 | 0.6348 |
| value_edge_v1 | 6 | 0 | $0 | 0.0 | None |

## By league
| league | n | settled | pnl | roi | hit |
|---|---:|---:|---:|---:|---:|
| NBA | 367 | 200 | $2965.28 | 0.1621 | 0.64 |

## By edge bucket
| edge | n | settled | pnl | roi |
|---|---:|---:|---:|---:|
| 3-6c | 65 | 36 | $629.48 | 0.1943 |
| 6-10c | 236 | 127 | $1488.7 | 0.1265 |
| >=10c | 66 | 37 | $847.1 | 0.2579 |

## Data modes
| mode | n | settled | pnl |
|---|---:|---:|---:|
| SIMULATED | 367 | 200 | $2965.28 |
