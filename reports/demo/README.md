# Demo trading report — Kalshi demo exchange

Generated: 2026-12-17T17:09:32Z · strategy `kalshi_jump_reversion_v2` ([frozen spec](data/strategies/kalshi_jump_reversion_v2.json)) · data class: **OBSERVED** (live exchange snapshots only)

## Account & connectivity

| Item | Value | Source |
|---|---|---|
| Demo API reachable | True (HTTP 200) | [exchange status](https://external-api.demo.kalshi.co/trade-api/v2/exchange/status) |
| Auth (signed balance) | True | [API keys docs](https://docs.kalshi.com/getting_started/api_keys) |
| Balance | — (—¢) | [GET /portfolio/balance](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/balance) |
| Portfolio value | —¢ | same |

## Trades

| # | Placed (UTC) | Topic | Ticker | Jump | Side | Price | Order id | Status | Result | PnL $ | Source |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2026-12-17T03:57:35Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5` | -12.0¢/3.08min | yes | 89.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5) |
| 2 | 2026-12-17T04:00:41Z | KXITFMATCH | `KXITFMATCH-26DEC16CHAMUE-CHA` | -14.0¢/3.12min | yes | 28.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXITFMATCH-26DEC16CHAMUE-CHA) |
| 3 | 2026-12-17T04:03:47Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5` | -12.0¢/3.1min | yes | 89.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5) |
| 4 | 2026-12-17T04:03:47Z | KXITFMATCH | `KXITFMATCH-26DEC16CHAMUE-MUE` | -18.0¢/3.1min | yes | 54.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXITFMATCH-26DEC16CHAMUE-MUE) |
| 5 | 2026-12-17T04:10:00Z | KXDEMOFUTHOURLY | `KXDEMOFUTHOURLY-26DEC17H05-UP` | -30.0¢/3.1min | yes | 99.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXDEMOFUTHOURLY-26DEC17H05-UP) |
| 6 | 2026-12-17T04:10:00Z | KXNHLSPREAD | `KXNHLSPREAD-26DEC16NYICOL-COL4` | -19.0¢/3.1min | yes | 8.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNHLSPREAD-26DEC16NYICOL-COL4) |
| 7 | 2026-12-17T04:35:25Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-LALZWILLIAMS11-5` | -12.0¢/25.7min | yes | 52.0¢ | 01a28248-96c8-77cd-bf95-26bb7b63227c | settled | no | -0.54 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALZWILLIAMS11-5) |
| 8 | 2026-12-17T04:38:14Z | KXNBAPTS | `KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5` | -12.0¢/2.83min | yes | 89.0¢ | 01a2824b-2af0-702b-a563-9ea7b878cc08 | settled | yes | 0.1 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5) |
| 9 | 2026-12-17T04:41:03Z | KXITFWMATCH | `KXITFWMATCH-26DEC16LINAPI-LIN` | -13.0¢/2.82min | yes | 48.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXITFWMATCH-26DEC16LINAPI-LIN) |
| 10 | 2026-12-17T16:58:33Z | KXBTC1M | `KXBTC1M-R-27JAN2209-T45590.79` | -91.0¢/3.65min | yes | 92.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXBTC1M-R-27JAN2209-T45590.79) |
| 11 | 2026-12-17T17:05:51Z | KXBTC1M | `KXBTC1M-M-27JAN2209-T50149.87` | -96.0¢/3.65min | yes | 97.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXBTC1M-M-27JAN2209-T50149.87) |
| 12 | 2026-12-17T17:09:30Z | KXDEMOFUTHOURLY | `KXDEMOFUTHOURLY-26DEC17H18-UP` | -10.0¢/3.65min | yes | 95.0¢ | 01a284fa-f910-74fb-8cbf-cb9f73bbe722 | filled | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXDEMOFUTHOURLY-26DEC17H18-UP) |
| 13 | 2026-12-17T17:09:31Z | KXBTC1M | `KXBTC1M-R-27JAN2209-T45590.79` | -91.0¢/3.65min | yes | 92.0¢ | — | rejected | — | — | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXBTC1M-R-27JAN2209-T45590.79) |

Settled: 2 · won: 1 · net PnL: **$-0.44** · fees: $0.04 · open: 1 · rejected: 10

### By topic

| Topic | Settled | Won | PnL $ |
|---|---|---|---|
| KXNBAPTS | 2 | 1 | -0.44 |

## Tamper-evident ledger

- entries: 28 · head `07e6d14f10e7e009260c75c611fa5d37f548c4db0da9382a0e27b9a98035ed1e` · recomputed locally: **VERIFIED**
- pick published before order, settlement stamped after result (chain: `data/demo/ledger.jsonl`)

## Validation gate

- `insufficient sample (2/200)` (min 200 settled bets — sample-size gate only; statistical significance is NOT established at small n)
- This report does not claim profitability; see [Flagged for review](../../flagged.html) for open items.

## Sources

- strategy: data/strategies/kalshi_jump_reversion_v2.json
- fee_schedule: https://kalshi.com/docs/kalshi-fee-schedule.pdf
- api_keys_docs: https://docs.kalshi.com/getting_started/api_keys
- create_order_docs: https://docs.kalshi.com/api-reference/order/create-order
- canvas: https://pro.kalshi.com/canvas
- demo_base: https://external-api.demo.kalshi.co/trade-api/v2
