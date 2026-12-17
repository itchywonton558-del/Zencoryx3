# Methodology (design and current implementation boundary)

## Daily sports scan

Desired coverage: NBA, NFL, NCAA football, NCAA men's basketball, NCAA women's basketball. The current `python/run_daily.py` reads local JSON files under `data/inputs/`; it does not fetch schedules, standings, official team-stat pages, injury reports or DraftKings odds. Inputs are empty and there is no verified daily slate. The scheduled Action cannot create missing sources. Do not treat the intended flow below as operational.

The proposed source contract requires raw artifacts with source URL, retrieval/revision timestamps, hash, parser version and league/event identifiers. Freshness/provenance gates must block rebuilds on missing schedule, standings, traditional/opponent/advanced stats, injury snapshots or market price evidence. The current helper has been tightened to fail closed on missing/invalid manifests, but there is still no official-source adapter or refresh job.

## Projection and bet surfaces

Projection should show source-backed model outputs and uncertainty, separated from bet recommendations. Bet publication should additionally require an exact current offer, fees, eligible market, frozen strategy, genuinely independent estimators, fresh source snapshots, validated uncertainty and risk gates. Current E1/E2 functions share the same player log and are explicitly not independent. Inherited props scan cannot support a published pick until a validated upstream model/data path is supplied.

## Injury, minutes and game flow requirements

Archive every injury report PDF with source, revision time, retrieval time and content hash; diff consecutive reports for status changes. Capture per-player game logs (minutes, points, rebounds, assists, opponent), at minimum for players listed on an injury report. Derive top-eight minute shares and replacement shares from sourced histories. Derive rest, B2B and 3-in-4 from official schedules; attach travel distance only from a sourced arena coordinate table. Display the report revision and retrieval timestamps on the injury page.

Store one result record per game: date, teams, final score, quarter scores, official source, retrieval timestamp and finality/correction state. Settlement must wait for official final scores and preserve a visible settlement stamp. No such feed or populated result archive currently exists.

## Kalshi and portfolio

The inherited client uses process environment variables rather than browser code for credentials, but its API details and live responses were not verified in this session. The static dashboard makes unauthenticated requests directly to a candidate demo API and falls back to a local snapshot; both remain unverified. The order method is intentionally fail-closed pending official request-schema, contract mapping, idempotency and risk-control review. No order was placed.

A future paper environment needs strict demo-host allowlisting, server-side secret handling, idempotent intent/fill reconciliation, limits, kill switch, immutable audit, exact fee handling and account reconciliation. GitHub Pages cannot provide secrets or a persistent backend.

## Strategy evaluation

See `docs/validation-protocol.md` for preregistration, chronological out-of-sample testing, baselines, multiple-search correction, uncertainty and robustness. Current calculations do not prove edge or remove luck. Rho must be estimated from aligned paired outcomes; two-leg covariance may be bounded by Bernoulli constraints, but 3+ leg dependence needs a validated joint distribution.
