"""Provenance, freshness and publishability gates.

Design contract
---------------
A number may only appear on the *publication* surface if it is backed by a
:class:`Source` record that (a) points at an official publisher, (b) was fetched during
this run, (c) returned HTTP 200, and (d) is inside its freshness window. If any of those
fail, the value is stored as ``None`` with an explicit status and the reason. The renderer
shows a blank cell plus a flag. It never guesses.

Status vocabulary is shared with the front end (``docs/assets/js/site.js``):

``VERIFIED``    fetched + hashed + fresh this run
``STALE``       fetched and hashed, but older than the dataset's freshness window
``UNVERIFIED``  no acceptable source; ``value`` is ``None``
``SIMULATED``   synthetic fixture; watermarked everywhere and never mixable with the above
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from .canonical import sha256_obj

VERIFIED = "VERIFIED"
STALE = "STALE"
UNVERIFIED = "UNVERIFIED"
SIMULATED = "SIMULATED"

#: Maximum age, in hours, of a fetched payload before it is refused for publication.
#: Every window is a pre-registered constant: changing one is a strategy change.
FRESHNESS_HOURS: dict[str, float] = {
    "schedule": 12.0,
    "standings": 24.0,
    "team_stats_traditional": 24.0,
    "team_stats_opponent": 24.0,
    "team_stats_advanced": 24.0,
    "injury_report": 6.0,
    "game_results": 12.0,
    "player_game_log": 24.0,
    "kalshi_market": 0.05,   # 3 minutes: market data dies fast
    "kalshi_orderbook": 0.05,
    # A market resolution is permanent once published by the exchange, so the evidence
    # window is generous — but still bounded, so a stale capture cannot settle a trade.
    "kalshi_resolution": 168.0,
    "arena_coordinates": 24 * 365.0,
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


@dataclass
class Source:
    """One retrieval of one official page or endpoint."""

    id: str
    name: str
    url: str
    publisher: str
    dataset: str
    retrieved_at: str | None = None      # ISO-8601 Z
    http_status: int | None = None
    sha256: str | None = None            # of the raw payload actually parsed
    content_length: int | None = None
    note: str = ""
    #: True only when a human (or CI with egress) has confirmed the URL resolves to the
    #: promised content. Until then the URL is a *candidate* source, not a source.
    url_validated: bool = False

    @property
    def is_live(self) -> bool:
        return (
            self.retrieved_at is not None
            and self.http_status == 200
            and self.sha256 is not None
            and self.url_validated
        )

    def age_hours(self, now: datetime | None = None) -> float | None:
        r = parse_iso(self.retrieved_at)
        if r is None:
            return None
        return ((now or utcnow()) - r).total_seconds() / 3600.0

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["is_live"] = self.is_live
        d["age_hours"] = None if (a := self.age_hours()) is None else round(a, 3)
        return d


@dataclass
class Cell:
    """A single fact in a table row: a value plus its evidentiary status."""

    value: Any = None
    status: str = UNVERIFIED
    source_id: str | None = None
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"value": self.value, "status": self.status,
                "source_id": self.source_id, "reason": self.reason}


def unverified(reason: str, source_id: str | None = None) -> Cell:
    return Cell(value=None, status=UNVERIFIED, source_id=source_id, reason=reason)


@dataclass
class GateResult:
    name: str
    passed: bool
    reasons: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)
    checked_at: str = field(default_factory=lambda: iso(utcnow()) or "")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def gate(name: str, passed: bool, reasons: Iterable[str] = (), **details: Any) -> GateResult:
    return GateResult(name=name, passed=bool(passed), reasons=list(reasons), details=details)


def freshness_gate(dataset: str, source: Source | None, now: datetime | None = None) -> GateResult:
    """Refuse a payload that is missing, unvalidated, non-200 or past its window."""
    if source is None:
        return gate(f"freshness:{dataset}", False, [f"no source record for dataset '{dataset}'"])
    reasons: list[str] = []
    if not source.url_validated:
        reasons.append(f"source URL not validated: {source.url}")
    if source.retrieved_at is None:
        reasons.append("never retrieved in this run (retrieved_at is null)")
    if source.http_status != 200:
        reasons.append(f"last HTTP status {source.http_status!r} (need 200)")
    if source.sha256 is None:
        reasons.append("payload hash missing (nothing parsed)")
    age = source.age_hours(now)
    limit = FRESHNESS_HOURS.get(dataset)
    if age is None:
        reasons.append("age unknown")
    elif limit is not None and age > limit:
        reasons.append(f"payload is {age:.2f}h old, window is {limit:.2f}h")
    return gate(f"freshness:{dataset}", not reasons, reasons,
                age_hours=None if age is None else round(age, 3),
                window_hours=limit, source_id=source.id, url=source.url)


def provenance_gate(cells: dict[str, Cell], sources: dict[str, Source] | None = None) -> GateResult:
    """Every cell must be VERIFIED against a live, validated source."""
    sources = sources or {}
    reasons: list[str] = []
    for name, cell in cells.items():
        if cell.status != VERIFIED:
            reasons.append(f"{name}: {cell.status}" + (f" ({cell.reason})" if cell.reason else ""))
            continue
        if cell.source_id is None:
            reasons.append(f"{name}: VERIFIED but no source_id")
        elif sources and cell.source_id not in sources:
            reasons.append(f"{name}: source_id '{cell.source_id}' not in registry")
        elif sources and not sources[cell.source_id].is_live:
            reasons.append(f"{name}: source '{cell.source_id}' is not live")
    return gate("provenance", not reasons, reasons,
                verified=sum(1 for c in cells.values() if c.status == VERIFIED),
                total=len(cells))


def publishability(gates: Iterable[GateResult]) -> dict[str, Any]:
    """Collapse a set of gate results into the one banner the UI renders."""
    gl = list(gates)
    failed = [g for g in gl if not g.passed]
    return {
        "publishable": not failed,
        "checked": len(gl),
        "failed": len(failed),
        "blocking": [{"gate": g.name, "reasons": g.reasons} for g in failed],
        "stamp": None if not failed else "BLOCKED",
        "hash": sha256_obj([g.to_dict() for g in gl]),
    }


def evidence_stamp(*, dataset: str, value: Cell, sources: dict[str, Source]) -> dict[str, Any]:
    """A UI-ready stamp: value, status, and the link a human can click to review it."""
    src = sources.get(value.source_id or "")
    return {
        "dataset": dataset,
        "value": value.value,
        "status": value.status,
        "reason": value.reason,
        "source": None if src is None else {
            "name": src.name, "url": src.url, "publisher": src.publisher,
            "retrieved_at": src.retrieved_at, "http_status": src.http_status,
            "sha256": src.sha256, "url_validated": src.url_validated,
        },
    }


def load_sources(raw: list[dict[str, Any]]) -> dict[str, Source]:
    out: dict[str, Source] = {}
    for r in raw:
        s = Source(**{k: v for k, v in r.items() if k in Source.__dataclass_fields__})
        out[s.id] = s
    return out
