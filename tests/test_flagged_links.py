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


def test_xv3_rows_survive_a_rebuild(tmp_path, monkeypatch):
    ids = {item.get("id") for item in _flagged_items()}
    for want in ("F-XV3-1", "F-XV3-2", "F-XV3-3", "F-XV3-4"):
        assert want in ids, f"{want} missing from flagged.json (generator dropped it?)"
    # The generator is the only writer of flagged.json: a rebuild must not
    # silently drop hand-added rows (REQ-M3, reproduced 2026-12-17: 34 -> 30).
    # These builders also write their output, so redirect that side effect to
    # tmp_path. A read-only regression test must never dirty published data.
    import sys
    sys.path.insert(0, ROOT)
    import pipeline.build.build_site as build_site

    published = {
        name: open(os.path.join(DOCS, "data", name), "rb").read()
        for name in ("sources.json", "flagged.json")
    }
    monkeypatch.setattr(build_site, "DATA_DIR", str(tmp_path))
    generated = {
        i["id"]
        for i in build_site.build_flagged(build_site.build_sources())["items"]
    }
    assert {"F-XV3-1", "F-XV3-2", "F-XV3-3", "F-XV3-4"} <= generated
    assert (tmp_path / "sources.json").is_file()
    assert (tmp_path / "flagged.json").is_file()
    for name, before in published.items():
        with open(os.path.join(DOCS, "data", name), "rb") as fh:
            assert fh.read() == before, f"read-only test rewrote published {name}"


def test_the_audit_is_reachable_from_the_review_queue():
    links = {item.get("link") for item in _flagged_items()}
    assert "falsification.html" in links, (
        "F-14/F-16/F-17 must point at the published falsification audit")
