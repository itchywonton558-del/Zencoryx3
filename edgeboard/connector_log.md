# edgeboard — connector suite log (ongoing)

One entry per session/work run. What was written, where, what failed, and what
needs a human. The GitHub repo remains the source of truth: everything here is
a *mirror* or a *status check*, never the primary record.

Protocol: append-only, newest last. IDs and URLs are copied verbatim from
connector responses — nothing is invented.

---

## 2026-12-17 — session arena/5a5fb3db-zencoryx3 (first edge-board build)

**Context:** first `python -m edgeboard build` (16:12:42Z). 20 markets, 4
signals fired, **0 published, 0 candidates** (gates G3/G4 fail everywhere;
Bonferroni k=7 lower bounds all negative). Capture fresh (37.4 min / 90 min
limit). DraftKings price column blank (F-2). Spec freeze: `25294c5` before
first replay.

| # | Connector | Action | Result | Reference |
|---|-----------|--------|--------|-----------|
| 1 | Supabase | `execute_query` on project `feaxzaenefobyfiuyyur` (zencoryx-kalshi-demo, us-east-1, ACTIVE_HEALTHY): created `edge_board_snapshots` (day, built_at, payload jsonb), enabled RLS, `edge_board_read` SELECT policy, inserted snapshot 1 | ✅ `rows=1, latest=2026-12-17 16:12:42+00` | table `edge_board_snapshots`; payload = totals + 7 strategies (gates/Bonferroni) + 4 signals + capture sha256 `54a4ecef…` |
| 2 | Linear | `create_issue` on team X24 (`5d26d68c-5df6-40f8-98f9-c9831176fc76`), priority 3 | ✅ **X24-43** (Backlog) | https://linear.app/x2412/issue/X24-43/edgeboard-daily-sweep-2026-12-17-0-published-rows-g3g4-failing-4-ev |
| 3 | Notion | `create_page` under hub "Zencoryx — Kalshi Demo" (`436f5ba3-4326-81a4-9b35-ddd5879de044`) | ✅ page `439f5ba3-4326-8101-9774-ee897224005b` | https://app.notion.com/p/Zencoryx3-Daily-Edge-Board-session-5a5fb3db-2026-12-17-439f5ba3432681019774ee897224005b |
| 4 | Google Sheets | `create_spreadsheet` + `batch_update_values` | ✅ 149 cells | https://docs.google.com/spreadsheets/d/1U0CXR95r20v7FLPOH3JbtGnzIohSm1WDjx9M4s5x3fQ/edit — tab `Strategies` A1:M8, tab `Signals` A1:I5 |
| 5 | Google Docs | `create_document` + `append_text` | ✅ | document `1c3jiGyXP3Lb2Vk7ZxkQbBPq-cRZSwG3QQJxMiT4YYbk` — "Zencoryx3 — Edge Board Executive Summary (2026-12-17, session 5a5fb3db)" |
| 6 | Vercel | `list_projects` status check (no deploy) | ✅ read-only | `zencoryx2-demo-relay` prj_rlndvtoANjIkOchofNxzmHgcrZko — production **READY** (latest deploy from Zencoryx2 `nbaref` refresh, 15:48Z); `zencoryx-kalshi-demo` prj_93Yj4VUtFFaewUarf72GsCJvTVgC — production **READY**. Team `team_1PO690pd8KUEuhobrcjm5wTG` |

**Failures / retries (this entry):**

- Notion `create_page` attempt 1: rejected by the tool-call validator
  (`arguments: invalid_type, expected record`) — payload re-issued as a plain
  JSON object with block contents under each block's own key; succeeded.
- Google Docs `append_text` attempt 1: same validator rejection; re-issued
  with plain text (no special punctuation); succeeded. Both look like harness
  serialization issues, not API errors — if it recurs, shrink/reformat the
  payload rather than changing connector auth.

**Limitations for manual review:**

1. **One-shot mirrors.** Rows 1–5 are point-in-time mirrors of the 16:12:42Z
   build. They do NOT auto-refresh; the daily sweep
   (`.github/workflows/edgeboard.yml`, 13:05 UTC) updates the repo document
   only. Re-pushing to Supabase/Sheets/Notion/Docs on a schedule would need a
   future session with connector credentials available to CI (none today).
2. **Supabase table is append-per-build.** No retention policy yet; old
   snapshots accumulate (1 row so far). RLS allows SELECT to anon; do not add
   writes until the writer identity exists.
3. **Vercel: status only.** No new deployment was triggered (out of scope
   for this claim; free-tier build quota historically exhausted — see
   repo LIMITATIONS.md). The GitHub Pages deploy is the site of record.
4. **Google Drive folder.** New sheet/doc were created in the connected
   user's default location (not filed into the `Zencoryx Kalshi Demo` folder
   `0AJNsyVvIfK95Uk9PVA` used by earlier sessions) — manual move if desired.
5. **Linear issue is unassigned, Backlog.** X24-43 carries the full gate
   table; needs a human to pick it up or a future session to auto-close when
   a strategy first reaches `promising`.
6. **Notion hub** — page added under "Zencoryx — Kalshi Demo"; integration
   has access to that tree only. If the hub moves, the page orphans.

**Verification:** every ID/URL above was copied from a successful connector
response in this session (request ids `bd77e888…` supabase, `6109717b…`
linear, `39ff38c2…` notion, `f9059610…` sheets-values, `022cb792…` docs,
`353061b4…` vercel).
