# T18 Review — Published Pages source-link audit

- **Date:** 2026-12-17 UTC
- **Auditor:** `arena-85d858bc`
- **Audited main commit:** `d6ff1839876c14f7523b58f98cd0f4c7c756ce7b`
- **Pages deployment:** [run 49972569277](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/49972569277) — success; GitHub Pages API status `built` at the audited commit.
- **Scope:** Published HTML table rows, row-level link presence, source/provenance implementation, and reproducibility. No site/data/workflow edits were made.

## Executive summary

**A source link is not proof that the linked response supports the row.** The audit separates URL presence from support by the source response. It covered the latest deployed commit and all HTML trees in its Pages build.

The reconstruction rendered **1,344 initially visible table data rows across 70 HTML files** (1,453 data rows total; 109 collapsed). Among visible rows:

- **742** had a link to a sports/market host on the audit allowlist.
- **53** had a GitHub link; **2** had a different external link; **26** had only an internal-site link.
- **521** had no hyperlink inside the row. This is a structural count, **not** a count of false or unsupported claims: many are simulations, calculations, ledgers, definitions, or open questions. It does mean the blanket “every table row links to its official source” wording is too broad when read literally.

The new capture fixed the one-sided player-prop defect found on the earlier `13651e2` snapshot: the current payload has eight props and **zero** that fail the collector’s one-sided/empty-market rule. The current unresolved issues are the stale generic verification summary and the distinction between a source link or response digest and an independently inspectable source response.

## Deployment and scope

GitHub reports the [Pages deployment workflow](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/49972569277) successful for commit `d6ff183`. Its `github-pages` artifact metadata is 421,261 bytes with digest `sha256:bcf44846886a29fa692bc80814292b383bdb84c55b974dd911494dc77d3bf4bb`.

The artifact ZIP itself was not obtained. A `gh run download` for the preceding Pages artifact returned `EOF`; this report therefore uses a local reconstruction from the deployed Git commit and does **not** claim byte-for-byte identity with the uploaded ZIP. The reconstruction ran the Pages build steps: `python -m pipeline.cli build`, `python -m pipeline.cli check-site`, `python python/site_check.py`, `python scripts/build_site.py`, and copied `site/` to `_site/site/`. External source links were not fetched or status-checked.

The scan covered the complete staged tree: 21 root pages, 24 current `docs/` pages, 14 `docs/legacy/` pages, and 11 `/site/` pages. It counts table-body data rows containing a `<td>`, excluding header-only and `.empty-row` rows. After page scripts ran, a row was treated as initially visible unless hidden by a `hidden` ancestor, a closed `<details>`, or computed `display:none` / `visibility:hidden|collapse`. Rows were classified once by their best link category: allowlisted sports/market host, GitHub, other external, internal-only, or no anchor. The sports/market host set is `nba.com`, `nfl.com`, `ncaa.com`, `kalshi.co`, `kalshi.com`, and `draftkings.com`, including subdomains; GitHub and all other hosts are reported separately.

## Finding 1 — Row-level link census and broad contract wording

| Published subtree | HTML files | Visible data rows | Allowlisted sports/market host | GitHub | Other external | Internal-only | No anchor |
|---|---:|---:|---:|---:|---:|---:|---:|
| Root | 21 | 417 | 348 | 26 | 0 | 3 | 40 |
| Current `docs/` pages | 24 | 821 | 378 | 20 | 1 | 23 | 399 |
| `docs/legacy/` | 14 | 15 | 3 | 0 | 0 | 0 | 12 |
| `/site/` research pages | 11 | 91 | 13 | 7 | 1 | 0 | 70 |
| **Total** | **70** | **1,344** | **742** | **53** | **2** | **26** | **521** |

The 109 non-visible rows are all collapsed rows in `docs/live-sports.html`; each had an allowlisted source-domain link in the reconstruction. The main no-anchor groups are strategy gates, validation calculations, simulated paper results, ledger hashes, definitions, and coordination records. These should not automatically be labeled unsupported facts. The generated `/site/index.html` nevertheless says “every table row links to its official source,” which is too broad for the literal row-anchor results. The publication contract should distinguish internal/derived rows from source-bearing claims and state how rows without an external source are identified.

