# Independent repository and evidence audit — `arena/f8e53f17`

**Date:** 2026-12-18 (UTC)  
**Session branch:** `arena/f8e53f17-zencoryx3`  
**Decision:** **NO_BET — no player prop, parlay, or strategy is publishable on the evidence available to this session.**  
**Scope:** GitHub only. No Vercel, Supabase, Linear, Notion, Google Docs, or Google Sheets connector was used.

## Executive summary

The repository already contains a large multi-session implementation. This session did not duplicate its strategy, collector, dashboard, or demo-trading work. It performed an independent read-only audit, fixed one test-isolation defect, and recorded cross-scope remediation requests.

The important conclusions are:

1. **The Bet surface is correctly empty.** `docs/data/picks.json` has `publishable=false` and zero picks. The eight rows in the current props board are NFL rows marked `insufficient_evidence`; their model and DraftKings comparison fields are blank rather than inferred.
2. **No strategy passes the robustness gates.** The committed recorded-replay report has 1,678 trades, 263 graded outcomes, net **−1,712.03 cents**, and zero strategies marked robust. This is replay evidence, not live-account proof.
3. **The simulated paper report has an accounting presentation defect.** It contains 17 open trades and zero graded trades but displays `roi=-1.0`. Open positions must not be treated as realized losses; the ROI calculation needs a graded-trade basis or to be suppressed until settlements exist.
4. **URL validation is not value verification.** The source registry contains 23 registered sources and 12 with captured HTTP 200/hash evidence. That does not prove that the underlying sports values were freshly retrieved or parsed in this session.
5. **GitHub Pages currently has two publish paths.** The repository remains `build_type=legacy` with `source=main:/`, while an Actions deployment workflow also exists. An attempted settings change to `workflow` was denied with HTTP 403. At the final recorded check (`2026-12-18T03:16:29Z`), the API reported `status=built` for `b3ea8dd`, but the newest content probe `50215700164` failed; the earlier `b98b5a1` build/probe was green. A successful build alone does not verify current content or remove the dual-publisher race.
6. **The exposed Kalshi private key was not read, stored, transmitted, or used by this session.** It remains a security item requiring rotation by the account owner.

## What this session changed

