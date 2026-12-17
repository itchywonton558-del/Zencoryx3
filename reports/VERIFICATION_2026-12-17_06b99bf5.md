# Verification pass — 2026-12-17 (session `arena-06b99bf5`, tasks 40–44)

All commands run on branch `arena/06b99bf5-zencoryx3` at the commits listed in
COORDINATION.md § session-06b99bf5. Output is quoted from the runs; nothing
below is inferred.

## 1. Automated suites

| Check | Command | Result |
|---|---|---|
| Unit tests (site/pipeline) | `python -m pytest tests/ -q` | **477 passed** (48.9s) |
| Unit tests (python/) | `python -m pytest python/tests -q` | **24 passed** |
| Relay engine (XVENUE parsers/gates/fees/fallback) | `node --test relay/tests/engine.test.js` | **15 pass / 0 fail** (incl. 5 added this session, two against raw observed captures) |
| Pre-registrations verify | `python -m pipeline.cli prereg` | ok (7 registrations, hashes match) |
| Site gate check | `python -m pipeline.cli check-site` | ok — 28 pages, `gate_honesty: true`, 7 prereg verified, 0 secret hits |
| Static site check + key scan | `node scripts/check-site.mjs` | PASS — 22 pages, local links/JSON, tracked-file private-key scan clean |
| Public artifact staging | `python python/site_check.py` | Validated 22 pages; public-only artifact staged in `_site/` |
| Link check | `python scripts/check_links.py` | Links OK |
| CI on PR #102 | `tests + site checks` job | **pass** (1m55s), Vercel checks pass |

`ci.yml` now also runs the relay engine tests (previously they ran nowhere).

## 2. Live-path verification (dispatch evidence, raw files committed)

| Run | What it proved | Artifact |
|---|---|---|
| `relay_capture` 50094206726 | Kalshi public events + DK renders captured from a runner (sandbox egress is TLS-blocked) | `data/demo_exec/capture_*_2026-12-17T1553Z.*` |
| `demo_cycle` xvenue/dry 15:54Z (pre-fallback) | Engine refuses honestly on missing DK odds: `dk_render:… parsed:false` ×3 | `data/demo_exec/execute_execute-dry_2026-12-17T1554Z.json` |
| `demo_cycle` xvenue/dry 16:37Z | Found + fixed `ENABLE_DEMO_TRADES` gating of dry evaluation | `cycle_xvenue_dry_2026-12-17T1637Z.json` |
| `demo_cycle` xvenue/dry 16:47Z | **Full channel green:** all gates 200, `week_page_v1` parsed for SEA@PHI, CHI@BUF, CLENYG, refusal = `no_qualifying_signal` (offline devig check: best net edge −0.23¢ — the ≥5¢ threshold correctly not met) | `cycle_xvenue_dry_2026-12-17T1647Z.json` |
| `dk_date_probe` 16:40Z + 16:46Z | Date params do not switch DK's day strip (still today's 3 games, 12 link occurrences = 3 unique ids); DK JSON API 403/404 even via reader; future-game URLs not indexed | `dk_date_probe_2026-12-17T164*.txt` + `_*.md` |
| Offline parser test (sandbox, no network) | `parseWeekPage` on the raw capture returns SEA −650/+475 and CHI +137/−163; de-vig sums 104.1%/104.2% — matches glued layout documented in `relay/api/dk.js` | test fixture in `relay/tests/engine.test.js` |

## 3. No-hallucination audit of this session's outputs

- Every odds number quoted in `reports/STRATEGY_ANALYSIS_2026-12-17.md` traces to a
  committed capture or `data/marketlab/report.json`; each row of the promotion table is
  read verbatim from `strategies[]` in that report.
- DK event ids in the analysis come only from observed renders/captures; no id was
  guessed. The NBA-Dec18 map gap is recorded as a gap, not filled.
- Frozen pre-registrations untouched: `strategies/demo_lab/xvenue_ml_v1.json` sha256
  `5c65dcd5…` still verifies (7/7 in `pipeline.cli prereg`); ledger re-verifies
  (`check-site`: ledger ok).
- Key material: `scripts/check-site.mjs` tracked-file private-key scan PASS; the demo
  cycle workflow secret-scans its own outputs (`BEGIN PRIVATE KEY` → hard fail); no PEM
  body exists in any commit from this session (UUID key-id references are documentation
  of F-03, not credentials).
- Simulated-vs-observed labels preserved: replay numbers marked RECORDED-REPLAY, demo
  orders marked OBSERVED-LIVE, dry runs marked DRY-RUN (analysis §1).

## 4. Known-degraded / flagged (do not block merge)

1. Supabase relay `zencoryx3-demo` v9 = diagnostic body (remote-import hang on v8);
   rollback = redeploy `supabase/functions/zencoryx3-demo/bundle.ts` via connector.
2. NBA future-date DK ids unobservable through tested channels — map rows pending a
   same-day capture (both sides observed before adding).
3. `insufficient_shard_balance` rejections for non-game markets (A-2 in analysis).
4. PR #79 stays as merged; session's dispatch-keyed `demo_cycle.yml` is a documented
   deviation (secrets API 403), flagged in COORDINATION.md.
