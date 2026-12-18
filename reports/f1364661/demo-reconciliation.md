# Demo reconciliation — FAIL CLOSED

> **Not account-verified performance and not evidence of profitability.** This offline reconciler placed no orders and did not fetch Kalshi or sports endpoints. URLs below are manual-review pointers, not claims of fresh official verification.

Report generated at `2026-12-18T23:57:00Z` (local report time). Input hashes below identify the exact bytes; the commit is the declared source snapshot.

Declared input snapshot: [`002d7180d2a7`](https://github.com/itchywonton558-del/Zencoryx3/tree/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo).

Full row-level evidence: [`data/review/f1364661/reconciliation.json`](../../data/review/f1364661/reconciliation.json).

## Input integrity

| Input | SHA-256 | Evidence / manual review |
|---|---|---|
| `ledger.jsonl` | `ee53e68cecb17a8f5439e54e8fc70f3560f7d5b602a0856d3a5f2068c132dee7` | [committed file](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/ledger.jsonl) |
| `portfolio.json` | `00e76e52ba472df3a4a5dd21c9e85cca532d0bb24437d5bc9681e47899bdd12e` | [committed file](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/portfolio.json) |
| `probe.json` | `817f3f5db8bd117faa14847dd6541e9c49fb53cfcc7a20dd0015c5b911e314a7` | [committed file](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/probe.json) |
| `summary.json` | `3d882e2ddf35e7594ea0e914bfbbf30a2b0d3f1c1df738305e340a9854aafed6` | [committed file](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/summary.json) |
| `trades.jsonl` | `f1c07c0e3cd2c968118b6409dc3abb7e88e435897c2557368d3ab092efa5b3d9` | [committed file](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/trades.jsonl) |

## Decision

**FAIL_CLOSED**; promotion allowed: **false**; account verified: **false**. The report contains **80 blockers** and **8 warnings**.

The hash chain recomputes for **168 entries** with head `9ec2220661de36d0c75a543b2c1c357f6ccb0de062b15bbe04de08851e2520fa`. This proves internal chain consistency only; it does not prove exchange execution, actual fees, official settlement, or independent pre-tip publication.

## Coverage and concordance

| Measure | Recomputed value | Committed evidence | Official manual-review endpoint |
|---|---:|---|---|
| Ledger entries | 168 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/ledger.jsonl) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/markets) |
| Trade rows classified | 88/88 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/trades.jsonl) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| Raw settled rows | 5 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/summary.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/fills) |
| Locally consistent settled arithmetic | 5 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/trades.jsonl) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/fills) |
| Raw open rows including resting | 18 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/summary.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| Executed orders marked no_fill | 53 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/trades.jsonl) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/fills) |
| Executed orders marked resting | 13 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/trades.jsonl) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| Zero-fill rows with nonzero stored position | 13 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/portfolio.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/positions) |
| Summary open-total mismatches | 1 | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/summary.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| Separate portfolio matches summary | true | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/portfolio.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/balance) |
| Separate probe matches summary | true | [artifact](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/probe.json) | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/balance) |

**Included in local settled arithmetic: 5 rows. Excluded: 83 rows.** Exclusions remain visible below and in the row-level JSON; exclusion is not proof that no trade occurred.

| Classification | Rows | Included in local arithmetic |
|---|---:|---:|
| `LOCAL_SETTLED_ARITHMETIC` | 5 | 5 |
| `OPEN_FILL_UNVERIFIED` | 5 | 0 |
| `REJECTED_NO_ORDER` | 12 | 0 |
| `UNRECONCILED_NO_FILL` | 53 | 0 |
| `UNRECONCILED_RESTING` | 13 | 0 |

Every trade row is classified in the JSON. Rejected, dry-run, open, adopted, no-fill, malformed, and contradictory rows are explicitly excluded from the local settled subset when their evidence is insufficient; none disappears silently.

## Locally consistent settled arithmetic only

