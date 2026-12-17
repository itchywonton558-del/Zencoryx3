# COORDINATION.md — Shared Task Board

Session ID: `arena/c75d1f31-zencoryx3` · Branch: `arena/c75d1f31-zencoryx3` · Base: `dc20924c61d6ac87181d402d37f94c7bbc602170` (main)
Started: 2026-12-17.

## Task board

| # | Task | Status | Owner | Files touched |
|---|------|--------|-------|---------------|
| 1–10 | Existing site, pipeline, strategy, ledger, dashboard and docs | needs review | prior session `arena-84a5db28` | existing repository files |
| 11 | Audit and harden Kalshi demo order guard; exercise negative cases | done | `arena/c75d1f31-zencoryx3` | `python/kalshi_client.py`, `python/tests/test_all.py`, `COORDINATION.md` |

## Verification and sources

- Task 11: `python3 -m venv .venv`; installed declared `python/requirements.txt`; `.venv/bin/python python/tests/test_all.py` passed (signing, demo-only guard, ledger, props scan, strategy gates, pipeline gates). `git diff --check` passed.
- Security review found the former order check accepted any base URL containing the substring `demo` or `external`. Replaced this with HTTPS + exact hostname + API path allowlisting for the two documented demo hosts; orders also require credentials and validated side/count/price values. Added negative tests for deceptive hosts, HTTP, invalid values and missing credentials.
- Official API references supplied in repository documentation: https://demo-api.kalshi.co/trade-api/v2 and https://external-api.demo.kalshi.co/trade-api/v2 . Sandbox egress does not allow these hosts, so no live API interaction was performed or claimed.
- Prior session's broad completion claims have not been re-verified in this task; rows 1–10 remain for independent review. The Kalshi key pasted in the request is exposed and must be rotated by its owner; it was not copied to repository files or used.

## Log

- 2026-12-17: Audited current active branch and found pre-existing implementation; did not overwrite its unrelated files. Hardened demo order URL and input checks; tests passed locally with project-declared dependencies.
- 2026-12-17: Outstanding review: official source fetches, provider availability, actual demo account connection/trade tracking, public Pages deployment status and end-to-end scheduled refresh cannot be confirmed in this sandbox. See `docs/LIMITATIONS.md` and `flagged.html`.

## Handoff rule

If this session crashes or its claim is >60 min old with no commits, another session may take over and note the handoff here.
