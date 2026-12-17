# Zencoryx3

Prototype for player-prop research (NBA, NFL, NCAAF men's, NCAAB men's & women's) and Kalshi demo-market monitoring. It is not currently a live data feed or automated trading system: picks require local sourced inputs, and no demo orders are placed by the daily job. See `docs/LIMITATIONS.md` before using any output.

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
