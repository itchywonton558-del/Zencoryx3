# DB-04 — Connected-tools suite pass (session arena/db44294e, 2026-12-18)

Every connector below was exercised this session and verified by a read-back, not by
configuration intent. Machine-readable twin: [`data/connections_db44294e.json`](../data/connections_db44294e.json).
**No credential material appears in any artifact** (standing rule L-02: the chat-exposed
Kalshi Ed25519 key is treated as compromised and was never read, copied or used).

## Verified inventory

| Connector | Status | Evidence (this session) | Artifact |
|---|---|---|---|
| **GitHub** | verified | `git`/`gh` pushes `9061a0b` → `6ed3be55` → `1b6f75b` on `arena/db44294e-zencoryx3`; rebase clean | [repo branch](https://github.com/itchywonton558-del/Zencoryx3/tree/arena/db44294e-zencoryx3) |
| **Vercel** | verified (read) | `list_projects`: `zencoryx2-demo-relay` READY/production (hobby), `zencoryx-kalshi-api` READY/production; team `vercx` | [zencoryx2-demo-relay.vercel.app](https://zencoryx2-demo-relay.vercel.app) |
| **Supabase** | verified (read) | project `zencoryx-kalshi-demo` (`feaxzaenefobyfiuyyur`) `ACTIVE_HEALTHY`, PG 17.12; health: db/rest/auth/realtime/storage all healthy | — |
| **Linear** | verified (write) | team `X24`; issue **X24-45** created with the DB-02/DB-03 findings + REJECTED verdict | [X24-45](https://linear.app/x2412/issue/X24-45/time-price-study-db-02db-03-jump-rate-structure-found-frozen-jump-fade) |
| **Notion** | verified (write) | child page under `Zencoryx — Kalshi Demo` with findings, verdict callout, sources | [page](https://app.notion.com/p/Zencoryx3-Time-price-study-DB-02-DB-03-session-db44294e-2026-12-18-43af5ba34326812eb8b8ee71497f0eb5) |
| **Google Docs** | verified (write) | `create_document` + `append_text` — full study summary | [doc](https://docs.google.com/document/d/1cD9F1oB6Ju10-MpFz_63udpnkh_KBf8vLsIYJon_Yoo) |
| **Google Sheets** | verified (write) | spreadsheet with `Explore aggregates` (25×4) + `Holdout eval gates` (8×3) = 124 cells | [sheet](https://docs.google.com/spreadsheets/d/1yZyDtYWIjZbUawa87Ht7RRkvvXeTD-n71ImW9hkfMVY/edit) |
| **Google Drive** | verified (read) | `search_files` finds both new files by name | — |

Published content on all write connectors is the DB-02/DB-03 study: jump-rate structure,
the frozen pre-registration hash, and the **REJECTED** holdout verdict with gates G1–G5 —
mirrored verbatim from [`timeprice-2026-12-18-db44294e.md`](timeprice-2026-12-18-db44294e.md).

## Limitations (manual review)

1. **Mirrors drift.** Linear/Notion/Docs/Sheets copies are point-in-time. If the repo
   report is amended, re-sync by hand — there is no write-back pipeline.
2. **Sheets is a static snapshot**, not a live query; the Holdout tab must keep carrying
   the REJECTED verdict (it is not an approval signal).
3. **Vercel/Supabase were read-only.** No deploys, env-var reads, migrations or SQL this
   cycle. Relay env-var rotation stays with the relay session.
4. **Supabase realtime** reports `db_connected=false` (no replication slot) — flagged for
   confirmation before any feature depends on it.
5. **GitHub integration PR** (Pages publish + nav link for `timeprice.html`) is DB-06
   scope; this session pushed only to its own branch.
6. **Linear X24-45** sits in Backlog; state transitions are manual.
7. **Drive files** were created in My Drive root (no folder tidy this cycle).
8. **Kalshi demo API** remains the only market connector of record; official sources cited
   are the demo markets endpoint, fee schedule and API-keys doc (see report §Sources).

## Security posture this session

- No secrets written to any file, log, dispatch or connector payload.
- Chat-exposed Kalshi key: untouched (L-02 / REQ-F-01).
- `check-site` secret scan: 0 hits (verified again at DB-03 final run).
