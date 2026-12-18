# Demo reconciliation — FAIL CLOSED

> **Not account-verified performance and not evidence of profitability.** This offline reconciler placed no orders and did not fetch Kalshi or sports endpoints. URLs below are manual-review pointers, not claims of fresh official verification.

Report generated at `2026-12-18T23:57:00Z` (local report time). Input hashes below identify the exact bytes; the commit is the declared source snapshot.

Declared input snapshot: [`a13ac9c1b003`](https://github.com/itchywonton558-del/Zencoryx3/tree/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo).

Full row-level evidence: [`data/review/f1364661/snapshots/84trades/reconciliation.json`](../../../data/review/f1364661/snapshots/84trades/reconciliation.json).

## Input integrity

| Input | SHA-256 | Evidence / manual review |
|---|---|---|
| `ledger.jsonl` | `97ce5a089b0199991fe330a2a18a7e0c9cd1b222aba551f4c6879856364bf805` | [committed file](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/ledger.jsonl) |
| `portfolio.json` | `c8da860c92a16255aa0cf1bec8bcc105860e7c7252815e34fc09f7b8309f9230` | [committed file](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/portfolio.json) |
| `probe.json` | `dca57a2cf03f76dde14bf14bf94a0c6eb6fd9bd7ffddef25729af815fb258f00` | [committed file](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/probe.json) |
| `summary.json` | `4e18f7fba48ae7b7ff0b91fb56558e3ad1ed27d36fe6470570d539a73dde2aab` | [committed file](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/summary.json) |
| `trades.jsonl` | `731b28f0e83284541bfa7341647297307752dcee5ddf9a7283ef80a5193d07da` | [committed file](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/trades.jsonl) |

## Decision

**FAIL_CLOSED**; promotion allowed: **false**; account verified: **false**. The report contains **80 blockers** and **5 warnings**.

The hash chain recomputes for **159 entries** with head `d2e5687c17d83d77e16093b392e2792fe1fe6dadd56f2f9ab7c8394938467afc`. This proves internal chain consistency only; it does not prove exchange execution, actual fees, official settlement, or independent pre-tip publication.

## Coverage and concordance

| Measure | Recomputed value | Committed evidence | Official manual-review endpoint |
|---|---:|---|---|
| Ledger entries | 159 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/ledger.jsonl) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| Trade rows classified | 84/84 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/trades.jsonl) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| Raw settled rows | 4 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/summary.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/fills) |
| Locally consistent settled arithmetic | 4 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/trades.jsonl) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/fills) |
| Raw open rows including resting | 15 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/summary.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| Executed orders marked no_fill | 53 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/trades.jsonl) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/fills) |
| Executed orders marked resting | 13 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/trades.jsonl) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| Zero-fill rows with nonzero stored position | 13 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/portfolio.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/positions) |
| Summary open-total mismatches | 1 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/summary.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| Separate portfolio matches summary | true | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/portfolio.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/balance) |
| Separate probe matches summary | true | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/probe.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/balance) |

**Included in local settled arithmetic: 4 rows. Excluded: 80 rows.** Exclusions remain visible below and in the row-level JSON; exclusion is not proof that no trade occurred.

| Classification | Rows | Included in local arithmetic |
|---|---:|---:|
| `LOCAL_SETTLED_ARITHMETIC` | 4 | 4 |
| `OPEN_FILL_UNVERIFIED` | 2 | 0 |
| `REJECTED_NO_ORDER` | 12 | 0 |
| `UNRECONCILED_NO_FILL` | 53 | 0 |
| `UNRECONCILED_RESTING` | 13 | 0 |

Every trade row is classified in the JSON. Rejected, dry-run, open, adopted, no-fill, malformed, and contradictory rows are explicitly excluded from the local settled subset when their evidence is insufficient; none disappears silently.

## Locally consistent settled arithmetic only

Recorded net: **$0.14** across **4** rows and **4** contracts; recorded fees: **$0.06**. Largest positive-net winner: **$0.54**. Excluding that row: **-$0.40**. These are recomputed recorded values, not expected returns or authenticated account P&L.

| Row | Market | Side → result | Contracts | Recorded price | Recorded fee | Recomputed net | Price / result manual review |
|---:|---|---|---:|---:|---:|---:|---|
| 7 | `KXNBAPTS-26DEC16LALMIN-LALZWILLIAMS11-5` | yes → no | 1 | $0.52 | $0.02 | -$0.54 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALZWILLIAMS11-5) · [result](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALZWILLIAMS11-5) |
| 8 | `KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5` | yes → yes | 1 | $0.89 | $0.01 | $0.10 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5) · [result](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5) |
| 12 | `KXDEMOFUTHOURLY-26DEC17H18-UP` | yes → yes | 1 | $0.95 | $0.01 | $0.04 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXDEMOFUTHOURLY-26DEC17H18-UP) · [result](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXDEMOFUTHOURLY-26DEC17H18-UP) |
| 14 | `KXINXU-26DEC17H1600-T7169.9999` | yes → yes | 1 | $0.44 | $0.02 | $0.54 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXINXU-26DEC17H1600-T7169.9999) · [result](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXINXU-26DEC17H1600-T7169.9999) |

