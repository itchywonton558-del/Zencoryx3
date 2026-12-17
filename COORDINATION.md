# Coordination board

This repository is currently a minimal scaffold. Work is coordinated on the active Arena branch `arena/a6a39ddb-zencoryx3` (session `a6a39ddb`); no parallel task claims were present when this file was created. The repository is too small to split into non-overlapping task scopes, so this session owns the initial scaffold and integration.

| Task | Status | Owner | File scope |
|---|---|---|---|
| Initial repository review, evidence-first product/dashboard scaffold, validation and deployment setup | in progress | `a6a39ddb` | `COORDINATION.md`, `README.md`, `index.html`, `assets/**`, `.github/**` |

## Sources and verification log

- Not yet complete. External sports, market, and Kalshi values must not be represented as verified until they are checked against primary sources. This initial work will ship with no fabricated live values or picks.

## Irregularities / review items

- The repository initially contained only a short `README.md`; no application, tests, source registry, or coordination board existed.
- A Kalshi demo private key was included in the task message. It is intentionally not copied into repository files, commands, logs, or commits. Treat it as compromised and rotate/revoke it before use. Demo-only trading is not implemented until credentials can be securely provisioned outside client code.

## Handoff / completion

- Pending implementation and validation.
