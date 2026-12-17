# Demo trading report — Kalshi demo exchange

Generated: 2026-12-17T03:45:34Z · strategy `kalshi_jump_reversion_v2` ([frozen spec](data/strategies/kalshi_jump_reversion_v2.json)) · data class: **OBSERVED** (live exchange snapshots only)

## Account & connectivity

| Item | Value | Source |
|---|---|---|
| Demo API reachable | None (HTTP None) | [exchange status](https://external-api.demo.kalshi.co/trade-api/v2/exchange/status) |
| Auth (signed balance) | None | [API keys docs](https://docs.kalshi.com/getting_started/api_keys) |
| Balance | — (—¢) | [GET /portfolio/balance](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/balance) |
| Portfolio value | —¢ | same |

## Trades

_No orders placed yet. Signals require a >=10¢ last-price jump between consecutive observed snapshots ([strategy spec](data/strategies/kalshi_jump_reversion_v2.json))._

## Tamper-evident ledger

- entries: 0 · head `0000000000000000000000000000000000000000000000000000000000000000` · recomputed locally: **VERIFIED**
- pick published before order, settlement stamped after result (chain: `data/demo/ledger.jsonl`)

## Validation gate

- `insufficient sample (0/200)` (min 200 settled bets — sample-size gate only; statistical significance is NOT established at small n)
- This report does not claim profitability; see [Flagged for review](../../flagged.html) for open items.

## Sources

- strategy: data/strategies/kalshi_jump_reversion_v2.json
- fee_schedule: https://kalshi.com/docs/kalshi-fee-schedule.pdf
- api_keys_docs: https://docs.kalshi.com/getting_started/api_keys
- create_order_docs: https://docs.kalshi.com/api-reference/order/create-order
- canvas: https://pro.kalshi.com/canvas
- demo_base: https://external-api.demo.kalshi.co/trade-api/v2
