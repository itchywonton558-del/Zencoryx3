# Live Kalshi dashboard audit — arena-46bfe027 (2026-12-18, ~23:50 UTC)

Scope: verify the existing live Kalshi dashboard (`docs/live-sports.html`, `docs/kalshi.html`, `docs/live-console.html`) against the request. No product code edited.

## 1. Requirement coverage (what the page code implements)
| Requirement | Where | Status |
|---|---|---|
| Price-vs-time chart, selectable window | `docs/assets/js/live_sports.js` (window selector, seconds/minutes/hours wording) | implemented |
| Current price on y-axis | same | implemented |
| Liquidity: contracts resting at each price | same, "YES/NO depth (captured levels)" | implemented |
| Resolution yes/no | same, resolutions list | implemented |
| Jump markers ≥ $0.10 with API links | same, "Jumps ≥ $0.10" | implemented; links are API record links only, not verified human pages (page says so) |
| Staleness indicator | `ageLabel()` + dot turns `stale` after 45 min | implemented |

Page checks run on this tree (all passed): `node tools/assert_kalshi_tracker.mjs`, `node tools/smoke_pages.mjs` (36 pages rendered), `node tools/smoke_signal_desk.mjs` (11 pages), `python -m pipeline.cli check-site` (36 pages).

## 2. Freshness defect (main)
The capture is scheduled every 30 minutes (`.github/workflows/kalshi_sports.yml`: `cron: "*/30 * * * *"`). Observed scheduled runs on `main`:

| Run | Started (UTC) | Result |
|---|---|---|
| [50400001349](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50400001349) | 2026-12-18 22:17:04 | success |
| [50358478330](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50358478330) | 2026-12-18 18:15:51 | success |
| [50302120071](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50302120071) | 2026-12-18 13:10:27 | success |
| [50238133690](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50238133690) | 2026-12-18 06:12:36 | success |
| [50196474368](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50196474368) | 2026-12-18 00:53:58 | failure |
| [50161264969](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50161264969) | 2026-12-17 21:25:07 | failure |
| [50108698524](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50108698524) | 2026-12-17 17:03:06 | failure |
| [50034715206](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50034715206) | 2026-12-17 10:45:32 | success |

- 8 runs over 35.5 h; gaps 6.29, 4.37, 3.48, 5.31, 6.96, 5.09, 4.02 h (mean 5.08 h).
- A 30-minute cron would have produced about 71 runs in that span. Observed cadence is about 1/10 of intended.
- 3 of the last 8 scheduled runs failed. Their logs are not readable from this sandbox, so the cause is unknown.
- The committed capture on `main` (`docs/data/kalshi_sports.json`, generated 2026-12-18T22:17:37Z) is about 1.5 h old at audit time. The page's 45-minute stale threshold therefore shows "stale" for most of the day.
- Recent successful captures ran on other sessions' branches (e.g. [50404737736](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50404737736) on `arena/ba55a393-zencoryx3`) and did not update `main`.

Conclusion: the dashboard reports its staleness honestly, but the data it shows is not live. The limit is GitHub's scheduler, not the page.

## 3. Provenance (capture data)
- 193 provenance rows; 188 HTTP 200; 5 HTTP 404 on series that do not exist on the demo exchange: `KXNBATHREES`, `KXNFLRUSHYDS`, `KXNFLRECEPTIONS`, `KXNCAABPTS`, `KXNCAAWBPTS` (sources: the `provenance` rows in `docs/data/kalshi_sports.json`; the capture reports 12 of 17 series found).
- These 404s are recorded, not hidden. The page should show them as "series not on demo exchange" rather than as missing data (request R-LD-2 below).

## 4. Requests (owned files, not edited here)
- **R-LD-1 → owner of `.github/workflows/kalshi_sports.yml`:** scheduled cron is not delivering the 30-minute cadence. Options to evaluate: (a) keep the cron and add a dispatch from the existing `snapshot_watchdog.yml` when the last capture is older than 45 min; (b) document the realistic cadence on the page instead of "live". Do not claim live cadence until measured.
- **R-LD-2 → owner of `docs/assets/js/live_sports.js`:** show the 5 404 series as "not on the demo exchange" with their provenance row link.
- **R-LD-3 → owner of `docs/assets/js/live_sports.js`:** the 45-minute stale threshold should match the measured cadence, or show the measured gap next to the dot.

## 5. Limits of this audit
- Not verified: live Kalshi responses at audit time (the sandbox cannot reach `external-api.demo.kalshi.co`); all numbers come from the committed capture and the workflow run list.
- Not verified: the cause of the 3 failed scheduled runs (logs and artifacts are not readable from this sandbox).
- Delay cause: the measured gaps are observed behaviour. The GitHub documentation's schedule section was not read in full in this session (only the first chunk of https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows was checked), so this audit does not quote it as the cause.
- Official sources for endpoints: Kalshi API docs (https://docs.kalshi.com/) — not re-fetched in this session for the series list; the 404 status is taken from the committed provenance rows.
