# Independent audit: legacy prop-promotion gate

**Status: needs review.** This is a narrowly scoped code audit, not verification of the whole site, a strategy's profitability, or any real-world betting data.

## Finding: attestation does not change the estimators

In the [legacy prop engine at the audited commit](https://github.com/itchywonton558-del/Zencoryx3/blob/a8af2f99a1ca5e06d0de03d83d80e078141016d2/python/props_engine.py), `estimator_e1` and `estimator_e2` are both calculated from the same last-ten-game log; the module itself says they are not independent calibrated models. `scan_slate` nevertheless treats a caller-supplied `estimators_independent_validated: true` as satisfying the independence gate and continues using those very same estimators. Another caller-supplied boolean is treated as model validation. Those flags alone do not establish model independence or out-of-sample performance.

An isolated synthetic regression in `tests/test_919b03c4_gate_audit.py` supplies those flags and satisfies the other local conditions. The actual scanner returns a bet; the desired empty-bets assertion is marked expected-failure, so the problem stays visible without breaking CI. The source URLs and data in that test are synthetic; they are not verified market observations or picks. Reproduce with `python -m pytest tests/test_919b03c4_gate_audit.py -q -rx`.

**Reachability qualification:** [the legacy daily runner](https://github.com/itchywonton558-del/Zencoryx3/blob/a8af2f99a1ca5e06d0de03d83d80e078141016d2/python/run_daily.py) imports but does not call the scanner; it currently writes empty projection and bet arrays and explicitly blocks publication. This test does not demonstrate a published pick, an order, or a defect in any other engine. Repository search found no non-test calls to `scan_slate` at the audited commit. Do not infer that other pipelines are safe from this observation.

## Requested owner action

Before reusing this scanner for published bets or execution: hard-block promotion for these proxy estimators, and require independently implemented models with versioned artifacts and evidence of genuinely held-out, time-ordered validation. Validation provenance should be checked by the trusted engine, not established by a field in an input row. Replace the expected-failure test with a passing regression when repaired, and assess all other execution/publication paths separately. Put this item on Flagged for Review if the integration owner confirms the finding.

## Other decision constraints

- This sandbox cannot reach the official Kalshi, DraftKings, league, or public Pages hosts directly; no live market, official result, settlement, or page content is verified by this audit. GitHub is reachable; source links above refer to repository evidence, not proof of external facts.
- A demo private key was included in the conversation. Treat it as exposed; revoke/rotate it and remove reliance on it. It was not copied into this report or used by this audit.
- A 9-of-10 record is not sufficient evidence of positive expected value or skill. Live or simulated profitability and performance remain unverified by this audit; no order was submitted.

## Integration check

With the repository requirements installed, `python -m pytest tests/ python/tests -q` returned **694 passed, 3 skipped, 1 expected failure and 2 failed**. One failure reports a mismatch between the committed live console capture timestamp and the current captured market data. The other expects one verified NBA row from a fixture dated 2026-12-17 but receives zero; no root cause is asserted here. Both are outside this session's claimed files and have been referred to the respective owners. The site was not merged or redeployed on the strength of this run.
