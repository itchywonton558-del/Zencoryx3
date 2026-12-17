# Line-by-line review — session `arena-898286d3` (2026-12-17)

Branch: `arena/898286d3-zencoryx3` · Base: `5c55a96f` (main, PR #28) · Mode: **GitHub-only**
(no Vercel/Supabase/Linear/Notion/Google calls in this session, per user instruction).

Rule followed: every table row / external claim below has a source link. Values that could
not be confirmed from an official source are marked UNVERIFIED, never filled in.

## A. What this session changed (and why)

| File | Change | Reason |
|---|---|---|
| `pipeline/kalshi/demo_live.py` (new) | Fail-closed demo-trading wrapper: `preflight` (read-only), `validate_order_intent` (pure gates), `place_gated_order` (v2 only, capped, never retried), `reconcile_by_client_id`, `run_paper_sim` harness, CLI | User asked to actually test strategies toward demo trades; nothing may place orders without gates |
| `pipeline/kalshi/client.py` (edit) | 100 ms pacing between calls; `get_order()`; `find_order_by_client_id()` | Pacing matches the official starter; lookup enables outcome-unknown reconciliation |
| `src/kalshi/emulator.py` (edit) | `v2_to_legacy_order()` + real-path routes: `POST/DELETE /portfolio/events/orders[/{id}]`, `GET /portfolio/orders/{id}`, `GET /exchange/status`, `GET /markets/{t}/orderbook` | The signed production order path was untestable locally; now it round-trips against the emulator |
| `tests/test_demo_live_898286d3.py` (new) | 40 tests: gate matrix, refuse-paths, v2 POST shape, unknown-outcome, preflight, pacing, emulator round-trip | Prove the gates without network or keys |
| `artifacts/demo_898286d3/` (new) | `paper_report.json`, `trades.jsonl`, `decisions.jsonl` from `paper-sim` | Evidence of the harness run (SIMULATED, watermarked) |
| `.github/workflows/demo-paper.yml` (new) | Scheduled paper-sim + gated demo-read/demo-trade on runners | Runners have egress; sandbox does not. Demo-trade fails closed today (no verified intent exists) |
| `docs/assets/js/live.js` (edit) | LIVE mode polls `data/live/markets.json` every 30 s and never simulates; 1m/15m windows; feed-age label | The chart previously appended random-walk points onto real history in LIVE mode |
| `COORDINATION.md` (append) | Claim + this record | Coordination protocol |

## B. Official sources fetched in this session (allowed hosts only)

Sandbox egress permits only `github.com`, `codeload.github.com`, `api.github.com`,
`registry.npmjs.org`, `pypi.org`, `files.pythonhosted.org`. The following were fetched
2026-12-17 via `api.github.com` / `codeload.github.com` (raw.githubusercontent.com is
blocked, exit-000, so tarballs were used):

| # | Source | URL | What it confirms |
|---|---|---|---|
| S-01 | Kalshi official starter `clients.py` (blob `ee0ba2d`) | https://github.com/Kalshi/kalshi-starter-code-python/blob/main/clients.py | Signing message = `timestamp_ms + METHOD + path` with query stripped; headers `KALSHI-ACCESS-KEY/SIGNATURE/TIMESTAMP`; demo base `https://demo-api.kalshi.co`; WS `wss://demo-api.kalshi.co/trade-api/ws/v2`; 100 ms pacing; `GET /trade-api/v2/portfolio/balance`; `GET /trade-api/v2/exchange/status` |
| S-02 | Third-party `build_order_v2_payload` + `place_order`/`cancel_order` | https://github.com/ryanfrigo/kalshi-ai-trading-bot/blob/main/kalshi_toolbox/clients/kalshi_client.py | Legacy `POST /portfolio/orders` deprecated with HTTP 410; current `POST /trade-api/v2/portfolio/events/orders` with `side` bid/ask, YES-leg `price` dollars (4 dp), `count` string (2 dp), `time_in_force`, `self_trade_prevention_type: taker_at_cross`; mapping buy-YES/sell-NO→bid, sell-YES/buy-NO→ask; NO `p`¢ = YES `100−p`¢; never retry an unconfirmed POST (`KalshiOrderOutcomeUnknown`) |

Conformance: `pipeline/kalshi/signing.py` message construction matches S-01 exactly
(algorithm differs — see F-898-04). `pipeline/kalshi/client.py::_event_order_body`
matches S-02 field-for-field (mapping, price/count formats, TIF, STP).

## C. Official sources NOT reachable from this sandbox (UNVERIFIED here)

| Host | Why | Standing |
|---|---|---|
| `docs.kalshi.com` (signing, order schema) | TLS reset by egress proxy | Earlier sessions cite it for Ed25519 + v2 schema; not re-fetched here — see F-898-04/05 |
| `demo-api.kalshi.co`, `external-api.demo.kalshi.co` | TLS reset by egress proxy | No demo call made; 0 demo orders placed |
| `www.nba.com`, `cdn.nba.com`, `nfl.com`, `ncaa.com` | TLS reset by egress proxy | No sports value verified; no picks published |
| `sportsbook.draftkings.com` | TLS reset by egress proxy | No price verified; edge column stays blank |

## D. Findings

| ID | Severity | Finding | Status |
|---|---|---|---|
| F-898-01 | fixed | Emulator exposed only non-production order paths (`POST /orders`); the production v2 path could not be tested signed end-to-end | Fixed: real-path v2 routes + signed round-trip test |
| F-898-02 | fixed | `live.js` random-walked new points even in LIVE mode, corrupting real history with fake ticks | Fixed: LIVE polls, SIMULATED simulates; labeled |
| F-898-03 | fixed | Pipeline client had no pacing; official starter paces 100 ms (S-01) | Fixed: `min_interval=0.1`, disable with `0` |
| F-898-04 | open | S-01 uses RSA-PSS; this repo signs Ed25519 per `docs.kalshi.com` reads by earlier sessions (not re-fetchable here). API acceptance of Ed25519 is unproven | Needs runner proof: `demo-paper.yml` demo-read preflight with secrets |
| F-898-05 | open | v2 events/orders schema is third-party-confirmed (S-02), not Kalshi-docs-confirmed from here | Needs runner proof: first `--allow-demo-orders` place, or docs fetch |
| F-898-06 | open | No producer writes `docs/data/live/markets.json`, so the dashboard's LIVE mode cannot trigger yet; meanwhile `data/site/kalshi/` (data_refresh.yml) holds a real public snapshot in a different shape | Request REQ-898-01 logged in COORDINATION.md: emit the dashboard shape or point the dashboard at the existing snapshot |
| F-898-07 | open, needs review | `data/site/kalshi/state.json` (2026-12-17T00:25:08Z) shows `yes_ask: 100.0` with `yes_ask_size: 0.0` on sampled rows — possibly empty books, possibly a cents/dollars or size-field mapping issue (cf. earlier REQ-02) | Lead only: not this session's scope (`python/kalshi_paper.py` untouched); flagged for the data-refresh owner |
| F-898-08 | open | Chat-pasted Kalshi Ed25519 private key still requires rotation; it was not written to the repo, history, logs, or pages in this session (verified by `git grep` + secret scan in `check-site`: 0 hits) | Owner action; also required before storing `KALSHI_*` secrets for demo-read |

## E. Profitability statement (honest)

- `paper-sim` run (`artifacts/demo_898286d3/paper_report.json`): 12 SIMULATED trades,
  6 wins, realized +$16.13, ROI 0.3677 — on synthetic markets with fair-coin settlement.
  This exercises harness mechanics (only the +0.07 scenario cleared the 0.05 edge gate);
  it is **not** strategy evidence and claims **no edge**.
- Demo orders placed: **0**. Sandbox cannot reach the demo host, and no verified signal
  inputs exist, so `place` refuses fail-closed on both counts.
- No picks published, no leaderboard promotion, no real money discussed.

## F. Verification performed (all executed 2026-12-17)

| Check | Command | Result |
|---|---|---|
| New tests | `pytest tests/test_demo_live_898286d3.py -q` | 40 passed |
| Full suite | `pytest tests/ -q` | 276 passed |
| Legacy suite | `python python/tests/test_all.py` | ALL TESTS PASSED |
| Site contract | `python -m pipeline.cli check-site` | 21 pages, ledger ok (23 entries), 7 prereg verified, 0 secret hits |
| Page render | `node tools/smoke_pages.mjs` | 21/21 clean (incl. `kalshi.html` with patched `live.js`) |
| JS syntax | `node --check docs/assets/js/live.js` | OK |
| Workflow YAML | `yaml.safe_load(.github/workflows/demo-paper.yml)` | OK |
| Fail-closed CLI | `demo_live preflight` without creds | exit 2, `missing KALSHI_KEY_ID`, no network |
| Paper harness | `demo_live paper-sim` | 12 SIM trades, only +7 scenario traded, evidence JSON written |
| Official refs | tarballs via `codeload.github.com` | S-01 + S-02 inspected, quotes above |
| Key hygiene | `git grep` for key material + check-site secret scan | 0 hits; key never in repo |

## G. Requests to other owners (not edited here)

- REQ-898-01 (data-refresh / integration owner): produce `docs/data/live/markets.json`
  in the dashboard's shape from the existing Kalshi public snapshot, or repoint
  `live.js` `LIVE_URL` at `data/site/kalshi/` with a documented transform. See F-898-06.
- REQ-898-02 (data-refresh owner): confirm `yes_ask_size: 0.0` rows in
  `data/site/kalshi/state.json` are genuinely empty books, not a field-mapping bug. See F-898-07.
- No action taken on open PR #23 (stale, not taken over) or PR #29 (active, avoided).
