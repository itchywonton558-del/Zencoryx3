# Slate research desk

Evidence-first static dashboard for sports and prediction market research. **Research only:** no feeds, bets, orders, projections, settlement or profit claims are implemented. See [limitations](docs/LIMITATIONS.md) and [research protocol](docs/RESEARCH.md).

Open `index.html` directly or serve the repository with `python3 -m http.server 8000`. The chart interval buttons change selection only; they do not load market data. No credentials should be placed in the repository or frontend.

Run `node --test tests/*.test.js` to validate local navigation, source links, and basic safety assertions. A GitHub Actions Pages workflow deploys the static site when Pages is configured for Actions and a push reaches the default branch.
