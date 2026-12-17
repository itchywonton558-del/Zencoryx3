#!/usr/bin/env python3
"""Static consistency checks for the GitHub Pages site and evidence registry."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_PAGES = [
    "signal-desk.html", "signal-events.html", "signal-projection.html", "signal-betting.html", "signal-strategies.html",
    "signal-portfolio.html", "signal-injuries.html", "signal-research.html", "signal-sources.html", "signal-suggestions.html", "signal-review.html",
]
# Scan for complete PEM private-key blocks, not marker strings in signing code or
# ephemeral-key test helpers. The label backreference requires matching BEGIN/END.
PRIVATE_KEY_PEM_RE = re.compile(
    r"-----BEGIN (?P<label>(?:[A-Z0-9]+ )*PRIVATE KEY)-----\r?\n"
    r"(?:[A-Za-z0-9+/]{4,76}={0,2}\r?\n)+"
    r"-----END (?P=label)-----"
)


def has_private_key_pem(text: str) -> bool:
    return PRIVATE_KEY_PEM_RE.search(text) is not None


class LocalLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        for key in ("href", "src"):
            value = values.get(key)
            if value:
                self.links.append(value)


def load_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def check_internal_links() -> list[str]:
    errors: list[str] = []
    for relative in REQUIRED_PAGES:
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing required page: {relative}")
            continue
        parser = LocalLinkParser()
        parser.feed(path.read_text(encoding="utf-8"))
        for link in parser.links:
            parsed = urlparse(link)
            if parsed.scheme or link.startswith("//") or link.startswith("#"):
                continue
            target_path = unquote(parsed.path)
            if not target_path:
                continue
            candidate = (path.parent / target_path).resolve()
            try:
                candidate.relative_to(ROOT)
            except ValueError:
                errors.append(f"{relative}: local link escapes repository: {link}")
                continue
            if candidate.is_dir():
                candidate = candidate / "index.html"
            if not candidate.is_file():
                errors.append(f"{relative}: broken local link: {link}")
    return errors


def check_sources_and_requirements() -> list[str]:
    errors: list[str] = []
    sources_data = load_json(ROOT / "data/site/signal-desk/official_sources.json")
    sources = sources_data.get("sources", [])
    source_by_id = {item.get("id"): item for item in sources}
    if len(source_by_id) != len(sources):
        errors.append("source registry has duplicate or missing IDs")
    for item in sources:
        url = item.get("url", "")
        if not url.startswith("https://"):
            errors.append(f"source {item.get('id')}: URL must be HTTPS")
        if item.get("verification", "").startswith("verified") and not sources_data.get("checked_at_utc"):
            errors.append(f"source {item.get('id')}: marked verified without a checked_at timestamp")
    requirements = load_json(ROOT / "data/site/signal-desk/requirements.json").get("requirements", [])
    for row in requirements:
        source_ids = row.get("source_ids")
        if not source_ids:
            errors.append(f"requirement {row.get('id')}: missing official source links")
        for source_id in source_ids or []:
            if source_id not in source_by_id:
                errors.append(f"requirement {row.get('id')}: unknown source ID {source_id}")
        if row.get("status") == "verified":
            errors.append(f"requirement {row.get('id')}: no requirement is verified in this checkout")
    picks = load_json(ROOT / "data/site/signal-desk/picks.json")
    if picks.get("publication_status") != "blocked_no_verified_inputs" and not picks.get("picks"):
        errors.append("empty pick file must state that publication is blocked")
    if picks.get("picks"):
        errors.append("no picks may be published while official sources remain unverified")
    return errors


def check_preregistrations() -> list[str]:
    errors: list[str] = []
    strategy_root = ROOT / "data/site/signal-desk"
    manifest = load_json(strategy_root / "strategies/manifest.json")
    for item in manifest.get("strategies", []):
        path = strategy_root / item["path"]
        if not path.is_file():
            errors.append(f"missing strategy registration: {item['path']}")
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != item.get("sha256"):
            errors.append(f"strategy registration hash mismatch: {item['path']}")
        registration = load_json(path)
        if registration.get("registration_status") != "locked_pre_bet":
            errors.append(f"registration is not locked pre-bet: {item['path']}")
        if registration.get("first_bet_at_utc") is not None or registration.get("eligible_for_trading") is not False:
            errors.append(f"strategy must remain paper-only with no first bet: {item['path']}")
        settlement = registration.get("settlement_rule") or {}
        if not settlement.get("scope"):
            errors.append(f"strategy lacks an exact settlement scope: {item['path']}")
    if not manifest.get("strategies"):
        errors.append("strategy manifest must list pre-registered strategies")
    return errors


def check_secret_markers() -> list[str]:
    errors: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts or path.suffix in {".pyc", ".pdf"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if has_private_key_pem(text):
            errors.append(f"private-key PEM block found in {path.relative_to(ROOT)}")
    return errors


def main() -> int:
    errors = check_internal_links() + check_sources_and_requirements() + check_preregistrations() + check_secret_markers()
    if errors:
        print("Static site checks FAILED:")
        for error in errors:
            print(f" - {error}")
        return 1
    print(f"Static site checks passed: {len(REQUIRED_PAGES)} pages, source IDs and requirement links, preregistration hashes, and secret-marker scan.")
    print("External URLs were not fetched; their reachability and data authority remain unverified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