Recorded net: **$0.42** across **5** rows and **5** contracts; recorded fees: **$0.08**. Largest positive-net winner: **$0.54**. Excluding that row: **-$0.12**. These are recomputed recorded values, not expected returns or authenticated account P&L.

| Row | Market | Side → result | Contracts | Recorded price | Recorded fee | Recomputed net | Price / result manual review |
|---:|---|---|---:|---:|---:|---:|---|
| 7 | `KXNBAPTS-26DEC16LALMIN-LALZWILLIAMS11-5` | yes → no | 1 | $0.52 | $0.02 | -$0.54 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALZWILLIAMS11-5) · [result](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-LALZWILLIAMS11-5) |
| 8 | `KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5` | yes → yes | 1 | $0.89 | $0.01 | $0.10 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5) · [result](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16LALMIN-MINTLYLES41-5) |
| 12 | `KXDEMOFUTHOURLY-26DEC17H18-UP` | yes → yes | 1 | $0.95 | $0.01 | $0.04 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXDEMOFUTHOURLY-26DEC17H18-UP) · [result](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXDEMOFUTHOURLY-26DEC17H18-UP) |
| 14 | `KXINXU-26DEC17H1600-T7169.9999` | yes → yes | 1 | $0.44 | $0.02 | $0.54 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXINXU-26DEC17H1600-T7169.9999) · [result](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXINXU-26DEC17H1600-T7169.9999) |
| 86 | `KXQUICKSETTLE-18DEC26H1850-2` | yes → yes | 1 | $0.70 | $0.02 | $0.28 | [market](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXQUICKSETTLE-18DEC26H1850-2) · [result](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXQUICKSETTLE-18DEC26H1850-2) |

### By topic — local arithmetic only

Source: [committed trades](https://github.com/itchywonton558-del/Zencoryx3/blob/002d7180d2a7cb0c360c179310b772198bc568e7/data/demo/trades.jsonl); these are not authenticated account results.

| Topic | Rows | Wins | Net |
|---|---:|---:|---:|
| `KXDEMOFUTHOURLY` | 1 | 1 | $0.04 |
| `KXINXU` | 1 | 1 | $0.54 |
| `KXNBAPTS` | 2 | 1 | -$0.44 |
| `KXQUICKSETTLE` | 1 | 1 | $0.28 |

Price is the recorded quote unless independent fill evidence is explicitly present. Fees are subtracted once as recorded totals; contract quantity multiplies price and payout. The fee model/actual-fee provenance and result payloads remain unverified.

## Findings requiring remediation

| Code | Severity | Count | Example | Source for manual review |
|---|---|---:|---|---|
| `EXCHANGE_ENDPOINTS_NOT_REFETCHED` | WARNING | 1 | `global` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| `EXECUTED_ORDER_MARKED_NO_FILL` | BLOCKER | 53 | `KXINDSLTOTAL-26DEC17BFCEB-7` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXINDSLTOTAL-26DEC17BFCEB-7) |
| `EXECUTED_ORDER_MARKED_RESTING` | BLOCKER | 13 | `KXAAAGASW-26DEC21-3.3400` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXAAAGASW-26DEC21-3.3400) |
| `FEE_PROVENANCE_UNVERIFIED` | WARNING | 1 | `global` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/portfolio/orders) |
| `OPEN_FILL_EVIDENCE_MISSING` | WARNING | 5 | `KXHIGHTATL-26DEC19-B49.5` | [manual review](https://external-api.demo.kalshi.co/trade-api/v2/markets/KXHIGHTATL-26DEC19-B49.5) |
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
  --output data/review/f1364661/reconciliation.json \
  --markdown reports/demo-reconciliation.md \
  --commit 002d7180d2a7cb0c360c179310b772198bc568e7
```

Omit `--audit-only` for strict automation: any blocker **or missing account verification** returns exit code 2. A zero exit code in audit-only mode means the evidence was written, **not** that reconciliation passed.
