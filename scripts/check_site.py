#!/usr/bin/env python3
"""Check local HTML href/src targets and fragment IDs without external requests."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import sys

ROOT = Path(__file__).resolve().parents[1]


class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.ids = set()
        self.table_rows = []
        self.current_row = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if tag == "tr":
            self.current_row = {"header": False, "linked": False}
        elif self.current_row is not None:
            if tag in ("th", "thead"):
                self.current_row["header"] = True
            if tag == "a" and attrs.get("href"):
                self.current_row["linked"] = True
        for attr in ("href", "src"):
            if attrs.get(attr):
                self.links.append(attrs[attr])

    def handle_endtag(self, tag):
        if tag == "tr" and self.current_row is not None:
            self.table_rows.append(self.current_row)
            self.current_row = None


files = sorted([*ROOT.glob("*.html"), *ROOT.glob("pages/*.html")])
parsed = {}
errors = []
for file in files:
    parser = Links()
    parser.feed(file.read_text(encoding="utf-8"))
    parsed[file.resolve()] = parser

for file in files:
    parser = parsed[file.resolve()]
    for row_number, row in enumerate(parser.table_rows, start=1):
        if not row["header"] and not row["linked"]:
            errors.append(f"{file.relative_to(ROOT)}: data table row {row_number} has no source/reference link")
    for href in parser.links:
        parsed_url = urlsplit(href)
        if parsed_url.scheme or parsed_url.netloc or href.startswith(("data:", "javascript:")):
            continue
        path = unquote(parsed_url.path)
        target = (file.parent / path).resolve() if path else file.resolve()
        if not target.is_file():
            errors.append(f"{file.relative_to(ROOT)}: missing local target {href!r}")
            continue
        if parsed_url.fragment and target.suffix.lower() == ".html":
            target_parser = parsed.get(target)
            if target_parser is None:
                target_parser = Links()
                target_parser.feed(target.read_text(encoding="utf-8"))
            if unquote(parsed_url.fragment) not in target_parser.ids:
                errors.append(f"{file.relative_to(ROOT)}: missing fragment #{parsed_url.fragment} in {target.relative_to(ROOT)}")

if errors:
    print("Site link check failed:")
    print("\n".join(f"- {error}" for error in errors))
    sys.exit(1)
print(f"Checked {len(files)} HTML pages; all local links and fragments resolve. External links were not fetched.")
