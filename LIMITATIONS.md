# Limitations

The full, filterable version of this file is the **Limitations page**:
<https://itchywonton558-del.github.io/Zencoryx3/limitations.html>.
This file exists so the limits are visible on GitHub itself, next to the code, and is kept in sync
with that page.

## 1. Connected tools

| Tool | Status in this session | What that means for the work |
|---|---|---|
| **GitHub** | Used | Repository, branch, pull request, merge, Pages deploy. All code and evidence live here. |
| **Linear** | Used | Team `X24`; issues X24-37 (key rotation, P1), X24-38 (source URL validation), X24-39 (Kalshi signing acceptance), X24-40 (DraftKings price feed decision), X24-41 (fee coefficient) — all in Backlog. |
| **Notion** | Used | Review hub page created under *Zencoryx — Kalshi Demo*; it links back to this repo rather than duplicating content, so it cannot drift. |
| **Vercel** | Not used | The site is GitHub Pages; a Vercel project was never created and no Vercel deploy is claimed. |
| **Supabase** | Not used | No database was created. State lives in JSON + a hash-chained JSONL ledger inside the repo, which is auditable and needs no credentials. A Supabase table would break the "everything is in git" audit trail. |
| **Google Docs / Sheets / Slides** | Not used | Every published table is generated from `docs/data/*.json` by `pipeline/build/build_site.py`. A spreadsheet copy would be a second, unaudited source of truth. |
| **Kalshi demo API** | **Unreachable** | Signed requests are implemented and the signature verifies locally against the derived public key, but every demo host connection is reset by the sandbox egress proxy. **No demo order was placed.** |

Nothing above is marked "verified" without an executed check; where a check could not run, the row
says so.

## 2. Data limits

- **No official sports value was verified.** Every sports and Kalshi host failed to connect from
  this environment (`curl` status `000`; the in-repo probe records `TLS/SSL connection has been
  closed`, i.e. the proxy resets the handshake). Accordingly every data table ships with blank
  values and an `UNVERIFIED` stamp. There is no inferred or back-filled number anywhere in
  `docs/data/`.
- **All 22 registry sources are `url_validated: false`.** Slug guessing was refused — a candidate
  URL that has never returned a `200` is not written as if it had.
- **No player game logs, injury PDFs, or finals were captured**, for the same reason. The
  collectors, the diffing logic, and the settlement path exist and are unit-tested against
  fixtures; they have not seen a real payload.
- **Freshness gates** (schedule 12 h, standings/team stats/game logs 24 h, injuries 6 h, results
  12 h, Kalshi market 3 min, arena coordinates 1 year) are enforced in code. With no fetchable
  source, every dataset evaluates to `stale`/`unverified` and stays unpublished.

## 3. Model limits

- The estimators, the minutes redistribution model and the ρ-priced parlay maths are exercised on
  **simulated** fixtures. They are `SIMULATED` and cannot be promoted: gate **G0** rejects any row
  whose `data_class` is not `OBSERVED`/`LIVE`, and an unknown class defaults to `SIMULATED`.
  So the site's headline number for published picks is **0**, by construction.
- The 9-of-10 heuristic is reproduced and criticised on the site: at a true rate of 0.60, roughly
  18.5 of 400 players clear 9 of 10 games by chance alone (P(≥9/10) = 4.64 %).
- Home-court advantage is pinned to the measured home-win rate, so it is blank until a season of
  verified results exists. It is not a constant borrowed from literature.
- The Kalshi **fee coefficient** is implemented from public documentation and marked unverified;
  paper P&L includes a fee-sensitivity band.

## 4. Security limits

- The user's Kalshi Ed25519 **private key was pasted into chat**, so it is exposed. It was used
  once from `/tmp` for a local signing self-check, then deleted; nothing in the repository, a
  commit, a log or a web page ever contained it. Derived public key:
  `3d9e7741cf73ab58eaf31f7205b427b3962a505089a2347570185dda9236bfc5`
  (key id `6a77cab2-a10a-41ff-a364-14c9a32fee8d`). **Rotate it** (X24-37).
- No API acceptance has been proven. A locally valid signature is not a Kalshi-accepted one
  (X24-39).
- `check-site` scans the published tree for secret-shaped strings; the current run reports 0 hits.
- Paper trading only: no real money, no real orders, no live account.

## 5. What would prove this wrong

1. A run on a host with egress (the scheduled `refresh.yml` job) that fills a table and passes the
   provenance gate.
2. A Kalshi demo `GET` that returns `200` for a signed request.
3. A settled paper trade whose final score is verified from an official results page.

Until one of those happens, the honest headline is: **the machinery runs end to end and publishes
nothing that isn't verified.**

## 6. Session `arena-ae5b5664` — Kalshi order schema + verification audit (2026-12-17)

