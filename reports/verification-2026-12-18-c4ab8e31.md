# Verification report — arena-c4ab8e31 — 2026-12-18

## Status and scope

**Changed-surface code review and local/GitHub verification completed; PR merge and Pages
confirmation are pending at the time of this writing.** No profitability, official-slate,
DraftKings player-prop, or real-money claim is made.

I read `COORDINATION.md` before claiming work, kept the Arena-assigned branch, pushed claims before
edits, and used small commits. The review was line by line for the changed Python/JavaScript/
workflow/HTML surfaces listed below. Generated JSON was checked programmatically, including the
independent row-provenance test, rather than manually reading every generated price point. This is
not a formal proof that every line of every historical session is correct.

Five `origin/main` integrations (`47c848c`, `ee16d3e`, `637b2a4`, `d8a65b7`, then `1f3fe29`) were
resolved without force-pushing. Shared coordination conflicts were resolved as unions. The tracker
conflict retains both honest-fallback labels and exact tier/provenance assertions. During the second
merge, main's newer `01:29:57Z` capture was preserved instead of overwritten by this branch's older
file; the repaired selector then produced a new automation capture on the merged head. During the
third merge, PR #116 had merged a stronger chronological/recomputed injury implementation, so main's
version and broader injury tests were retained and this session's redundant handoff test was removed.
The fourth merge preserved the decision-readiness and cross-venue dry-run changes from PRs #112 and
#121. The fifth integrates later main through `1f3fe29`; its three overlaps were coordination, the
injury JSON, and the injury builder. Main's current injury implementation/output was retained
byte-for-byte, the coordination sections were unioned, and the superseded C4 injury test stayed
removed.

## Changed-surface findings and repairs

| Surface | Finding | Repair and regression evidence |
|---|---|---|
| `.github/workflows/kalshi_sports.yml`, `tools/fixture_kalshi_sports.py`, feed assertions | Fixture rendering could overwrite committed evidence; fallback assertions did not match the actual LIVE-feed tier | Fixture output is isolated; committed bytes are asserted unchanged. Capture and workflow feeds must be `data_class=LIVE`; fallback must retain its own LIVE/SIMULATED label and provenance. |
| `docs/assets/js/live.js`, `tools/assert_kalshi_tracker.mjs` | A synthetic fixture could be mistaken for the real capture, while a truthful LIVE fallback was rejected as though it had to be SIMULATED | Feed-class gates and headless tier/provenance/watermark checks added; main's broader honest-fallback check is preserved. |
| `scripts/kalshi_sports.py` | Global game/prop caps allowed high-volume leagues to starve every other requested league | Pure bounded selector reserves available core-league slots inside the existing 12-game/8-prop caps, prevents duplicates, and records shortfalls. Synthetic tests cover five leagues, optional WNBA, small/zero caps, and absent rows. |
| `.github/workflows/edgeboard.yml` | The workflow named nonexistent `tests/test_marketlab_replay.py`; pytest exited 4 before building | Workflow now runs the real edgeboard, marketlab, and new regression files, then the headless edge-board assertion. |
| `edgeboard/signals.py`, `edgeboard/build.py` | `datetime.now()` bypassed the injected build time; a prop could be published from a Kalshi ask without a DraftKings comparison | Evaluation time is injected through row/signal/build calls. Every fired prop receives `draftkings_price_unverified` and cannot become published/candidate without an exact player/stat/line/side DK match. A synthetic all-other-gates-pass test proves the gate. |
| `edgeboard/build.py`, `docs/assets/js/edge_board.js`, `docs/edge-board.html` | League absence was ambiguous; observed and selected counts were conflated; stale hard-coded commentary and cents/dollar quote formatting misstated evidence | Five-league table separates observed-open from selected counts. `OBSERVED` requires sourced selected games and props, `PARTIAL` names a missing kind, and `UNVERIFIED` has no sourced selected row. Dollar quotes use a dollar formatter; cent values retain the cents formatter. |
| Injury provenance handoff | The initial diff rows lacked auditor-recognized bilateral report provenance | The initial generator-side repair passed its focused audit. During final integration, merged PR #116 superseded it with chronological manifest ordering, exact stored-text row/diff recomputation, current/predecessor URLs and hashes, and fail-closed withholding. Main's implementation, output, and broader tests are retained; the independent auditor was not edited. |

