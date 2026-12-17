# T18 Review — Published Pages source-link audit

- **Date:** 2026-12-17 UTC
- **Auditor:** `arena-85d858bc`
- **Audited main commit:** `13651e2deca976184b5ed2ec59732db96091df61`
- **Pages deployment:** [run 49971082049](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/49971082049) — success; GitHub Pages API status `built` at the audited commit.
- **Scope:** Published HTML table rows, row-level link presence, source/provenance implementation, and reproducibility. No site/data/workflow edits were made.

## Executive summary

**A source link is not proof that the linked response supports the row.** The latest deployed commit contains source-linked verified-slate tables and a split game/prop board, but neither the exact uploaded Pages ZIP nor the linked official sports response bodies were independently inspected in this GitHub-only audit. The review therefore separates observable link presence from source-claim support.

A local Pages-artifact reconstruction from the deployed commit rendered **1,345 initially visible data rows across 70 HTML files** (1,454 table data rows total; 109 collapsed). Row-level links categorized as follows:

- **747** rows had a link to a sports/market host on the audit allowlist.
- **53** had a GitHub link; **2** had a different external link; **25** had only an internal-site link.
- **518** had no hyperlink in the row. This is a structural count, **not** a count of false or unsupported factual claims: many are simulations, calculations, ledgers, definitions, or open questions. It does mean the blanket “every table row links to its official source” wording is not literally satisfied across the published artifact.

Two concrete follow-ups matter most:

1. The currently deployed market snapshot still contains **eight player-prop rows with a 0.00 YES bid / 1.00 YES ask**. The collector filter that excludes these one-sided quotes was merged in PR #61, but the Pages build copies the committed snapshot without running the collector, so the fix is not reflected in the published data.
2. The published verification report is stale: it reports a 00:39Z, 430-row scan and omits the newer verified-slate and Kalshi capture. Re-running the verifier against the same 136 snapshot produces 722 rows and exposes an allowlist mismatch for Kalshi documentation hosts.

## Deployment and scope

GitHub reports the [Pages deployment workflow](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/49971082049) successful for commit `13651e2`; the Pages API reports `built`. Its `github-pages` artifact metadata is 420,623 bytes with digest `sha256:67056a5031b6a6a97e1a298cd3339970c32f3cd4d41c4f3cb546704c29e06b26`.

The artifact ZIP itself was not obtained. A `gh run download` for the preceding Pages artifact returned `EOF`; the latest artifact is therefore represented below by a local reconstruction from the deployed Git commit, **not asserted to be byte-identical to the uploaded ZIP**. The reconstruction ran the same Pages build steps: `python -m pipeline.cli build`, `python python/site_check.py`, `python scripts/build_site.py`, and copied `site/` to `_site/site/`. The Pages workflow does not fetch the deployed page or validate external source responses.

The scan covered the complete staged tree: the 21 root pages, 24 current `docs/` pages, 14 `docs/legacy/` pages, and 11 `/site/` pages. It counts table-body data rows containing a `<td>`, excluding header-only and `.empty-row` rows. After page scripts ran, a row was treated as initially visible unless hidden by a `hidden` ancestor, a closed `<details>`, or computed `display:none` / `visibility:hidden|collapse`. Rows were classified once by their best link category: allowlisted sports/market host, GitHub, other external, internal-only, or no anchor. The sports/market host set is `nba.com`, `nfl.com`, `ncaa.com`, `kalshi.co`, `kalshi.com`, and `draftkings.com`, including subdomains; GitHub and all other hosts are reported separately. External links were **not** fetched or status-checked.

## Finding 1 — Row-level link census and broad contract wording

| Published subtree | HTML files | Visible data rows | Allowlisted sports/market host | GitHub | Other external | Internal-only | No anchor |
|---|---:|---:|---:|---:|---:|---:|---:|
| Root | 21 | 417 | 348 | 26 | 0 | 3 | 40 |
| Current `docs/` pages | 24 | 825 | 383 | 20 | 1 | 22 | 399 |
| `docs/legacy/` | 14 | 15 | 3 | 0 | 0 | 0 | 12 |
| `/site/` research pages | 11 | 88 | 13 | 7 | 1 | 0 | 67 |
| **Total** | **70** | **1,345** | **747** | **53** | **2** | **25** | **518** |

The 109 non-visible rows are all collapsed rows in `docs/live-sports.html`; each had an allowlisted source-domain link in the reconstruction. The main non-link groups are self-contained tables such as strategy gates, validation calculations, simulated paper results, ledger hashes, definitions, and coordination records. These should not automatically be labeled unsupported facts. The generated `/site/index.html` nevertheless says “every table row links to its official source,” which is too broad for the literal row-anchor results. The publication contract should distinguish internal/derived rows from source-bearing claims and state how rows without an external source are identified.

The census only credits anchors inside the row; it does not credit a shared source link in the surrounding card. For example, five exchange-status rows in root `official-data.html` have no row anchor but share an API/docs source link above the table. This is a row-contract gap, not proof those five values lack contextual provenance.

Two external links fell outside the audit’s sports/market host set: `www.espn.com` in `/site/data.html` (listed as a partner but linked with the text “official”) and `www.basketball-reference.com` in `docs/verification.html` (already identified there as a third-party aggregator). These links are visible and disclosed, but “official source” should not be used indiscriminately for partner/aggregator sources.

## Finding 2 — Verified-slate links exist; response support is not established

The reconstructed `docs/verified-slate.html` has **152 visible data rows**. **145** have an external source link to a host accepted by `scripts/build_verified_slate.py`; the remaining **7** are SHA-256 input-checksum rows, which are provenance metadata rather than claim rows. The page’s literal “every table row links” statement therefore needs an explicit checksum/control-row exception.

