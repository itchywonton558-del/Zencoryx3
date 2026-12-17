# Coordination task board

This repository was empty apart from `README.md` when this task was claimed. No other session claims were present.

| Task | Status | Owner/session | File scope |
|---|---|---|---|
| Establish a truthful initial dashboard, research/validation framework, source register, and review log | needs review | `arena/7bf9737c-zencoryx3` | `COORDINATION.md`, `README.md`, `index.html`, `assets/`, `pages/`, `scripts/`, `.github/workflows/` |

## Claim and constraints

- Claimed on 2026-12-17 after reading the repository root and confirming no prior `COORDINATION.md` existed.
- Current Arena branch is fixed as `arena/7bf9737c-zencoryx3`; work remains on that branch. No additional worktree/branch is created.
- This task will not use external connected apps or credentials. The user explicitly requested GitHub-only work for this session.
- No other session owner or file scope was listed at claim time.

## Verification and source log

- Initial repository review: only `README.md` existed; no application, tests, data, or scheduled jobs were present. `README.md` contained only the repository title. Verified locally at claim time.
- Implementation verification: `python3 scripts/check_site.py` passes for four HTML pages, all local links/fragments, and a source/reference link in every non-header data table row; `git diff --check` passes. External links are intentionally not fetched by the link checker.
- Official-source links in the dashboard are candidate research starting points only. They are not represented as checked or as supplying current data. External source access is not used in this session; any factual feed, live market, odds, stats, injury, or game result remains unverified until retrieved and validated from the source.
- Completed the initial static-site prototype and its documentation/review pages. The broader requested live system (official feed ingestion, model training, verified picks, schedule/injury/results pipeline, market chart streaming, trade execution, demo ledger, actual Pages deployment verification) is not implemented and remains blocked by missing feeds/backend/credentials and the source validation work.
- GitHub Pages was queried via GitHub API: public URL `https://itchywonton558-del.github.io/Zencoryx3/`, configured to publish from `main` root (legacy). Existing Pages build runs were successful before this change. The site URL and deploy status for this change must still be confirmed after merge.
- Attempted to switch Pages to Actions publishing, but GitHub returned HTTP 403 `Resource not accessible by integration`; no Pages setting was changed. The repository is left on its existing `main`-branch publishing configuration, and the workflow only checks local links. This deployment configuration limitation is flagged on `pages/flagged-review.html`.
- This task is marked `needs review` because source URLs and this change's deployment are not externally verified; corresponding limitations are published on `pages/flagged-review.html`.

## Irregularities / manual review

- The user pasted a Kalshi private signing key in chat. It has not been copied into repository files, commands, logs, or API requests. Treat it as exposed: revoke/rotate it in Kalshi and configure a replacement only in an approved secret manager before enabling any API activity.
- No Kalshi API key is available in the repository environment; no demo account calls, orders, or trade simulation can be represented as completed.
- There is no existing site, dataset, backend, database schema, deployment workflow, or verified connection configuration to extend. Static GitHub Pages can host a prototype, but cannot by itself perform live authenticated trading, persist trades, poll feeds, or schedule jobs.
- Requested scope spans multiple sports, official live feeds, modeling, validated strategies, interactive market charting, automated settlement, and deployment. The initial deliverable will clearly separate available design/research from unverified and unavailable live functions.