## Final local verification

The complete local build/link/browser sequence was executed on the resolved integration of PR head
`7ef050a` with `origin/main` `1f3fe29`. Earlier `e05404f`/`42d894f` results are historical and are
superseded by the current-tree results below. The capture/board automation commits remain `029ab47`
and `848b1d1`. Final PR-head CI is tracked separately:

| Check | Result |
|---|---|
| `.venv/bin/python -m pytest tests/ python/tests/ -q` | **634 passed, 15 subtests passed** in 52.99s |
| `node --test relay/tests/engine.test.js` | **15/15 passed** |
| `python -m pipeline.cli prereg` | **7/7 kept and verified** by this command; the broader site check verifies 8 registrations |
| `python -m pipeline.cli build` | Completed; 12 sources validated, 0 picks published, 0 projections published, ledger OK, 33 flagged items |
| `python -m pipeline.cli check-site` | `ok=true`; **26/26 JSON**, **122 internal links**, 18 data links, **0 secret-scan hits**, 23 ledger entries, 8 preregistrations, gate honesty true, **30 pages** |
| `python tools/falsify.py --quick` | Completed; verdict remains **`fails_closed_underpowered`**. Calibrated-null acceptance was 0, but the harness says planted-edge detection is underpowered. A separate 960-bet Monte-Carlo power check printed 0.802; it does not erase the harness's overall limitation. |
| `python -m unittest discover -s tests -v` | **67/67 passed** |
| `python python/site_check.py` / `python tools/check_site.py` | **33 pages** validated by the earlier-session check; **11 pages** by the Signal Desk check |
| `node tools/verify_ledger_browser.mjs` | All **23** browser-recomputed hashes and chain links matched |
| `node tools/smoke_pages.mjs` / `node tools/smoke_signal_desk.mjs` | **30/30 main pages** and **11/11 Signal Desk pages** rendered cleanly |
| Tracker/live-sports/edge-board behavioral assertions | All passed; REAL capture tier, populated books/jumps/resolutions, exact quote units, five-league coverage, and DK prop gate verified |
| `python scripts/build_site.py` / `python tools/build_site.py --output _site` | **11 research-site pages** and **30 Signal Desk artifact files** built |
| `git diff --check` | C4-resolved files passed. The repo-wide merge diff still reports three trailing-whitespace lines inherited from later main's decision-readiness report/generator/artifact; those out-of-scope files were not rewritten. Check-generated timestamp/data drift was reverted from the verified index rather than committed. |

## GitHub automation evidence

- Capture run [50202229456](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50202229456)
  at merged head `3276cde` completed **success** and committed `029ab47`.
- Edge-board run [50202463898](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50202463898)
  at capture `029ab47` completed **success** and committed `848b1d1`.
- Earlier pre-merge CI run [50201346390](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50201346390)
  completed **success**. Final PR-head CI and merged-main CI must be checked separately; neither is
  preclaimed here.
- Non-fatal CI annotations remain for deprecated Node.js 20 action runtimes and clean-rebuild
  timestamp drift. They are not represented as failures or as proof that generated files are current.

## Final stored-data outcome

### Public demo-exchange capture

`docs/data/kalshi_sports.json` is `LIVE`, generated **2026-12-18T01:35:13Z**: 20 selected markets
(12 games, 8 props), 50 resolutions, 20 jumps, 3,746 history points, 105 requests/100 HTTP OK,
12/17 candidate series found, and 1,861 open markets seen. `LIVE` here means a fresh HTTP capture
from the **Kalshi demo exchange** with request provenance. It does not mean real-money activity,
official-league verification, or a DraftKings quote.

### Edge board

`docs/data/edge_board.json` was generated **2026-12-18T01:36:19Z**. Its recorded capture SHA-256
matches the final capture file. It contains 24 fired signals, **0 published rows, 0 candidates,
0 promising strategies, and 0 robust strategies**. All **20/20 fired player-prop signals** are
blocked and carry `draftkings_price_unverified` (other blockers may also be present).

