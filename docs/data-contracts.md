# Data contracts and provenance

## Evidence rule

A value is usable only when its record carries an exact official source URL, retrieval time, source revision time when applicable, content SHA-256, source/game/player identifiers, and a verification status. A source link in `data/site/signal-desk/official_sources.json` is only a **discovery link** until its exact page or payload has been fetched and archived. No current sports or sportsbook facts are embedded in this repository.

The site distinguishes:

- **Projection:** analysis that may be shown with its data freshness and uncertainty.
- **Bet:** a separately gated recommendation. No projection is silently promoted to a bet.

Missing, stale, contradictory, or unverified values are blank/unknown and block dependent picks. Do not infer a player is active, infer a score, geocode a venue from memory, or fill missing odds.

## Canonical files

- `data/site/signal-desk/official_sources.json` — source registry, with verification/access state.
- `data/site/signal-desk/requirements.json` — feed coverage and publication gates.
- `data/site/signal-desk/snapshot_manifest.json` — required rolling-slate snapshot families/scopes; it is currently empty and blocks any refresh/build. Every row points to one or more official-site discovery links.
- `data/game_results.csv` — one row per official game ID, including date, teams, final score, period/quarter breakdown, source URL, retrieval time, payload hash, and verification status. The CSV currently contains only its header.
- `data/player_game_logs.csv` — player/event/opponent/stat rows. Minutes or snaps, points, rebounds, and assists are blank unless the official source reports them. Currently header-only.
- `data/injury_reports.csv` — player/team status, report revision time, retrieval time, archived PDF path/hash, previous report hash, status diff, source URL. Currently header-only.
- `data/arena_coordinates.csv` — venue coordinates only when the exact venue and official source are verified. Currently header-only.
- `data/site/signal-desk/picks.json` — empty, blocked publication state; separate from the existing main-site `data/site/picks.json` output.
- `data/ledger/picks.jsonl` and `data/ledger/settlements.jsonl` — append-only, hash-chained records. Both are empty.

## Official game results

Use a stable official game ID, not a team-name/date guess. Keep one current row per game in the analytical table; preserve every original source payload and any correction as a separate immutable revision. Store each team's final score and the source's reported period/quarter scores. Some NCAA men's games are reported by halves rather than quarters; keep the source's actual period structure and do not manufacture quarter scores. A final is eligible for settlement only when the source marks the game final and its source hash is archived.

## Injury PDFs and revisions

For each official report, retain the original PDF bytes under a date/league/team path outside the public Pages bundle when access/licensing or privacy requires it. Record both the source's revision time and the time retrieved; compute SHA-256; extract text with a versioned parser; diff consecutive reports; retain the prior hash and a status-change record. If the report is unavailable or extraction changes, flag it for review and block dependent picks. No injury documents have been downloaded or archived in this session.

## Player logs and rotations

Keep player, team, opponent, event ID, date, official box-score link, minutes/snaps, and points/rebounds/assists where reported. Store rows for every player on an official injury report and every player used by a candidate signal. For basketball, calculate top-eight minutes shares over a specified prior-only window and explicit replacement shares for absent players. For football, use a separate snap/opportunity-share model. Report window, sample count, and missing games; never treat a missing log as zero production.

## Markets and prices

Every quote must include sportsbook/exchange, jurisdiction, event/market/player ID, exact line, both sides' price, retrieval time, line/rules version, and source hash. For parlays, preserve the quoted payout and all leg definitions. Kalshi order books store each side, price, contracts available at that price, and observation timestamp. A `$0.10` jump means ten cents in contract price, but a detected move does not identify its cause. Link any contemporaneous report separately and label it "possible context; causality unproven".

## Freshness and rebuild order

A slate rebuild is permitted only after all required official schedules, standings/team statistics, result feeds, and injury reports pass provenance and freshness checks. Re-read traditional, opponent, and advanced team-stat inputs as separate source snapshots. Compute rest, back-to-back, and 3-in-4 from the official schedule. Add travel only from a sourced arena-coordinate table. Rebuild projections after the inputs pass; publish bets only after the strategy-specific OOS, price, uncertainty, rotation, and settlement gates pass.

## Manual review points

The current links do not establish exact API endpoints, legal access, rate limits, completeness, source revision semantics, or retention rights. Exact NCAA injury-report sources, venue coordinates, DraftKings line access, final-score feeds, quarter/period score fields, and Kalshi market-specific settlement rules remain unresolved. See `docs/limitations.md` and the site's **Flagged for Review** page.
