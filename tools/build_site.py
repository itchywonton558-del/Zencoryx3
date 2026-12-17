#!/usr/bin/env python3
"""Build the isolated Signal Desk subsite for local preview and link checks.

The repository's existing GitHub Pages workflow publishes all root HTML pages,
assets/, data/site/, and docs/*.md. This helper assembles only this subsite for
local validation; it does not replace the repository's production build.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = [
    "signal-desk.html", "signal-events.html", "signal-projection.html", "signal-betting.html",
    "signal-strategies.html", "signal-portfolio.html", "signal-injuries.html",
    "signal-research.html", "signal-sources.html", "signal-suggestions.html", "signal-review.html",
]
DOCS = [
    "data-contracts.md", "kalshi-demo.md", "ledger.md", "limitations.md",
    "signal-desk.md", "site-deployment.md", "strategy-hypotheses.md", "suggestions.md",
]


def build(output: Path) -> None:
    destination = (output if output.is_absolute() else ROOT / output).resolve()
    if destination != (ROOT / "_site").resolve():
        raise ValueError("Build output is restricted to the ignored repository _site/ directory")
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    for page in PAGES:
        shutil.copy2(ROOT / page, destination / page)
    assets_dir = destination / "assets"
    assets_dir.mkdir()
    for asset in ("site.css", "site.js"):
        shutil.copy2(ROOT / "assets" / asset, assets_dir / asset)
    shutil.copytree(ROOT / "data/site/signal-desk", destination / "data/site/signal-desk")
    docs_dir = destination / "docs"
    docs_dir.mkdir()
    for doc in DOCS:
        shutil.copy2(ROOT / "docs" / doc, docs_dir / doc)
    (destination / ".nojekyll").write_text("", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("_site"))
    args = parser.parse_args()
    build(args.output)
    target = args.output if args.output.is_absolute() else ROOT / args.output
    print(f"Built local Signal Desk artifact at {target} ({sum(1 for p in target.rglob('*') if p.is_file())} files).")


if __name__ == "__main__":
    main()
