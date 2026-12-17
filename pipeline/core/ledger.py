"""Tamper-evident ledger.

Each entry commits to the previous entry's hash, so changing any published pick breaks every
later entry and any verifier notices at the exact sequence number that was altered.

Lifecycle for a pick:

1. ``seal_pick`` before tip-off → entry kind ``pick_seal`` with the payload hash inside the
   chain. The head hash is what gets published (site + commit) at that moment.
2. ``settle`` after the official final is verified → entry kind ``settlement`` referencing the
   seal's entry hash, plus the resolution (YES/NO) and the evidence hash.
3. ``verify()`` recomputes the whole chain and every payload hash.

The ledger is append-only JSONL. Rewriting history is detectable; that is the only property
that matters, and it is tested (``tests/test_ledger.py``).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Iterable

from .canonical import canonical_json, merkle_root, sha256_obj
from .provenance import iso, utcnow

ZERO_HASH = "0" * 64


@dataclass
class Entry:
    seq: int
    ts: str
    kind: str
    subject: str
    payload: dict[str, Any]
    payload_hash: str
    prev_hash: str
    hash: str
    meta: dict[str, Any] = field(default_factory=dict)

    def body(self) -> dict[str, Any]:
        return {
            "seq": self.seq, "ts": self.ts, "kind": self.kind, "subject": self.subject,
            "payload_hash": self.payload_hash, "prev_hash": self.prev_hash,
        }

    def to_dict(self) -> dict[str, Any]:
        d = self.body()
        d.update({"payload": self.payload, "hash": self.hash, "meta": self.meta})
        return d


class Ledger:
    def __init__(self, entries: list[Entry] | None = None):
        self.entries: list[Entry] = entries or []

    # ---- io ---------------------------------------------------------------------------
    @classmethod
    def load(cls, path: str) -> "Ledger":
        if not os.path.exists(path):
            return cls()
        out: list[Entry] = []
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    d = json.loads(line)
                    out.append(Entry(**d))
        return cls(out)

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            for e in self.entries:
                fh.write(canonical_json(e.to_dict()) + "\n")

    # ---- append -----------------------------------------------------------------------
    @property
    def head(self) -> str:
        return self.entries[-1].hash if self.entries else ZERO_HASH

    def append(self, kind: str, subject: str, payload: dict[str, Any],
               meta: dict[str, Any] | None = None, ts: str | None = None) -> Entry:
        e = Entry(
            seq=len(self.entries) + 1,
            ts=ts or iso(utcnow()) or "",
            kind=kind,
            subject=subject,
            payload=payload,
            payload_hash=sha256_obj(payload),
            prev_hash=self.head,
            hash="",
            meta=meta or {},
        )
        e.hash = sha256_obj(e.body())
        self.entries.append(e)
        return e

    def seal_pick(self, pick_id: str, payload: dict[str, Any], **kw: Any) -> Entry:
        return self.append("pick_seal", pick_id, payload, **kw)

    def settle(self, pick_id: str, resolution: str, evidence: dict[str, Any],
               **kw: Any) -> Entry:
        seal = self.find(kind="pick_seal", subject=pick_id)
        payload = {
            "resolution": resolution,                     # "YES" | "NO" | "VOID"
            "evidence": evidence,
            "seal_entry_hash": seal.hash if seal else None,
        }
        return self.append("settlement", pick_id, payload, **kw)

    # ---- query ------------------------------------------------------------------------
    def find(self, kind: str | None = None, subject: str | None = None) -> Entry | None:
        for e in reversed(self.entries):
            if (kind is None or e.kind == kind) and (subject is None or e.subject == subject):
                return e
        return None

    def all_of(self, kind: str) -> list[Entry]:
        return [e for e in self.entries if e.kind == kind]

    # ---- verification -----------------------------------------------------------------
    def verify(self) -> dict[str, Any]:
        problems: list[str] = []
        prev = ZERO_HASH
        for i, e in enumerate(self.entries):
            if e.seq != i + 1:
                problems.append(f"entry {i + 1}: seq is {e.seq}, expected {i + 1}")
            if e.prev_hash != prev:
                problems.append(f"entry {e.seq}: prev_hash mismatch (chain broken)")
            if sha256_obj(e.payload) != e.payload_hash:
                problems.append(f"entry {e.seq}: payload hash mismatch (payload altered)")
            recomputed = sha256_obj(e.body())
            if recomputed != e.hash:
                problems.append(f"entry {e.seq}: entry hash mismatch (entry altered)")
            prev = e.hash
        sealed = {e.subject for e in self.all_of("pick_seal")}
        settled = {e.subject for e in self.all_of("settlement")}
        return {
            "ok": not problems,
            "entries": len(self.entries),
            "head": self.head,
            "problems": problems,
            "sealed_picks": len(sealed),
            "settled_picks": len(settled),
            "unsettled": sorted(sealed - settled),
            "merkle_root": merkle_root([e.hash for e in self.entries]),
        }

    def to_dict(self) -> dict[str, Any]:
        v = self.verify()
        return {
            "verification": v,
            "entries": [e.to_dict() for e in self.entries],
        }


def tamper_demo() -> dict[str, Any]:
    """Prove the chain detects an edit. Used by tests and by the site's ledger page."""
    led = Ledger()
    led.seal_pick("demo-1", {"market": "DEMO", "side": "YES", "price": 0.42})
    led.seal_pick("demo-2", {"market": "DEMO", "side": "NO", "price": 0.55})
    before = led.verify()
    led.entries[0].payload["price"] = 0.99
    after = led.verify()
    return {"before_ok": before["ok"], "after_ok": after["ok"],
            "detected": (not after["ok"]) and before["ok"],
            "problems": after["problems"]}
