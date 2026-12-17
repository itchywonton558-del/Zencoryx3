"""Verification gate for official_data/ and the static site (run before publish).

Checks (exit 1 on any failure):
  1. Every CSV/JSON capture: any non-empty value in a row -> that row has an https
     source_url on an allowlisted official host.
  2. Every blank data cell -> the row's status_note explains why (no silent blanks).
  3. official-data.html is byte-identical to what build_official_page.py generates now.
  4. Every local href/src in root *.html points to an existing file.
"""
from __future__ import annotations
import csv, glob, json, os, re, sys
from urllib.parse import urlparse

HERE = os.path.dirname(__file__)
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
from build_official_page import build, OUT  # noqa: E402

ALLOWED_HOSTS = {"www.nba.com", "external-api.demo.kalshi.co", "sportsbook.draftkings.com", "docs.kalshi.com"}
META = {"source_url", "event_url", "retrieved_date", "status_note", "season_filter_seen", "start_time_as_shown"}
errors: list[str] = []


def _ok_source(url: str, where: str) -> None:
    p = urlparse(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS:
        errors.append(f"{where}: source '{url}' is not https on an allowlisted official host")


def check_csv(path: str) -> None:
    name = os.path.basename(path)
    with open(path, newline="", encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            where = f"{name}:{i}"
            src = row.get("source_url", "")
            values = {k: v for k, v in row.items() if k not in META}
            if any(v for v in values.values()):
                _ok_source(src, where)
                if not src:
                    errors.append(f"{where}: values present without source_url")
            for k, v in values.items():
                if v == "" and not row.get("status_note", "").strip():
                    errors.append(f"{where}: blank '{k}' with no status_note explanation")
            if row.get("event_url"):
                _ok_source(row["event_url"], where + " event_url")


def check_json(path: str) -> None:
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    _ok_source(d.get("source_url", ""), os.path.basename(path))
    _ok_source(d.get("official_docs", ""), os.path.basename(path) + " official_docs")


def check_page_in_sync() -> None:
    with open(OUT, encoding="utf-8") as f:
        on_disk = f.read()
    if on_disk != build():
        errors.append("official-data.html is stale: run python scripts/build_official_page.py")


def check_local_links() -> None:
    pat = re.compile(r'(?:href|src)=["\']([^"\'#?]+)')
    for page in glob.glob(os.path.join(ROOT, "*.html")):
        with open(page, encoding="utf-8", errors="replace") as f:
            for target in pat.findall(f.read()):
                if target.startswith(("http://", "https://", "mailto:", "data:", "//")):
                    continue
                if "${" in target or "{" in target:  # JS template literal, resolved at runtime
                    continue
                if not os.path.exists(os.path.join(ROOT, target)):
                    errors.append(f"{os.path.basename(page)}: broken local link '{target}'")


def main() -> int:
    base = os.path.join(ROOT, "official_data")
    for p in glob.glob(os.path.join(base, "*.csv")):
        check_csv(p)
    for p in glob.glob(os.path.join(base, "*.json")):
        check_json(p)
    check_page_in_sync()
    check_local_links()
    if errors:
        print("VERIFY FAILED:")
        for e in errors:
            print(" -", e)
        return 1
    print("VERIFY OK: official_data sources valid, blanks explained, page in sync, local links resolve")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
