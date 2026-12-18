# Open Questions — Information Needed Before Any Decision

> No decision should be made on unverified data. Each item below states what
> is missing, why it matters, and how to discover it. Owner input is **not**
> required for the system to run — items are auto-flagged until resolved.

## Q1. DraftKings odds — official feed?
- **Missing:** A documented, licensed DraftKings odds feed (API or export).
- **Why:** Edge = model prob − implied prob. Without a sourced price, every
  edge is unverified and picks must stay blank.
- **Discover:** Request DraftKings affiliate/data API; interim: sourced daily
  snapshot (screenshot/CSV with timestamp + URL) stored in `data/dk_snapshots/`.
- **Status:** UNVERIFIED — DraftKings columns blank until sourced.

## Q2. Kalshi demo account — key rotation + permissions?
- **Missing:** Confirmation the pasted Ed25519 key is rotated; demo account
  balance/position limits; whether demo fills are realistic (queue position).
- **Why:** Paper-trade P&L is meaningless if fills are unrealistic.
- **Discover:** Rotate key in Kalshi demo settings; record limits in
  `data/kalshi_account.json` via `GET /portfolio/balance` in live mode.
- **Status:** BLOCKED — key pasted in chat must be rotated (see LIMITATIONS L-02).

## Q3. NCAA (NCAAB M/W, NCAAF) — official stats source of record?
- **Missing:** Single source of record for schedule/results/stats (NCAA.com vs
  Sports-Reference). They occasionally disagree on dates/times.
- **Why:** Settlement + provenance gates need one authority.
- **Discover:** Cross-check 20 games NCAA.com vs Sports-Reference; log diffs
  in Flagged page; pick winner as source of record.
- **Status:** UNVERIFIED — both listed; conflicts flagged.

## Q4. NFL player props — official game logs?
- **Missing:** Official per-play/player game logs for NFL props (NFL.com stats
  vs Next Gen Stats). Player-prop lines need snap counts.
- **Why:** 9/10 clear-rate needs reliable game logs.
- **Discover:** Validate NFL.com player stats page against official NFL
  gamebooks for 5 players; record source in fetchers.
- **Status:** UNVERIFIED.

## Q5. Injury report — revision cadence per league?
- **Missing:** Confirmed revision times (NBA ~1:30pm ET, NFL Wed/Thu/Fri, NCAA varies).
- **Why:** Banner must show revision + retrieval time; stale reports must gate rebuild.
- **Discover:** Fetch each league PDF for 7 days, record `Last-Modified` / revision stamp.
- **Status:** PARTIAL — NBA/NFL cadence documented; NCAA cadence unverified.

## Q6. Kalshi sports markets — which series/tickers?
- **Missing:** Exact Kalshi event series for NBA/NFL/NCAA player props (if any)
  vs game-winner markets. Canvas trending events ≠ prop markets.
- **Why:** Strategy S3 (momentum-jump) needs the right tickers.
- **Discover:** `GET /events` + `GET /markets?series_ticker=...` in live mode;
  record tickers in `data/kalshi_markets.json`.
- **Status:** UNVERIFIED — dashboard groups by topic generically until tickers confirmed.

## Q7. Bankroll / stake sizing?
- **Missing:** Bankroll, max stake per bet, max daily exposure, Kelly fraction cap.
- **Why:** Leaderboard ROI needs a stake rule to be comparable.
- **Discover:** Default in code: flat 1 unit, Kelly capped at 25% — confirm or change in pre-registration.
- **Status:** DEFAULT APPLIED — flagged for owner review, not blocking paper trades.

## Q8. Settlement authority for props?
- **Missing:** Who settles player props (DraftKings official stats vs NBA/NFL official)?
  DNP / void rules?
- **Why:** Ledger settlement must match the book's rule exactly.
- **Discover:** DraftKings rules page per sport; encode void rule in pre-registration.
- **Status:** UNVERIFIED — default: official league stats, DNP = void (no action).

## Q9. Connected tools (Vercel/Supabase/Linear/Notion/Google) — in scope?
- **Missing:** Whether to wire Supabase (ledger store), Vercel (dashboard host),
  Linear (task tracking) in addition to GitHub Pages.