| League | Observed open markets | Selected rows | Games | Props | Coverage |
|---|---:|---:|---:|---:|---|
| NBA | 641 | 2 | 1 | 1 | OBSERVED |
| NFL | 742 | 12 | 5 | 7 | OBSERVED |
| NCAA football | 78 | 6 | 6 | 0 | PARTIAL — player-prop gap |
| NCAA men's basketball | 0 | 0 | 0 | 0 | UNVERIFIED |
| NCAA women's basketball | 400 | 0 | 0 | 0 | UNVERIFIED — no eligible selected row |

These counts describe only this bounded demo capture. Zero selected rows does not prove that no
game exists. Series 404s and selection shortfalls remain visible in the generated documents.

### Recorded replay and injuries

- `docs/data/market_lab.json` (`RECORDED-REPLAY`, `2026-12-18T01:28:36Z`) totals 1,457 trades,
  263 graded, 1,194 open, net PnL **-1,712.03 cents**, ROI **-0.10316**, and 0 promising/robust
  strategies. This does **not** support a profitability claim.
- Latest main's PR #116-derived `docs/data/injuries.json` (`2026-12-18T02:06:59Z`) contains two
  status-change rows with the current `12:45 PM` and immediate-predecessor `12:30 PM` official NBA
  PDF URLs and hashes. Its stored-text recomputation tests pass in the merged tree. Those reports
  were not freshly re-fetched in this session; no new injury value is inferred.

## Flagged for Review / unresolved limitations

1. **No DraftKings player-prop price feed.** No exact DK player/stat/line/side comparison was
   freshly verified. No DK-qualified prop or daily parlay is published. Cross-venue moneyline data
   merged from another session is a different market and is not substituted.
2. **No freshly verified 9-of-10 player-log slate.** The requested parlay construction therefore
   remains unpopulated rather than filled with invented players or lines.
3. **Incomplete league coverage.** NCAAF props, NCAA men's basketball, and eligible NCAA women's
   basketball selections remain explicit gaps. Candidate-series 404s are not interpreted as proof
   of no games.
4. **Official-data refresh remains incomplete.** This session did not freshly verify official
   schedules, standings, team statistics, results, player logs, rest/travel, or new injury PDFs.
   Stored values retain their original provenance and timestamps.
5. **No validated profitable strategy.** Recorded replay is negative overall and all edge-board
   strategies fail promotion/robustness. The quick falsification harness remains underpowered.
6. **Credential boundary.** No credential was read, printed, dispatched, or used; no demo order or
   real-money action occurred. The chat-exposed key remains compromised and requires rotation.
7. **Connector-request conflict.** The standing “Use only github for these sessions” instruction
   conflicts with the requested full Vercel/Supabase/Linear/Notion/Google connector suite. No
   connected-app writes were made. The connector suite remains unresolved and flagged rather than
   silently claimed complete.
8. **External browser limitation.** Public-page verification must use GitHub Actions/Pages API
   evidence available to this environment; a successful build alone is not represented as an
   independent browser render of the public URL.
9. **External Vercel check.** PR #120 received a Vercel `build-rate-limit` failure while both
   GitHub CI runs passed. No Vercel retry, deployment, or connector write was attempted under the
   GitHub-only constraint; this external status is not represented as a GitHub build failure.

## Manual-review links

- [Assigned branch](https://github.com/itchywonton558-del/Zencoryx3/tree/arena/c4ab8e31-zencoryx3)
- [Final stored capture](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/c4ab8e31-zencoryx3/docs/data/kalshi_sports.json)
- [Final edge board](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/c4ab8e31-zencoryx3/docs/data/edge_board.json)
- [Edge-board source](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/c4ab8e31-zencoryx3/edgeboard/build.py)
- [Independent provenance auditor](https://github.com/itchywonton558-del/Zencoryx3/blob/arena/c4ab8e31-zencoryx3/scripts/verify_session_83f3916d.py)
- [Current stored official injury PDF](https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-17_12_45PM.pdf)
- [Immediate-predecessor stored official injury PDF](https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-17_12_30PM.pdf)
- [Kalshi fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf)
- [Flagged for Review page](https://itchywonton558-del.github.io/Zencoryx3/flagged.html)

## Integration record

PR number, merge commit, final CI run, and Pages deployment result will be appended only after those
operations actually complete. No PR, merge, or deployment success is asserted in advance.
