"""Canonical serialisation + hashing helpers.

Everything that gets hashed in this repository (ledger entries, pre-registrations,
source payloads) goes through :func:`canonical_json` first, so a hash is a function of the
*content* and not of key order or whitespace.

**Cross-language contract.** The site re-verifies the ledger in the browser, so the Python and
JavaScript encoders must byte-for-byte agree. Two rules make that true:

1. keys sorted, separators ``","`` and ``":"``, no whitespace, ``ensure_ascii=False``;
2. integral floats are normalised to integers (``2.0`` → ``2``), because JSON.parse in the
   browser cannot tell ``2`` from ``2.0`` and ``JSON.stringify`` would print ``2`` while Python
   would print ``2.0`` — a difference that would look exactly like tampering.

``docs/assets/js/canonical.js`` mirrors this file, and ``tests/test_canonical_js.py`` proves the
two agree on a fixture set by running node.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

MAX_EXACT_INT = 2 ** 53


def normalise(obj: Any) -> Any:
    """Recursively normalise values into the cross-language canonical form."""
    if isinstance(obj, float):
        if obj.is_integer() and abs(obj) < MAX_EXACT_INT:
            return int(obj)
        return obj
    if isinstance(obj, dict):
        return {str(k): normalise(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [normalise(v) for v in obj]
    return obj


def canonical_json(obj: Any) -> str:
    """Deterministic JSON: sorted keys, no insignificant whitespace, UTF-8 safe."""
    return json.dumps(normalise(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def sha256_obj(obj: Any) -> str:
    """SHA-256 of the canonical JSON encoding of ``obj``."""
    return sha256_hex(canonical_json(obj))


def merkle_root(hashes: list[str]) -> str | None:
    """Binary Merkle root over a list of hex digests (RFC6962-style pairing).

    Used to publish one hash that commits to a whole batch of picks, so a batch can be sealed
    before tip-off without publishing every leg individually.
    """
    if not hashes:
        return None
    level = list(hashes)
    while len(level) > 1:
        nxt: list[str] = []
        for i in range(0, len(level), 2):
            left = level[i]
            right = level[i + 1] if i + 1 < len(level) else left
            nxt.append(sha256_hex(left + right))
        level = nxt
    return level[0]


def short(h: str | None, n: int = 12) -> str:
    """Short form of a hash for display."""
    return "—" if not h else h[:n]
