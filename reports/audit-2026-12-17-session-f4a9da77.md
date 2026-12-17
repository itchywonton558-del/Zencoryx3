# Independent repository audit — session `arena-f4a9da77`

**Audit date:** 2026-12-17 (UTC)  
**Branch:** `arena/f4a9da77-zencoryx3`  
**Scope:** read-only review of the current repository plus this report. No sports, odds, or Kalshi API was called; no trades were placed; no credential was read or used. No connected apps were used, consistent with “Use only GitHub.”

## Executive summary

The repository has a substantial research/dashboard scaffold and its local integrity checks pass. This session independently ran the two Python test suites (252 passed), preregistration verification (7/7), the data/site/ledger checker (21 pages, 70 internal links, 15/15 data files parsed, 0 scanner hits, ledger chain valid), and the root site checker (21 pages). The current working tree is still limited to this report and its coordination record.

**No sports pick can be promoted from this audit.** Official sports pages, sportsbook offers, and the Kalshi demo service were not fetched in this session; the embedded official-data captures are not independently re-verified here. Keep their figures blank/unverified until a fresh payload, retrieval time, source URL, and content hash pass the repository’s provenance gates. The private key pasted in the conversation is compromised and must be rotated before any account activity; it was not used here.

## Findings requiring review

### A-01 — The baseline `daily.yml` was not runnable as described (high; mitigated on current main)

This code-path finding was verified against the audit baseline commit `f78ab0c4babf42ff7c5890c5255615f7e5647152`; it was not a claim about a live workflow run.

- At that baseline, `.github/workflows/daily.yml` invoked `python scripts/run_backtest.py`, but that path was absent from the checked-in `scripts/` directory. It also passed `--allow-stale` to `scripts/refresh_slate.py`, which defines no such argument and has no CLI parser; the shell suffix `|| true` hid that failure.
- At that baseline, the workflow exported `KALSHI_ACCESS_KEY_ID`, while `src/paper/trader.py` reads `KALSHI_KEY_ID`. The trader defaults to `SIMULATED` and `http://127.0.0.1:8099/trade-api/v2`; the workflow did not opt into `LIVE_DEMO` or provide a demo URL. Consequently, the workflow was not evidence of an automated Kalshi demo trade.

**Resolution on the current combined branch:** while this PR was being prepared, `main` advanced with the independent `arena-6052904a` safety follow-up. The current `.github/workflows/daily.yml` is now read-only, provides no account credentials, performs checks/probes, and does not execute trades. `tests/test_workflow_safety.py` guards against restoring the order-capable path. The follow-up reports 253 passing tests; this PR merge preserves that change. This session did not edit those files.

