# Execution-path audit — 2026-12-17

## Executive finding

**Do not interpret the checked-in performance report as evidence of profitable betting or place demo orders from this workflow as-is.** This is a source-code audit, not live verification. The checked-in `reports/trades.jsonl` and performance summaries are marked `SIMULATED`; their origins, inputs, fills, and resolution are not verified against Kalshi or official sports feeds here.

## Reproducible findings

| Finding | Evidence in repository | Impact | Safe remediation |
|---|---|---|---|
| Scheduled trade pass uses generated fixtures regardless of `data_mode`. | `src/paper/trader.py`, `run_pass`: always calls `fixtures.generate(...)` for past and today's rows; the adjacent comment says official feed in CI, but no official rows are loaded in this path. | Simulated signals and any resulting metrics cannot establish real-slate performance. `LIVE_DEMO` mode does not change this data source. | Block order submission unless the signal rows carry current provenance/source IDs and the production path consumes those rows. Keep fixture mode isolated as emulator-only. |
| Scheduled workflow's market endpoint defaults to local emulator URL and does not start an emulator. | `.github/workflows/daily.yml`: trader step does not pass `--base-url`; CLI default in `src/paper/trader.py` is `http://127.0.0.1:8099/trade-api/v2`; workflow has no emulator startup step. | The scheduled trader cannot reach a Kalshi demo service at that default. The shell `|| true` masks the failure, so a green workflow does not prove trading ran. | Fail the job visibly when a required stage fails; configure an explicit demo endpoint only after independently verifying endpoint/auth and data gates. Do not silently swallow execution errors. |
| Workflow does not set the environment variable names consumed by the CLI for key ID. | Workflow sets `KALSHI_ACCESS_KEY_ID`; CLI reads `KALSHI_KEY_ID`, then falls back to `secrets/kalshi_demo_key_id.txt`. | Unless that fallback file is intentionally available, authenticated trading fails before execution. | Align secret variable names; test with a non-secret presence check, never print or store secret contents. |
| Workflow says paper trading, but CLI supports `LIVE_DEMO` and order placement is not guarded by an explicit endpoint allowlist. | `src/paper/trader.py`: `--data-mode` accepts `LIVE_DEMO`; `execute()` calls `client.place_order`; workflow supplies key secrets but does not explicitly set mode or endpoint. | Configuration drift can cause authenticated orders to a non-emulator host if future defaults/overrides change. | Enforce a demo-host allowlist and explicit opt-in; add tests proving production hosts are rejected. Keep scheduled mode emulator-only until data and gate validation pass. |
| Runtime freshness gate failure is non-fatal to the scheduled workflow. | `.github/workflows/daily.yml`: `refresh_slate.py --allow-stale || true`, followed by backtest and trading. | A failed refresh can be followed by later stages using stale or fixture inputs; workflow success is not evidence freshness passed. | Persist gate result and require a positive machine-readable pass before any signal generation or order; fail closed. |
| Synthetic/demo settlement is conflated with actual account performance in shared trade reports. | `src/paper/trader.py` records `data_mode`; `src/paper/performance.py` aggregates all records overall and reports simulated mode separately. `reports/performance.json` contains simulated metrics. | Consumers may mistake simulation output for actual demo account fills or out-of-sample evidence. | Keep distinct report partitions; show provenance, execution environment, source snapshot IDs and settlement authority. Label fixture-derived metrics conspicuously; do not headline them as returns. |

## What was verified

- Read the scheduled workflow and trader CLI/run path, order execution path, and report aggregation implementation directly in the checked-out repository.
- Confirmed the mismatch between workflow variable `KALSHI_ACCESS_KEY_ID` and CLI lookup `KALSHI_KEY_ID` by text inspection.
- Confirmed default URL, lack of emulator startup in the workflow, and failure masking in workflow YAML by text inspection.
- No external Kalshi, NCAA, NBA, NFL, or DraftKings requests were made. No key was read, used, echoed, or changed. No demo orders were placed.
- This audit does **not** validate external official sources, credentials, fills, resolutions, or the checked-in return figures.

## Manual review / required gates

Before allowing any order call, require all of the following: (1) explicit demo hostname allowlist; (2) fresh official source records with source URL, retrieval timestamp, event/game identity, and immutable snapshot hash; (3) verified sportsbook quote with timestamp and market identity; (4) pre-registered frozen strategy; (5) all validation gates passing on leakage-free historical data; (6) available order-book quote/depth and bounded sizing; (7) no duplicate/idempotency collision; (8) immutable order acknowledgement and fill records; (9) official final-score settlement provenance; and (10) separate reporting of emulator, demo-account, and real-world measurements. Missing any gate must mean zero orders and a visible failure status.

## Source links / boundaries

This repository audit's claims point to checked-in paths above. No live source facts are asserted. Official references already catalogued in `data/sources.json` or site pages require retrieval and content verification in a network-enabled run; merely listing a URL is not evidence that its data was fetched. User-provided Kalshi API URLs are not treated as independently verified.
