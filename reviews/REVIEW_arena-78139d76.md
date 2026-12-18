# Independent workflow-safety review — `arena/78139d76-zencoryx3`

**Date:** 2026-12-18 (UTC)  
**Scope:** Read-only static inspection of this repository's demo-trading workflow and relay execution path. This review did not inspect workflow run inputs/logs, deployment environment settings, or external account data.

## Executive summary

The repository currently contains an unsafe credential-input path and several order-boundary gaps that should be fixed before enabling unattended demo execution. The most important findings are:

1. `demo_cycle.yml` accepts a key ID and private-key field as `workflow_dispatch` inputs and maps them into the runner environment.
2. The relay's `execute` route has no request-authentication check. If deployed with demo trading enabled and credentials configured, a caller who can reach the route can trigger the strategy.
3. The executor records the portfolio-orders GET status but does not require HTTP 200 before relying on that response for idempotency and proceeding toward a POST.
4. The relay transport accepts `KALSHI_BASE_URL` from the environment without enforcing a demo-host allowlist before signing and sending requests.
5. The executor does not consult an out-of-sample or sample-size promotion gate before its order POST. A frozen signal and a positive quote edge are not proof of profitability.

A separate repository-consistency check found that `flagged.html` says there are no settled trades, while the checked-in demo summary—timestamped 2026-12-17 22:31 UTC—records four settled trades and still reports an insufficient 4/200 sample. This is a stale-page discrepancy, **not** independent verification of the demo account or a profitability claim.

## Findings

| ID | Severity | Finding | Evidence for manual review |
|---|---|---|---|
| SEC-01 | High | Credential-shaped fields are accepted as workflow-dispatch inputs and mapped to runner environment variables. Do not use this path for a long-lived key. This review did not inspect any run values. | [Input declarations](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/demo_cycle.yml#L25-L42) · [Environment mapping and live-mode switch](https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/demo_cycle.yml#L83-L109) |
| SEC-02 | High | The `execute` route invokes the order engine without a relay-token check. The README explicitly lists the route as unauthenticated. Impact is conditional on deployment and demo-trading configuration; deployment reachability was not tested. | [Route](https://github.com/itchywonton558-del/Zencoryx3/blob/main/relay/api/demo.js#L67-L74) · [Endpoint auth table](https://github.com/itchywonton558-del/Zencoryx3/blob/main/relay/README.md#L11-L18) |
| SEC-03 | High | The orders-list response status is recorded, but no status guard is applied before the idempotency check and order POST. A non-200 response that returns normally can leave the ID set empty and allow a duplicate submission. | [Orders read/status](https://github.com/itchywonton558-del/Zencoryx3/blob/main/relay/execute.js#L125-L127) · [Idempotency and POST path](https://github.com/itchywonton558-del/Zencoryx3/blob/main/relay/execute.js#L154-L207) |
| SEC-04 | High | `KALSHI_BASE_URL` can replace the demo default, but the request transport does not validate the resulting hostname before signing and sending. This is a configuration hazard; no claim is made about the currently deployed value. | [Base URL and request transport](https://github.com/itchywonton558-del/Zencoryx3/blob/main/relay/api/_lib.js#L13-L14) · [Signed fetch](https://github.com/itchywonton558-del/Zencoryx3/blob/main/relay/api/_lib.js#L79-L95) · [Documented demo expectation](https://github.com/itchywonton558-del/Zencoryx3/blob/main/relay/README.md#L20-L28) |
| STRAT-01 | Medium | The order path applies a live quote-edge threshold and account/size checks, but it does not enforce minimum settled sample, out-of-sample performance, calibration, or a promotion decision before POST. The frozen preregistration does not itself certify a profitable strategy. | [Runtime gates and order path](https://github.com/itchywonton558-del/Zencoryx3/blob/main/relay/execute.js#L94-L127) · [Signal-to-order path](https://github.com/itchywonton558-del/Zencoryx3/blob/main/relay/execute.js#L177-L207) · [Frozen strategy spec](https://github.com/itchywonton558-del/Zencoryx3/blob/main/strategies/demo_lab/xvenue_ml_v1.json#L10-L36) |
| SITE-01 | Low | The static Flagged page says “No settled trades,” but the repository summary says `settled_total=4` and `gate_status=insufficient sample (4/200)` at 2026-12-17 22:31 UTC. Refresh the page from the sourced artifact while retaining the small-sample warning; the artifact was not re-fetched from Kalshi in this audit. | [Flagged row F-06](https://github.com/itchywonton558-del/Zencoryx3/blob/main/flagged.html#L18) · [Timestamped summary fields](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/demo/summary.json#L19-L31) · [Settled count](https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/demo/summary.json#L43-L62) |

## Recommended remediation

1. **Credential safety:** remove the `key_id` and `private_key` dispatch inputs from `demo_cycle.yml`. Do not reuse the credential pasted in the conversation; treat it as compromised and rotate/revoke it at the exchange. Only a newly issued key should be stored as a GitHub Actions secret or a protected deployment secret. No key was copied, read from the environment, or used in this session.
2. **Execution authorization:** require a server-side authorization check for `execute`; consider making the route POST-only and dry-run by default. CORS is not an authentication boundary.
3. **Fail-closed idempotency:** refuse to order unless the authenticated open-orders request succeeds and returns a valid order list; verify the generated client-order ID against that list before posting.
4. **Demo-only transport:** parse and validate the destination hostname against an explicit allowlist of the two approved demo hosts before signing any request. Refuse all other hosts.
5. **Strategy qualification:** enforce preregistered minimum sample, genuinely held-out evaluation, uncertainty/calibration, fee-adjusted net return, and robustness gates at the order boundary. Keep a separate explicit `experimental demo` mode if exploratory fills are desired; do not label those trades as a validated strategy or publish them as picks.
6. **Site accuracy:** regenerate the Flagged page from current timestamped artifacts and state which metrics are internal snapshots versus independently verified exchange records.

## Coordination requests

These findings are in files already owned or scoped by other sessions. In accordance with `COORDINATION.md`, this session did not edit those workflows, relay files, tests, or shared site pages. Requests for the integration/owning session are recorded in the session's coordination log: remove dispatch credentials, authenticate the execute route, fail closed on an unsuccessful order-list lookup, add a demo-host allowlist, enforce a strategy promotion gate, and refresh F-06 with its source artifact.

## Verification and limits

- `python3 tools/audit_78139d76.py --self-test` — passed using in-memory fixtures only.
- `python3 tools/audit_78139d76.py` — scanned 23 workflow files and reported five code findings (SEC-01…SEC-04, STRAT-01). SITE-01 is a separate manual repository-consistency check. The script prints only source paths, line numbers, and finding metadata; it does not read credentials or inspect workflow-run inputs.
- `node --test relay/tests/engine.test.js` — 15 passed.
- `python3 -m pytest -q tests python/tests` — not run because `pytest` is not installed in this environment; dependencies were not installed during this GitHub-only review.
- `git diff --check` — passed.
- No order was placed and no workflow was dispatched. Only the GitHub repository and GitHub API were used; no exchange, sports-data or DraftKings service, Vercel, Supabase, Linear, Notion, or Google service was contacted.
- No official sports, odds, injury, settlement, or API-documentation fact is verified by this report. All evidence links above are GitHub source/artifact links for manual review. The checked-in demo summary is a repository artifact, not an externally re-fetched account statement.
- The audit is a limited static check, not a complete penetration test or proof of current deployment behavior. External documentation and deployed environment values remain unverified.
