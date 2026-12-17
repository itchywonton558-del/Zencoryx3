# Repository verification audit — session 3c2705ad

Date: 2026-12-17 (UTC). Scope: read-only validation of the checked-out `main` snapshot at `74a28f4`; no source-code changes and no trades/API calls.

## Executed checks

| Check | Result | Evidence |
|---|---|---|
| Python test suite | PASS, 445 tests | `pytest tests/ python/tests -q` in an ignored local virtual environment; 47.56 seconds. |
| Pipeline/site validation | PASS | `python -m pipeline.cli check-site`: 25 pages, 19 data files parsed, 93 internal links, 18 data links, zero secret-scan hits, ledger valid (23 entries; head `d09a5b2589e1ac58`), 7 preregistrations verified, gate honesty true. |
| Node site validation | PASS | `node scripts/check-site.mjs`: 22 pages, local links/assets, JSON fixtures and credential scan. |
| Whitespace validation | PASS | `git diff --check` clean. |

The pipeline check refreshed `artifacts/site_check.json`; its changed counts and timestamp correspond to the successful check above.

## Findings / limits

- This was a repository-level verification, not proof of live-market profitability or live/demo API connectivity. No orders were submitted and no account credentials were accessed. The repository's existing coordination record documents that the private key pasted in conversation must be rotated and that new authenticated demo orders depend on securely provisioned secrets. Do not reuse the exposed key.
- No sports lines or picks were independently re-verified against official sources in this session. The existing fail-closed source and pick limitations remain in force; test success must not be represented as strategy validation.
- No external services other than GitHub were used. All unverified market/account claims remain unverified.

## Reproduction

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt pytest
.venv/bin/pytest tests/ python/tests -q
python -m pipeline.cli check-site
node scripts/check-site.mjs
git diff --check
```
