# Site and decision-quality suggestions

1. Keep **Projection** and **Bet** permanently separate in navigation, URLs, exports, and APIs. Add a visible gate status and timestamp to each.
2. Make estimator disagreement the headline; show signed and absolute differences, both individual estimates, and the optional market-weighted blend beneath.
3. Put `Rotation / availability` in the picks table as its own column, with source report revision/retrieval time and explicit unknown state.
4. For parlays, show measured rho, pair sample size, shrinkage, rho-adjusted joint price, naive-product price, actual quote, and uncertainty side by side.
5. Make event price charts filterable by seconds/minutes/hours and display the order-book depth table at each price level. Retain raw snapshots centrally with source timestamps and hashes.
6. Flag moves of at least $0.10 without implying a cause; allow only separately verified contemporaneous sources as possible context.
7. Show injury report revision time and retrieval time in a banner; expose PDF hashes and consecutive status diffs.
8. Show official score/settlement stamp, source link, and correction history for every result; never settle from an unverified score.
9. Display rest, back-to-back, 3-in-4, and sourced travel distance next to each projection, with the schedule/venue source.
10. Make every metric drillable to its raw source row and calculation version; keep method version, data freshness, and missingness visible.
11. Leaderboard by risk-adjusted out-of-sample evidence (sample size, lower ROI bound, log loss, calibration, drawdown, CLV, exposure, and luck z-score), not raw win rate or short-run profit.
12. Keep a **Flagged for Review** page with owner, source links, status, date, failed gate, and resolution evidence; do not remove a flag without retaining its audit trail.

These are design suggestions, not results from live users or measured usability research.