### By topic — local arithmetic only

Source: [committed trades](https://github.com/itchywonton558-del/Zencoryx3/blob/a13ac9c1b003510f7c4822c58094b396da706c74/data/demo/trades.jsonl); these are not authenticated account results.

| Topic | Rows | Wins | Net |
|---|---:|---:|---:|
| `KXDEMOFUTHOURLY` | 1 | 1 | $0.04 |
| `KXINXU` | 1 | 1 | $0.54 |
| `KXNBAPTS` | 2 | 1 | -$0.44 |

Price is the recorded quote unless independent fill evidence is explicitly present. Fees are subtracted once as recorded totals; contract quantity multiplies price and payout. The fee model/actual-fee provenance and result payloads remain unverified.

## Findings requiring remediation

| Code | Severity | Count | Example | Source for manual review |
|---|---|---:|---|---|
| `EXCHANGE_ENDPOINTS_NOT_REFETCHED` | WARNING | 1 | `global` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| `EXECUTED_ORDER_MARKED_NO_FILL` | BLOCKER | 53 | `KXINDSLTOTAL-26DEC17BFCEB-7` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXINDSLTOTAL-26DEC17BFCEB-7) |
| `EXECUTED_ORDER_MARKED_RESTING` | BLOCKER | 13 | `KXAAAGASW-26DEC21-3.3400` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXAAAGASW-26DEC21-3.3400) |
| `FEE_PROVENANCE_UNVERIFIED` | WARNING | 1 | `global` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| `OPEN_FILL_EVIDENCE_MISSING` | WARNING | 2 | `KXHIGHTATL-26DEC19-B49.5` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXHIGHTATL-26DEC19-B49.5) |
| `POSITION_WITH_ZERO_RECORDED_FILL` | BLOCKER | 13 | `KXAAAGASW-26DEC21-3.3400` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/balance) |
| `PRE_TIP_PUBLICATION_NOT_VERIFIED` | WARNING | 1 | `global` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| `SUMMARY_OPEN_TOTAL_MISMATCH` | BLOCKER | 1 | `open_total` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |

## Questions that must be answered before any decision

1. Authenticated, paginated raw orders and every individual fill with order_id/trade_id, quantity, price and actual fee.
2. Raw market-result responses with retrieval timestamps and payload hashes for each settlement.
3. Independent public commitment timestamps proving each pick existed before order placement and tip/close.
4. Current balance/positions reconciled to all local and exchange-side orders, including resting and partial fills.
5. A rotated credential stored only in an approved secret manager; the chat-exposed key must not be used.
6. Held-out chronological samples and uncertainty/multiple-testing gates before any strategy promotion.

## Suggested changes for owner review

1. **Demo-runner owner:** stop treating an `executed` adoption as a zero-fill resting order; fetch and reconcile every fill before no-fill/resting/settled classification. Preserve actual quantity, VWAP, remaining count, and actual fee rather than inferring them. [Code for review](https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/demo_trade_run.py).
2. **Demo-runner owner:** make settlement quantity-aware, reject settlement with nonzero remaining contracts absent cancellation evidence, and include resting orders in open totals. [Official orders manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) · [Official fills manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/fills).
3. **Integration owner:** publish this report and its row-level JSON on Flagged for Review; shared navigation/generated surfaces were deliberately not edited in this handoff.
4. **Account owner:** rotate the exposed credential and supply authenticated raw evidence through an approved secret/evidence channel before any performance or strategy-promotion claim.

## Connected-tool and verification limitations

- GitHub and repository-local artifacts only for this handoff. Supabase, Vercel, Linear, Notion, Google Docs/Drive/Sheets/Slides were not called; no sync or connector write is claimed.
- No external official page was fetched in this run. Committed `OBSERVED` labels are source labels, not this reconciler's verification. Blank/unavailable account evidence remains unverified.
- The chat-exposed private key was not read, reproduced, stored, or used. Rotate it before any future account work and use only an approved secret manager.
- Original stale PR: [#140](https://github.com/itchywonton558-del/Zencoryx3/pull/140). This report supersedes its single-contract-only, silent-exclusion approach under the recorded handoff.

## Reproduce

```bash
python scripts/demo_reconcile.py --audit-only \
  --output data/review/f1364661/snapshots/84trades/reconciliation.json \
  --markdown reports/demo-reconciliation.md \
  --commit a13ac9c1b003510f7c4822c58094b396da706c74
```

Omit `--audit-only` for strict automation: any blocker **or missing account verification** returns exit code 2. A zero exit code in audit-only mode means the evidence was written, **not** that reconciliation passed.
