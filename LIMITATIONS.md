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
| **Vercel** | **Present, not verified** | `relay/` (Vercel Functions project, `zencoryx3-demo-relay`) and `relay/vercel.json` are in the repo from session `arena-561458a0`. No deployment is claimed from this session: the Vercel GitHub check on PR #84 failed with `build-rate-limit` (a Vercel account free-plan limit, `vercel.com/vercx?upgradeToPro=build-rate-limit`), and `https://zencoryx3-demo-relay.vercel.app/api/health` could not be fetched from the sandbox. **Manual review:** confirm the relay deployment and its env vars. |
| **Supabase** | **Present, not verified** | `supabase/functions/zencoryx3-demo/` (Edge Function + `noble_ed25519.ts` signer) is in the repo from another session; no database, no deployment, and no credential is claimed. State for this session still lives in JSON + a hash-chained JSONL ledger inside the repo, which is auditable and needs no credentials. |
| **Google Docs / Sheets / Slides** | Not used | Every published table is generated from `docs/data/*.json` by `pipeline/build/build_site.py`. A spreadsheet copy would be a second, unaudited source of truth. |
| **Kalshi demo API** | **Unreachable** | Signed requests are implemented and the signature verifies locally against the derived public key, but every demo host connection is reset by the sandbox egress proxy. **No demo order was placed.** The only orders this session produced were against the local signed emulator. |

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

## 8. Session `arena/075a2528-zencoryx3` — scheduled execution safety audit (2026-12-17)

- **High-severity workflow irregularity found and contained:** the previous `.github/workflows/daily.yml`
  passed exchange credentials to `src.paper.trader` even though `README.md` describes `src/` as
  unvalidated and the trader builds its daily signal set from generated fixtures. It also called
  `scripts/run_backtest.py`, which is absent from the repository, and passed secret names that do not
  match the trader's expected environment variable names. That combination could not prove safe,
  verified demo execution and could fail at runtime.
- A concurrent session, `arena/6052904a`, merged the stronger fix in PR #33 before this audit's
  integration: the current daily workflow is read-only, has no exchange credentials or order runner,
  and runs tests, a registered-source reachability probe, preregistration checks, gated build/site
  validation, and evidence artifact upload. A workflow regression test was added there. This session's
  proposed simulated-workflow variant was dropped during rebase so it would not overwrite that work.
- The automated schedule is therefore a validation cycle, **not** an automated Kalshi demo-account
  trading system. A local run of the separate `pipeline.cli paper` simulator returned
  `data_class: SIMULATED`, a valid local ledger, and refused settlement when final-score cells were
  unverified; that synthetic output is not evidence of profitability. No network call, demo account
  request, or order was made in this audit. Demo execution remains disabled pending verified live
  inputs, a vetted execution path, and end-to-end account acceptance. See `COORDINATION.md`.
- Verification on the rebased checkout: `.venv/bin/python -m pytest -q tests python/tests` →
  **255 passed**, including the upstream workflow regression test. `python -m pipeline.cli prereg`
  and `check-site` also passed (7 frozen registrations, 70 internal links, zero secret-scan hits).

## 9. Live demo execution path — session `arena-5275780a` (2026-12-17)

