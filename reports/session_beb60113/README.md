# Session `arena-beb60113`: read-only evidence capture

Updated: 2026-12-18T23:30:10Z
Branch: `arena/beb60113-zencoryx3`
Assigned base: `3f671ac9ab5966f500c0dbc252e5114d0fcb97c5`

## Status that can be stated without inference

- **Kalshi authentication success: UNMEASURED.** GitHub rejected the initial workflow dispatch and the single
  permitted retry with HTTP 403 before creating a run. The Actions HTML showed no run on this assigned branch.
  No Kalshi authentication request, account-balance value, order, fill, or position was obtained. Other branches'
  auth artifacts are not evidence for this branch.
- **Live public capture: NOT YET RUN.** The implementation and offline regressions exist, but no live response is
  represented as captured. The manual workflow must produce and verify raw evidence before any data commit.
- **Offline focused verification: 19 passed** at hardened code head
  `ceda3da3c5e3c52863f71edb03108c3219058b07`.
- **Full verification at that same code head:** `.venv/bin/python -m pytest tests/ python/tests -q` returned
  **887 passed, 4 skipped, 15 subtests passed in 85.78s**. The rebase onto `origin/main` `7bd4e38` preserved the
  incoming board; only the first board append conflicted and was resolved as a union. The five known generated
  snapshots drifted during testing and were restored at 2026-12-18T23:30:10Z.
- **Baseline:** at `bf52fd80d3f4728163a3ad04578aefffc6632a9c`, the full command
  `.venv/bin/python -m pytest tests/ python/tests -q` returned 860 passed, 4 skipped, and 15 subtests passed in
  86.16 seconds. Generated snapshot drift was restored rather than committed.
- No pick, official sports final, strategy validation, trade, profit, or causal price-jump explanation is claimed.

## Capture contract

The session-owned script preserves each response body within its explicit size cap as raw bytes. Oversize bodies
are rejected and flagged, never silently truncated. Its JSONL manifest records the GET method, source URL, UTC
request-start and completion times, HTTP status, byte count, payload SHA-256, raw filename, JSON validity, and
error type. Valid JSON with an unexpected raw schema is not counted as usable evidence. A separate verifier
re-reads the files, recomputes sizes/digests/JSON/schema validity, checks contiguous sequences and summary totals,
rejects unmanifested files, and revalidates every URL against its endpoint kind.

The request bound is calculated before network activity. Pagination cursors and detail selection are bounded;
request spacing is 120 ms. Only two explicit demo bases and exact public path/kind pairs are accepted. Redirects
are refused by the default transport. The module reads no credential environment variable and contains no account
or order code path. Its workflow is manual-dispatch only and uploads raw evidence before any commit/push step.

`complete` describes only attempted requests with HTTP 200, valid JSON, and a recognized raw schema; it does not
mean full coverage. `exhaustive` is always false. `detail_truncated` records eligible markets not selected under
the bound. Candidate league mappings are copied exactly from the existing five-league
candidate list but remain **UNVERIFIED**. Exchange settlement fields are preserved as exchange claims, not promoted
to independently verified official sports finals. Retrieval timestamps are not event-occurrence timestamps.

## Sources actually inspected

- [Verified Kalshi GitHub organization](https://github.com/Kalshi) — establishes the official GitHub organization
  used for the reference below; it does not verify any market value.
- [Kalshi official Python starter, `clients.py` at commit `08fd693c`](https://github.com/Kalshi/kalshi-starter-code-python/blob/08fd693c0ff0080179d97126536436f0498df036/clients.py)
  — confirms `https://demo-api.kalshi.co`, `/trade-api/v2`, the balance path, and a signing pre-image of timestamp +
  method + path without query. This old starter uses RSA-PSS; it does **not** independently verify the current
  Ed25519 documentation or the series/orderbook/candlestick endpoint semantics.
- [Repository auth workflow](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/kalshi_auth_check.yml)
  and [repository auth script](https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/kalshi_auth_check.py)
  — inspected as existing dispatch-only references; neither was edited by this session.
- [Repository public-capture reference](https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/kalshi_sports.py)
  — source of the candidate tickers and existing endpoint patterns; it is not independent official documentation.
- [Auth workflow run history](https://github.com/itchywonton558-del/Zencoryx3/actions/workflows/kalshi_auth_check.yml)
  — HTML inspected after the first rejected dispatch; only the two other-branch runs listed above were present.

Current official Kalshi web documentation and official sports pages were not independently fetched in this session;
the sandbox's outbound host allowlist does not include those web hosts. No endpoint is represented as currently
documented merely because a repository docstring cites it. Live response schemas and values remain subject to
raw-evidence review.

## Flagged for review / manual links

1. **Authentication unmeasured:** use the [manual auth workflow](https://github.com/itchywonton558-del/Zencoryx3/actions/workflows/kalshi_auth_check.yml)
   only through the existing read-only dispatch after GitHub access is restored. Do not infer failure from dispatch
   rate limiting and do not infer success from another branch.
2. **Compromised chat-exposed key:** rotation remains required. Live ordering stays blocked pending proven rotation
   and a separate claim. No secret value is stored in this report, source, workflow, or artifact.
3. **Public endpoint documentation not independently verified:** compare any future raw capture with current
   official documentation before deriving prices, depth, intervals, or resolutions.
4. **Bounded sample:** review `detail_truncated`, warnings, HTTP statuses, and `exhaustive:false` in each future
   `capture_summary.json`, including `schema_valid` response counts; do not describe the sample as full-market coverage.
5. **Official results and causality missing:** exchange YES/NO fields are not official finals, and raw price series
   alone do not establish why a price moved.

## Reproduction

```bash
.venv/bin/python -m pytest tests/test_beb60113_public_capture.py -q
.venv/bin/python -m pytest tests/ python/tests -q
```

The manual GitHub workflow is [beb60113 public time-price capture](https://github.com/itchywonton558-del/Zencoryx3/actions/workflows/beb60113_public_capture.yml).
It must be dispatched only on `arena/beb60113-zencoryx3`. A successful integrity check means internal consistency
of the manifest and raw bytes, not external truth, complete coverage, authentication, settlement, or profitability.
