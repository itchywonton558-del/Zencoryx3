# Zencoryx3 — Player-Prop Edge Engine + Kalshi Live Dashboard

Daily scan of NBA, NFL, NCAA Football (Men's), NCAA Basketball (Men's + Women's)
player props. **Only bets where the model number beats the DraftKings price are
published** — most days that is a few strong picks, not a long list. Daily
parlays are built only from players who cleared the line in **9 of their last
10** games, priced with measured correlation (ρ), never the naive product alone.

## What this repo does

1. **Refresh (scheduled):** official schedule, standings, team stats
   (traditional / opponent / advanced), injury reports (PDF stored + diffed),
   per-game results (one row per game, settled only after verified finals).
   Rebuild happens **only after freshness + provenance gates pass**.
2. **Model:** two independent estimators. Their **disagreement is the headline
   confidence signal**; the blend is printed underneath. Home-court advantage
   is pinned to the measured home-win rate. Luck is a per-team z-score;
   strategies leaning on a team outside the noise band are refused.
3. **Props:** 9/10 clear-rate filter → model probability vs DraftKings implied
   probability → edge gate. Rotation availability is its own column.
   Minutes redistribution is modeled explicitly when a player is out.
4. **Kalshi demo trading:** automated paper/simulated trades on the Kalshi
   demo API, tracked until resolution (YES/NO), portfolio performance,
   trades categorized by strategy/type, leaderboard of strategies.
5. **Ledger:** every published pick is SHA-256 hash-chained, hash published
   **before** tip, verified **after** settlement. Settlement stamp visible.
6. **Site:** GitHub Pages dashboard — live price chart (time × price,
   seconds/minutes/hours), liquidity depth, jump alerts ≥ $0.10, topics kept
   separate, events grouped within topic. Split into **Projection** (safe to
   publish now) and **Bet** (gated) surfaces — never mixed.

## Quick start

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python scripts/run_pipeline.py --mode simulated   # sandbox-safe
python -m unittest discover -s tests -v
python src/dashboard_server.py --port 8000        # live preview
```

Live mode (outside the sandbox, with network access to Kalshi + sports sites):

```bash
export ZENCORYX_MODE=live
export KALSHI_KEY_ID="..."          # demo key id
export KALSHI_PRIVATE_KEY="..."     # Ed25519 PEM — NEVER commit this
python scripts/run_pipeline.py --mode live
```

## Docs

| Doc | Purpose |
|-----|---------|
| [EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md) | Decision-ready summary |
| [STRATEGY_HYPOTHESIS.md](STRATEGY_HYPOTHESIS.md) | Hypothesis, test plan, robustness critique |
| [QUESTIONS.md](QUESTIONS.md) | Open questions / missing information |
| [SUGGESTIONS.md](SUGGESTIONS.md) | Site + strategy improvement suggestions |
| [LIMITATIONS.md](LIMITATIONS.md) | Connected-tool limitations + issue log |
| [COORDINATION.md](COORDINATION.md) | Parallel-session task board |
| [PRE_REGISTRATIONS/](PRE_REGISTRATIONS/) | Frozen strategy specs (before first bet) |
| [docs/](docs/) | GitHub Pages site source |

## Safety / honesty rules (enforced in code)

- No hallucinated values: any number that cannot be confirmed from an official
  source is left **blank** and flagged **unverified**.
- Simulated data is always labeled `SIMULATED` — never presented as live.
- The Kalshi private key is read from environment only and is git-ignored.
- Projection and Bet surfaces are separate pages with separate data files.