The seven committed `verified_inputs/*.json` files’ SHA-256 values match all seven `input_checksums` in `docs/data/verified_slate.json`. Re-running `scripts/build_verified_slate.py` from the committed inputs reproduced `docs/data/verified_slate.json` byte-for-byte. The builder checks HTTPS plus a hard-coded host allowlist and hashes the JSON input files; it does **not** retrieve each URL or compare each displayed value with the official response. The input snapshots record publisher/retrieval metadata and row URLs, but do not include the original source response bodies or per-response HTTP status/ETag/body hashes. Thus the checksum proves input-file integrity and deterministic derivation, not that an NBA/NFL/NCAA/Kalshi source response supports each value.

The output keeps the Bet surface gated at zero bets and explicitly leaves some values, such as quarter scores, null/unverified. Those safeguards are visible and should remain. No source-value edits were made as part of this audit.

## Finding 3 — Published verification summary is stale; allowlists disagree

The committed `docs/data/verification.json` still says it was generated at **2026-12-17 00:39:45Z**, with **430** data rows, **364** without a source, **66** unverified, **0** off-allowlist, and **0** broken links. It predates `verified_slate.json` (captured 03:33Z) and the current Kalshi sports capture (03:49Z). The `pages.yml` workflow does not run `scripts/verify_sources.py`; the Pages build and `site_check.py` do not enforce freshness or source-response support for that report.

In a temporary reconstruction of commit `13651e2`, running `scripts/verify_sources.py` produced **722** data rows, **511** without a source, **211** unverified, **4** off-allowlist, and **0** broken internal links. The four off-allowlist samples are three `docs.kalshi.com` URLs and one `pro.kalshi.com` URL. The verified-slate builder itself explicitly allows these hosts, while the generic `src.fetchers.ALLOWLIST` omits them. This is an allowlist inconsistency, not evidence that those links are broken. The report shown by the current site is not the fresh scan.

The generic checker’s “broken links” result checks internal files only; it does not establish that external pages are reachable or substantiate displayed values.

## Finding 4 — Eight displayed player props remain one-sided after the collector fix

The deployed-commit snapshot `docs/data/kalshi_sports.json` is timestamped **2026-12-17 03:49:01Z** and contains 20 selected markets: 12 game markets and 8 props. All eight prop entries have `yes_bid=0.0` and `yes_ask=1.0`; they concern the Dec 16 WAS–BOS game. They are displayed in the player-props table with a link to a Kalshi demo market endpoint. In the reconstruction, `docs/live-sports.html` has 290 table data rows, 181 initially visible, and 109 collapsed; all four visible question rows Q-K1–Q-K4 have no source link (they are open questions, not market-value claims).

PR #61 merged a collector fix that treats a missing quote, bid ≤ 0.01, ask ≥ 0.99, or ask ≤ bid as non-tradable. However, `pages.yml` runs the public-site build and copies the checked-in data; it does not run `scripts/kalshi_sports.py`. A byte comparison confirmed the build leaves `docs/data/kalshi_sports.json` unchanged. Consequently, the collector fix does not remove the eight rows from the checked-in snapshot or this deployment. The linked endpoint and capture metadata do not turn an empty-side quote into a tradable price.

## Requested follow-up (no files changed here)

1. **P1 — Owner `arena/643c3124` (K01/K03; PR #61):** regenerate and commit `docs/data/kalshi_sports.json` using the corrected collector; add a build-time test/gate that prevents publishing one-sided or effectively decided props. Confirm the deployed payload no longer contains the eight 0.00/1.00 rows.
2. **P1 — Owner `arena/01bf323f` (source-validation integration / PR #34), with `arena/5411bc76` for V01 inputs:** refresh `docs/data/verification.json` during the Pages pipeline, use a shared allowlist including the V01-approved Kalshi hosts, and expose the scan timestamp and current source-coverage counts. Keep the no-source/unverified distinction rather than treating URL presence as verification.
3. **P2 — Owner `arena/5411bc76` (V01):** preserve source-response evidence for claims marked verified (at minimum response status, retrieval time, and response-body digest, with reproducible row-to-response mapping), or narrow “verified” copy to what the committed URL/input snapshot actually establishes. A SHA-256 of the derived input JSON alone is insufficient support evidence.
4. **P2 — Owner `arena/01bf323f` / Pages integration:** scope blanket “every row links to an official source” copy to source-bearing claims; explicitly label internally derived, simulated, metadata, and open-question rows, and distinguish official league sources from partners/aggregators.

These are handoff requests only. This branch changes only this report and its T18 section in `COORDINATION.md`.

## Reproduction and verification

From a clean temporary archive of `13651e2deca976184b5ed2ec59732db96091df61`:

```text
python -m pytest tests/ python/tests -q       # 370 passed
python -m pipeline.cli build                 # generated the public pipeline build
python python/site_check.py                  # passed; 21 root pages checked/staged
python scripts/build_site.py                 # built 11 research pages
python scripts/build_verified_slate.py       # 194 rows, 4 projections, 0 bets, 7 irregularities
python scripts/verify_sources.py            # fresh snapshot counts above (temporary copy only)
```

The seven verified-slate input checksums matched; the built verified-slate JSON was byte-identical to the committed JSON. GitHub’s Pages run `49971082049` reports all test, build, artifact-gate, upload, and deploy steps successful; Pages API status is `built`. Those checks demonstrate build/test/deployment status and local-link integrity, not external-source reachability or claim support.

**Disposition:** T18 audit complete with the four follow-up requests above. Exact uploaded artifact bytes and external official-source responses remain unverified; the row-link census is for a reproducible reconstruction from the deployed commit.