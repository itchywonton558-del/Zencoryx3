"""Event lifecycle tracking: open → closed → resolved (YES/NO) → settled.

The requirement that matters here is *"track events until they have resolved, and record how
they resolved — yes or no"*. So an event row is never deleted and never re-opened; it walks a
one-way state machine, and settlement is refused until an official final-score cell carries
``VERIFIED`` status.

Every price tick kept here also feeds the dashboard's jump detector: a move of at least
``JUMP_THRESHOLD`` dollars in either direction is recorded with its timestamp and its
``cause`` field, which stays ``unverified`` until a human (or an evidence run) attaches a
source. The UI shows the jump with a "cause unverified" chip rather than a guessed headline.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Iterable

from ..core.provenance import VERIFIED, Cell, iso, utcnow

JUMP_THRESHOLD = 0.10           # dollars of contract price
STATES = ("open", "closed", "resolved", "settled")


@dataclass
class PricePoint:
    ts: str
    yes_price: float            # dollars, 0..1
    yes_ask: float | None = None
    yes_bid: float | None = None
    contracts_available: int | None = None   # size resting at the best ask
    source: str = "unverified"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Event:
    event_ticker: str
    title: str
    category: str
    market_ticker: str
    open_time: str | None = None
    close_time: str | None = None
    state: str = "open"
    resolution: str | None = None        # "YES" | "NO" | "VOID"
    resolved_at: str | None = None
    settled_at: str | None = None
    settlement_evidence: dict[str, Any] | None = None
    prices: list[PricePoint] = field(default_factory=list)
    jumps: list[dict[str, Any]] = field(default_factory=list)
    feeds: list[str] = field(default_factory=list)

    # -- state machine ------------------------------------------------------------------
    def _require(self, allowed: Iterable[str], action: str) -> None:
        if self.state not in allowed:
            raise ValueError(f"cannot {action} while state={self.state}")

    def close(self, ts: str | None = None) -> None:
        self._require(("open",), "close")
        self.state = "closed"
        self.close_time = ts or iso(utcnow())

    def resolve(self, resolution: str, ts: str | None = None) -> None:
        if resolution not in ("YES", "NO", "VOID"):
            raise ValueError("resolution must be YES, NO or VOID")
        self._require(("open", "closed"), "resolve")
        self.state = "resolved"
        self.resolution = resolution
        self.resolved_at = ts or iso(utcnow())

    def settle(self, final_score: dict[str, Cell], ts: str | None = None) -> dict[str, Any]:
        """Settle only when the official final score is VERIFIED for both teams."""
        self._require(("resolved",), "settle")
        problems = [k for k, c in final_score.items() if c.status != VERIFIED]
        if problems:
            return {"settled": False,
                    "reason": "final score not verified for: " + ", ".join(problems),
                    "blocked_cells": problems}
        self.state = "settled"
        self.settled_at = ts or iso(utcnow())
        self.settlement_evidence = {k: c.to_dict() for k, c in final_score.items()}
        return {"settled": True, "resolution": self.resolution, "at": self.settled_at}

    # -- market data --------------------------------------------------------------------
    def add_price(self, point: PricePoint) -> dict[str, Any] | None:
        """Append a tick and return a jump record if this tick moved >= $0.10."""
        prev = self.prices[-1] if self.prices else None
        self.prices.append(point)
        if prev is None:
            return None
        delta = point.yes_price - prev.yes_price
        if abs(delta) >= JUMP_THRESHOLD - 1e-9:
            jump = {
                "from_ts": prev.ts, "to_ts": point.ts,
                "from_price": prev.yes_price, "to_price": point.yes_price,
                "delta": round(delta, 4),
                "direction": "up" if delta > 0 else "down",
                "threshold": JUMP_THRESHOLD,
                "cause": None,
                "cause_status": "unverified",
                "cause_note": "no attributable public source attached; shown as unexplained",
            }
            self.jumps.append(jump)
            return jump
        return None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["n_prices"] = len(self.prices)
        d["last_price"] = self.prices[-1].yes_price if self.prices else None
        d["jumps"] = self.jumps
        d["prices"] = [p.to_dict() for p in self.prices]
        return d


class EventBook:
    """All tracked events, with the aggregates the dashboard needs."""

    def __init__(self, events: list[Event] | None = None):
        self.events: dict[str, Event] = {e.event_ticker: e for e in (events or [])}

    def upsert(self, event: Event) -> Event:
        self.events[event.event_ticker] = event
        return event

    def by_state(self, state: str) -> list[Event]:
        return [e for e in self.events.values() if e.state == state]

    def resolution_counts(self) -> dict[str, int]:
        out = {"YES": 0, "NO": 0, "VOID": 0, "unresolved": 0}
        for e in self.events.values():
            if e.resolution in ("YES", "NO", "VOID"):
                out[e.resolution] += 1
            else:
                out["unresolved"] += 1
        return out

    def all_jumps(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for e in self.events.values():
            for j in e.jumps:
                rows.append({**j, "event_ticker": e.event_ticker, "title": e.title,
                             "category": e.category})
        return sorted(rows, key=lambda r: r["to_ts"], reverse=True)

    def summary(self) -> dict[str, Any]:
        return {
            "events": len(self.events),
            "open": len(self.by_state("open")),
            "closed": len(self.by_state("closed")),
            "resolved": len(self.by_state("resolved")),
            "settled": len(self.by_state("settled")),
            "resolutions": self.resolution_counts(),
            "jumps": len(self.all_jumps()),
            "unexplained_jumps": sum(1 for j in self.all_jumps()
                                     if j.get("cause_status") == "unverified"),
        }
