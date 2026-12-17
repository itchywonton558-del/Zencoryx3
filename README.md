# Zencoryx3 · Sports Markets Lab

An evidence-first research dashboard for NBA, NFL, NCAA football, NCAA men's and women's basketball props, plus a separate Kalshi demo-market monitor and paper-trading research scaffold.

**GitHub Pages:** https://itchywonton558-del.github.io/Zencoryx3/ (available only after Pages is enabled and a deployment succeeds).

## What is present

- Static, multi-page dashboard with separate projection and gated bet surfaces, event monitor, strategy lab, portfolio/ledger, review register and suggestions.
- A Python Kalshi demo API client, local mock tests, a daily workflow, strategy/data/ledger scaffolds and preregistration JSON examples inherited from the repository's earlier work.
- Empty, fail-closed public data fixtures. No verified slate, player props, injury reports, prices, results, trades or returns are currently published.
- Candidate source links are catalogued as **unverified** in `data/source-register.json` and on the Flagged for Review page.

The existing Python pipeline is a scaffold, not a verified official-source ingest: `python/run_daily.py` reads local `data/inputs/*.json` but does not fetch official schedules, standings, stats, injury PDFs or DraftKings lines. The daily GitHub Action does not make those inputs appear. Kalshi API calls and authenticated activity were not exercised in this session. Do not interpret the code's existence as live functionality or profitable performance.

Kalshi binary event contracts are not interchangeable with sportsbook player props. A valid market mapping, price source, fee model and exact settlement semantics are required before comparison or simulated execution.

## Run locally

```sh
python3 -m http.server 8000 --bind 0.0.0.0
# open http://localhost:8000
```

Run isolated mock tests after installing the declared dependencies:

```sh
pip install -r python/requirements.txt
python python/tests/test_all.py
node scripts/check-site.mjs
node --check assets/app.js
```

Do not provide credentials to the browser or commit them. The demo client reads `KALSHI_KEY_ID` and `KALSHI_PRIVATE_KEY` from its process environment. A private key was disclosed in the request; treat it as compromised and rotate/revoke it before any use. The static site cannot securely hold signing keys.

## Key pages and documentation

- `index.html` — dashboard landing page
- `dashboard.html` — Kalshi market / order-book monitor scaffold
- `projection.html`, `bet.html`, `picks.html` — distinct projection and gated-bet views
- `events.html` — timestamped event chart schema and jump monitor
- `strategies.html`, `strategy-register.html` — hypotheses and pre-registered strategy definitions
- `portfolio.html`, `ledger.html` — paper ledger status and hash-chain scaffold
- `review.html`, `flagged.html`, `suggestions.html`, `suggestion-register.html`
- `docs/validation-protocol.md` — robust evaluation specification
- `docs/EXECUTIVE_SUMMARY.md`, `docs/HYPOTHESIS.md`, `docs/METHODOLOGY.md`, `docs/LIMITATIONS.md`, `docs/QUESTIONS.md`, `docs/SUGGESTIONS.md`
- `COORDINATION.md` — task history, source status, verification and irregularities

## Safety and evidence policy

Never put API private keys in source, browser code, issues or logs. Keep trade operations demo-only, server-side and disabled until exact endpoint allowlisting, idempotency, strict exposure controls, audit/reconciliation, a kill switch, secure secrets and all source/strategy gates are proven. No real-money execution is implemented or enabled. Empty values stay empty; unverified items remain flagged.
