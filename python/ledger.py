"""Tamper-evident ledger: hash each published pick BEFORE tip, verify AFTER
settlement from official finals. SHA-256 over canonical JSON."""
from __future__ import annotations
import hashlib, json, os, time

LEDGER_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "ledger.jsonl")


def canonical(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def hash_pick(pick: dict) -> str:
    return hashlib.sha256(canonical(pick).encode()).hexdigest()


def append_pick(pick: dict, path: str = LEDGER_PATH) -> str:
    """Publish hash before tip. Returns the hash."""
    h = hash_pick(pick)
    entry = {"hash": h, "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             "pick": pick, "settled": False, "outcome": None, "verified": None}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(entry) + "\n")
    return h


def settle(hash_: str, outcome: str, official_source: str, path: str = LEDGER_PATH) -> bool:
    """Settle from official finals. outcome: 'won'|'lost'|'push'. Returns True if hash matched.

    The outcome vocabulary is validated so a typo ('win') can never be
    recorded as a settlement, and the official source must be present."""
    if outcome not in ("won", "lost", "push"):
        raise ValueError(f"invalid outcome {outcome!r}: expected 'won', 'lost' or 'push'")
    if not isinstance(official_source, str) or not official_source.strip():
        raise ValueError("settlement requires a non-empty official source")
    rows = [json.loads(l) for l in open(path)] if os.path.exists(path) else []
    for r in rows:
        if r["hash"] == hash_:
            ok = hash_pick(r["pick"]) == hash_
            r["settled"] = True
            r["outcome"] = outcome
            r["official_source"] = official_source
            r["verified"] = ok
            r["settled_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            with open(path, "w") as f:
                for row in rows:
                    f.write(json.dumps(row) + "\n")
            return ok
    raise KeyError(f"hash not in ledger: {hash_}")


def verify_all(path: str = LEDGER_PATH) -> dict:
    rows = [json.loads(l) for l in open(path)] if os.path.exists(path) else []
    bad = [r["hash"] for r in rows if hash_pick(r["pick"]) != r["hash"]]
    return {"total": len(rows), "tampered": bad, "ok": not bad}
