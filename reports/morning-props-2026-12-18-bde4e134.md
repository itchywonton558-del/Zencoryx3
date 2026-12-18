# League-aware morning props pass — session arena-bde4e134 (2026-12-18)

**Scope:** `scripts/morning_props_check.py`, `tests/test_morning_props_check.py`,
`.github/workflows/props_morning.yml` (new), and the regenerated projection documents
(`docs/data/game_logs.json`, `docs/data/props_9of10.json`, `data/site/props_9of10.json`,
`data/site/props_model_validation.json`, `data/site/props_passes.jsonl`).
Claim: `COORDINATION.md` § "Session arena-bde4e134" (B1).

No threshold, price, preregistration hash, or settlement rule was changed. Blank cells
stay blank and carry a reason; no value is inferred.

## Defects found on main before this change

| # | Defect | Evidence (verified this session) |
|---|---|---|
| 1 | The engine read **only** `data/game_logs/nba/*.jsonl`, so every non-NBA prop row was stamped `verdict: blank` with the reason *"no verified game logs for `<series>` in this repository (game logs cover NBA only)"*. That sentence is now false. | `load_game_logs()` globbed `nba` only (script line ~150). `data/game_logs/` holds five league directories with verified official logs: **nba** 10,185 rows, **ncaab_m** 49,216, **ncaab_w** 47,641, **nfl** 427, **ncaaf** 73. |
| 2 | **No workflow scheduled the engine**, so the two documents the props page reads went stale while the capture moved on: `docs/data/game_logs.json` was the 0-player file (`generated_at 2026-12-18T02:07:00Z`, `counts {players 0, games_rows 0}`) and `docs/data/props_9of10.json` was ~20 h old (`markets_scanned 8`) against a live capture carrying **32** prop markets (27 `KXNBAPTS` + 5 `KXNFLRECYDS`). | `grep -rn morning_props_check .github/` → empty; the only writer is this script. |
| 3 | The frozen S7 pre-registration was **not enforced**. It states `universe.start_date = "first verified slate after 2026-12-18"` and `universe.player_filter = "... a player listed OUT is refused"`, but the seal loop had neither guard — so a scheduled pass would have sealed the **2026-12-18** slate (and any OUT player) into the strategy's track record before its pre-registered start. | `prereg/S7_props_two_estimator.json` (frozen 2026-12-18T01:37:44Z, sha `30880318…`); no code read `start_date` or `availability == "Out"`. |
| 4 | `availability_for()` read the **NBA** injury report for a player of **any** league — an NFL or NCAAB player sharing an NBA surname would have been given a foreign injury status. | The function opened `data/injuries/nba/latest.json` unconditionally. |

## What changed

- **League-aware loader and mapping.** `load_game_logs()` reads every directory under
  `data/game_logs/` and tags each row with its league. `SERIES_STAT_SUFFIX` maps the
  prop series the capture probes to canonical stats (`KXNFLRECYDS→rec_yds`,
  `KXNFLPASSYDS→pass_yds`, `KXNFLRUSHYDS→rush_yds`, `KXNFLRECEPTIONS→rec`,
  `KXNCAAFRECYDS/PASSYDS/RUSHYDS/RECEPTIONS`, and the NBA/NCAAB `PTS/REB/AST/PRA/THREES`).
  `LEAGUE_STAT_FIELDS` holds each league's own field names (`ncaaf` `receiving_yards`/
  `receiving_tds`/`passing_yards`/`rushing_yards`/`receptions`; `nfl` `rec_yds`/`pass_yds`/
  `rush_yds`/`rec`; `ncaab` `points`/`rebounds`/`assists`/`three_made`). A missing field
  is `None` — never zero, never inferred.
- **League-scoped player resolution (fail-closed).** `build_index()` keeps a
  `(league_dir, norm_name)` index plus a per-name identity set (NBA `person_id`; NCAAB
  `(team, number)`; football `team`). `resolve_player()` matches exact-normalised names
  only, and for **NFL** also the `F.Last` abbreviation form **only when it is unique**.
  An ambiguous name, a cross-league name, or an unmapped stat returns `blank` with an
  explicit reason (`ambiguous…`, `no verified NFL game log for …`). Verified counts:
  NBA 596 names / 0 person_id collisions; NFL 299/299 alias keys unique (5 capture
  players resolve: `Matt Hibner→M.Hibner`, `Michael Pittman Jr.→M.Pittman`,
  `Rico Dowdle→R.Dowdle`, `Germie Bernard→G.Bernard`, `Josh Cuevas→J.Cuevas`);
  NCAAB 64 (men) / 110 (women) ambiguous names stay unmatched.
- **Football "played" rule.** `played(row, stat)` keeps the basketball rule
  (`minutes is not None and not did_not_play`) and for football counts a row only when
  that stat's field is present on it (a rushing row is not a receiving game).