| Item | Status | Evidence |
|---|---|---|
| Supplied Ed25519 key loads and derives the published public key | **verified locally** | `3d9e7741…36bfc5` matches `artifacts/signing_selfcheck.json`; key used in memory only, never written to the repo |
| `src/kalshi/client.py` speaks the real v2 unified-book schema | **fixed** | `POST /portfolio/events/orders`, `side=bid\|ask`, `price` dollars, `count` string; regression tests in `tests/test_kalshi_v2_schema.py` |
| Orderbook route aligned with the real API | **fixed** | `GET /markets/{ticker}/orderbook` (emulator keeps `/orderbooks/{ticker}` as an alias) |
| Orders refused on a non-demo host | **added** | `src/kalshi/client.py::_check_demo`; test `test_client_refuses_a_non_demo_host` |
| Emulator accepts the same v2 routes | **added** | `POST /portfolio/events/orders`, `DELETE /portfolio/events/orders/{id}`, `GET /markets/{ticker}/orderbook` |
| `LIVE_DEMO` on synthetic fixture signals | **fail-closed** | refused unless `--allow-synthetic-signals`; every pick/trade stamped `signal_source=SIMULATED_FIXTURE` |
| `LIVE_DEMO` without a real-market intent file | **fail-closed** | fixture rows carry `SIG-…` tickers that exist nowhere on the exchange; the pass is refused rather than reporting a clean no-op. Intents are remapped onto real tickers only when `player` / `stat` / `side` / `line` match exactly (`attach_intent_tickers`), or carried as explicit signals (`intent_signals`) when the capture knows the contract but not the fixture identity. `intent_loaded` / `intent_remap` rows record both counts in the ledger. |
| Intent signals must reference a gated strategy | **enforced** | `intent_signals` drops any row whose `strategy_id` is not in the strategies that already passed the gates, and any row without `model_p` / `price`; an intent file cannot smuggle in an unvalidated strategy or a data gap. |
| No intent file is committed | **blocked** | `data/demo_intents.jsonl` is deliberately absent: the real capture (`docs/data/kalshi_sports.json`) has exchange tickers and contract terms but no verified model probability for them, and inventing one would violate the no-inference rule. The workflow records `blocked` until a verified model supplies real signals. |
| `--fast-forward` / `--settle` on the real exchange | **refused** | the real exchange has no time control; settling early would assert an outcome that is not yet known. The trader records a `settle_skipped` ledger row instead. |
| Scheduled demo-live workflow | **added** | `.github/workflows/demo_live.yml`; writes `blocked` evidence when secrets **or** the intent file are absent, never prints key material |
| **Still open:** repo secrets cannot be set from this session | **blocked** | `gh secret set` → `403 Resource not accessible by integration` (token lacks `actions: write`). Until the owner adds `KALSHI_KEY_ID` / `KALSHI_PRIVATE_KEY`, the workflow records `blocked` and no demo order is placed. |
| **Still open:** Kalshi acceptance of a signed request | **unproven** | the demo hosts are unreachable from the sandbox (curl `35`). The v2 schema itself is now confirmed by Kalshi's own docs — `verified_inputs/kalshi_v2_verification_2026_12_17.json` KV-02 cites `https://docs.kalshi.com/api-reference/orders/create-order-v2` — so F-10's documentation half is closed; only authenticated order acceptance remains unproven. |

**Manual review needed:** add the two repository secrets (one time, by a token with
`actions: write`), then trigger `Live demo trading (v2, fail-closed)` manually. The first run's
`reports/live_demo/run.json` is the acceptance test for the signed request.


## 10. Session `arena-0beb8db7` — props pipeline review, cadence, paper strategy (2026-12-17)

Numbering continues past `docs/LIMITATIONS.md` (L-11…L-18, session `arena-745a368d`).

- **L-19 — No scheduler.** GitHub has never fired a `schedule` event for this repository
  (Actions run API: 431 runs, 0 schedule, as of 2026-12-17T04:03Z). All cron-based promises in
  `data_refresh.yml` (`*/30`), `daily.yml` (`0 5,17`) and `refresh.yml` (`0 11,21`) are therefore
  unfulfilled. The repository-settings API returns 403 to this token, so the cause (a disabled
  scheduled-workflow setting vs. a GitHub-side issue) cannot be diagnosed from here.
  Mitigation: `snapshot_watchdog.yml` runs on push to `main` and refreshes the public Kalshi
  snapshot when the newest one is older than 45 minutes. Overnight, when merges stop, cadence
  stops again — the owner must fix the scheduler or add an external trigger.
- **L-20 — Jump-reversion sample accrual is slow.** The frozen v2 spec needs consecutive
  snapshots ≤35 min apart with a ≥10¢ `last`-price move. Observed so far: 3 snapshots, 1 valid
  pair, max |Δ| 6¢, 0 entries, 0 settled (gate: 200). Real-market testing of this strategy is
  months of cadence away at the current rate, and no threshold may be relaxed post-hoc without a
  new pre-registration (see SUGGESTIONS).
