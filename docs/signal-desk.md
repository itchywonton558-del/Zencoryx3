# Signal Desk subsite

The new evidence-gated subsite is published at [`signal-desk.html`](../signal-desk.html) with separate Live Events, Projection, Bet, Strategies, Portfolio, Injuries, Research, Sources, Suggestions, and Flagged for Review pages. It is deliberately namespaced to avoid replacing the existing root dashboard and pages while parallel integration work is in flight.

Data used by the subsite lives under `data/site/signal-desk/`; its preregistration manifest hashes the exact strategy JSON. The repository's current Pages packager includes root HTML, `assets/`, `data/site/`, and Markdown files directly under `docs/`.

**Integration request:** add a link to `signal-desk.html` in the root site's navigation when the owner of the shared root `index.html`/navigation next integrates the changes. That file is outside this subsite's scoped edits and was preserved.