- **Fixed (live path).** `pipeline/kalshi/client.py` was posting to `POST /portfolio/orders`,
  which Kalshi deprecated (HTTP 410). It now defaults to `POST /portfolio/events/orders` with the
  unified-book payload: `side` is `bid`/`ask`, `price` is the YES-leg price in dollars (4 dp
  string), `count` is a 2 dp string, plus `time_in_force`, `self_trade_prevention_type` and
  `client_order_id`. Mapping: buy YES → bid, sell NO → bid, sell YES → ask, buy NO → ask; a NO leg
  at `p` cents is the YES leg `100 − p` cents. Evidence:
  https://github.com/ryanfrigo/kalshi-ai-trading-bot/blob/main/kalshi_toolbox/clients/kalshi_client.py
  (commit 2026-12-13). The legacy payload stays available as `schema="legacy"`.
- **Still open.** That schema is confirmed by a third-party repository, not by Kalshi's own docs,
  and it has never been accepted by the demo host — the sandbox cannot reach `*.kalshi.co`
  (F-10). The first `--mode live` order is the test.
- **Also fixed** in the older trees that `legacy-validate.yml` still exercises: request-body
  signing and the missing `/trade-api/v2` prefix (`src/kalshi_client.py`), the settlement stub
  (`src/scheduler.py`), the injury-diff key (`src/fetchers.py`), duplicate ledger seals
  (`src/ledger.py`) and `T+Ns` chart timestamps (`scripts/run_pipeline.py`).
- **New checks.** `scripts/verify_sources.py` scans every committed data row for a source URL,
  flags unverified rows, checks internal links and writes `docs/data/verification.json`
  (rendered by `docs/verification.html`). `tests/test_kalshi_order_schema.py` intercepts
  `urllib.request.urlopen` and asserts the exact order request — no network, no key.
- **Honest ceiling.** Nothing here proves a Kalshi-accepted request. `pipeline/kalshi/signing.py`
  already documented that ceiling; this session closes the order-schema half of it and leaves the
  acceptance half explicitly open.

## 7. Archived work from other sessions

Earlier sessions in this repository published their own site and their own limitations document
(`L-01`…`L-10`, including the Kalshi legacy order endpoint returning `410 Gone` and the demo market
field-name mismatch). That content is preserved verbatim under
[`docs/legacy/`](docs/legacy/) — `LIMITATIONS.md`, `AUDIT-2026-12-17.md`, and their pages — rather
than being deleted or silently folded into this file. Their findings remain open where they are
still open; where this document contradicts one of theirs, this document describes what was
executed in *this* session and says so.

## 8. Session `arena-01bf323f` — live source validation + connector inventory (2026-12-17)

- **Live fetches (fetch path, not sandbox bash egress).** Kalshi docs
  (https://docs.kalshi.com/getting_started/api_keys) confirm the signing convention:
  `base64(Ed25519(timestamp_ms + METHOD + path))`, path without query parameters,
  headers `KALSHI-ACCESS-KEY/TIMESTAMP/SIGNATURE`, 30 s timestamp tolerance.
  This closes the *convention* half of F-04; API *acceptance* (X24-39) still needs a
  signed call with the rotated key. Evidence: `docs/data/source_validation.json`.
- **Kalshi demo exchange is live and trading.** `GET /trade-api/v2/exchange/status`
  returns `exchange_active: true, trading_active: true`; `GET /markets?status=open`
  lists KXNBAGAME / KXNCAAMBGAME / KXNCAAWBGAME / KXNFLGAME markets. F-02 is
  therefore "reachable via fetch path" — sandbox bash egress is still blocked, and
  no authenticated call was made.
- **Official sports hubs validated.** NBA schedule (Week 9, Dec 14–20; Dec 16 finals +
  Dec 17 slate), NFL schedules (Dec 17 TNF 49ers at Chargers; Week 15), NCAA MBB
  scoreboard (live + FINAL games), NBA injury-report hub (2026-27, Dec 16 PDFs at
  ak-static.cms.nba.com). URL validation only — datasets stay unpublished until
  collectors fetch, hash, and pass freshness + provenance gates. F-01 narrows to
  "collector run pending", not "source unknown".
- **Connector inventory (observed via list/search tools).** Supabase
  `zencoryx-kalshi-demo` ACTIVE_HEALTHY; Vercel `zencoryx2-demo-relay` READY with
  Kalshi env set (bound to the Zencoryx2 repo — L-CONN-01); Linear team X24;
  Notion "Zencoryx — Kalshi Demo" hub; Google Drive 20 files / Sheets 8
  spreadsheets / Docs + Slides present. Full record: `data/connections.json`.
- **Secret scan.** The chat-pasted Ed25519 key fragment is NOT in tracked files
  (grep exit 1); PEM header strings are code + test fixtures only. The key was
  pasted in chat again this session, so rotation (X24-37) is still required before
  any authenticated use. This session deliberately did NOT place demo orders with
  the chat-pasted key. No order execution was configured by this session.
- **Workflow reconciliation after merge with main.** The initial branch edit tried
  to make `daily.yml` commit refreshed data. The main-branch safety follow-up
  replaced that design with read-only scheduled checks, backed by
  `tests/test_workflow_safety.py`; this safer version was retained during PR #34
  conflict resolution. `daily.yml` rebuilds locally and uploads evidence only.
  The existing `refresh.yml` is the publishing path: it rebuilds and commits
  `docs/data/` only if one or more datasets pass freshness/provenance gates. No
  direct push or order runner is in `daily.yml`.
