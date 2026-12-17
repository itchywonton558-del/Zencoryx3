#!/usr/bin/env python3
"""Capture a layout-mode text extraction of the newest official NBA injury-report PDF.

Token-mode pypdf output interleaves columns; layout mode preserves the table rows.
This script writes the layout text (first 4 pages) so the collector's parser can be
written from observed structure. Public GET only, no credentials.

Output: data/verification/injury_pdf_layout_sample.txt
"""
from __future__ import annotations

import io
import json
import os
import re
import ssl
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "verification", "injury_pdf_layout_sample.txt")
HUB = "https://www.nba.com/players/injury-report"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=30, context=ssl.create_default_context()) as r:
        return r.read()


def main() -> int:
    try:
        import pypdf
    except Exception as exc:  # noqa: BLE001
        print("pypdf missing:", exc)
        return 1
    html = get(HUB).decode("utf-8", "ignore")
    links = sorted(set(re.findall(
        r"https://ak-static\.cms\.nba\.com/referee/injury/Injury-Report_[0-9_\-]+(?:AM|PM)\.pdf", html)))
    if not links:
        print("no pdf links found")
        return 1
    url = links[-1]
    pdf = get(url)
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    parts = []
    for i, page in enumerate(reader.pages[:4]):
        parts.append(f"=== PAGE {i + 1} ===")
        try:
            parts.append(page.extract_text(extraction_mode="layout") or "")
        except Exception as exc:  # noqa: BLE001
            parts.append(f"[layout extraction failed: {exc}]")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(f"# source: {url}\n# bytes: {len(pdf)}\n")
        fh.write("\n".join(parts))
    print(json.dumps({"url": url, "bytes": len(pdf), "pages": len(reader.pages), "out": OUT}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