- **L-21 — Demo execution is out of this session's reach.** Sandbox egress to both demo hosts
  fails (TLS reset) and the integration token cannot read or write Actions secrets (HTTP 403).
  The Ed25519 key from chat remains uncompromised-in-repo only because it was never written;
  it is still exposed in chat history and must be rotated. No demo order was placed by this
  session; execution is claimed by `arena-ad1e66d8` (D1–D4).
- **L-22 — Official ingestion still absent for the `python/` props path.** After the B01 review
  the runner is correct and fail-closed, but `data/inputs/` has no adapter feeding it, so the
  published picks surface stays empty (F-22). The 9-of-10 / rho-parlay maths is unit-tested
  against synthetic fixtures only.

## 11. Session `arena-ec1f7a32` — connector re-inventory + flagged-generator fix (2026-12-17)

- **REQ-M3 fixed (executed, not asserted).** `docs/data/flagged.json` carried F-XV3-1..4
  hand-added by session `arena-561458a0`, but `build_flagged()` in
  `pipeline/build/build_site.py` did not contain them: a clean
  `python -m pipeline.cli build` dropped the flagged count 34 → 30 (reproduced this session).
  The four rows now live in the generator and `tests/test_flagged_links.py::test_xv3_rows_survive_a_rebuild`
  pins them. Lesson recorded for the integration session: **hand-editing generated
  `docs/data/*.json` files does not survive CI's rebuild** — edit the generator.
- **Connector inventory re-verified by executed reads** (full detail in `data/connections.json`):
  Supabase `zencoryx-kalshi-demo` ACTIVE_HEALTHY; Vercel projects exist
  (`zencoryx2-demo-relay` READY, linked to the *Zencoryx2* repo — not this one;
  `zencoryx-kalshi-demo`); Linear team X24 with X24-37…X24-42 still Backlog; Notion
  "Zencoryx — Kalshi Demo" hub present; Google Drive holds 10 Zencoryx files all modified
  2026-12-15 (Zencoryx1-era snapshots, **not** current Zencoryx3 state).