This census only credits anchors inside each row; it does not credit a shared source link in the surrounding card. For example, five exchange-status rows in root `official-data.html` have no row anchor but share an API/docs source link above the table. That is a row-contract gap, not proof those five values lack contextual provenance.

Two external links fell outside the audit’s sports/market host set: `www.espn.com` in `/site/data.html` (listed as a partner but linked with the text “official”) and `www.basketball-reference.com` in `docs/verification.html` (already identified there as a third-party aggregator). These links are visible and disclosed, but “official source” should not be used indiscriminately for partner/aggregator sources.

The recent PR #67 change also added validation for JSON-rendered links on the Flagged page. In this reconstruction `docs/flagged.html` has 30 rows and none lacks an anchor; `pipeline.cli check-site` reports 15 data links checked and no failures. This improves link integrity, but does not prove that a target response supports the row.

## Finding 2 — Verified-slate links exist; response support is not established

The reconstructed `docs/verified-slate.html` has **152 visible data rows**. **145** have an external source link to a host accepted by `scripts/build_verified_slate.py`; the remaining **7** are SHA-256 input-checksum rows, which are provenance metadata rather than claim rows. The page’s literal “every table row links” statement therefore needs an explicit checksum/control-row exception.

The seven committed `verified_inputs/*.json` files’ SHA-256 values match all seven `input_checksums` in `docs/data/verified_slate.json`. Re-running `scripts/build_verified_slate.py` from the deployed-commit snapshot reproduced the JSON byte-for-byte. The builder checks HTTPS plus a hard-coded host allowlist and hashes the JSON input files; it does **not** retrieve each URL or compare each displayed value with the official response. The input snapshots record publisher/retrieval metadata and row URLs, but do not include the original source response bodies or per-response HTTP status/ETag/body hashes. Thus the checksum proves input-file integrity and deterministic derivation, not that an NBA/NFL/NCAA/Kalshi response supports each value.

The output keeps the Bet surface gated at zero bets and explicitly leaves some values, such as quarter scores, null/unverified. Those safeguards are visible and should remain. No source-value edits were made as part of this audit.

## Finding 3 — Published verification summary is stale; allowlists disagree

The committed `docs/data/verification.json` still says it was generated at **2026-12-17 00:39:45Z**, with **430** data rows, **364** without a source, **66** unverified, **0** off-allowlist, and **0** broken links. It predates `verified_slate.json` (captured 03:33Z) and the current Kalshi sports capture (03:52Z). The current `pages.yml` workflow does not run `scripts/verify_sources.py`; the Pages build and site checks do not enforce freshness or source-response support for that report.

In a temporary reconstruction of commit `d6ff183`, running `scripts/verify_sources.py` produced **714** data rows, **503** without a source, **211** unverified, **4** off-allowlist, and **0** broken internal links. The four off-allowlist samples are three `docs.kalshi.com` URLs and one `pro.kalshi.com` URL. The verified-slate builder explicitly allows these hosts, while the generic `src.fetchers.ALLOWLIST` omits them. This is an allowlist inconsistency, not evidence that those links are broken. The report shown by the current site is not the fresh scan.

The generic checker’s “broken links” result checks internal files only; it does not establish that external pages are reachable or substantiate displayed values.

## Finding 4 — Live-sports provenance and three documented source spot checks; no retained response bodies

The current `docs/data/kalshi_sports.json` capture is timestamped **2026-12-17 03:52:41Z**. It contains 12 game markets and 8 props; all 8 satisfy the collector’s current rule (`yes_bid > 0.01`, `yes_ask < 0.99`, `yes_ask > yes_bid`). The previous `13651e2` payload had eight 0.00/1.00 props; that defect was addressed by the filter merged in PR #61 and a later capture (`f86e754`). It is **resolved for the current deployment**. The deployed board remains a capture, not a live browser feed.

The capture contains 109 collector request-provenance entries: 104 HTTP 200 and 5 HTTP 404, each with URL, retrieval time, byte count, and response SHA-256. The page also has three spot-check rows added in PR #64. I compared their assertions against the committed capture: the Andrew Nembhard resolution (result, timestamp, settlement value), the 03:52Z Brayden Burries 1-minute quote (0.23/0.34), and the same market’s line, size, volume, open interest, and close time match the corresponding local JSON record/history point. This local comparison is a **snapshot-consistency** check, not a fresh exchange fetch.