Manual review of the baseline: [daily.yml at audit base](https://github.com/itchywonton558-del/Zencoryx3/blob/f78ab0c4babf42ff7c5890c5255615f7e5647152/.github/workflows/daily.yml), [refresh_slate.py at audit base](https://github.com/itchywonton558-del/Zencoryx3/blob/f78ab0c4babf42ff7c5890c5255615f7e5647152/scripts/refresh_slate.py), and [`src/paper/trader.py` at audit base](https://github.com/itchywonton558-del/Zencoryx3/blob/f78ab0c4babf42ff7c5890c5255615f7e5647152/src/paper/trader.py). Current safety implementation: [daily.yml](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/daily.yml) and [workflow guard tests](https://github.com/itchywonton558-del/Zencoryx3/blob/main/tests/test_workflow_safety.py).

### A-02 — The stored portfolio and paper summary are distinct simulated outputs (medium)

`data/portfolio.json` labels itself `simulated` and reports two open positions, one closed position, and `realized_pnl_cents: 480`. `data/site/paper_summary.json` separately reports zero total entries and zero settled trades. Both are repository JSON artifacts; neither is a statement of Kalshi account performance. Presenting one without its mode and generation/provenance context risks a misleading portfolio headline.

**Follow-up status on current main:** `arena-189d969e` corrected the secondary `site/` copy to label those figures as simulated fixture accounting and remove unsupported demo-account/signed-order claims, with regression coverage. This mitigates the publication-copy risk. The two JSON artifacts cited above still contain distinct totals, so a canonical output contract and explicit mode/timestamp should still be maintained. This audit did not modify the site.

Manual review: [`data/portfolio.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/portfolio.json), [`data/site/paper_summary.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/site/paper_summary.json), and [simulated-copy regression](https://github.com/itchywonton558-del/Zencoryx3/blob/main/tests/test_site_simulated_copy.py).

### A-03 — The checked-in “official” captures are not independently source-verified in this session (high for any betting decision)

`official_data/` contains CSV/JSON snapshots with source URLs and dates; some rows explicitly say prices are unverified or that the capture is partial. The repository’s `data/sources.json` also mixes official league landing pages with ESPN API URLs labelled as sources, while the accompanying `data/source-register.json` calls its URLs candidate references and says they were not independently checked. This audit did not fetch NBA/NFL/NCAA, DraftKings, or Kalshi endpoints, and did not inspect any archived raw response. Accordingly, the rows are **not freshly verified by this session**, regardless of the presence of a URL/date. Do not calculate or publish picks from those captures as verified current data.

**Requested follow-up:** for each accepted dataset, store its exact endpoint/page, retrieval timestamp, HTTP status, raw-payload hash, schema/season context, and validator result. Verify official ownership and the actual fields served by each URL; use secondary sources only as explicitly labelled cross-checks. Preserve blanks for values not in the source payload.

Manual review: [`official_data/README.md`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/official_data/README.md), [`data/sources.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/sources.json), [`data/source-register.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/source-register.json), [NBA captured rows](https://github.com/itchywonton558-del/Zencoryx3/blob/main/official_data/nba_team_traditional_2026-12-17.csv), and [DraftKings listing capture](https://github.com/itchywonton558-del/Zencoryx3/blob/main/official_data/draftkings_nba_matchups_2026-12-17.csv).

### A-04 — The gated `refresh.yml` job commits generated files directly to `main` (medium)

At the audit baseline, both `daily.yml` and `refresh.yml` could push generated data to `main`. The separate safety follow-up removed write access and pushes from `daily.yml`. On current main, `.github/workflows/refresh.yml` still has `contents: write` and, when datasets pass, stages selected `docs/data`, `artifacts`, and `prereg` files, commits them, then pushes directly to the checked-out branch. A passing provenance gate reduces bad-data risk but does not provide review for unexpected schema changes or code/data interactions.

**Requested follow-up:** publish refresh output as a workflow artifact or open a bot PR with the gate report and data diff; require checks before merge. Keep the daily workflow read-only. Do not let a refresh job silently overwrite reviewed strategy registrations or site content.

Manual review: [current refresh.yml](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/refresh.yml), [current read-only daily.yml](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/daily.yml), and [safety regression test](https://github.com/itchywonton558-del/Zencoryx3/blob/main/tests/test_workflow_safety.py). This overlaps the existing refresh-write concern F-13; the daily workflow portion is resolved.

### A-05 — Rotate the conversation-exposed demo key before any use (high)

The private key value shared in the project request is sensitive and must be treated as compromised. This audit did not access or use it, and the repository check found no private-key material in tracked source. Rotate/revoke it in Kalshi and set a replacement only as a GitHub Actions secret after the workflow’s data and execution gates are fixed. Do not copy it into issues, reports, source files, artifacts, or logs.

## Strategy robustness status

The checked-in engine includes useful controls such as provenance gates, frozen preregistrations, out-of-sample requirements, luck controls, and a measured-correlation requirement for parlays. Passing these software checks is not evidence that a strategy is profitable. Current project artifacts explicitly show a simulated paper summary with zero settled trades; the separate legacy portfolio is also labelled simulated. There is no basis in this audit to claim skill, expected profit, live-market fills, DraftKings price edge, or validated performance. A 9-of-10 recent-hit filter is only a candidate-selection heuristic until tested against time-ordered, source-verified results and executable price/fee assumptions.

## Verification performed

| Check | Result |
|---|---|
| `python -m pytest -q tests/ python/tests` using a local venv with repository requirements | **252 passed** |
| `python -m pipeline.cli prereg` | **7 frozen preregistrations verified** |
| `python -m pipeline.cli check-site` | **OK**; 21 pages, 70 internal links, 15/15 JSON files parsed, 0 secret-scan hits, 23-entry ledger chain valid, 7 preregistrations verified, gate-honesty check passed |
| `python python/site_check.py` | **Validated 21 pages**; public-only artifact staged in `_site/` |
| `python -m compileall -q pipeline src scripts python tests` | **Passed** |
| Official source fetch, DraftKings price fetch, Kalshi API request/order, connector calls | **Not performed**; no external factual claims from those services are marked verified |
| Secret scan | Repository checker: **0 hits**. A source-text grep found only test fixtures, key-loader documentation, and the scanner’s own patterns; no embedded private-key value was found in tracked files. |

The report intentionally identifies links as manual-review pointers. They are not proof that an official page was reachable or that a value was freshly verified during this session.
