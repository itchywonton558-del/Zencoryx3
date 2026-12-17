# Zencoryx3

Research prototype for NBA, NFL, NCAAF men's, and NCAAB men's & women's player props, plus a Kalshi demo dashboard, strategy gates, and tamper-evident ledger scaffolding. Live sports-source ingestion is not implemented; daily runs currently scan only locally supplied `data/inputs/*.json` and must not be treated as a complete live picks service.

**Live site:** https://itchywonton558-del.github.io/Zencoryx3/ (after Pages deploy)

## Quick start
```bash
pip install -r python/requirements.txt
python python/tests/test_all.py     # mock-tested, no network needed
KALSHI_KEY_ID=... KALSHI_PRIVATE_KEY=... python python/run_daily.py
python -m http.server 8000          # open http://localhost:8000
```

## ⚠️ Security
Never commit a Kalshi private key. If one was ever pasted in chat, rotate it first.
Credentials live only in env vars / GitHub secrets.

## Docs
- `docs/EXECUTIVE_SUMMARY.md` — what was built and why no picks are published yet
- `docs/HYPOTHESIS.md` — strategy hypotheses + validation gates
- `docs/METHODOLOGY.md` — daily scan, estimators, rho pricing, settlement
- `docs/LIMITATIONS.md` — connected-tool limitations + issue log
- `docs/SUGGESTIONS.md` — improvement suggestions for review
- `docs/QUESTIONS.md` — open questions blocking decisions
- `COORDINATION.md` — task board / session log
