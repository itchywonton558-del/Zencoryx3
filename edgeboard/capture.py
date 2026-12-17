"""Observed-capture loading and freshness gates.

The capture document (docs/data/kalshi_sports.json) is written by
scripts/kalshi_sports.py on a GitHub runner with one provenance row per HTTP
request. This module validates its shape, hashes it, and decides whether it is
fresh enough to publish signals against — a stale capture fails closed: rows
are still evaluated, but every signal carries the 'capture_stale' blocker.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Any, Optional

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_CAPTURE = os.path.join(ROOT, "docs", "data", "kalshi_sports.json")

# A capture older than this cannot back a published signal. The capture job
# runs every 30 minutes; 90 minutes tolerates two missed schedules while
# still being the same trading day.
FRESH_LIMIT_MINUTES = 90.0


class CaptureError(RuntimeError):
    """The capture document is missing, malformed, or lacks required shape."""


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def load_capture(path: str = DEFAULT_CAPTURE) -> dict:
    """Load and structurally validate the observed capture document."""
    if not os.path.exists(path):
        raise CaptureError(f"capture document missing: {path}")
    try:
        doc = json.load(open(path, encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CaptureError(f"capture document is not valid JSON: {exc}") from exc
    for key in ("generated_at", "data_class", "markets", "provenance"):
        if key not in doc:
            raise CaptureError(f"capture document missing required key {key!r}")
    if not isinstance(doc.get("markets"), list):
        raise CaptureError("capture 'markets' must be a list")
    for i, m in enumerate(doc["markets"]):
        for key in ("ticker", "api_market_url", "status"):
            if key not in m:
                raise CaptureError(
                    f"markets[{i}] missing {key!r} — every row needs a source URL")
    try:
        parse_iso(doc["generated_at"])
    except ValueError as exc:
        raise CaptureError(f"generated_at is not an ISO timestamp: {exc}") from exc
    return doc


def freshness(doc: dict, now: Optional[datetime] = None,
              limit_minutes: float = FRESH_LIMIT_MINUTES) -> dict:
    """Age and verdict for the capture: fresh rows may publish, stale fail closed."""
    now = now or now_utc()
    gen = parse_iso(doc["generated_at"])
    if gen.tzinfo is None:
        gen = gen.replace(tzinfo=timezone.utc)
    age = (now - gen).total_seconds() / 60.0
    fresh = 0 <= age <= limit_minutes
    return {
        "generated_at": doc["generated_at"],
        "age_minutes": round(age, 2),
        "limit_minutes": limit_minutes,
        "fresh": fresh,
        "verdict": "fresh" if fresh else (
            "future_dated" if age < 0 else "stale"),
    }


def provenance_summary(doc: dict) -> dict:
    rows = doc.get("provenance") or []
    ok = sum(1 for r in rows if int(r.get("status") or 0) == 200)
    retrieved = sorted({r.get("retrieved_at") for r in rows if r.get("retrieved_at")})
    return {
        "requests": len(rows),
        "requests_ok": ok,
        "retrieved_at_first": retrieved[0] if retrieved else None,
        "retrieved_at_last": retrieved[-1] if retrieved else None,
    }
