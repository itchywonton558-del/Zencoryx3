#!/usr/bin/env python3
"""Dependency-free structural checks for the static dashboard."""
from html.parser import HTMLParser
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "index.html"


class SiteAudit(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = set()
        self.links = []
        self.rows = []
        self.row = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if tag in {"a", "link", "script"}:
            ref = attrs.get("href") or attrs.get("src")
            if ref:
                self.links.append((tag, ref))
        if tag == "tr":
            self.row = {"header": False, "has_source_link": False, "text": ""}
        elif self.row is not None:
            if tag == "th":
                self.row["header"] = True
            if tag == "a":
                self.row["has_source_link"] = True

    def handle_data(self, data):
        if self.row is not None:
            self.row["text"] += data

    def handle_endtag(self, tag):
        if tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def fail(message):
    print(f"FAIL: {message}", file=sys.stderr)
    sys.exit(1)


if not INDEX.is_file():
    fail("index.html is missing")
source = INDEX.read_text(encoding="utf-8")
audit = SiteAudit()
audit.feed(source)

missing = sorted({ref for tag, ref in audit.links if ref.startswith("#") and ref[1:] not in audit.ids})
if missing:
    fail(f"broken in-page anchors: {', '.join(missing)}")

bad_rows = [row["text"].strip() for row in audit.rows if not row["header"] and not row["has_source_link"]]
if bad_rows:
    fail("table rows missing an inline source link: " + " | ".join(bad_rows))

for tag, ref in audit.links:
    if ref.startswith("http://"):
        fail(f"non-HTTPS external reference: {ref}")
    if ref.startswith("assets/") and not (ROOT / ref).is_file():
        fail(f"missing local asset referenced by {tag}: {ref}")

if re.search(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", source):
    fail("private key material must never be embedded in the static site")

for path in (ROOT / "assets/site.css", ROOT / "assets/app.js", ROOT / ".github/workflows/pages.yml"):
    if not path.is_file():
        fail(f"required file missing: {path.relative_to(ROOT)}")

print(f"PASS: {len(audit.ids)} IDs, {len(audit.links)} references, {len(audit.rows)} table rows; all local references and source-link checks passed.")
