"""Strategy pre-registration.

A strategy may not place its first bet until its definition is frozen on disk and hashed.
The frozen file records, at minimum:

* ``signal``      — the exact feature(s) and their computation
* ``thresholds``  — every numeric cut-off (min edge, min sample, luck band, ρ prior …)
* ``universe``    — leagues, markets, player filters, date range
* ``settlement``  — the exact rule that decides YES/NO, including which official source wins
* ``pricing``     — how the parlay is priced (ρ source) and how the fee is modelled

If a later run changes any of those, the hash changes and the strategy is a *new* strategy
that must earn its own track record. The lockfile keeps every frozen hash so a re-registration
cannot silently overwrite history.
"""

from __future__ import annotations

import json
import os
from typing import Any

from .canonical import canonical_json, sha256_obj
from .provenance import iso, utcnow

REQUIRED_SECTIONS = ("signal", "thresholds", "universe", "settlement", "pricing")
LOCKFILE = "prereg/LOCKFILE.json"


class PreregError(Exception):
    pass


def validate(definition: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for s in REQUIRED_SECTIONS:
        if s not in definition:
            problems.append(f"missing required section: {s}")
    th = definition.get("thresholds", {})
    for k in ("min_edge", "min_bets", "luck_band_z", "min_oos_share"):
        if k not in th:
            problems.append(f"thresholds.{k} not frozen")
    st = definition.get("settlement", {})
    for k in ("rule", "source", "final_marker"):
        if k not in st:
            problems.append(f"settlement.{k} not frozen")
    un = definition.get("universe", {})
    if not un.get("leagues"):
        problems.append("universe.leagues empty")
    return problems


def freeze(definition: dict[str, Any], *, strategy_id: str, path: str,
           lockfile: str = LOCKFILE, frozen_at: str | None = None,
           allow_reregister: bool = False) -> dict[str, Any]:
    """Write a frozen pre-registration. Refuses to overwrite an existing bet-bearing file."""
    problems = validate(definition)
    if problems:
        raise PreregError("cannot freeze: " + "; ".join(problems))
    body = {
        "strategy_id": strategy_id,
        "frozen_at": frozen_at or iso(utcnow()),
        "definition": definition,
    }
    digest = sha256_obj(body)
    record = dict(body) | {"sha256": digest}

    if os.path.exists(path) and not allow_reregister:
        existing = json.load(open(path, encoding="utf-8"))
        if existing.get("sha256") != digest:
            raise PreregError(
                f"{path} already frozen with hash {existing.get('sha256', '?')[:12]}; "
                "re-registration must be a new strategy id")

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, sort_keys=True)
        fh.write("\n")

    lock = {"frozen": []}
    if os.path.exists(lockfile):
        lock = json.load(open(lockfile, encoding="utf-8"))
    lock.setdefault("frozen", []).append({
        "strategy_id": strategy_id, "sha256": digest,
        "frozen_at": record["frozen_at"], "path": path,
    })
    with open(lockfile, "w", encoding="utf-8") as fh:
        json.dump(lock, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return record


def verify(path: str, strategy_id: str | None = None) -> dict[str, Any]:
    """Recompute the hash of a frozen file and confirm it is unchanged."""
    if not os.path.exists(path):
        return {"ok": False, "reason": f"{path} not found", "sha256": None}
    record = json.load(open(path, encoding="utf-8"))
    body = {k: v for k, v in record.items() if k != "sha256"}
    recomputed = sha256_obj(body)
    ok = recomputed == record.get("sha256")
    if strategy_id and record.get("strategy_id") != strategy_id:
        return {"ok": False, "reason": "strategy_id mismatch", "sha256": recomputed}
    return {"ok": ok, "sha256": recomputed,
            "reason": "" if ok else "hash mismatch: file changed after freezing",
            "frozen_at": record.get("frozen_at"),
            "strategy_id": record.get("strategy_id")}


def summary(path: str) -> dict[str, Any]:
    record = json.load(open(path, encoding="utf-8"))
    d = record.get("definition", {})
    return {
        "strategy_id": record.get("strategy_id"),
        "frozen_at": record.get("frozen_at"),
        "sha256": record.get("sha256") or sha256_obj(
            {k: v for k, v in record.items() if k != "sha256"}),
        "signal": d.get("signal", {}).get("summary"),
        "thresholds": d.get("thresholds"),
        "universe": d.get("universe", {}).get("leagues"),
        "settlement_rule": d.get("settlement", {}).get("rule"),
        "pricing": d.get("pricing"),
    }
