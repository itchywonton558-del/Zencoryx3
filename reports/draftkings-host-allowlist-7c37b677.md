# DraftKings source-host classification — arena/7c37b677-zencoryx3

**Scope:** resolve the outstanding REQ-EE-1 false-negative in the legacy row-provenance auditor. This change only changes whether two explicitly recorded DraftKings sportsbook hosts pass the URL-host allowlist. It does **not** validate any odds, market identity, payload field, retrieval time, or current availability.

## Change

The allowlist now recognizes the two hosts already recorded in the repository's DraftKings capture/review trail:

- [DraftKings NBA sportsbook page](https://sportsbook.draftkings.com/leagues/basketball/nba)
- [DraftKings sportscontent endpoint](https://sportsbook-nash.draftkings.com/api/sportscontent/dkusva/v1/leagues/42648)

Both links are included for manual review; this session did not fetch either URL. No price or player-prop value was copied or modified. A row remains eligible for a bet only if the independent price, timestamp, market, settlement, and strategy gates pass.

Regression coverage classifies those HTTPS hosts as sourced, rejects lookalike attacker suffixes, and rejects HTTP. The source-host check does not establish that a linked page is official merely because it is reachable, nor does it imply that the captured values are fresh.

## Verification

- `python3 -m py_compile scripts/verify_session_83f3916d.py tests/test_session_83f3916d.py` — passed.
- `.venv/bin/pytest tests/test_session_83f3916d.py tests/test_site_secret_scan.py tests/test_tracked_credential_scan.py -q` — **13 passed**.
- `git diff --check` — passed.

## Limitations

The historical capture was recorded by an earlier session. This session did not independently fetch DraftKings, so the endpoint's current response, supported leagues, prices, and retrieval freshness remain unverified. Existing generated audit JSON/HTML are not regenerated in this scope; the integration owner should refresh or mark those artifacts historical after integrating this classifier change.