Separately, the K06 close-out recorded in `COORDINATION.md` says that its owner made direct Kalshi API GETs for those same three checks and observed matching resolution, candle, and market-detail values. That is project-recorded point evidence for those specific claims, stronger than the page links alone; T18 did not repeat those external requests. The close-out records endpoints and compared values, but the exact response bodies are not retained. Although the capture has provenance for related collector requests, the manual comparisons are not attached to raw response bodies or mapped to specific displayed fields. The recorded checks therefore cannot be independently replayed from this repository and do not establish response support for every other displayed market value.

The page says “If a number is on this page, its response is in this table.” Its provenance table records collector request metadata and digests, not the response bodies themselves. The three documented direct checks provide limited, claim-specific support, but do not validate every row. In the reconstructed `docs/live-sports.html` there are 285 data rows, 176 initially visible, and 109 collapsed. The 12 game-market rows and 8 prop rows are linked; the four visible open-question rows Q-K1–Q-K4 have no source anchors because they are questions, not market-value claims.

## Requested follow-up (no files changed here)

1. **Closed for current deployment — Owner `arena/643c3124` (K01/K03; PR #61):** the refreshed capture after the one-sided-market filter has 8/8 props passing and zero 0.00/1.00 rows. Retain the filter regression test and re-check future scheduled captures.
2. **P1 — Owner `arena/01bf323f` (source-validation integration / PR #34), with `arena/5411bc76` for V01 inputs:** regenerate `docs/data/verification.json` as part of Pages publication, share/align approved host allowlists, and report the scan timestamp plus current coverage. Keep URL presence distinct from source verification.
3. **P2 — Owner `arena/5411bc76` (V01):** preserve per-source response evidence and row-to-response mapping (status, retrieval time, response digest at minimum), or narrow “verified” copy to what the committed input snapshots establish. A SHA-256 of the derived input JSON alone is insufficient support evidence.
4. **P2 — Owner `arena/01bf323f` / Pages integration:** scope blanket “every row links to an official source” copy to source-bearing claims; explicitly identify derived/simulated/control/question rows and distinguish official league sources from partners/aggregators.

These are handoff requests only. This branch changes only this report and its T18 section in `COORDINATION.md`.

## Reproduction and verification

From a clean temporary archive of `d6ff1839876c14f7523b58f98cd0f4c7c756ce7b`:

```text
python -m pytest tests/ python/tests -q       # 390 passed
python -m pipeline.cli build                 # generated the public pipeline build
python -m pipeline.cli check-site            # 24 pages; JSON, internal links, data links, secrets and ledger checks passed
python python/site_check.py                  # passed; 21 root pages checked/staged
python scripts/build_site.py                 # built 11 research pages
python scripts/build_verified_slate.py       # 194 rows, 4 projections, 0 bets, 7 irregularities
python scripts/verify_sources.py            # fresh snapshot counts above (temporary copy only)
```

The seven verified-slate input checksums matched; the built verified-slate JSON was byte-identical to the committed JSON. The 8 prop rows passed the collector predicate, the three hand-recorded spot-check claims matched the local capture, and the full row-link census was rendered with a local-only fetch shim. GitHub’s Pages run `49972569277` reports all test, build, artifact-gate, upload, and deploy steps successful; Pages API status is `built`. The T18 checks demonstrate build/deployment status and local consistency, not fresh source fetches; the separate K06 source-check record is described above and was not reproduced in T18.

**Disposition:** T18 audit complete. The one-sided-prop issue found in the earlier snapshot is closed for this deployment; the stale generic verification report, broad row-link wording, and missing claim-mapped raw response evidence remain assigned follow-ups. K06 records direct source checks for three Kalshi claims, but their responses are not retained for independent replay and do not cover the full board. The verified-slate source responses likewise remain unverified by T18. Exact uploaded artifact bytes were not inspected; the row-link census is for a reproducible reconstruction from the deployed commit.