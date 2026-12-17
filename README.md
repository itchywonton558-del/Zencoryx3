# Zencoryx3 — Research-only strategy lab

**No verified picks, demonstrated edge or demo trades. Execution in the audited python/ client is disabled; the separate src/ pipeline remains unvalidated and must not receive credentials.**

- Site: https://itchywonton558-del.github.io/Zencoryx3/
- [Executive audit / evidence / test plan](docs/AUDIT-2026-12-17.md)
- [Coordination and deployment log](COORDINATION.md)
- [Public review register](https://itchywonton558-del.github.io/Zencoryx3/audit.html)
- [Northstar dashboard home](https://itchywonton558-del.github.io/Zencoryx3/)
- [Projection and gated bet pages](projection.html) · [Events](events.html) · [Strategies](strategies.html) · [Flagged review](review.html) · [Suggestions](suggestions.html)
- [Captured source-data page](official-data.html) — values are from a parallel session's capture and not independently re-fetched in this pass.

## Local checks

```sh
python -m venv .venv
.venv/bin/pip install -r python/requirements.txt pytest
.venv/bin/python -m pytest python/tests -q
.venv/bin/python python/site_check.py
```

`python/run_daily.py` performs an unauthenticated public demo snapshot attempt and writes fail-closed picks/status. It does not refresh official sports feeds or trade. GitHub Pages workflow runs tests, refreshes the snapshot and publishes only staged public assets. Scheduled at 23:00 UTC (07:00 Singapore), best effort. Browser polling every 15 seconds is separate from scheduled builds.

Credentials must never appear in files or browser code. The chat-exposed key must be rotated; its type does not match the official RSA-PSS starter inspected for this audit. No secret is needed for current workflows. Never interpret local mock tests or synthetic paper accounting as exchange authentication or profitable performance.

## Scheduled data refresh (session arena-745a368d)
`.github/workflows/data_refresh.yml` runs every 30 min on GitHub-hosted runners with **no exchange credentials**: NBA official results feed (two-source verified; currently blocked by the NBA CDN, see Flagged F-13), Kalshi public snapshot (`data/site/kalshi/`), and simulated paper trades (`python/kalshi_paper.py`, pre-registered spec `data/strategies/kalshi_jump_reversion_v2.json`). Commits use `[skip ci]`; the public site picks up new data on the next Pages deploy.

