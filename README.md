# Zencoryx3 — evidence-gated sports prediction-market research engine

A research system for pricing NBA / NFL / NCAA football / NCAA men's and women's basketball
markets, testing the prices against a **paper** Kalshi demo account, and publishing only what
passes verification gates.

Live site: **https://itchywonton558-del.github.io/Zencoryx3/**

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

## Honest limitations

See **`docs/limitations.html`** (and `LIMITATIONS.md`). The short version:

1. This session's sandbox can only reach `github.com`, `codeload.github.com`, `api.github.com`,
   `registry.npmjs.org`, `pypi.org`, `files.pythonhosted.org`. Every sports and Kalshi host
   returned curl `000`. So: no official stats were fetched, and no demo order was placed.
2. Therefore the Bet surface is empty **by design** — the gate refuses to publish picks without
   verified inputs. The gate itself is tested.
3. The Kalshi private key pasted in chat was never written to this repo; rotate it.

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
artifacts/          probe evidence, ledger, paper state, lab results
tests/              test suite
COORDINATION.md     shared task board (read this before editing)
```
