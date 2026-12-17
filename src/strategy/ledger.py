"""Tamper-evident ledger: hash every published pick BEFORE tip, settle AFTER
official final, verify the chain afterward (user requirement).

Format: append-only JSONL. Each line:
  {"ts", "type", "payload", "prev_hash", "hash"}
  hash = sha256(canonical_json({ts,type,payload,prev_hash}))
Genesis prev_hash = "0"*64.

Settlement appends type="settlement" referencing the pick's hash. Verification
walks the chain and recomputes every hash; any edit breaks it.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any, Callable, Iterator

GENESIS = "0" * 64


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def entry_hash(ts: float, typ: str, payload: Any, prev_hash: str) -> str:
    return hashlib.sha256(
        canonical({"ts": ts, "type": typ, "payload": payload,
                   "prev_hash": prev_hash}).encode()).hexdigest()


class Ledger:
    def __init__(self, path: str):
        self.path = path

    def _read(self) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        out = []
        with open(self.path) as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out

    @property
    def entries(self) -> list[dict]:
        return self._read()

    def tip(self) -> str:
        rows = self._read()
        return rows[-1]["hash"] if rows else GENESIS

    def append(self, typ: str, payload: Any) -> dict:
        rows = self._read()
        prev = rows[-1]["hash"] if rows else GENESIS
        ts = time.time()
        e = {"ts": ts, "type": typ, "payload": payload, "prev_hash": prev,
             "hash": entry_hash(ts, typ, payload, prev)}
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "a") as f:
            f.write(json.dumps(e, sort_keys=True) + "\n")
        return e

    def verify(self) -> tuple[bool, str]:
        """Recompute the whole chain; returns (ok, message)."""
        rows = self._read()
        prev = GENESIS
        for i, e in enumerate(rows):
            if e.get("prev_hash") != prev:
                return False, f"entry {i}: prev_hash mismatch (chain broken)"
            recomputed = entry_hash(e["ts"], e["type"], e["payload"], prev)
            if recomputed != e.get("hash"):
                return False, f"entry {i}: hash mismatch (payload edited)"
            prev = e["hash"]
        return True, f"{len(rows)} entries verified, tip={prev[:12]}…"

    def publish_tip(self) -> str:
        """Current tip hash — the value to publish externally (commit/PR note)
        BEFORE tip-off so later tampering is detectable."""
        return self.tip()

    def find(self, predicate: Callable[[dict], bool]) -> Iterator[dict]:
        for e in self._read():
            if predicate(e):
                yield e
