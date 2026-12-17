# marketlab — recorded-market strategy testbed

Replays **frozen, pre-registered** strategies against **real recorded** Kalshi demo
market data and settles only on **official exchange results**. No credentials, no
order endpoints, no look-ahead: signals are pure functions of `(prev_point,
cur_point)`, fills are simulated at the recorded quote with the official taker fee,
and every output is labeled `RECORDED-REPLAY`.

```
python -m marketlab.cli run                     # offline replay -> report
python -m marketlab.cli run --fetch             # CI: backfill public history first
python -m marketlab.cli run --fetch --min-interval-min 55   # rate guard
python -m marketlab.cli verify-specs            # frozen-spec integrity (tamper check)
```

## Layout

| Path | What |
|---|---|
| `marketlab/specs/*.json` + `.sha256` | Pre-registrations: signal, thresholds, universe, exact settlement rule, gates. Frozen **before** the first run; a changed byte refuses to load. |
| `marketlab/series.py` | Unified per-market series from the 30-minute recorded snapshots (`data/site/kalshi/ticks.jsonl`) + backfilled candlesticks. Points without a reference price are dropped **and counted**, never imputed. |
| `marketlab/replay.py` | One position per market, taker entry at the recorded ask, official fee formula, size-0 ask = no fill, missing size = `liquidity_unverified`, settlement only from recorded `result`. |
| `marketlab/report.py` | Bootstrap CI (fixed seed), Bonferroni bound (α = 0.05/k), chronological split, per-topic and per-fill-quality cuts, strategy correlation, gates G1–G5 where unevaluable ⇒ `not_evaluable`, never `pass`. |
| `marketlab/backfill.py` | CI-only, read-only public GETs (`/markets/candlesticks`, `/markets/{ticker}`) with per-row provenance, HTTP-status evidence, fail-closed error recording. |
| `data/marketlab/` | Committed outputs: `report.json`, `backfill_status.json`, `resolutions.json`, `candles/*.jsonl`. |
| `docs/market-lab.html` | Published page (NAV: Research → Market lab). |

## Promotion rule (frozen in every spec)

`promising` = G1–G5 all actually pass (n ≥ 30 graded, net PnL > 0 after fees,
95% bootstrap lower bound > 0, both chronological halves ≥ 0, no topic carries
> 80% of positive PnL). `robust` additionally requires the Bonferroni-corrected
lower bound > 0. A gate that cannot be evaluated reports `not_evaluable`.

## Automation

`.github/workflows/marketlab.yml`: `schedule` (2 h) + `workflow_dispatch` +
`workflow_run` fallback on completed `ci` / data-refresh runs on `main` — because
the API shows GitHub has never fired a `schedule` event in this repo. The network
leg is rate-limited to ≥ 55 minutes between fetches, and unchanged inputs produce
no commit at all.

## Evidence links (for manual review)

- Fee schedule (official): https://kalshi.com/docs/kalshi-fee-schedule.pdf
- Endpoint schemas: https://github.com/Foxnet-Lab/kalshi/blob/main/specs/openapi.yaml
  (third-party copy of the official OpenAPI spec — flagged as third-party evidence,
  same class as F-10; swap for docs.kalshi.com when egress allows)
- Demo REST base (public GETs, no auth): https://demo-api.kalshi.co/trade-api/v2
- Live page: https://itchywonton558-del.github.io/Zencoryx3/market-lab.html
