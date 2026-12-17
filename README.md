# Zencoryx3 — evidence-gated sports prediction-market research engine

> **Status, stated up front:** no verified picks, no demonstrated edge, no demo orders, no real
> money. The execution path in `python/` is disabled; the separate `src/` pipeline is unvalidated
> and must not receive credentials. Everything below describes what runs and what it refuses to
> publish — not a claim of profit.

A research system for pricing NBA / NFL / NCAA football / NCAA men's and women's basketball
markets, testing the prices against a **paper** Kalshi demo account, and publishing only what
passes verification gates.

- Live site: **https://itchywonton558-del.github.io/Zencoryx3/**
- Coordination + deployment log: [`COORDINATION.md`](COORDINATION.md)
- Limits: [`LIMITATIONS.md`](LIMITATIONS.md) · [page](https://itchywonton558-del.github.io/Zencoryx3/limitations.html)
- Audit from an earlier session: [`docs/legacy/AUDIT-2026-12-17.md`](docs/legacy/AUDIT-2026-12-17.md)

## Two implementations live here

This repository was built by several concurrent sessions. Both bodies of work are kept; nothing
was deleted during the final merge.

| Tree | What it is | State |
|---|---|---|
| `pipeline/`, `tests/`, `prereg/`, `artifacts/`, `docs/` | this session's engine and the **published site** (22 pages, gate-driven) | runs end to end, 259 tests |
| `python/`, `src/`, `assets/`, `data/`, `official_data/`, `reviews/`, root `*.html` | earlier sessions' clients, pipeline, captures and pages | preserved; `python/` execution path disabled, `src/` unvalidated |
| `docs/legacy/` | the earlier sessions' published pages and markdown docs, archived verbatim with their own `assets/` | browsable, self-contained |

The published site is built from `docs/data/*.json` by `pipeline/build/build_site.py`; no page
hard-codes a number.

---

## The one thing to know first

**Nothing in this repository's data tables is a real sports statistic yet.**
Every value that could not be checked against an official source is left **blank** and stamped
`UNVERIFIED`. That is deliberate: the verification contract for this project is *never infer,
never fill in* — a blank cell is a truthful cell, a plausible-looking number is not.

Three data classes exist and are never mixed in the UI:

| Class | Meaning | Where it appears |
|---|---|---|
| `VERIFIED` | value fetched from an official source this run, with URL + retrieval time + SHA-256 of the payload | *Projection* surface |
| `UNVERIFIED` | could not be confirmed; value is `null` in the JSON and flagged | *Flagged for Review* |
| `SIMULATED` | synthetic fixture used to prove the machinery works; watermarked everywhere | *Lab / Simulated* surface |

The *Projection* surface (model output, publishable) and the *Bet* surface (anything with a
price, gated) are separate pages that never share a table.

---

## What is actually built and executed

| Layer | Path | Status |
|---|---|---|
| Provenance / freshness gate engine | `pipeline/core/provenance.py` | implemented, unit-tested |
| Statistics core | `pipeline/core/stats.py` | implemented, unit-tested |
| Two independent estimators + disagreement | `pipeline/core/estimators.py` | implemented, unit-tested |
| Rotation/minutes redistribution | `pipeline/core/minutes.py` | implemented, unit-tested |
| Rest, B2B, 3-in-4, travel | `pipeline/core/rest.py` | implemented, unit-tested |
| ρ-priced parlays (copula) vs naive product | `pipeline/core/parlay.py` | implemented, unit-tested |
| Tamper-evident ledger | `pipeline/core/ledger.py` | implemented, unit-tested |
| Strategy pre-registration + validation gates | `pipeline/core/prereg.py`, `pipeline/core/gates.py` | implemented, unit-tested |
| Kalshi demo client (Ed25519) | `pipeline/kalshi/` | implemented, signing tested locally, **not exercised live** |
| Paper-trading engine + event lifecycle | `pipeline/kalshi/paper.py`, `pipeline/kalshi/events.py` | implemented, unit-tested |
| Market simulator + strategy lab | `pipeline/sim/` | implemented, runs |
| Site build + link/JSON checker | `pipeline/build/build_site.py`, `pipeline/cli.py` | implemented, runs |
| GitHub Pages dashboard | `docs/` | published |

## Quick start (no installs needed for the core)

```bash
python3 -m pytest tests/ -q        # or: python3 -m unittest discover -s tests
python3 -m pipeline.cli probe      # reachability evidence for every official source
python3 -m pipeline.cli lab        # run the strategy lab on simulated markets
python3 -m pipeline.cli paper      # advance/settle paper trades, write ledger entries
python3 -m pipeline.cli build      # rebuild docs/data/*.json with gate results
python3 -m pipeline.cli check-site # internal links + JSON parse + hash-chain verify
```

Live Kalshi demo calls (only work on a host with internet egress):

```bash
export KALSHI_KEY_ID=...           # key id
export KALSHI_PRIVATE_KEY_PATH=~/kalshi_demo.key
python3 -m pipeline.cli kalshi-status --env demo
python3 -m pipeline.cli paper --live
```

## The site, page by page

Twenty pages under `docs/`, each one built from `docs/data/*.json` (the only writer of those files
is `pipeline/build/build_site.py`). Projection and Bet surfaces never share a table.

| Page | Surface | What it answers |
|---|---|---|
| `index.html` | front door | status, current gate results, where to go next |
| `executive-summary.html` | summary | what exists, what is blocked, what the research says |
| `methodology.html` | summary | hypothesis, data classes, both estimators, all nine gates, reproduce commands |
| `projections.html` | **projection** | model lines with the A/B estimator gap in the same row |
| `rotations.html` | **projection** | top-8 shares, replacement shares, 240-minute invariant, availability column |
| `slate.html` | **projection** | schedule, rest/B2B/3-in-4, travel distance, freshness per dataset |
| `injuries.html` | **projection** | report revision, retrieval time, PDF diff, revision history |
| `picks.html` | **bet** | gated picks — empty, with the gate result shown for every suppressed row |
| `strategies.html` | **bet** | pre-registered strategies, freeze hashes, gate verdicts |
| `validation.html` | **bet** | nine-of-ten critique, ρ pricing, fee curve, reliability bins, robustness attacks |
| `kalshi.html` | **bet** | demo-account tracker: price chart, ladder, ≥$0.10 jumps, event links |
| `events.html` | **bet** | open → closed → resolved → settled lifecycle |
| `paper.html` | **bet** | paper trades, categorised outcomes, equity, luck z per team |
| `ledger.html` | audit | hash chain, re-verified **in your browser**, seal and settlement proofs |
| `flagged.html` | review | every unverified cell and irregularity, severity-filtered |
| `sources.html` | review | source registry, probe results, `url_validated` badges |
| `falsification.html` | research | can the gates fail? calibrated null vs planted edge, and the sample size an edge needs |
| `questions.html` | review | 15 open questions, what would change each answer |
| `suggestions.html` | review | UI and research proposals |
| `limitations.html` | review | tool-by-tool limits, data/model/security limits, maintain log |
| `coordination.html` | review | this board, rendered |

### Verify the work instead of trusting it

```bash
python3 -m pipeline.cli check-site      # links, JSON, secret scan, ledger chain, prereg hashes
python3 -m pytest tests/ -q             # 259 tests across both suites
# in a browser: ledger.html re-hashes every entry with WebCrypto and compares the chain head
```

The ledger page is the important one: the JSON encoder used by the browser
(`docs/assets/js/canonical.js`) is proven byte-identical to the Python encoder by
`tests/test_canonical_js.py`, which runs both and diffs the output — so a green tick on that page
is a real verification, not decoration.

## Automation

| Workflow | Trigger | What it does |
|---|---|---|
| `.github/workflows/ci.yml` | every push / PR | tests, prereg re-verify, rebuild, `check-site` |
| `.github/workflows/refresh.yml` | cron 11:00 + 21:00 UTC, manual | probe sources, signed Kalshi status, gate-checked rebuild; publishes only if a dataset actually passed its gates |

The refresh job is where the blank cells get filled: on a GitHub runner the sports hosts are
reachable. It refuses to commit when zero datasets pass the gates, so a bad night cannot replace
verified data with guesses.

## Honest limitations

See **`docs/limitations.html`** (and `LIMITATIONS.md`). The short version:

1. This session's sandbox can only reach `github.com`, `codeload.github.com`, `api.github.com`,
   `registry.npmjs.org`, `pypi.org`, `files.pythonhosted.org`. Every sports and Kalshi host fails
   to connect (curl `000`; the code's own probe records `TLS/SSL connection has been closed`, i.e.
   the egress proxy resets the handshake). So: no official stats were fetched, and no demo order
   was placed.
2. Therefore the Bet surface is empty **by design** — the gate refuses to publish picks without
   verified inputs. The gate itself is tested.
3. The Kalshi private key pasted in chat was used once, from `/tmp`, and deleted; only the derived
   public key (`3d9e7741cf73ab58eaf31f7205b427b3962a505089a2347570185dda9236bfc5`) is published.
   It was still exposed in chat — rotate it.
4. Connected tools: GitHub, Notion and Linear were used. Vercel, Supabase and Google
   Docs/Sheets/Slides were **not** used and nothing here claims otherwise; the per-tool status
   table is on `docs/limitations.html`.

## Repo layout

```
pipeline/           engine (stdlib only for the core)
  core/             provenance, stats, estimators, minutes, rest, parlay, ledger, prereg, gates
  kalshi/           signing, REST client, paper engine, event lifecycle
  sim/              market simulator, strategy lab
  collectors/       official-source registry + reachability probes
  build/            site data builder
docs/               published site (GitHub Pages source)
prereg/             frozen strategy pre-registrations (hashed)
artifacts/          probe evidence, ledger, paper state, lab results, signing self-check
.github/workflows/  CI and the scheduled gate-checked refresh
tests/              test suite
COORDINATION.md     shared task board (read this before editing)
LIMITATIONS.md      limits, stated on GitHub as well as on the site

python/ src/        earlier sessions' clients, pipeline and fetch helpers (preserved)
assets/ data/       earlier sessions' dashboard assets and captured JSON/CSV
official_data/      earlier sessions' official captures, with per-row source URLs
reviews/            earlier sessions' line-by-line review notes
docs/legacy/        earlier sessions' published site, archived verbatim
```

### Earlier sessions' pages at the repository root

These are served from the repo root by GitHub Pages' *legacy* paths only if configured; the
published site is `docs/`. They exist and are kept for review:
[projection](projection.html) · [bet](bet.html) · [events](events.html) ·
[strategies](strategies.html) · [review register](review.html) · [audit](audit.html) ·
[dashboard](dashboard.html) · [official capture](official-data.html) ·
[strategy register](strategy-register.html) · [portfolio](portfolio.html).

Values on `official-data.html` come from a parallel session's capture and were **not**
independently re-fetched; treat them as a lead, not as verified input.

### Practical notes for whoever picks this up

- `python/` and `src/` are **not** wired to `pipeline/`; they are two different implementations of
  the same brief, kept for review. A fix in one does not reach the other.
- The Pages site is `docs/`. The root `*.html` files are the earlier sessions' pages and are not
  what gets published.
- Credentials must never appear in files, browser code, or chat. The chat-exposed Kalshi key must be
  rotated (Linear X24-37).
- Local mock tests and synthetic paper accounting are never evidence of exchange authentication or
  of profitable performance.

## Scheduled data refresh (session arena-745a368d)
`.github/workflows/data_refresh.yml` runs every 30 min on GitHub-hosted runners with **no exchange credentials**: NBA official results feed (two-source verified; currently blocked by the NBA CDN, see Flagged F-13), Kalshi public snapshot (`data/site/kalshi/`), and simulated paper trades (`python/kalshi_paper.py`, pre-registered spec `data/strategies/kalshi_jump_reversion_v2.json`). Commits use `[skip ci]`; the public site picks up new data on the next Pages deploy.