- **L-23 — Google mirrors are stale by construction.** This session ran GitHub-only (per the
  brief's "Use only github for these sessions"), so no Docs/Sheets/Slides copy was refreshed.
  Anyone opening the Dec-15 Google files will see superseded numbers. They are labelled as
  snapshots in `data/connections.json`; a future mirror must be generated from `docs/data/*.json`.
- **L-24 — Scheduler partially alive.** GitHub Actions API `event=schedule` total_count is now
  7 (2026-12-17, all success on `main`), superseding the "0 schedule events" evidence in L-19.
  `data_refresh.yml` and `kalshi_sports.yml` still lack the `workflow_run` fallback that
  `marketlab.yml` has (REQ-M1/M2 open, owned by prior sessions — logged, not edited here).
- **L-25 — Strategy evidence is negative, not merely insufficient.** Market-lab replay on real
  recorded demo prices (`data/marketlab/report.json`, 2026-12-17T11:15Z): 200 graded trades,
  net **−1,317.51¢**, ROI −9.94%; jump_fade −385.85¢, momentum −869.75¢, longshot_fade +46.13¢
  (n small, not promoted). Live demo fills settled: 2 trades, net −$0.44. No strategy passes
  its gates; the correct output of the system today is *no promotion*, and jump-fade demo
  orders must not be described as a profit-seeking edge until a pre-registered variant earns it.

--- union-merge (integration pass R531-7, block 1): incoming tail kept verbatim ---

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

## 8. Session `arena-fa067b5e-zencoryx3` addendum (2026-12-18)

- **Vercel relay — present and READY (verified read-only this session).** The Vercel
  connector lists project `zencoryx3-demo-relay` with a production deployment in
  READY/PROMOTED state from `main` (alias `zencoryx3-demo-relay.vercel.app`). This
  upgrades the §1 "Present, not verified" row for deployment existence only: env-var
  *values* were not read, no deploy was triggered, and relay signer health still
  depends on rotating the chat-exposed key (L-02) — if the relay holds that key, it
  must receive the rotated one too (operator action). A second project,
  `zencoryx-demo-exec`, has no deployments.
- **GitHub Actions demo signer — secrets unset (new flag F-FA1).** Two `cycle`
  dispatches on 2026-12-18 (runs 50213859879 dry, 50213971074 live) both downgraded
  to keyless settle passes because repo secret `KALSHI_PRIVATE_KEY` is unset
  (workflow guard, verbatim in `.github/workflows/demo_trades.yml`); the demo probe
  reported reachable/HTTP 200 with `auth_ok: false`. No orders were placed by these
  runs. Evidence: `data/demo_exec/fa067b5e_dispatch_*.json`, summary in
  `reports/session-fa067b5e-2026-12-18.md`. The chat-pasted key was not used.
- **Live console data limits.** `docs/live-console.html` charts the committed LIVE
  capture only (20 markets, hourly-ish points): the seconds/minutes windows are
  honestly sparse for most markets, jump causes are unverified by construction, and
  the morning props gate still publishes 0 picks (no verified DraftKings feed, F-02).
## 2026-12-17 — Morning props run (arena-4a4ab24f)

- **DraftKings odds values are unrecoverable** through available tooling (SPAs render names but not
  numeric odds; the two candidate APIs return SPA HTML / 500). DK-derived rows show the captured SGP
  leg text and an `unverified (IRR-DK-ODDS)` price cell — never a guessed number. Parlays cannot
  become bets without a verified parlay price (S8).
- **Sandbox egress** (github.com/npmjs/pypi only) blocks nba.com/kalshi/draftkings from bash — live
  capture runs through fetch-page tooling now and a `--fetch` CI job (GitHub runners) later; the
  runner has a documented `--from-captures` mode for exactly this split.
- **Injury revision timing:** the 10:00 AM official PDF had DAL & IND as NOT YET SUBMITTED; rotation
  gates for those teams stay closed until a submitted revision. Rows say so rather than assuming
  active.
- **One captured cell group was blanked, not guessed** (Gafford 2026-11-02 OREB/DREB split failed
  parity). REB was retained from the capture; the split cells are null with a capture_flag.


---

## 9. Live connected-apps re-audit & E6-2 deploy check — 2026-12-18T23:55Z (`arena-1b496f4e`)

All 8 connectors (`supabase`, `vercel`, `notion`, `linear`, `google_docs`, `google_drive`, `google_sheets`, `google_slides`) reported `enabled`. No secret values were read, printed, or committed.

| Tool | Live state observed (2026-12-18) | Resolved / action taken | Open limitation for manual review |
|---|---|---|---|
| **GitHub** | `main` active with scheduled runs (`pages.yml`, `ci.yml`, `demo_trades.yml`, `kalshi_readonly_auth.yml`, `kalshi_auth_check.yml`, `e6a93597-relay.yml`); PR #196 merged (`bb71b72`); 14 open PRs audited for zero-overlap scope | Rebased cleanly onto `a3d3435`; all local tests + `check-site` + relay tests pass | Integration token gets `HTTP 403` on `gh secret list`; shared token hits periodic rate limits; legacy GitHub Pages branch deployer occasionally races `pages.yml` (retry already configured) |
| **Supabase** | Project `zencoryx-kalshi-demo` (`feaxzaenefobyfiuyyur`, `us-east-1`, `ACTIVE_HEALTHY`, Postgres `17.12.0.002`); 7 ACTIVE edge functions (`verify_jwt: false`); `XV3_*` secret names incl. `XV3_RELAY_TOKEN` confirmed present (values never read). `zencoryx3-demo` is still **v16** (`2026-12-17T18:03:53.606Z`, pre-hardening) | Verified committed `supabase/functions/zencoryx3-demo/bundle.ts` is **byte-identical** (`90,382 B`, `sha256: 718a96ecccd7547759cf3ee6607901c57af730f75fc43faf3dd1bf849c5c756d`) to `scripts/build_edge_function.mjs` | **Do not inline-paste 90 KB via MCP:** `update_edge_function` takes raw inline `body` (no file path) and `get_edge_function` truncates the middle, preventing byte/hash verification after upload of Ed25519 signing math. Deploy via CLI: `supabase functions deploy zencoryx3-demo --no-verify-jwt --project-ref feaxzaenefobyfiuyyur`. Meanwhile PR #181's `tools/demo_relay_evidence.py` preflight fails closed on v16 because v16 omits `auth_mode: "token"`. |
| **Vercel** | `zencoryx3-demo-relay` (`prj_wCLziPNrRCTC3Jxx71lknPbzAhDj`, linked to `itchywonton558-del/Zencoryx3`, `rootDirectory: relay`): prod `dpl_B4Saf6HhDWfgehx2mT4y8THYD3Cg` (`main` `67817317`, PR #179) `READY`/`PROMOTED`; `KALSHI_BASE_URL`, `ENABLE_DEMO_TRADES=1`, sensitive `KALSHI_KEY_ID`/`KALSHI_PRIVATE_KEY`/`RELAY_TOKEN` set; crons enabled | Verified live config via `get_project` (supersedes stale `data/connections.json` note referencing `Zencoryx2`) | `ssoProtection.deploymentType = all_except_custom_domains` causes external probes (`e6a93597_vercel_probe`) to return HTTP `302/401` (`Protected by Vercel Authentication`). Legacy projects `server` (`ERROR`) and `zencoryx-kalshi-demo` (`BLOCKED`) remain uncleaned for owner review. |
| **Linear** | Team `X24` (`5d26d68c-5df6-40f8-98f9-c9831176fc76`); open backlog issues incl. `X24-37` (key rotation, P1), `X24-39` (Kalshi signing, P2), `X24-40` (DK feed), `X24-41` (fees), `X24-42` (integration status), `X24-43` (edgeboard 0 published), `X24-44` (`z7_ticks` 762,571 rows export), `X24-45` (`db44294e` jump-fade REJECTED) | Posted dated status comments on `X24-39` (HTTP 200 signed auth proven) and `X24-42` (connected-apps audit + E6-2 CLI deploy handoff) | Issues remain Backlog pending owner sign-off (especially `X24-37` key rotation, which only the account owner can confirm). |
| **Notion** | Hub `Zencoryx — Kalshi Demo` (`436f5ba3-4326-81a4-9b35-ddd5879de044`) active with 2026-12-18 child pages (`db44294e`, `5a5fb3db`, `85cc05d9`) plus older Zencoryx1 pages | Added dated `Zencoryx3 — Command Center & Connector Audit (session 1b496f4e, 2026-12-18)` subpage | Mirror only — git remains the source of truth; older Zencoryx1 subpages remain archived in place for audit history. |
| **Google Drive / Docs / Sheets / Slides** | Enabled; 2026-12-18 governance & `db44294e` docs/sheets present alongside older Dec-15 Zencoryx1 files and unrelated personal files | Inventoried read-only (no duplicate snapshots created) | Auto-sync from `docs/data/command_center.json` is not wired (proposed D21). Treat Dec-15 files as historical. |
| **Kalshi demo API** | Reachable from GitHub runners (`data/demo/probe.json`: `HTTP 200`, `auth_ok: true`, balance `$4,982.2201`, `14` exchange positions at `2026-12-18T23:42:26Z`); `kalshi_readonly_auth.yml` & `kalshi_auth_check.yml` green on `main` | Surfaced live observed state separately on Command Center (`docs/index.html`) | Sandbox egress still blocks direct `*.kalshi.co` calls; compromised chat-pasted key (`X24-37`) still requires owner rotation confirmation. |

### Known stale/split repo surfaces logged (non-blocking)
- `docs/data/status.json`, `docs/data/slate.json`, `docs/data/injuries.json`, `docs/data/paper.json`, `docs/data/ledger.json`, `docs/data/picks.json` remain at `2026-12-18T02:06:59Z` (`~22h` old). Tracked explicitly in the Command Center cadence table (`aging` until `pipeline/build/build_site.py` refreshes after PR #205).
- `docs/assets/js/site.js` `NAV` omits 7 existing pages (`collected-feeds.html`, `live-console.html`, `performance-audit-5978f553.html`, `review-2f6d5539.html`, `review-432106bb.html`, `session-83f3916d.html`, `temporal-research.html`). All 40 pages are linked from `docs/index.html` and cross-scope request logged in `COORDINATION.md`.