- **Why:** User asked to build on the full suite but also said "use only github
  for these sessions" — contradictory. Current build: GitHub only.
- **Discover:** Owner confirms scope after reviewing LIMITATIONS.md.
- **Status:** DEFERRED — GitHub-only build; connectors listed as future work.

## Q10. Real-money readiness criteria?
- **Missing:** Minimum paper-trade sample (e.g., 200 bets), min ROI, max drawdown,
  min log-loss improvement before real money is discussed.
- **Why:** Prevents premature real-money decisions on small samples.
- **Discover:** Defaults in validation gates (see STRATEGY_HYPOTHESIS.md §5).
- **Status:** DEFAULT APPLIED — flagged for owner review.

## Q11. Scheduled workflows — is the repo setting blocking them?

The Actions API shows **0** `schedule`-event runs in the repository's entire history (431 runs
checked 2026-12-17T04:03Z) although three workflows carry active crons. This session cannot read
repository settings (HTTP 403 on the settings API). *Needed:* open Settings → Actions → General
and confirm scheduled workflows are permitted, then watch for a `schedule` run after the next
cron boundary. Until then only push-triggered refreshes (the snapshot watchdog) keep data fresh.

## Q12. Cadence when merges stop?

`snapshot_watchdog.yml` fires on push to `main`. During active development that approximates the
intended 30-minute cadence; overnight it does not. *Needed:* either a working scheduler (Q11) or
an external trigger (a calendar-based webhook, or the owner dispatching `data_refresh.yml`
manually). The frozen jump-reversion spec's ≤35-minute pair window means any gap >35 min is
wasted for entry detection.

## Q13. Re-register the jump threshold, or keep v2 untouched?

v2 (≥10¢ in ≤35 min) produced 0 entries in its first valid pair (max observed |Δ| 6¢). Tuning
the threshold on this same data would be overfitting. *Needed:* a decision — (a) keep v2 frozen
and wait for enough pairs, or (b) pre-register a v3 with a smaller threshold/best-quote
definition **before** any v3 bet, evaluated only on data captured after the freeze. The project
rule (freeze before first bet) applies either way.

## Q14. Who owns the demo-execution workflow dispatch cadence?

A "Demo trades (Kalshi demo exchange)" workflow was observed dispatching at 03:53Z under session
`arena-ad1e66d8` (D1–D4). *Needed:* confirmation of its fill policy, order sizes, and whether its
results will land in the shared portfolio/performance surfaces so they are not double-counted
against the paper-trading numbers reported here.

## Q16. NFL and NCAA game logs: which collector extends first?

The props engine already emits blank+flagged rows for KXNFL*/KXNCAAF*/KXNCAAB*/KXNCAAWB* prop
markets (8 NFL receiving-yards props on the 01:44Z capture) because this repo has **no verified
game logs** for those leagues. *Needed:* a decision on the source order (official NFL box scores
at nfl.com vs NCAA official pages at ncaa.com) and one runner cycle per source to measure what
the pages actually return to GitHub runners (cf. `data/verification/runner_sources_probe.json`).
The engine needs no code change when the logs land. (Numbering note: the site's
questions page carries its own Q15 — flagged-queue review ownership — so this session's
additions start at Q16 on both surfaces.)

## Q17. Confirm the price-context gate policy for in-game quotes.

The 2026-12-17 slate exposed the problem: props captured after tip carry LIVE prices that no
pre-game model can beat. The engine now refuses any quote whose `occurrence_datetime` has
passed and publishes the refusal reason. *Needed:* confirmation that (a) the morning pass should
run pre-game only, and (b) in-game trading (if ever wanted) is a separate, separately
pre-registered strategy — not a silent extension of S7.

## Q18. Promotion-gate accounting: which ledger counts toward 200 settlements?

S7's paper ledger (`data/paper/props_edge_ledger.jsonl`), the marketlab replay (263 graded
RECORDED-REPLAY rows) and the demo account (2 settled DEMO orders) are three different data
classes. *Needed:* a ruling that the promotion gate counts only hash-chained paper settlements
from pre-registered strategies (my assumption in `reports/strategy_lab_531ef79b.md` §6), so a
replay's graded rows cannot be mistaken for a track record.
## 2026-12-17 — Morning props run (arena-4a4ab24f)

