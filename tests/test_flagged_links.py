"""Regression: links that pages render from JSON must resolve on the live site.

`docs/flagged.html` builds its Link column in the browser from
`docs/data/flagged.json`, so a broken target there is invisible to a static
href scan and to the headless render (a bad link still renders as a link).

The live site shipped `docs/docs/limitations.html` and
`docs/docs/falsification.html` — a 404 for every flagged row — because the
builder wrote paths relative to the repository root while the page resolves
them relative to `docs/`. This test pins the fixed behaviour.
"""

from __future__ import annotations

import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOCS = os.path.join(ROOT, "docs")


def _flagged_items():
    with open(os.path.join(DOCS, "data", "flagged.json"), encoding="utf-8") as fh:
        return json.load(fh).get("items", [])


def test_no_flag_link_is_root_relative():
    for item in _flagged_items():
        link = item.get("link") or ""
        assert not link.startswith("docs/"), (
            f"{item.get('id')}: 'docs/' prefix resolves to docs/docs/ on the live site")
        assert not link.startswith("/"), (
            f"{item.get('id')}: absolute path would escape the Pages sub-path")


def test_every_relative_flag_link_exists():
    missing = []
    for item in _flagged_items():
        link = item.get("link") or ""
        if not link or link.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = os.path.normpath(os.path.join(DOCS, link.split("?")[0]))
        if not os.path.exists(target):
            missing.append(f"{item.get('id')} -> {link}")
    assert not missing, "flagged rows link to missing files: " + ", ".join(missing)


def test_the_audit_is_reachable_from_the_review_queue():
    links = {item.get("link") for item in _flagged_items()}
    assert "falsification.html" in links, (
        "F-14/F-16/F-17 must point at the published falsification audit")