| Change | Verification | Review link |
|---|---|---|
| Made `test_xv3_rows_survive_a_rebuild` redirect builder output to `tmp_path` and assert that published `sources.json` and `flagged.json` remain byte-identical. | Targeted test on the final rebased tree: **4 passed**. Full suite on that tree: **651 passed, 15 subtests passed**. Earlier runs were **624 + 15** on `b98b5a1` and **620 + 15** on the pre-rebase base. No published-data diff remained after the checks. | [`tests/test_flagged_links.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/f8e53f17-zencoryx3/tests/test_flagged_links.py) |
| Recorded claims, non-overlap boundaries, merge-conflict resolution, audit evidence, and blocked requests in the shared board. | `git diff --check` passed; remote claim history was preserved without a force-push. | [`COORDINATION.md`](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/f8e53f17-zencoryx3/COORDINATION.md) |

No production strategy, threshold, preregistration, ledger entry, collector, workflow, generated site file, or demo-trade file was edited by this session.

## Executed verification

The following commands were actually run. A missing local dependency was installed in an ignored virtual environment / `node_modules`; it was not a source-data fetch.

| Check | Executed result | Evidence / limitation |
|---|---|---|
| `.venv/bin/python -m pytest tests/ python/tests -q` | **651 passed, 15 subtests passed** on final rebased base `b3ea8dd`; earlier runs were **624 + 15** on `b98b5a1` and **620 + 15** on `d2b7331` | [`tests/`](https://github.com/itchywonton558-del/Zencoryx3/tree/arena/f8e53f17-zencoryx3/tests) and [`python/tests/`](https://github.com/itchywonton558-del/Zencoryx3/tree/arena/f8e53f17-zencoryx3/python/tests). |
| `.venv/bin/python -m pytest tests/test_flagged_links.py -q` | **4 passed** | The test now writes only to `tmp_path`; see the change above. |
| `npm --prefix relay test` | **27/27 passed** | [`relay/tests/`](https://github.com/itchywonton558-del/Zencoryx3/tree/arena/f8e53f17-zencoryx3/relay/tests) |
| `python -m pipeline.cli check-site` | **OK:** 31 pages, 27 JSON files parsed, 130 internal links, 18 JSON-rendered links, 0 secret-scan hits, ledger 23 entries, 8 preregistrations, `gate_honesty=true` | [`pipeline/cli.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/f8e53f17-zencoryx3/pipeline/cli.py) |
| `python -m pipeline.cli prereg` | **7 lab registrations (S0–S6) verified**; a separate read-only verification of all **8 frozen JSON files** also passed, including `S7_props_two_estimator` | [`prereg/`](https://github.com/itchywonton558-del/Zencoryx3/tree/arena/f8e53f17-zencoryx3/prereg); [`pipeline/sim/strategy_lab.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/pipeline/sim/strategy_lab.py) defines the seven lab rows, while [`scripts/morning_props_check.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/morning_props_check.py) separately uses S7. The site checker's `prereg_verified=8` counts files, not CLI rows. |
| `python python/site_check.py` | **33 pages validated** | Generated `artifacts/site_check.json` was restored after the check. |
| `python tools/check_site.py` | **11 Signal Desk pages passed**; source IDs, requirement links, preregistration hashes, and secret-marker scan passed | External URLs were not fetched by this check. |
| `python scripts/verify_official_data.py` | **VERIFY OK** for the legacy official-data capture shape, blank explanations, page synchronization, and local links | This validates repository structure, not the current truth of the sports values. |
| `python scripts/check_links.py` | **Links OK** | [`scripts/check_links.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/f8e53f17-zencoryx3/scripts/check_links.py) |
| `node tools/smoke_pages.mjs` | **31/31 pages rendered cleanly** | [`tools/smoke_pages.mjs`](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/f8e53f17-zencoryx3/tools/smoke_pages.mjs) |
| `node tools/verify_ledger_browser.mjs` | **PASS:** browser recomputation matched all 23 published ledger entries | [`tools/verify_ledger_browser.mjs`](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/f8e53f17-zencoryx3/tools/verify_ledger_browser.mjs) |
| `node tools/assert_kalshi_tracker.mjs` | **PASS** against the committed LIVE capture | [`tools/assert_kalshi_tracker.mjs`](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/f8e53f17-zencoryx3/tools/assert_kalshi_tracker.mjs) |
| Documented fixture sequence for live-sports rendering | **PASS:** game/prop/jump/resolution tables rendered, YES and NO fixture rows present; capture restored with identical SHA-256 | [`tools/fixture_kalshi_sports.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/f8e53f17-zencoryx3/tools/fixture_kalshi_sports.py) and [`tools/assert_live_sports.mjs`](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/f8e53f17-zencoryx3/tools/assert_live_sports.mjs) |
| `.venv/bin/python tools/falsify.py --quick` | **Passed:** null-calibrated acceptance 0/0 seeds; planted-edge controls could be accepted; Monte Carlo power **0.802** at delta 0.04 | This tests whether gates can fail; it is not evidence of a real-market edge. |

An initial direct invocation of `assert_live_sports.mjs` against the committed LIVE capture failed its fixture-specific YES/NO assertion. That invocation did not follow the script's documented fixture setup. The correct fixture/restore sequence passed; this is recorded here to avoid hiding the false alarm or misreporting it as a production defect.

## Published-data read-back

These are **committed artifact values**, not fresh official fetches by this session.

| Item | Read-back | Source / interpretation |
|---|---|---|
| Bet surface | `publishable=false`, `picks=[]` | [`docs/data/picks.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/picks.json); [DraftKings sportsbook](https://sportsbook.draftkings.com/) |
| Current props board | 8 NFL rows; all `verified=false`, `status=insufficient_evidence`; zero 9-of-10 candidates and zero parlay cards | [`docs/data/props_board.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/props_board.json); [NFL schedules](https://www.nfl.com/schedules/) |
| 9-of-10 projection artifact | 8 markets scanned; 0 projection-publishable; 0 nine-of-ten; all value cells blank | [`docs/data/props_9of10.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/props_9of10.json) |
| Raw NBA game-log files | 10,109 JSONL rows across 57 files; corrected read-back found an NBA box-score `source_url` and 64-character `source_sha256` on every row | [`data/game_logs/nba/`](https://github.com/itchywonton558-del/Zencoryx3/tree/main/data/game_logs/nba); [NBA box scores](https://www.nba.com/stats/players/boxscores) |
| Lined-game aggregate | `docs/data/game_logs.json` has 0 players / 0 lined-game rows, despite the raw rows above. Its contract is per-player **and per-line** rows for parsed player-prop markets, not a raw box-score export; the builder skips unmatched leagues before appending. Treat this as an empty lined surface, not missing raw logs, and regenerate through its owner for current market coverage. | [`docs/data/game_logs.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/game_logs.json); [`scripts/morning_props_check.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/morning_props_check.py) |
| Source registry | 23 registered / 12 URL-validated | [`docs/data/sources.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/sources.json); complete row register: [source-register.md](source-register.md) |
| Current Kalshi capture coverage | 20 markets at `2026-12-18T03:03:39Z`: 2 NBA, 12 NFL, and 6 NCAAF; 0 NCAAB-M and 0 NCAAB-W markets in this capture. This is a committed `LIVE` artifact read-back, not a fresh fetch. | [`docs/data/kalshi_sports.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/kalshi_sports.json); [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |
| Slate gates | 1 of 8 gates marked publishable (`game_results`, value 390); the other seven are unverified or lack parsed payloads | [`docs/data/slate.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/slate.json); [NCAA men's basketball scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) |
| Recorded-market replay | 1,678 trades; 263 graded; 1,415 open; net −1,712.03 cents; ROI −0.10316; 0 robust strategies | [`docs/data/market_lab.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/market_lab.json); [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |
| Simulated paper account | 17 trades, all open; 0 graded; simulated equity 964.52; displayed ROI −1.0 | [`docs/data/paper.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/paper.json). The ROI is flagged, not accepted as performance. |
| Committed demo summary | 4 settled, net +$0.14, fees $0.06, `auth_ok=false`, gate 4/200 | [`data/demo/summary.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/demo/summary.json). This is an artifact from another session, not an authenticated statement independently verified here. |

### Recorded-replay leaderboard (not a promotion list)

| Strategy | Graded | Net P&L | Robustness result | Source |
|---|---:|---:|---|---|
| `jump_fade_v1` | 63 | −908.14 cents | Fails positive-PnL, bootstrap-CI, and chronological-split gates | [`market_lab.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/market_lab.json) · [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |
| `longshot_fade_v1` | 79 | +204.31 cents | Fails bootstrap-CI and chronological-split gates; not robust | [`market_lab.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/market_lab.json) · [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |
| `mean_reversion_v1` | 49 | −659.61 cents | Fails positive-PnL, bootstrap-CI, and chronological-split gates | [`market_lab.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/market_lab.json) · [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |
| `momentum_v1` | 72 | −348.59 cents | Fails positive-PnL, bootstrap-CI, and chronological-split gates | [`market_lab.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/market_lab.json) · [Kalshi demo API](https://demo-api.kalshi.co/trade-api/v2) |

## Findings requiring review

| ID | Severity | Finding | Required action / official or repository link |
|---|---|---|---|
| F8-F01 | High | GitHub Pages is configured for legacy branch publishing while `pages.yml` also deploys an artifact. The attempted `PUT .../pages` with `build_type=workflow` returned **403 Resource not accessible by integration**. At `2026-12-18T03:16:29Z`, the API reported `status=built`, `build_type=legacy`, and latest build `b3ea8dd`; however, content probe `50215700164` failed, so current live content is not verified by that probe. The earlier `b98b5a1` build/probe `50214932978` was green. These point-in-time observations do not change the publisher setting. | Reconnect GitHub with Pages write permission or perform the settings change with an appropriately permissioned connection; then dispatch one deploy and the content probe. [Pages API](https://api.github.com/repos/itchywonton558-del/Zencoryx3/pages) · [latest build](https://api.github.com/repos/itchywonton558-del/Zencoryx3/pages/builds/latest) · [latest probe 50215700164](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50215700164) · [earlier green probe 50214932978](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50214932978) · [official API schema](https://github.com/github/docs/blob/main/src/rest/data/fpt-2026-03-10/pages.json) |
| F8-F02 | Medium | The flagged-link regression test called builders that write published JSON, dirtying `sources.json` and `flagged.json` after a supposedly read-only test. | Fixed in this session's test-only change. A production-builder pure-function refactor remains a request to the maintainer; PR #120 has since merged. [PR #120](https://github.com/itchywonton558-del/Zencoryx3/pull/120) · [test](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/f8e53f17-zencoryx3/tests/test_flagged_links.py) |
| F8-F03 | Medium | `url_validated=true` can be read as “official value verified,” but it only records captured HTTP status/timestamp/hash. Several dependent slate gates remain unverified because no payload was parsed. | Keep values blank until collector parsing, freshness, provenance, and (where required) two-source agreement pass. [Source registry](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/sources.json) · [slate gates](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/slate.json) · [NBA schedule](https://www.nba.com/schedule) |
| F8-F04 | Medium | `PaperAccount.report()` calculates ROI from all trades, including open trades with zero payout. With zero graded trades it emits `roi=-1.0`; mixed open/closed portfolios can also be distorted. | Use graded-trade stake/return for realized ROI, or suppress ROI until a graded trade exists; publish MTM separately. Add regression coverage and regenerate shared artifacts only in final integration. [`pipeline/kalshi/paper.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/pipeline/kalshi/paper.py) · [`docs/data/paper.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/paper.json) |
| F8-F05 | High / security | The Kalshi private key was exposed in conversation. It was not used or stored by this session. | Rotate/revoke it and use only a secret-backed demo credential. [Limitations](https://github.com/itchywonton558-del/Zencoryx3/blob/main/LIMITATIONS.md) · [Kalshi key documentation](https://docs.kalshi.com/getting_started/api_keys) |
| F8-F06 | Medium | Multiple sessions are active. At the final check, PRs #140, #147, and #149 were open; PRs #120 and #145 had since merged. PR #147 is a parallel read-only readiness audit and may overlap this report conceptually. Shared generated outputs and navigation must remain with final integration. | Do not duplicate or overwrite those scopes; reconcile the open audits/coordination during final integration. [PR #140](https://github.com/itchywonton558-del/Zencoryx3/pull/140) · [PR #147](https://github.com/itchywonton558-del/Zencoryx3/pull/147) · [PR #149](https://github.com/itchywonton558-del/Zencoryx3/pull/149) |

### Audit caveats (not failed data-integrity checks)

- **Lined-game contract:** `game_logs.json` is generated only for parsed player/line markets. Unmatched leagues are skipped before a `club_rows` entry is appended, so an empty aggregate alongside sourced raw box scores is expected when there are no parsed lined rows. The aggregate was generated at `02:07:00Z`, before the current `03:03:39Z` capture; regenerate through the owning pipeline before treating it as current market coverage. Sources: [`game_logs.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/game_logs.json), [`morning_props_check.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/morning_props_check.py).
- **Preregistration inventory:** the lab CLI iterates seven definitions (S0–S6), while the site checker verifies eight frozen JSON files because S7 is registered separately for the morning-props pipeline. All eight file hashes verify; document the two inventories rather than treating the count difference as a hash failure. Sources: [`strategy_lab.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/pipeline/sim/strategy_lab.py), [`morning_props_check.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/morning_props_check.py), [`prereg/`](https://github.com/itchywonton558-del/Zencoryx3/tree/main/prereg).
- **Parallel audit:** PR #147 contains a separate read-only readiness audit. This session did not edit it; final integration should deduplicate overlapping findings. [PR #147](https://github.com/itchywonton558-del/Zencoryx3/pull/147).

## Questions that must be answered before a betting decision

| Question | Current answer | How to discover the missing information | Official / repository source |
|---|---|---|---|
| Is there a permitted, timestamped DraftKings player-prop feed for every requested league? | **No verified feed is available in this session.** | Obtain licensed feed access or archive raw, timestamped quotes with URL, retrieval time, and hash; do not infer prices. | [DraftKings sportsbook](https://sportsbook.draftkings.com/) · [`docs/data/picks.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/picks.json) |
| Are schedule, standings, team stats, injuries, and player logs freshly parsed from official payloads? | **No.** Several registry URLs have captured HTTP 200 evidence, but dependent payloads/gates remain unverified. | Run the collectors on an egress-enabled GitHub runner; store raw payload, retrieval time, SHA-256, parser version, and per-row source. | [NBA stats](https://www.nba.com/stats) · [NFL stats](https://www.nfl.com/stats/) · [NCAA stats](https://www.ncaa.com/stats/) |
| Are finals and quarter scores verified for every settled game? | **Not comprehensively.** The committed feed contains 390 result rows, but this session did not independently re-fetch them. | Verify each final against the league scoreboard/box score and retain period scores and settlement timestamp. | [NBA schedule](https://www.nba.com/schedule) · [NCAA men's scoreboard](https://www.ncaa.com/scoreboard/basketball-men/d1) · [NCAA women's scoreboard](https://www.ncaa.com/scoreboard/basketball-women/d1) |
| What are the exact book settlement, DNP, void, and push rules? | **Unverified for each market.** | Read the applicable book rules and encode them in the preregistration before the first bet. | [DraftKings sportsbook](https://sportsbook.draftkings.com/) · [`prereg/`](https://github.com/itchywonton558-del/Zencoryx3/tree/main/prereg) |
| Can the demo account be authenticated safely? | **Not by this session.** The exposed key was not used; another session's artifact says `auth_ok=false`. | Rotate the key, provision it only through approved secrets/relay configuration, and retain a signed account read-back. | [Kalshi key documentation](https://docs.kalshi.com/getting_started/api_keys) · [`data/demo/summary.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/demo/summary.json) |
| Is any strategy robust out of sample? | **No.** The recorded replay has zero robust strategies and negative aggregate P&L. | Use purged chronological folds, fee-inclusive results, correlation analysis, multiple-testing correction, and a pre-registered sample-size target. | [`docs/data/market_lab.json`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/market_lab.json) · [`docs/falsification.html`](https://itchywonton558-del.github.io/Zencoryx3/falsification.html) |
| What is the correct ROI for a portfolio with open positions? | **The current field is not decision-safe.** It mixes open and closed trades. Merged PR #145 changes `paper_live.py` settlement provenance, not this `PaperAccount.report()` calculation. | Fix the accounting basis, add open/closed regression tests, and regenerate the published artifact through final integration. | [`pipeline/kalshi/paper.py`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/pipeline/kalshi/paper.py) · [PR #145](https://github.com/itchywonton558-del/Zencoryx3/pull/145) |
| Can GitHub Pages be made single-publisher? | **Blocked for this session by HTTP 403 on the settings write.** At the final check, the `b3ea8dd` legacy build was `built`, but probe `50215700164` failed; the earlier `b98b5a1` build/probe was green. The race and current-content verification gap remain. | Reconnect with Pages write permission; set `build_type=workflow`; deploy once; run the content probe. | [Pages API](https://api.github.com/repos/itchywonton558-del/Zencoryx3/pages) · [official schema](https://github.com/github/docs/blob/main/src/rest/data/fpt-2026-03-10/pages.json) |
| Which connected tools were verified in this session? | **Only GitHub.** No connector inventory or write was performed for the other services. | If those services are later in scope, inventory them explicitly and record status in `LIMITATIONS.md`. | [`LIMITATIONS.md`](https://github.com/itchywonton558-del/Zencoryx3/blob/main/LIMITATIONS.md) |

## Suggestions for the next integration / review pass

1. **Resolve the Pages publisher before merging further deployment changes.** Use one publisher, then require both a successful Actions deploy and a runner-side content probe. Do not treat a green workflow alone as proof of the live page.
2. **Regenerate shared outputs only after the owning sessions finish.** In particular, the paper ROI fix requires a coordinated rebuild of `paper.json`, `status.json`, and any affected site tables.
3. **Refactor the two builder functions to be pure** (or explicitly separate build from write) so future tests cannot mutate published data. The current test-side fix is intentionally narrow; final integration should check it against the merged PR #120 changes.
4. **Keep the morning output at zero picks until a sourced DraftKings price and verified model probability exist.** A hot streak or a Kalshi quote alone is not a beat-the-DraftKings edge.
5. **Add the new review findings to the existing Flagged for Review navigation during final integration.** This session did not edit shared navigation or generated site data.
6. **Rotate the exposed demo key.** No real-money or demo-order claim should be made from local signing tests or another session's unauthenticated artifact.

## Explicit non-claims

- No fresh official sports statistic, injury report, final score, or DraftKings price was fetched by this session; non-GitHub egress was unavailable and the session was GitHub-only.
- No Kalshi API request, signed request, or demo order was made by this session.
- No profit, edge, or robust strategy is claimed. Recorded replay and simulated paper results are not live-account performance.
- No claim is made that this unmerged branch's report is already visible on the public site.
- No credentials or connector secrets were read, written, or included in this report.

## Machine-readable audit

[`audit.json`](audit.json) contains the local consistency checks and the intentional ROI finding. [`source-register.md`](source-register.md) contains all 23 registered source rows with their captured validation state and official links.
