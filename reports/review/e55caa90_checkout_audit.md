# Checkout audit — `arena/e55caa90-zencoryx3`

**Audit time:** 2026-12-17 (UTC)  
**Checkout:** `74a28f49eff693502cd9b79dd6dac33ae6715fd9` (`data: scheduled refresh 2026-12-17T13:37Z`)  
**Evidence scope:** local automated checks and GitHub Actions metadata. This is not a verification of current sports schedules, player props, sportsbook prices, or Kalshi account holdings.

## Verification results

| Check | Observed result | Evidence / source |
|---|---|---|
| Python test suites | **445 passed** (`tests/` and `python/tests/`) | Executed locally with declared dependencies from [`requirements.txt`](../../requirements.txt); test code in [`tests/`](../../tests/) and [`python/tests/`](../../python/tests/). |
| Static site/resource scan | **Pass**, 22 pages; local links/assets and credential scan passed | [`scripts/check-site.mjs`](../../scripts/check-site.mjs) |
| Pipeline site check | **Pass**, 25 pages, 93 internal links, 19 JSON data files parsed, 18 data links, zero secret-scan hits; ledger check reports 23 entries and head `d09a5b2589e1ac58`; 7 preregistrations verified; gate-honesty check true | [`pipeline/cli.py`](../../pipeline/cli.py), [`pipeline/`](../../pipeline/). These are repository consistency checks, not independent confirmation of the underlying sports or market data. |
| Scheduled public-data refresh | GitHub Actions run **50065642848** completed successfully at 2026-12-17 13:37 UTC | [Run details](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50065642848); workflow source [`.github/workflows/data_refresh.yml`](../../.github/workflows/data_refresh.yml). Success indicates workflow completion, not that every desired official feed is implemented. |
| Demo trading workflow | Run **50063505057** completed successfully; Actions metadata shows the trade step was **skipped** | [Run details](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50063505057); [fail-closed workflow](../../.github/workflows/demo_live.yml). No order placement is evidenced by this run. |
| GitHub Pages build | Run **50065781135** completed successfully | [Deployment run](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50065781135). This is GitHub's deployment status, not a browser-level check from this sandbox. |
| Whitespace / patch hygiene | `git diff --check` passed | Local Git check. |

## Findings and review items

1. **Do not treat workflow success as proof of profitable execution.** The latest inspected demo trading run skipped its trade step; this audit did not place orders or access any account credentials. The workflow is designed to block when its required repository secrets are absent, and test/fixture signals are explicitly labeled synthetic in [`demo_live.yml`](../../.github/workflows/demo_live.yml).
2. **Credential exposure:** a Kalshi private key was pasted into the conversation. Treat that key as compromised: revoke/rotate it through Kalshi, then provision a fresh key only through the repository's approved secret-management path. This session did not use, repeat, store, or attempt to recover the pasted key. Do not enable trading with the exposed key.
3. **Sports/odds source verification remains out of scope for these local checks.** The passing checks validate code, structure, and provenance gates; they do not establish that live schedules, injury reports, DraftKings props/prices, or game results were retrieved from official sources for this audit. Keep picks empty/blocked wherever required evidence is absent.
4. **No performance conclusion:** the 445 tests are software tests, not a statistically meaningful strategy sample. Do not describe any strategy as profitable unless its frozen rules, point-in-time data, fees, out-of-sample results, uncertainty, and independent replay all support that claim.

## Reproduction

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest tests/ python/tests/ -q
node scripts/check-site.mjs
python -m pipeline.cli check-site
```

`pipeline.cli check-site` updates `artifacts/site_check.json`; that generated timestamped file was not included as an audit change. The execution results above are recorded here with their scope and limitations so a passing structural check cannot be mistaken for live-data verification.
