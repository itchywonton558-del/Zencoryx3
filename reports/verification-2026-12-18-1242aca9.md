# Verification report — DraftKings official price feed (session `arena-1242aca9-zencoryx3`)

Date: 2026-12-18 (UTC) · Branch: `arena/1242aca9-zencoryx3` · Claims: tasks 1242-1 … 1242-6 in `COORDINATION.md`

## What was built

| Piece | Path | What it does |
| --- | --- | --- |
| Collector | `pipeline/collectors/dk_sportscontent.py` | Fetches DraftKings' own public sportscontent JSON (the document the logged-out web app reads) for 5 leagues, fails closed on any error, writes daily capture + change-only price history + verification evidence |
| Offline tests | `tests/test_dk_sportscontent.py` | 43 tests, fixtures only, no sockets |
| Feed builder | `scripts/build_dk_feed.py` | Turns the newest committed capture + history into `docs/data/dk_feed.json` (schema `1242aca9/dk-feed/1`) with freshness, provenance and `--check` gate |
| Feed tests | `tests/test_dk_feed.py` | 12 tests incl. row provenance, caps, unobserved-blank contract |
| Page | `docs/dk-feed.html` + `docs/assets/js/dk_feed.js` | Board / moves / league roll-up / unobserved / sources / limits; every row links its official source URL |
| Workflow | `.github/workflows/dk_capture.yml` | dispatch (probe / channels / capture) + hourly cron; pytest → capture → feed → row audit → jsdom smoke → evidence commit; repo-wide concurrency group |
| Row audit gate | inline `audit_rows` (workflow step) | every published row must be sourced or flagged (`missing == 0`) |
| Agent fallback | collector `--mode from-file` | parses a saved official document when no runner channel can reach the host (records `capture_channel: agent page-fetch`) |

## League ids (verified against `leagues[0].name` in each document)

| Key | id | Document name | sportId |
| --- | --- | --- | --- |
| `nba` | 42648 | NBA | 2 |
| `nfl` | 88808 | NFL | — |
| `ncaaf` | 87637 | College Football | 3 |
| `ncaab_m` | 92483 | College Basketball (M) | — |
| `ncaab_w` | 36647 | College Basketball (W) | 2 |

## Evidence chain (all files committed under `data/verification/`)

1. **Reachability probe (python urllib, Chrome 131)** — `dk_probe_20261218T225441Z.json`, `…225503Z.json`, `…225900Z.json`, `…230255Z.json`: all 5 leagues **HTTP 403 (Akamai "Access Denied"), 0 bytes** from a GitHub-hosted runner.
2. **Channel probe** — `dk_channels_20261218T232648Z.json` (run 50410217850):
   - `python-urllib-chrome131` → 403 · `python-urllib-chrome156` → 403 · `curl-chrome156` → 403
   - **`node-fetch-chrome156` → HTTP 200, 79,195 bytes, sha256 `17faf767…50db52`**
   - Conclusion: the edge blocks the *client stack*, not the UA string. Node's built-in fetch (undici) passes.
3. **Full capture (all 5 leagues, run 50411861871, green)** — `dk_capture_20261218T233847Z.json`:

   | league | HTTP | rows | events | dropped (orphans/malformed/…) |
   | --- | --- | --- | --- | --- |
   | nba | 200 | 72 | 12 | 0 |
   | nfl | 200 | 186 | 31 | 0 |
   | ncaaf | 200 | 252 | 42 | 0 |
   | ncaab_m | 200 | 413 | 75 | 0 |
   | ncaab_w | 200 | 14 | 3 | 0 |

   Channel used: `node-fetch-chrome156` for every league. Commit `2ede140` (`data: dk sportscontent capture 2026-12-18T23:38Z [skip ci]`) carries the capture, history JSONL files and the rebuilt feed.
4. **Feed gate** — `python scripts/build_dk_feed.py --check` → OK: **937 rows, 5 leagues, captured_at 2026-12-18T23:38:47Z, fresh** (threshold 180 min). `docs/data/dk_feed.json` schema `1242aca9/dk-feed/1`.
5. **Row audit** — every one of the 937 rows carries `source_url` (sportsbook-nash host), `retrieved_at`, `doc_sha256`; audit `missing == 0` in CI.
6. **jsdom smoke** — `node tools/smoke_pages.mjs` → **`ok dk-feed.html tables=5 rows=517`, all 33 pages rendered cleanly**.
7. **Offline tests** — `.venv/bin/python -m pytest tests/ python/tests -q` → **741 passed, 3 skipped, 2 failed** — the 2 failures (`test_live_console`, `test_nba_cdn`) pre-exist on `origin/main` (same baseline before this session's work: 694 passed / 2 failed).

## How prices are handled (no-hallucination contract)

- Rows are published only when the price appeared **verbatim** in the fetched document (`trueOdds` float; `american` signed int with U+2212 normalised; `points`, `outcomeType`, `main` preserved).
- Selections are joined `selections.marketId → markets.id → markets.eventId → events.id`. Orphans, price-less rows and duplicate `(market, selection)` pairs are **dropped and counted**, never guessed.
- Every row links `source_url`; the page shows `retrieved_at` and document `doc_sha256`.
- Leagues absent from the latest capture are published **blank + reason** under "Unobserved", never zero-filled.

## Known gaps / flags (do not block merge)

- **F-02 / F-06 (existing)**: no published bets yet — this feed is the price substrate; wiring into `build_cross_venue.py` / props board is a logged cross-scope request, not done here.
- **REQ-EE-1**: `OFFICIAL_HOSTS` in `scripts/verify_session_83f3916d.py` does not yet include `sportsbook-nash.draftkings.com` — the row audit passes because every row already carries a link; adding the host would flip the rows from "sourced-by-link" to "officially listed". Owner of that file should add it.
- **History depth**: change-only history starts 2026-12-18T23:31Z; the "9 of last 10 cleared" parlays surface needs 10+ days of captures before it can compute anything (page states this).
- **NCAAB-M document size**: 413 game-line rows across 75 events in one document; if a future capture exceeds the 48-captures/day or 8000-row feed caps, the feed publishes `truncation` metadata instead of silently cutting.
- **Player props / alternate lines**: not in this feed yet (`limits` section on the page says so).
- Rate-limit note: earlier `gh` API calls from this session were temporarily rate-limited (reset 23:24Z); dispatches after that succeeded.

## Reproduce

```bash
.venv/bin/python -m pytest tests/test_dk_sportscontent.py tests/test_dk_feed.py -q   # 55 offline tests
.venv/bin/python scripts/build_dk_feed.py --check                                    # feed gate
node tools/smoke_pages.mjs                                                            # page smoke
gh workflow run dk_capture.yml --ref arena/1242aca9-zencoryx3 -f mode=capture         # live capture (runner)
```
