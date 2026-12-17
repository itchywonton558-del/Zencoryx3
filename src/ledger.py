"""Tamper-evident ledger: SHA-256 hash chain.
Hash each published pick, publish hash BEFORE tip, verify AFTER settlement.
Settlement stamp visible. Settle from official finals only.
"""
from __future__ import annotations
import hashlib
import json
from datetime import datetime, timezone


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def hash_pick(pick: dict) -> str:
    return hashlib.sha256(canonical(pick).encode()).hexdigest()


class Ledger:
    def __init__(self, path: str):
        self.path = path
        self.entries: list[dict] = []
        try:
            with open(path) as f:
                self.entries = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.entries = []

    def _prev_hash(self) -> str:
        return self.entries[-1]["hash"] if self.entries else "GENESIS"

    def seal(self, pick: dict) -> dict:
        """Seal a pick BEFORE tip. Returns entry with hash + timestamp."""
        entry = {
            "pick": pick,
            "prev_hash": self._prev_hash(),
            "sealed_at": datetime.now(timezone.utc).isoformat(),
            "settled": False,
            "settlement": None,
            "settlement_stamp": None,
        }
        entry["hash"] = hashlib.sha256(
            (entry["prev_hash"] + canonical(pick)).encode()).hexdigest()
        self.entries.append(entry)
        self._save()
        return entry

    def settle(self, pick_hash: str, result: str, official_source: str) -> dict | None:
        """Settle from official finals. result in {win, loss, void}."""
        for e in self.entries:
            if e["hash"] == pick_hash and not e["settled"]:
                e["settled"] = True
                e["settlement"] = {"result": result, "official_source": official_source}
                e["settlement_stamp"] = datetime.now(timezone.utc).isoformat()
                self._save()
                return e
        return None

    def verify(self) -> dict:
        """Verify full chain. Returns {ok, checked, broken_at}."""
        prev = "GENESIS"
        for i, e in enumerate(self.entries):
            if e["prev_hash"] != prev:
                return {"ok": False, "checked": i, "broken_at": i}
            expect = hashlib.sha256(
                (e["prev_hash"] + canonical(e["pick"])).encode()).hexdigest()
            if expect != e["hash"]:
                return {"ok": False, "checked": i, "broken_at": i}
            prev = e["hash"]
        return {"ok": True, "checked": len(self.entries), "broken_at": None}

    def _save(self):
        with open(self.path, "w") as f:
            json.dump(self.entries, f, indent=2)
