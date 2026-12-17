# Limitations — Connected Tools & Environment (manual review log)

> Log of limitations, issues, and resolutions for manual review. New issues
> are appended with date + status. Nothing here blocks the GitHub-only build.

## Connected tools

| Tool | Status in this build | Limitation | Workaround / resolution |
|------|----------------------|------------|-------------------------|
| GitHub (repo, Actions, Pages) | **Primary — fully used** | None blocking. Pages serves `docs/`; Actions run refresh + tests. | — |
| Kalshi demo API | Code complete; **live blocked in sandbox** | Sandbox TLS blocks `*.kalshi.co` (see L-01). Ed25519 signing needs `cryptography` lib. | Simulated mode in sandbox; live mode in Actions/local with env secrets. |
| Vercel | Not wired | User asked to build on full suite but also "use only github for these sessions" (contradiction). No Vercel project linked. | Dashboard server (`src/dashboard_server.py`) is deployable to Vercel later; GitHub Pages is the live site now. |
| Supabase | Not wired | Same scope contradiction; no project URL/keys provided. Ledger currently file-based (`data/ledger.json`) with hash chain. | Ledger JSON is Supabase-migratable (one row per pick + hash). |
| Linear | Not wired | Same scope contradiction; no workspace/project IDs provided. | COORDINATION.md + GitHub Issues serve as task board. |
| Notion | Not wired | Same scope contradiction; no page IDs provided. | Markdown docs in repo are the source of truth. |
| Google Docs / Sheets / Slides / Drive | Not wired | Same scope contradiction; no doc IDs provided. | `data/*.json` exports are Sheets-importable; docs are Markdown. |

## Issue log

### L-01 — Sandbox blocks Kalshi + sports sites (2026-12-17, OPEN)
- **Symptom:** `curl`/`requests` to `demo-api.kalshi.co`, `external-api.demo.kalshi.co`,
  `basketball-reference.com` fail with TLS EOF (`SSLZeroReturnError`). Only
  `github.com`, `pypi.org`, `registry.npmjs.org` reachable.
- **Impact:** No live Kalshi demo trades, no live sports data in this session.
  All generated data is labeled SIMULATED.
- **Resolution path:** Run `scripts/run_pipeline.py --mode live` in GitHub
  Actions (`.github/workflows/refresh.yml`) or locally with network access.
  Code paths are identical; only the fetcher transport differs.
- **Status:** OPEN — needs live-mode run outside sandbox.

### L-02 — Kalshi private key pasted in chat (2026-12-17, ACTION REQUIRED)
- **Symptom:** Ed25519 private key + key ID were pasted into the chat transcript.
- **Impact:** Key must be treated as compromised.
- **Resolution:** Rotate the key in Kalshi demo settings. Supply new key ONLY
  via env (`KALSHI_PRIVATE_KEY`, `KALSHI_KEY_ID`) / GitHub Secrets. Repo
  `.gitignore` blocks `*.pem`, `.env`. Key was never written to repo (verified
  via `git grep`).
- **Status:** OPEN — owner must rotate.

### L-03 — DraftKings odds have no official public API (2026-12-17, OPEN)
- **Symptom:** No documented DraftKings odds endpoint; scraping violates ToS.
- **Impact:** Edge calculations need a sourced price snapshot process.
- **Resolution:** Daily sourced snapshot (timestamped CSV + source URL) in
  `data/dk_snapshots/`; until then DK price columns are blank + unverified.
- **Status:** OPEN — see QUESTIONS.md Q1.

### L-04 — NCAA source-of-record ambiguity (2026-12-17, OPEN)
- **Symptom:** NCAA.com vs Sports-Reference occasionally disagree.
- **Impact:** Settlement provenance needs one authority.
- **Resolution:** Cross-check log in Flagged page; pick source of record.
- **Status:** OPEN — see QUESTIONS.md Q3.

### L-05 — `cryptography` not preinstalled in sandbox (2026-12-17, RESOLVED)
- **Symptom:** `ModuleNotFoundError: cryptography` for Ed25519 signing.
- **Resolution:** `requirements.txt` pins `cryptography`; venv install verified.
  Dashboard + pipeline degrade gracefully without it (public endpoints only).
- **Status:** RESOLVED.

### L-06 — No manual input requirement (2026-12-17, RESOLVED)
- **Symptom:** User required zero manual input.
- **Resolution:** All tasks automated; only owner actions are key rotation
  (L-02) and post-live review of Flagged page. No prompts in code.
- **Status:** RESOLVED.
