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
    """Hash chain over a JSON file.

    Two on-disk shapes occur in this repository: a bare list of entries, and a
    wrapper object ``{"schema_version": ..., "entries": [...]}`` written by the
    newer ``pipeline`` package. Both are accepted; the wrapper is preserved on
    save so this class never rewrites another writer's file into its own shape.
    """

    def __init__(self, path: str):
        self.path = path
        self.entries: list[dict] = []
        self._wrapper: dict | None = None
        try:
            with open(path) as f:
                data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            data = None
        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            self._wrapper = {k: v for k, v in data.items() if k != "entries"}
            self.entries = data["entries"]
        elif isinstance(data, list):
            self.entries = data

    def _prev_hash(self) -> str:
        return self.entries[-1]["hash"] if self.entries else "GENESIS"

    def seal(self, pick: dict) -> dict:
        """Seal a pick BEFORE tip. Returns entry with hash + timestamp.

        Idempotent: re-sealing a pick that is already in the chain returns the
        existing entry instead of appending a duplicate. Picks that should be
        distinct across days must carry a ``slate_date``/``game_id``.
        """
        target = canonical(pick)
        for e in self.entries:
            if isinstance(e, dict) and canonical(e.get("pick", {})) == target:
                return e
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
            if not isinstance(e, dict):
                return {"ok": False, "checked": i, "broken_at": i}
            if e["prev_hash"] != prev:
                return {"ok": False, "checked": i, "broken_at": i}
            expect = hashlib.sha256(
                (e["prev_hash"] + canonical(e["pick"])).encode()).hexdigest()
            if expect != e["hash"]:
                return {"ok": False, "checked": i, "broken_at": i}
            prev = e["hash"]
        return {"ok": True, "checked": len(self.entries), "broken_at": None}

    def _save(self):
        out = {**self._wrapper, "entries": self.entries} if self._wrapper is not None else self.entries
        with open(self.path, "w") as f:
            json.dump(out, f, indent=2)
