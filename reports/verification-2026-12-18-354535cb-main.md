# Latest merged-main verification — 2026-12-18

## Scope

Audited GitHub `main` commit `7cf3d0f0a44319d5a2cf5899bf30e6693e894336` in an isolated archive; the assigned branch was not switched. This is a repository/CI reproducibility audit, not a live sports-data check. No external sports endpoint, connector, credential, or trading action was used.

## Verification results

| Check | Result | Interpretation |
|---|---|---|
| Initial full Python suites (`tests/`, `python/tests/`) on the exact committed tree | **961 passed, 5 skipped, 15 subtests; 1 failed** | Failure was `tests/test_time_price_robustness.py::test_document_declares_its_data_class_and_inputs`: the robustness JSON's recorded SHA-256 for `data/site/kalshi/ticks.jsonl` did not match the committed ticks file. |
| Exact repair reproduction in the isolated archive | Ran the existing `scripts/time_price_robustness.py` generator; it regenerated `docs/data/time_price_robustness.json` from the current committed inputs. Targeted robustness suite: **20 passed, 1 skipped**. Then full Python suites: **963 passed, 4 skipped, 15 subtests passed**. No source-code edits were needed for this reproduction. |
| Pipeline static check, after regeneration | **ok**; 40 pages, 35/35 data files parsed, 171 internal links, 18 data links, 0 secret-scan hits, 23 ledger entries verified, 10 preregistrations, gate honesty true | Static checks only. |
| Pipeline build, after regeneration | Exit 0; 12 sources validated; **0 publishable datasets, 0 picks, 0 projections**; 33 flagged items; ledger okay | Correct fail-closed output under current evidence/gates. |
| Relay tests | **15/15 passed** | Unit-level tests, not exchange performance. |
| Quick falsification harness | Exit 0; simulation only; the site build labels the gate result `fails_closed_underpowered` | Not a strategy-performance result. The built report says the current gates detect a planted edge less than half the time. A separate simulated power figure is not empirical evidence. |
| Remaining CI-style checks on the previous main snapshot `0b216ae` | Python, relay, 112 Signal Desk unittests, ledger/source checks, 40-page headless render, tracker assertions, browser ledger SHA-256, site generator, and staging all passed | These were run against `0b216ae`, not repeated on `7cf3d0f`; do not count them as exact-head verification for this commit. |

## Concrete finding and owner request

Main's latest commit updated `data/site/kalshi/ticks.jsonl`, while `docs/data/time_price_robustness.json` still carried the prior input hash. The test is intentionally catching provenance drift. Rebuilding with the committed generator repairs the mismatch in the isolated archive and restores the full suite to green, but this session did **not** modify or commit that generated artifact because the time-price workflow/report files belong to the `arena/432106bb` task.

**Request logged to that owner:** ensure every workflow that refreshes `data/site/kalshi/ticks.jsonl` runs `python scripts/time_price_robustness.py` afterwards, validates with `--check`, and commits the regenerated JSON in the same refresh cycle. This should prevent a future capture from leaving the published robustness report stale. Do not weaken the SHA-256 test.

## Decision-relevant status

- The latest pipeline build permits **no picks or projections**; do not bypass its provenance/freshness gates.
- The build explicitly reports the strategy research as underpowered. The synthetic falsification harness and any small positive demo results do not establish profitability.
- Existing committed demo summary data reports an insufficient sample; no account refresh was performed in this audit. Treat repository snapshots as records to reconcile, not independently verified account P&L.
- The read-only demo authentication workflow succeeded in GitHub run [50409161282](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409161282); this does not establish a strategy edge or current portfolio reconciliation.

## Provenance / limitations

All test/build values above come from local commands on the stated GitHub snapshot; the snapshot commit and code are the sources. External content was not retrieved here; no live score, injury, sportsbook line, contract quote, or settlement is claimed as freshly verified. For manual review, the repo's official-source entry points include:

- Kalshi API docs: https://docs.kalshi.com/
- Kalshi demo Trade API: https://external-api.demo.kalshi.co/trade-api/v2
- NBA schedule: https://www.nba.com/schedule
- NCAA Division I men's basketball: https://www.ncaa.com/sports/basketball-men/d1
- NCAA Division I women's basketball: https://www.ncaa.com/sports/basketball-women/d1

These are source links only; their current contents were not fetched.
