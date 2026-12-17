# GitHub Pages deployment

The Signal Desk is an isolated static subsite: `signal-desk.html` and its `signal-*.html` category pages use `assets/site.css`, `assets/site.js`, and the JSON bundle under `data/site/signal-desk/`. The existing repository Pages pipeline builds the root-level HTML, copies `assets/`, `data/site/`, and `docs/*.md` into `_site`, then uploads that artifact. The Signal Desk files are included by that existing packaging path without replacing the main site or its Pages workflow.

`tools/build_site.py` creates a Signal Desk-only local artifact for preview/link checking. It is not the production deployment workflow. The production build and deployment status must be inspected from the repository's GitHub Actions run and Pages settings after merge.

The static site has no server-side credentials or shared database. It must stay read-only for account actions. If external browser requests fail, use an approved server-side collector rather than adding a key or signed request to the page.