- **Pre-registration gates (new, fail-closed).** `slate_before_prereg_start()` refuses any
  slide dated on/before the frozen `start_date` (strictly after 2026-12-18), and a player
  the official report lists `Out` is refused; both publish the reason and set
  `verdict: blank`. When the frozen date cannot be parsed, or the ticker carries no date,
  the slate is treated as ineligible.
- **League-scoped injury status.** `availability_for(player, league_dir)` consults only
  NBA's parsed report; any other league returns `None` (no status recorded) rather than a
  foreign match.
- **Accurate published copy.** `docs/data/game_logs.json` now carries
  `counts.log_rows_by_league`, `leagues_with_logs`, a corrected `source_note`, and each
  player row's `league`/`league_key`. `docs/data/props_9of10.json` adds
  `league_coverage`. The stale "game logs cover NBA only" sentence is gone.
- **Scheduled read-only workflow** `.github/workflows/props_morning.yml`
  (cron `23 12 * * *` + `workflow_dispatch`): runs the offline tests, the engine, a
  fail-closed validator (counts reconcile, every row source-linked or reason-bearing,
  no stale NBA-only reason, paper ledger chain verifies), the jsdom smoke for
  `props.html`, an append-only commit of only the regenerated documents (`[skip ci]`),
  then dispatches `pages.yml`. It contains **no `secrets.`**, no Kalshi key and no order
  path (only `github.token` to dispatch the deploy).

## Result on the committed capture (`docs/data/kalshi_sports.json` @ 2026-12-18T22:17:37Z)

| Quantity | Before | After |
|---|---|---|
| `docs/data/game_logs.json` players / game rows | 0 / 0 | **32 / 267** |
| `docs/data/props_9of10.json` markets scanned | 8 (stale) | **32** |
| NFL prop rows resolved against verified logs | 0 (blank, "NBA only") | **5, blank with the true reason** ("only 1 logged game(s) (need 10)") |
| `projection_publishable` | 0 | **0** (the 2026-12-18 slate is before the frozen S7 start; refused with the reason) |
| `nine_of_ten` | 0 | **4** (NBA; all blank — edge/disagreement/prereg gates) |
| Validation: scored / Brier vs base rate | 32 / 0.1864 vs 0.2344 | **13 / 0.2407 vs 0.2485** (13 NBA scored; 21 NFL skipped with "only 1 pre-game NFL game logs (need 5)") |
| S7 paper ledger entries | 0 | **0** (nothing sealed — correct: pre-registered start is after 2026-12-18) |

The five NFL receiving props (M.Hibner 40+, J.Cuevas 40+, R.Dowdle 40+, M.Pittman 60+,
G.Bernard 80+) each have one verified NFL log row in the four-game window, below the
`MIN_GAMES = 10` gate. They stay **blank and flagged** — accurate reasons now, not the
false "NBA only" claim.

## Verification performed

- `python -m pytest tests/test_morning_props_check.py -q` → **21 passed** (10 new tests:
  series mapping, per-league stat fields, football played-rule, multi-league loading,
  unique-alias resolution, cross-league/ambiguous refusal, no stale NBA-only reason,
  league-aware validation, prereg start-date gate + fail-closed, OUT/league-scoped
  injury status).
- Full suite `python -m pytest tests/ python/tests -q` → **714 passed, 3 skipped, 15 subtests**.
- `python -m pipeline.cli check-site` → ok: 29 data files parsed, 33 pages, 137 internal
  links, 0 secret hits, ledger chain ok, 10 preregs verified, `gate_honesty: true`.
- Row auditor (`scripts/verify_session_83f3916d.py::audit_rows`) → `missing: 0`.
- Workflow validator logic re-run locally against the fresh documents (passes).
- `node tools/smoke_pages.mjs props.html` → `props.html tables=2 rows=40` rendered cleanly.

## What this does NOT claim

- No new DraftKings price and no bet: `docs/data/picks.json` stays empty (F-06).
- No NFL/NCAAF value is computable yet: their verified log windows are 4 games (NFL) and
  1 game (NCAAF), below the 10-game gate. The engine now says so accurately.
- No NCAAB prop rows exist in the capture (`KXNCAABPTS` / `KXNCAAWBPTS` probe 404 in
  `series_status`); if they appear, the NCAAB-M 49,216-row and NCAAB-W 47,641-row logs
  make them computable.
- The frozen S7 prereg is unchanged (`sha 30880318…`); the engine now honours its
  `start_date` and OUT rule instead of silently ignoring them.

## Sources

- `data/game_logs/{nba,nfl,ncaaf,ncaab_m,ncaab_w}/*.jsonl` — official box scores, each row
  URL + payload SHA-256 (per-row `source_url`).
- `docs/data/kalshi_sports.json` — public Kalshi demo capture, provenance per request.
- `prereg/S7_props_two_estimator.json` — frozen S7 definition and hash.
- `data/injuries/nba/latest.json` — parsed official NBA injury report.
