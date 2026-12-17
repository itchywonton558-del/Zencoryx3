# Zencoryx3

Player-props daily picks (NBA, NFL, NCAAF men's, NCAAB men's & women's) + live Kalshi demo dashboard + strategy lab with validation gates and a tamper-evident ledger.

**Live site:** https://itchywonton558-del.github.io/Zencoryx3/ (after Pages deploy)

## Quick start
```bash
pip install -r python/requirements.txt
python python/tests/test_all.py     # mock-tested, no network needed
KALSHI_KEY_ID=... KALSHI_PRIVATE_KEY=... python python/run_daily.py
python -m http.server 8000          # open http://localhost:8000
```

## Scheduled data (GitHub runners)
`.github/workflows/daily.yml` runs every 30 min: NBA official results (two-source verified; currently blocked from the runner, see F-10), Kalshi demo public snapshot + paper trades (`python/kalshi_paper.py`), props scan. Results land in `data/`, and the job commits them to this branch.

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
