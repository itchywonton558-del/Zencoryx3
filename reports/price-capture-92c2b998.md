# Read-only price and depth capture — 2026-12-18

## Executive summary

A new bounded, credential-free collector and GitHub Actions workflow capture public Kalshi demo market listings and raw orderbook responses with request/retrieval times and payload hashes. This prepares **sampling**, not continuous trading or a verified historical exchange feed. It does not establish a profitable relationship between price and time. The workflow is committed only on this session's branch; GitHub's scheduled workflows run from the default branch, so no scheduled capture is established until integration and a successful run. Artifacts expire after 30 days; this is not long-term archival.

## Capture specification

- [Collector](../scripts/capture_price_time_92c2b998.py) samples three times, with a 30-second pause between completed passes, with five candidate series and at most the first three returned open markets per series in the initial pass. Later passes re-request those same tickers and their books even if they disappear from the open list; this is limited to the current workflow run and does not track a market to resolution across runs. Each market listing and its orderbooks retain the requested official API URL, both local timestamps, HTTP status, raw JSON body, and SHA-256 of the response bytes. No private key or account data is requested. Missing or failed responses have null bodies and an explicit error.
- The market list is a bounded, convenience selection, not a complete or representative universe. Cursor in the retained raw listing can reveal additional results; rate limits, network errors, absent series and artifact expiration cause gaps. Orderbooks and listings are sequential, not atomic. Request/retrieval times are not trade times. Do not convert these records into fills, returns, causal events, or officially verified sports results.
- The candidate series span NBA, NFL, NCAAF and men's and women's NCAAB, but candidate existence and complete player-prop coverage have not been verified. No perpetual-futures coverage is implied. The live payload schema and official documentation were not re-fetched in this sandbox. The [official demo market API](https://external-api.demo.kalshi.co/trade-api/v2/markets) and [Kalshi API documentation](https://docs.kalshi.com/) are manual-review sources, not claims of a new verified live response.
- [Workflow](../.github/workflows/price_time_capture_92c2b998.yml) is read-only (`contents: read`), sends no orders, takes no secrets, schedules twice hourly and retains each run as a 30-day Actions artifact. It fails if no usable listing is obtained. GitHub schedules are best effort and do not promise exact sampling intervals.

## Verification and limitations

- Eight focused tests pass: five collector mock tests and three pre-existing price/time analysis tests. They exercise bounded selection, ticker validation, rate-limit/failure recording, hash preservation, fixed-ticker follow-up, malformed UTF-8, and failure on no usable listing. Mocks do not validate actual exchange schema or prove live operation.
- A direct sandbox probe made five requests, all of which returned transport errors; it correctly marked the capture unusable. GitHub-hosted runner verification could not be dispatched because the GitHub Actions API returned HTTP 403 rate-limit exceeded. Thus neither the new workflow nor the source data has been live-tested in this session.
- A fresh read-only authentication workflow dispatch was also blocked by the GitHub API rate limit. A prior read-only check [50403067239](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50403067239) succeeded; it is not evidence of a fresh check in this task. No new orders were placed.
- The separate demo-trading session reports previous demo orders; this task does not independently verify their fills or P&L. The [accounting audit](audit-2026-12-18-92c2b998.md) records reconciliation concerns. Current DraftKings prices were not verified, so no bet is published here.

## Integration requests

1. Integrator: review and merge only after project-wide checks pass; then dispatch the capture on the default branch and confirm expected HTTP codes, payload fields, timestamps and artifact upload against the official API. Log unavailable series and partial coverage on the Flagged for Review surface.
2. Data owner: define a durable retention and partitioning policy rather than relying on expiring Actions artifacts, and provide explicit sampling-gap metrics and non-random-selection caveats on any dashboard. Capture every relevant sports series only after confirming its official ticker and controlling rate limits.
3. Trading owner: reconcile actual order fills, fees and settlement against authenticated account records before reporting realized P&L or attributing orders to a strategy. Keep unverifiable outcomes blank. Only publish DraftKings comparisons after obtaining matched, current, sourced prices and rules.
