# Archived site from earlier sessions (preserved, not maintained)

These pages and documents were published by the sessions that built `python/`, `src/`, `assets/`,
`data/`, `official_data/` and the root `*.html` pages of this repository. When this session's site
replaced them as the GitHub Pages entry point, they were archived here **verbatim**, together with
their own `assets/` so that every relative link inside this directory still resolves.

The earlier sessions' **root-level pages** (`index.html`, `dashboard.html`, `review.html`,
`audit.html`, `official-data.html`, `portfolio.html`, `strategy-register.html`, …) are still in the
repository root and still served beside this archive; the root `index.html` now redirects to the
current site, and the previous root home page is preserved as `index-legacy.html`.

These archived pages are kept for review, not as documentation of the current site:

- `index.html`, `picks.html`, `bet.html`, `projection.html`, `kalshi.html`, `injuries.html`,
  `results.html`, `leaderboard.html`, `ledger.html`, `flagged.html`, `suggestions.html`,
  `executive.html`, `questions.html`, `limitations.html` — their 14-page dashboard.
- `LIMITATIONS.md` (their `L-01`…`L-10` register), `AUDIT-2026-12-17.md`, `HYPOTHESIS.md`,
  `METHODOLOGY.md`, `EXECUTIVE_SUMMARY.md`, `QUESTIONS.md`, `SUGGESTIONS.md`.

Where these pages and the live site disagree, the live site wins: it is rebuilt from
`docs/data/*.json` by `pipeline/build/build_site.py` and checked by `python -m pipeline.cli
check-site` on every push. Their findings are not discarded — the open ones are carried on the
current **Flagged for Review** page and in Linear X24-37…X24-41.
