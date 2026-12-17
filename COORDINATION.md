# COORDINATION.md — Shared Task Board

Session board for the Zencoryx3 project (sports-signal research + Kalshi demo trading + dashboard + GitHub Pages site).
All sessions read this file before starting, claim tasks by writing their session ID and file scope, and commit the claim immediately.

## Session registry

| Session ID | Branch | Status | Notes |
|---|---|---|---|
| `arena-1936f527` | `arena/1936f527-zencoryx3` (platform-fixed) | active | Sole session in this run. Platform constraint: this session may only work on its fixed branch `arena/1936f527-zencoryx3`; creating/switching to `session-<id>/<task>` branches is not permitted by the harness, so all claims below are file-scoped within this branch instead of branch-scoped. PR to `main` happens at the end from this branch. |

## Task board

Status values: `unclaimed` | `in progress` | `done` | `needs review` (needs review = published on the Flagged for Review page, does not block anything).

| ID | Task | Status | Owner | File scope | Notes |
|---|---|---|---|---|---|
| T01 | Repo scaffold, COORDINATION.md, gitignore, requirements | done | arena-1936f527 | README.md, requirements.txt, .gitignore, COORDINATION.md | Claimed 2026-12-17 |
| T02 | Kalshi demo API client (Ed25519 signing per official docs) + local demo-API emulator so trades run end-to-end offline | in progress | arena-1936f527 | src/kalshi/*, tests/test_kalshi* | Signing scheme verified vs docs.kalshi.com (timestamp+method+path, no query) |
| T03 | Data layer: schedule/standings/team-stats/injury/results/player-logs fetchers with provenance + freshness gates | unclaimed | — | src/data/*, data/* | Runs in CI (full network); sandbox ships verified sample fixtures |
| T04 | Strategy hypothesis doc + strategy implementations (value vs DraftKings price, 9-of-10 parlays, two-estimator disagreement, market-anchored prior, possessions×PPP totals, pinned home court, rest/travel, minutes redistribution, rho-priced parlays) | unclaimed | — | docs/HYPOTHESIS.md, src/strategy/* | |
| T05 | Validation gates + pre-registration freeze files + tamper-evident hash ledger | unclaimed | — | strategies/*, src/strategy/pre_registration.py, ledger/* | |
| T06 | Backtest harness + robustness critique (walk-forward, OOS, sensitivity, luck z-score) | unclaimed | — | src/strategy/backtest.py, docs/ROBUSTNESS.md | |
| T07 | Automated paper/simulated trade runner + portfolio performance tracking + trade categorization | unclaimed | — | src/paper/*, reports/* | Targets Kalshi demo API key 6a77cab2-a10a-41ff-a364-14c9a32fee8d |
| T08 | Live interactive dashboard (price charts w/ sec/min/hr axis, liquidity depth, event resolution, ≥$0.10 jump news links, topic grouping) | unclaimed | — | src/dashboard/* | |
| T09 | GitHub Pages site: landing + categorized subpages + tables with source links + Flagged for Review | unclaimed | — | site/*, scripts/build_site.* | |
| T10 | Scheduled jobs (Actions): slate refresh, injury PDF store+diff, ledger settle, gated rebuild | unclaimed | — | .github/workflows/* | |
| T11 | Line-by-line verification pass: every table row has official source link; unverified ⇒ blank + flagged | unclaimed | — | site/*, data/*, reports/* | |
| T12 | Final integration, PR to main, merge, confirm Pages deploy, record PR link here | unclaimed | — | COORDINATION.md | |

## Cross-session requests

_log requests to change files owned by another session here — do not edit them directly._

## Incident log

| Date | What happened | Resolution |
|---|---|---|
| 2026-12-17 | Sandbox outbound network allowlist blocks direct TLS to `external-api.demo.kalshi.co` / `demo-api.kalshi.co` (DNS resolves, connection reset). | Built API-compatible local emulator for in-sandbox execution; real signed client runs in GitHub Actions (full network) against the live demo API. Client signing verified against docs.kalshi.com via web_search. |
| 2026-12-17 | Repo had no content beyond README. | Session `arena-1936f527` scaffolded the full project on branch `arena/1936f527-zencoryx3`. |

## Sources & verification log

| Item | Official source | Verified |
|---|---|---|
| Kalshi Ed25519 request signing (timestamp+method+path, no query, ms timestamp, 30s tolerance) | https://docs.kalshi.com/getting_started/api_keys , https://docs.kalshi.com/getting_started/quick_start_authenticated_requests | yes (2026-12-17, via web_search of docs.kalshi.com) |
| Kalshi demo REST base URL `https://external-api.demo.kalshi.co/trade-api/v2` | user-provided + docs.kalshi.com | yes (docs reachable via search; direct TLS blocked in sandbox — see incident log) |

## Irregularities flagged

| Item | Why flagged | Where published |
|---|---|---|
| (updated during build) | | site: Flagged for Review |
