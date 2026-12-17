# Coordination board — Zencoryx3

Session `45edf63b` on branch `arena/45edf63b-zencoryx3` (branched from `main@5bdf9a5`).
Repo was empty at claim time (single `README.md`). This session owns **all Zencoryx3 files**
listed below. No overlap with Zencoryx1/Zencoryx2 (read-only reference; their Supabase project
`feaxzaenefobyfiuyyur` and Vercel relay `zencoryx2-demo-relay` are reused as infrastructure,
never edited from this repo).

> Branch note: Arena assigns this session to `arena/45edf63b-zencoryx3`. Per Arena rules this
> session stays on that branch and pushes only to it; the parallel-session `session-<id>/<task>`
> branch convention in the request is recorded here but not used, to avoid orphaning work.

## Task board

| Task | Status | Owner | Scope |
|---|---|---|---|
| Repo audit + connector inventory (GitHub, Supabase, Vercel, Linear, Notion, Google) | done | 45edf63b | `COORDINATION.md`, `LIMITATIONS.md`, `pages/connections.html` |
| Hypothesis + test harness + robustness critique (profitable-strategy search) | in progress | 45edf63b | `engine/backtest.py`, `strategies/`, `docs/hypothesis.md`, `pages/strategies.html` |
| Kalshi demo client (Ed25519, demo-only guard, fees, orderbook) + paper/sim trading + portfolio tracking | in progress | 45edf63b | `engine/kalshi_client.py`, `engine/paper.py`, `data/kalshi/`, `pages/portfolio.html` |
| Live Kalshi dashboard (price chart sec/min/hr, liquidity, ≥$0.10 jump feed, topic grouping) | in progress | 45edf63b | `index.html`, `pages/kalshi-live.html`, `assets/js/*` |
| Player-props engine (NBA/NFL/NCAAF/NCAAB-M/NCAAB-W, 9/10 parlays, DK edge, disagreement headline) | in progress | 45edf63b | `engine/models.py`, `engine/props.py`, `data/picks.json`, `data/parlays.json`, `pages/picks.html`, `pages/parlays.html` |
| Official-data pipeline (schedule/standings/3 stat cuts/injuries+diff/results/player logs, freshness+provenance gates) | in progress | 45edf63b | `engine/ingest.py`, `scripts/refresh.py`, `data/*`, `.github/workflows/refresh.yml` |
| Tamper-evident ledger + pre-registrations + settlement from verified finals | in progress | 45edf63b | `engine/ledger.py`, `data/ledger.jsonl`, `strategies/preregistration/`, `pages/ledger.html` |
| GitHub Pages site (landing + subpages, projection vs bet split, verified tables) | in progress | 45edf63b | `index.html`, `pages/*`, `assets/*`, `.github/workflows/pages.yml` |
| Executive summary, questions/answers, suggestions, flagged-for-review, verification log | in progress | 45edf63b | `EXECUTIVE_SUMMARY.md`, `pages/questions.html`, `pages/suggestions.html`, `pages/flagged.html`, `VERIFICATION.md` |
| Final integration: verify build, no broken links, PR to main, merge, confirm Pages | unclaimed | 45edf63b | PR + `COORDINATION.md` (this file) |

`needs review` = published on the Flagged for Review page; does not block anything.

## Session log

- 2026-12-17 (45edf63b) — Claimed all Zencoryx3 scopes (repo empty). Environment: sandbox egress
  allowlist is github/pypi/npm only; Kalshi/NBA/Vercel unreachable from sandbox (curl 000), so all
  external fetches run on GitHub Actions runners; sandbox consumes committed JSON + `fetch_page`
  verification. Python venv created with `cryptography`+`requests` for local tests.
- 2026-12-17 (45edf63b) — Connector inventory (verified via connector tools, not assumed):
  Supabase project `zencoryx-kalshi-demo` (`feaxzaenefobyfiuyyur`, ACTIVE_HEALTHY, 61 public tables);
  Vercel projects `zencoryx2-demo-relay` + `zencoryx-kalshi-demo` (KALSHI env already set, relay live);
  Linear team `X24` + projects `Zencoryx Kalshi Demo`; Notion Zencoryx workspace (Executive Summary,
  Z902 H1a Forward Test, etc.). Google Docs/Drive/Sheets/Slides enabled per Arena note (not yet
  inventoried — see `LIMITATIONS.md` L-07). GitHub Pages already enabled for Zencoryx3
  (`https://itchywonton558-del.github.io/Zencoryx3/`, legacy, source `main` `/`).
- 2026-12-17 (45edf63b) — **Credential irregularity (flagged, not repeated):** operator pasted a Kalshi
  demo Ed25519 private key in chat. Prior sessions (Zencoryx1/Zencoryx2) record it was also committed
  in public history and used for a verified demo-balance call; rotation is unverified. This session
  does **not** commit any key material: code reads `KALSHI_API_KEY_ID`/`KALSHI_PRIVATE_KEY` from env
  only, fails closed without them, and the key must be rotated before any new secret is configured.
  See `pages/flagged.html` F-01 and `LIMITATIONS.md` L-01.
- 2026-12-17 (45edf63b) — Prior-work reuse (read-only): Zencoryx2 `canvas-app/scripts/kalshi_client.py`
  (signing: `timestamp+METHOD+path`, Ed25519 via `cryptography` with Node fallback; July 7 2026 fee
  formulas) and `model.py` (pinned HCA, two estimators, luck z, copula parlays) are the reference
  implementations. Zencoryx3 re-implements them stdlib-clean for the 5-league props scope and cites
  them; no files are copied across repos.