- **Q-91 (unknown):** Does Gafford's +4.08 luck z regress mid-game or persist? The surge (2.09 →
  3.10 S+B mean) is outside noise per the frozen z; the model refuses to extrapolate it.
- **Q-92 (unknown):** Is Flagg's 4+ STOCK at 33¢ a market mistake or private injury/rotation info?
  Edge +12.4¢ is large enough to be suspicious; the DAL report is pending and no bid side exists to
  test the market's conviction.
- **Q-93 (known):** Why zero bets — the numbers didn't beat the price after the gates, or no prices?
  Answer: prices existed (7 quoted asks), the largest gap (Flagg 4+ STOCK) fails rotation + luck
  sample gates; everything else fails edge or disagreement first. The veto is working as
  pre-registered, not starved of data.
- **Q-94 (open):** How much of Avdija's 9/10 at 20+ PTS survives POR's five-man absences? His one
  miss was a 15:04 game; the replacement-minutes model is unquantified pending the 5:00 PM report.


---

## Status updates & new questions — 2026-12-18T23:55Z (`arena-1b496f4e`)

### Earlier questions updated by observed `2026-12-18` evidence
- **Q1 (DraftKings odds feed):** *IN FLIGHT* — open PR `#206` (`arena/1242aca9-zencoryx3`) proposes a provenance-verified 5-league DK capture feed (`dk_capture.yml`, `data/dk/*`). On `main`, `morning_props.json` still records `dk_odds_captured: false` (`IRR-DK-ODDS`).
- **Q2 (Kalshi demo auth & rotation):** *PARTIAL (auth resolved, rotation open)* — signed read auth is verified `HTTP 200` on `main` (`data/demo/probe.json`, balance `$4,982.2201`, `14` exchange positions at `2026-12-18T23:42:26Z`). Owner confirmation that the chat-pasted key (`X24-37` / F-03) was rotated remains **OPEN**.
- **Q3 / Q4 / Q16 (5-league game logs):** *LARGELY UNBLOCKED* — `docs/data/game_logs.json` (`2026-12-18T23:28:42Z`) now carries `107,542` rows across all 5 leagues (`NBA 10,185 · NFL 427 · NCAAF 73 · NCAAB-M 49,216 · NCAAB-W 47,641`), though single-authority conflict resolution & NFL snap counts remain open.
- **Q6 (Kalshi sports series):** *PARTIAL* — `edge_board.json` confirmed HTTP 200 series for `KXNBAGAME/PTS/REB/AST/PRA`, `KXNFLGAME/PASSYDS/RECYDS`, `KXNCAAFGAME`, `KXNCAABGAME`, `KXNCAAWBGAME` (and HTTP 404 for `KXNBATHREES`, `KXNFLRUSHYDS`, `KXNFLRECEPTIONS`, `KXNCAABPTS`, `KXNCAAWBPTS`).

### New open questions for owner decision
- **Q19 (Supabase `zencoryx3-demo` v17 deploy):** Will you run `supabase functions deploy zencoryx3-demo --no-verify-jwt --project-ref feaxzaenefobyfiuyyur` (or add `SUPABASE_ACCESS_TOKEN` for an Actions deploy job)? Live v16 lacks the POST-only + `x-relay-token` gate and `auth_mode: "token"`.
- **Q20 (Vercel relay SSO protection & legacy projects):** Should `zencoryx3-demo-relay` keep `ssoProtection` enabled (blocking external probes with `302/401`) and retire legacy projects `server` (`ERROR`) and `zencoryx-kalshi-demo` (`BLOCKED`), or standardize solely on Supabase Edge + GitHub runners?
- **Q21 (`z7_ticks` 762,571-row export, `X24-44`):** Should the Supabase `z7_ticks` dataset be exported into versioned Parquet/external storage for reproducible out-of-sample time–price validation, or left query-only inside Supabase?
