# Repo review — arena-4fcedff8 (2026-12-17)

Scope: line-by-line review of `main` (merged state at `3856d5d`) plus this session's captures.
Every "official" claim below links to the official page it was checked against. Anything that
could not be checked is marked **UNVERIFIED** and is listed in the Flagged section.
This file is the review log for manual review. Nothing here was inferred or filled in.

## A. Irregularities found (ordered by severity)

| ID | Sev | Where (repo) | What is wrong | Official evidence | Action |
|----|-----|--------------|---------------|-------------------|--------|
| R-01 | **Critical** | `python/kalshi_client.py` `place_order`/`cancel_order`; `src/kalshi_client.py` `place_order` | Both post to legacy `POST /portfolio/orders` with `side: bid/ask` and `yes_price` cents. Kalshi's docs state the legacy write endpoints (create, cancel, amend, decrease and batch forms) **have been removed and return `410 Gone` (`deprecated_v1_order_endpoint`)**. Any trade call therefore fails. | [Create Order (V2)](https://docs.kalshi.com/api-reference/orders/create-order-v2): use `POST /portfolio/events/orders` with `ticker`, `client_order_id`, `side` (`bid`/`ask`), `count` (string), `price` (dollar string, e.g. `"0.5600"`), `time_in_force`, `self_trade_prevention_type`. | Request REQ-01 (owner session). Not edited here (claimed scope). |
| R-02 | High | `python/kalshi_client.py` `snapshot_for_dashboard`; `assets/kalshi.js` | Reads `yes_bid`, `yes_ask`, `last_price`, `volume`, `open_interest`. The live API returns `yes_bid_dollars`, `yes_ask_dollars`, `last_price_dollars`, `volume_fp`, `open_interest_fp` (string dollars / fixed-point). Dashboard cells therefore show "—". | Live response: [markets?status=open&limit=8](https://external-api.demo.kalshi.co/trade-api/v2/markets?status=open&limit=8) (see `official_data/kalshi_demo_markets_2026-12-17.csv`). Field names are taken from the live response itself (the API returned them). Dollar/fixed-point convention: [Create Order (V2)](https://docs.kalshi.com/api-reference/orders/create-order-v2). | Request REQ-02. |
| R-03 | High | `python/props_engine.py` `estimator_e1` | Docstring says "E1: possessions x PPP team model". Code is a hit-rate count of the last 10 games (`stat > line`). That is not a possessions × points-per-possession model. | Code only (no external source applies). | Request REQ-03. Docstring must not claim the model until implemented. |
| R-04 | High | `python/props_engine.py` `estimator_e1` / `estimator_e2` | Both estimators read the same player game log. They are not two independent estimators as the spec requires, so "disagreement" between them is not an independent signal. | Requirement text in the task (not an external source). | Request REQ-03. Log as methodology gap. |
| R-05 | Medium | `scripts/run_pipeline.py` lines ~143–151 | Simulated Kalshi markets are written with a real Kalshi `source_url` (`demo-api.kalshi.co/trade-api/v2/markets`) and `verified: false`. The URL can be read as a verified source. | Official URL is real, but the row is not from it. | Request REQ-05: drop `source_url` on SIMULATED rows. |
| R-06 | Medium | `LIMITATIONS.md` L-03 vs `assets/kalshi.js` | L-03 says the fallback is `data/kalshi_snapshot.json`; code reads `data/site/kalshi_snapshot.json`. | Repo only. | Request REQ-06. |
| R-07 | Medium | `python/kalshi_client.py` and `src/kalshi_client.py` | Two Kalshi clients with different behaviour (`side` handling, base URLs). Duplicated and divergent, so fixes will land in one and not the other. | Repo only. | Request REQ-07: consolidate to one client. |
| R-08 | High (security) | Chat history, this session | The Kalshi **private key was pasted in chat again** in this session. It is **not** in the repo or any commit (checked with `git grep` over all refs for the key body and key ID). It must still be treated as exposed. | Kalshi key rotation: [API keys docs](https://docs.kalshi.com/getting_started/api_keys) (create a new key pair in Profile Settings; old keys can be deleted with `DELETE /trade-api/v2/api_keys/{api_key}`). | **Owner action: rotate the key.** No credential was written anywhere by this session. |
| R-09 | Medium | Sandbox (bash) | Bash egress is limited to github, npm, pypi. Kalshi, NBA, DraftKings are unreachable from bash. Demo trading is therefore impossible from the sandbox. The fetch tool can read public pages. | `curl` to `external-api.demo.kalshi.co` returned 000 (no connection). | Limitation L-S1 below. |
| R-10 | Medium | `official_data/draftkings_nba_matchups_2026-12-17.csv` | Listing page capture shows matchups and "Spread / Total / Moneyline" labels but **no prices**. Odds are client-rendered. | [DraftKings NBA listing](https://sportsbook.draftkings.com/leagues/basketball/nba) | All prices UNVERIFIED. No picks can be derived. |
| R-11 | Low | `pro.kalshi.com/canvas` | The Kalshi Pro Canvas URL redirects to a sign-in page. Its content is not public. | [Kalshi Pro login redirect](https://pro.kalshi.com/login?redirect=%2Fcanvas) | Not used. Needs owner login (not automated). |
| R-12 | Low | `data/arena_coords.csv` | Arena coordinates table is empty and marked UNVERIFIED. Travel-distance features are blocked until sourced. | — | Open item (Q-07). |
| R-13 | Low | `COORDINATION.md` | Several sessions claimed overlapping scopes (`python/*`, `*.html`, `docs/*`, `data/*`). Edits to shared files risk conflicts. | — | This session edited only new paths and its own section. |
| R-14 | Info | `scripts/verify_official_data.py` (this session) | Link checker first flagged JS template literals (`${r.source_url}` in `injuries.html`, `results.html`) as broken links. These are runtime values, not links. | — | Checker now skips template expressions. |

## B. Verified items (checked against an official page on 2026-12-17)

| Item | Value | Source |
|------|-------|--------|
| Kalshi demo exchange status (content returned; the fetch tool did not show the HTTP code) | exchange_active=true, trading_active=true, 5 exchange indices | [exchange/status](https://external-api.demo.kalshi.co/trade-api/v2/exchange/status) · [docs](https://docs.kalshi.com/api-reference/exchange/get-exchange-status) |
| Kalshi request signing | Ed25519 over `timestamp+METHOD+path` (no query string); the existing client matches this | [API keys docs](https://docs.kalshi.com/getting_started/api_keys) |
| Kalshi legacy order endpoint | Removed, returns 410 Gone | [Create Order (V2)](https://docs.kalshi.com/api-reference/orders/create-order-v2) |
| NBA 2026-27 team stats (6 teams) | see `official_data/nba_team_traditional_2026-12-17.csv` | [NBA team traditional](https://www.nba.com/stats/teams/traditional) |
| Kalshi demo open markets (sample of 4) | see `official_data/kalshi_demo_markets_2026-12-17.csv` | [markets API](https://external-api.demo.kalshi.co/trade-api/v2/markets?status=open&limit=8) |

## C. Limitations of the connected tools (manual review)

| ID | Tool | Limitation | Effect | Workaround |
|----|------|------------|--------|------------|
| L-S1 | Sandbox shell | Only github/npm/pypi reachable | No authenticated Kalshi calls, no live data pull via bash | Fetch tool used for public pages; live jobs must run in GitHub Actions with secrets |
| L-S2 | Fetch tool | Returns chunked text; long pages need several calls; client-rendered prices absent | Partial captures (NBA 6/30, DK no prices, 1 Kalshi market partial) | Captures marked partial; cells UNVERIFIED |
| L-S3 | Kalshi demo | Sampled open markets have zero volume and no quotes | Liquidity and fill quality cannot be measured from this sample | Pull orderbooks when markets are active |
| L-S4 | Kalshi auth | Private key exposed in chat (twice across sessions) | Key must be treated as compromised | Owner rotation (R-08) |
| L-S5 | GitHub Pages | Static site; no server-side secrets | Dashboard can only read public data | Unchanged |
| L-S6 | Vercel / Supabase / Linear / Notion / Google | Not used by this session. The user asked for GitHub-only work in this session. | No cross-tool sync | Repo is the source of truth |

## D. Flagged for Review (unverified or irregular — published on the site, do not block merge)

| # | Item | Why flagged | Source link |
|---|------|-------------|-------------|
| F-A | All DraftKings prices | Not captured (client-rendered) | [DK NBA listing](https://sportsbook.draftkings.com/leagues/basketball/nba) |
| F-B | 24 of 30 NBA teams | Not captured this session | [NBA team traditional](https://www.nba.com/stats/teams/traditional) |
| F-C | Kalshi demo markets: prices/volume | Zero volume, no quotes in capture; one market partial | [markets API](https://external-api.demo.kalshi.co/trade-api/v2/markets?status=open&limit=8) |
| F-D | Kalshi order path in both clients | Legacy endpoint removed (410) | [Create Order (V2)](https://docs.kalshi.com/api-reference/orders/create-order-v2) |
| F-E | Kalshi private key in chat | Exposed; rotation pending | [API keys](https://docs.kalshi.com/getting_started/api_keys) |
| F-F | Arena coordinates | Empty; no sourced table yet | `data/arena_coords.csv` |
| F-G | "Today" in DraftKings list | Relative date; timezone not shown | [DK NBA listing](https://sportsbook.draftkings.com/leagues/basketball/nba) |

## E. Questions and answers

**Answered by an official source (with link):**
- Is the Kalshi demo API reachable from the fetch tool? **Yes** — it returned the exchange status content (see B). The HTTP code was not shown.
- Does the legacy Kalshi order endpoint still work? **No** — 410 Gone ([docs](https://docs.kalshi.com/api-reference/orders/create-order-v2)).
- Which signing algorithm does the key type use? **Ed25519 over timestamp+method+path** ([docs](https://docs.kalshi.com/getting_started/api_keys)).

**Open — cannot be answered from current data:**
1. Q-01 Real DraftKings prices for any player prop? Needs a licensed or captured price feed. Nothing captured. Discover: scheduled capture with timestamp and URL, or a licensed feed.
2. Q-02 Does any strategy beat the price after fees? Needs settled, price-stamped history. None exists.
3. Q-03 Are the 9-of-10 hit rates real? Needs per-player game logs from an official stats source for every player with a line. Only a schema exists.
4. Q-04 Are the two estimators independent? No — both read the same game log (R-04). Needs a second, distinct input (for example, team pace/efficiency).
5. Q-05 Does the strategy hold out of sample? No out-of-sample period exists yet.
6. Q-06 Is the Kalshi demo book liquid enough to fill orders? Sampled markets show zero volume (L-S3). Discover: capture orderbooks during trading hours.
7. Q-07 Travel distance: what are the official arena coordinates? Need a sourced table (R-12).
8. Q-08 Is the injury PDF revision time available? Not captured this session.

**Information we have:** official exchange status, 6 NBA team rows, 4 Kalshi sample markets, 9 DraftKings matchups without prices, and the corrected trading specification.
**Information we do not have:** any verified price, any settled trade, any out-of-sample result, any authenticated Kalshi account data, 24 NBA teams, arena coordinates, injury reports.

## F. Suggestions to discover missing information
1. Run a scheduled capture (GitHub Actions) of DraftKings NBA pages with timestamp and URL per snapshot. Store raw HTML in `official_data/raw/` with a SHA-256 hash.
2. Capture the full NBA traditional table (chunks 2–5) and store the Per Mode / Season filter values from the page controls.
3. Record Kalshi orderbook depth during trading hours before any strategy test.
4. Obtain a sourced arena-coordinate table (team home arena pages on each official team site).
5. Rotate the Kalshi key and set `KALSHI_KEY_ID` / `KALSHI_PRIVATE_KEY` as GitHub Actions secrets only.
