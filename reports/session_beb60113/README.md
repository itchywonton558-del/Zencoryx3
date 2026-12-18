# Session `arena-beb60113`: read-only evidence capture

Updated: 2026-12-18T23:45:39Z
Branch: `arena/beb60113-zencoryx3`
Assigned base: `3f671ac9ab5966f500c0dbc252e5114d0fcb97c5`
PR: [#201](https://github.com/itchywonton558-del/Zencoryx3/pull/201)

## Status that can be stated without inference

- **Kalshi authentication success: UNMEASURED.** GitHub rejected the initial workflow dispatch and the single
  permitted retry with HTTP 403 before creating a run. No Kalshi authentication request, account-balance value,
  order, fill, or position was obtained. Other branches' auth artifacts are not evidence for this branch.
- **Two public demo captures have run.** Both workflow runs completed their raw capture, independent verification,
  artifact upload, and commit steps. Neither run used credentials or placed an order. Both summaries say
  `complete:false` and `exhaustive:false`; workflow success is not full-coverage or profitability evidence.
- **Current candidate tree:** 21 focused tests passed both in `.venv` and in a clean temporary venv installed only
  from `requirements.txt`; `PyYAML` was confirmed absent in the clean venv. The test-only YAML import was removed
  rather than editing out-of-scope requirements. A new full-suite result will be recorded only after it runs.
- **Latest completed full suite:** at `870b1b5a80ff271dab079b050c16fe269617d309`, after main repaired the shared
  robustness-input hash, `.venv/bin/python -m pytest tests/ python/tests -q` returned **904 passed, 4 skipped, 15
  subtests passed in 92.69s**. Generated test drift was restored, including the two newer trade-analytics outputs.
- No pick, official sports final, strategy validation, trade, profit, or causal price-jump explanation is claimed.

## Source-linked capture ledger

Each row links the exact raw summary and the GitHub Actions run. Byte/digest verification establishes internal
consistency only; it does not establish external truth or nonempty market coverage.

| Capture | Raw evidence and run | Verified result | Coverage and irregularities |
|---|---|---|---|
| `/1`, 2026-12-18T23:36:49Z | [summary](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/beb60113-zencoryx3/data/session_beb60113/captures/20261218T233649Z/capture_summary.json) · [run 50411603474](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50411603474) | Original verifier: 40 records/files, 9,271,768 bytes, 35 schema-valid responses; raw consistency OK | 35 HTTP 200 and 5 HTTP 404; zero details. The old selector incorrectly treated absent `series_ticker` as missing `ticker`. Retained as a flagged historical partial capture, not used for price analysis. |
| `/2`, 2026-12-18T23:42:20Z | [summary](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/beb60113-zencoryx3/data/session_beb60113/captures/20261218T234220Z/capture_summary.json) · [run 50412338316](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50412338316) | `/2` verifier: 70 records/files, 9,367,932 bytes, 65 schema-valid responses, 10 detail rows and all 30 detail requests; raw consistency OK | 65 HTTP 200 and 5 HTTP 404; 10 of 1,626 eligible details selected, 1,616 unselected. Manual raw inspection found 2/10 order books with levels, 2/10 fine and 2/10 coarse candlesticks nonempty, totaling 454 points. Empty arrays remain empty. |

The five candidate metadata 404s in both captures were `KXNBATHREES`, `KXNFLRUSHYDS`, `KXNFLRECEPTIONS`,
`KXNCAABPTS`, and `KXNCAAWBPTS`. A 404 at retrieval time is not proof that a series never existed or that no games
were scheduled. The next bounded run raises only the workflow's first-returned detail cap from one to five per
series; it does not rank by price/volume and will record raw level/point counts automatically.

## Verification and CI history

- Baseline `bf52fd80d3f4728163a3ad04578aefffc6632a9c`: **860 passed, 4 skipped, 15 subtests passed in 86.16s**.
- Hardened code head `ceda3da3c5e3c52863f71edb03108c3219058b07`: **887 passed, 4 skipped, 15 subtests passed in
  85.78s**, plus 19 focused tests at that stage.
- Head `90e2a3fe5b62090bdf15caa0dd8dded0cbb44529`: **897 passed, 5 skipped, 15 subtests passed, 1 failed**. The
  failure was a shared robustness-document/input hash mismatch. Direct `origin/main` blob hashing confirmed it;
  PR #192's owner had also flagged it. This is historical, not the current result.
- Main `d60b5a4e19be71801c1bb0d90194c6d76b02ed6d` subsequently made the resolutions blob and declared hash equal
  (`477b84c4…`). The 904-test green result above was run after that repair.
- CI run [50412338388](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50412338388) exited 2 during
  pytest collection. The runner installed only `requirements.txt`, while the local venv also contained manually
  installed `PyYAML`, and the new test imported `yaml`. Raw log download was blocked, so no unobserved error text is
  quoted. The import was removed; the clean-venv 21-test result above is the reproduction check. Current-head CI
  must still be observed before merge.
- Earlier capture run [50411305069](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50411305069)
  stopped in offline collection before network activity. Its missing test dependency and empty artifact-path
  secondary error were addressed; no Kalshi request or data commit resulted.

## Capture contract

The script preserves each response body within its explicit size cap as raw bytes. Oversize bodies are rejected and
flagged, never silently truncated. Its JSONL manifest records GET method, source URL, UTC request-start/completion
times, HTTP status, byte count, payload SHA-256, raw filename, JSON/schema validity, error type, and series-routing
basis. Valid JSON with an unexpected raw schema is not counted as usable evidence.

A present mismatched raw `series_ticker` skips detail. If that field is absent, `raw_series_ticker` remains null and
only the already-explicit candidate query may route the detail URL; `series_ticker_basis` discloses this. No league
is inferred from a ticker. Every selected detail links its source market URL, raw response, digest, and retrieval
time. Repeated warnings are aggregated with event counts rather than committed as thousands of duplicate rows.

New coverage rows record raw order-book level counts by field name, candlestick point counts, and raw min/max
`end_period_ts`. They do not interpret prices or fill missing values. The verifier recomputes sizes, digests,
JSON/schema validity, sequences, totals, URLs, detail provenance, warning counts, and these coverage values when
present. Additive coverage fields remain optional so the earlier `/2` capture can still be verified.

The request bound is calculated before network activity. Pagination and detail selection are bounded, with 120 ms
spacing, explicit demo hosts, exact public path/kind pairs, and default redirect refusal. The module reads no
credential environment variable and contains no account or order code path. The workflow has no schedule or
data-path trigger; its push trigger is limited to this branch and three code paths. Capture commits use `[skip ci]`.
Raw evidence is uploaded before commit/push.

`complete` describes only attempted requests with HTTP 200, valid JSON, and a recognized raw schema. It does not
mean full coverage or nonempty books/candles. `exhaustive` is always false. Candidate league mappings remain
**UNVERIFIED**. Exchange settlements are exchange claims, not independently verified official finals. Retrieval
timestamps are not event-occurrence timestamps.

## Sources actually inspected

- [Verified Kalshi GitHub organization](https://github.com/Kalshi) — official GitHub organization used for the
  reference below; it does not verify any market value.
- [Official Kalshi Python starter at `08fd693c`](https://github.com/Kalshi/kalshi-starter-code-python/blob/08fd693c0ff0080179d97126536436f0498df036/clients.py)
  — confirms demo host/base and signing pre-image structure. It uses RSA-PSS and does not verify current Ed25519 or
  all public endpoint semantics.
- [Existing auth workflow](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/kalshi_auth_check.yml)
  and [script](https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/kalshi_auth_check.py) — existing
  dispatch-only references, not edited here.
- [Existing public-capture reference](https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/kalshi_sports.py)
  — candidate/endpoint pattern source, not independent official documentation.
- [Auth workflow history](https://github.com/itchywonton558-del/Zencoryx3/actions/workflows/kalshi_auth_check.yml)
  — HTML inspected after the first rejected dispatch; no run on this branch was present.

Current official Kalshi web documentation and official sports pages were not independently fetched because those
hosts are outside the sandbox allowlist. A repository docstring is not represented as current official documentation.

## Flagged for review / manual links

1. **Authentication unmeasured:** use only the [existing read-only auth workflow](https://github.com/itchywonton558-del/Zencoryx3/actions/workflows/kalshi_auth_check.yml)
   after GitHub access is restored. Dispatch rate limiting is neither auth success nor auth failure.
2. **Compromised chat-exposed key:** rotation remains required. Live ordering stays blocked pending proven rotation
   and a separate claim. No secret value is stored here.
3. **Current endpoint documentation unverified:** compare raw responses with current official documentation before
   deriving prices, depth, interval units, or resolutions.
4. **Partial/empty coverage:** review `detail_truncated`, `complete:false`, `exhaustive:false`, HTTP statuses,
   warning groups, and raw level/point counts in each [capture summary](data/session_beb60113/captures/). Schema
   validity does not mean an array is nonempty.
5. **Missing raw series fields:** the `/2` open-market rows omitted `series_ticker`; nulls and explicit-query routing
   basis are preserved for manual review rather than silently filled.
6. **Official results and causality missing:** exchange YES/NO fields are not official finals, and raw prices alone
   do not establish why a price moved.
7. **Actions dependency warning:** runs reported Node.js 20 deprecation for existing v4/v5 action majors. This is a
   warning, not a test pass; update action majors separately after verifying current official releases.

## Reproduction

```bash
.venv/bin/python -m pytest tests/test_beb60113_public_capture.py -q
.venv/bin/python -m pytest tests/ python/tests -q
```

The [capture workflow](https://github.com/itchywonton558-del/Zencoryx3/actions/workflows/beb60113_public_capture.yml)
is limited by repository procedure to `arena/beb60113-zencoryx3`. Integrity success means manifest/raw-byte
consistency, not external truth, complete coverage, authentication, settlement, or profitability.
