# zencoryx3-demo-relay

Kalshi **demo** relay for Zencoryx3 (strategy `XVENUE_ML_v1`).

- Live URL: `https://zencoryx3-demo-relay.vercel.app` (after first deployment)
- Pre-registration: `strategies/demo_lab/xvenue_ml_v1.json`
  (sha256 `5c65dcd5bd8892eb7b25776188a81bf3bb98308af3e0862aed9a257d6ea345e1`)
- Env vars (Vercel project, never in git): `KALSHI_KEY_ID`, `KALSHI_PRIVATE_KEY`,
  `KALSHI_BASE_URL`, `ENABLE_DEMO_TRADES`, `RELAY_TOKEN`

## Endpoints (GET)

| action | auth | purpose |
| --- | --- | --- |
| `health` | none | service + prereg status |
| `execute[&dry_run=1]` | none | gated XVENUE_ML_v1 engine (not steerable) |
| `markets`, `events`, `market`, `orderbook` | none | public Kalshi demo market data |
| `balance`, `positions`, `orders`, `fills`, `settlements` | `x-relay-token` header or `?token=` | signed portfolio reads |

## Security / limits

- Signed Kalshi calls per official docs (Ed25519 PKCS#8, `ts+METHOD+path` pre-sign text,
  ±30 s window). Private key material exists only in Vercel env vars.
- Demo only: `ENABLE_DEMO_TRADES=1` + `KALSHI_BASE_URL` points at
  `external-api.demo.kalshi.co`. Live trading is not reachable from this relay.
- Engine caps (enforced server-side, preregistered): net edge ≥ 0.05 after the official
  taker fee, ≤ 10 contracts, ≤ $10 notional, ≥ 10 contracts of book size, price in
  [0.05, 0.95], pre-game only, one order per market per day, ≤ 30 open contracts.

## Tests

```bash
node --test relay/tests/engine.test.js
```
