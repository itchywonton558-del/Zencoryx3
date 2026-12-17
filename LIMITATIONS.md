# Limitations

The full, filterable version of this file is the **Limitations page**:
<https://itchywonton558-del.github.io/Zencoryx3/limitations.html>.
This file exists so the limits are visible on GitHub itself, next to the code, and is kept in sync
with that page.

## 1. Connected tools

| Tool | Status in this session | What that means for the work |
|---|---|---|
| **GitHub** | Used | Repository, branch, pull request, merge, Pages deploy. All code and evidence live here. |
| **Linear** | Used | Team `X24`; issues X24-37 (key rotation, P1), X24-38 (source URL validation), X24-39 (Kalshi signing acceptance), X24-40 (DraftKings price feed decision), X24-41 (fee coefficient) — all in Backlog. |
| **Notion** | Used | Review hub page created under *Zencoryx — Kalshi Demo*; it links back to this repo rather than duplicating content, so it cannot drift. |
| **Vercel** | Not used | The site is GitHub Pages; a Vercel project was never created and no Vercel deploy is claimed. |
| **Supabase** | Not used | No database was created. State lives in JSON + a hash-chained JSONL ledger inside the repo, which is auditable and needs no credentials. A Supabase table would break the "everything is in git" audit trail. |
| **Google Docs / Sheets / Slides** | Not used | Every published table is generated from `docs/data/*.json` by `pipeline/build/build_site.py`. A spreadsheet copy would be a second, unaudited source of truth. |
| **Kalshi demo API** | **Unreachable** | Signed requests are implemented and the signature verifies locally against the derived public key, but every demo host connection is reset by the sandbox egress proxy. **No demo order was placed.** |

Nothing above is marked "verified" without an executed check; where a check could not run, the row
says so.

## 2. Data limits

- **No official sports value was verified.** Every sports and Kalshi host failed to connect from
  this environment (`curl` status `000`; the in-repo probe records `TLS/SSL connection has been
  closed`, i.e. the proxy resets the handshake). Accordingly every data table ships with blank
  values and an `UNVERIFIED` stamp. There is no inferred or back-filled number anywhere in
  `docs/data/`.
- **All 22 registry sources are `url_validated: false`.** Slug guessing was refused — a candidate
  URL that has never returned a `200` is not written as if it had.
- **No player game logs, injury PDFs, or finals were captured**, for the same reason. The
  collectors, the diffing logic, and the settlement path exist and are unit-tested against
  fixtures; they have not seen a real payload.
- **Freshness gates** (schedule 12 h, standings/team stats/game logs 24 h, injuries 6 h, results
  12 h, Kalshi market 3 min, arena coordinates 1 year) are enforced in code. With no fetchable
  source, every dataset evaluates to `stale`/`unverified` and stays unpublished.

## 3. Model limits

- The estimators, the minutes redistribution model and the ρ-priced parlay maths are exercised on
  **simulated** fixtures. They are `SIMULATED` and cannot be promoted: gate **G0** rejects any row
  whose `data_class` is not `OBSERVED`/`LIVE`, and an unknown class defaults to `SIMULATED`.
  So the site's headline number for published picks is **0**, by construction.
- The 9-of-10 heuristic is reproduced and criticised on the site: at a true rate of 0.60, roughly
  18.5 of 400 players clear 9 of 10 games by chance alone (P(≥9/10) = 4.64 %).
- Home-court advantage is pinned to the measured home-win rate, so it is blank until a season of
  verified results exists. It is not a constant borrowed from literature.
- The Kalshi **fee coefficient** is implemented from public documentation and marked unverified;
  paper P&L includes a fee-sensitivity band.

## 4. Security limits

- The user's Kalshi Ed25519 **private key was pasted into chat**, so it is exposed. It was used
  once from `/tmp` for a local signing self-check, then deleted; nothing in the repository, a
  commit, a log or a web page ever contained it. Derived public key:
  `3d9e7741cf73ab58eaf31f7205b427b3962a505089a2347570185dda9236bfc5`
  (key id `6a77cab2-a10a-41ff-a364-14c9a32fee8d`). **Rotate it** (X24-37).
- No API acceptance has been proven. A locally valid signature is not a Kalshi-accepted one
  (X24-39).
- `check-site` scans the published tree for secret-shaped strings; the current run reports 0 hits.
- Paper trading only: no real money, no real orders, no live account.

## 5. What would prove this wrong

1. A run on a host with egress (the scheduled `refresh.yml` job) that fills a table and passes the
   provenance gate.
2. A Kalshi demo `GET` that returns `200` for a signed request.
3. A settled paper trade whose final score is verified from an official results page.

Until one of those happens, the honest headline is: **the machinery runs end to end and publishes
nothing that isn't verified.**

## 6. Archived work from other sessions

Earlier sessions in this repository published their own site and their own limitations document
(`L-01`…`L-10`, including the Kalshi legacy order endpoint returning `410 Gone` and the demo market
field-name mismatch). That content is preserved verbatim under
[`docs/legacy/`](docs/legacy/) — `LIMITATIONS.md`, `AUDIT-2026-12-17.md`, and their pages — rather
than being deleted or silently folded into this file. Their findings remain open where they are
still open; where this document contradicts one of theirs, this document describes what was
executed in *this* session and says so.
