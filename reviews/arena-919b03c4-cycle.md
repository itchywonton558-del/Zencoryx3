# Cross-venue demo strategy: dry-run review

## Result

A GitHub Actions [dry run](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50403218825) of the existing `XVENUE_ML_v1` engine completed on 2026-12-18. The [recorded run output](../data/demo_exec/cycle_xvenue_dry_2026-12-18T2238Z.json) reports `dry_run: true`, `signal_present: false`, `ordered: null`, and `no_qualifying_signal`. One DraftKings render was not parsed. No order was submitted by this dry run, and no follow-on live cycle was run: a passing workflow is not a qualifying signal or evidence of profitability.

The reported DraftKings prices and game associations in that artifact have **not** been independently verified against the [official DraftKings page](https://sportsbook.draftkings.com/leagues/football/ncaaf); they are parser output via an intermediary and must not be treated as verified picks. Kalshi data in the run is attributed to the [demo REST API](https://external-api.demo.kalshi.co/trade-api/v2); account-derived calculations have not been independently audited. Local sandbox egress prevents direct verification of both sites.

## Important gate limitation for owner review

The [engine](../relay/execute.js) asks for `/portfolio/positions` under response key `positions`, and `fetchAllPages` defaults a missing key to an empty array. That means an unexpected response shape could be interpreted as zero open contracts instead of blocking the account cap. The observed output's `open_contracts: 0` is therefore **not independent proof** that no positions exist. Compare the actual signed response schema with the [official positions documentation](https://docs.kalshi.com/api-reference/portfolio/get-positions), handle valid current fields, and fail closed on missing or malformed arrays before treating the cap as verified. No account response body or credentials were stored by this review.

## Decision constraints

This run concerns game moneylines, not the requested 9-of-10 player props. It does not establish expected profit, statistical skill, or reliable settlement; no picks were published. The broader project still requires verified fresh player logs, DraftKings prop prices, independent estimators and out-of-sample validation, among other gates. The local full suite remains red as recorded in `COORDINATION.md`; no integration merge was attempted.
