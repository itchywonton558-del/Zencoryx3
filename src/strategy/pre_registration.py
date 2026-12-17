"""Pre-registration: freeze a file per strategy BEFORE its first bet.

Contents (user requirement): signal, thresholds, universe, exact settlement
rule + version, plus hashes tying the strategy to the tamper-evident ledger.

Freeze flow:
  1. author writes a StrategySpec (dict)                -> spec
  2. freeze(spec) -> strategies/<id>.json + .sha256      (immutable once frozen)
  3. ledger.append("strategy_freeze", {spec_hash})       (published before tip)
  4. first bet may only reference a frozen spec whose
     hash matches the ledger entry.

Re-freezing an existing id requires bumping `revision` and appending a new
ledger entry (audit trail of every change).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any

from .ledger import Ledger, canonical

STRATEGY_DIR = "strategies"


class PreRegistrationError(RuntimeError):
    pass


REQUIRED_FIELDS = [
    "strategy_id", "revision", "hypothesis_ref", "signal", "thresholds",
    "universe", "settlement_rule", "created_utc", "author",
]


def spec_hash(spec: dict) -> str:
    return hashlib.sha256(canonical(spec).encode()).hexdigest()


def validate_spec(spec: dict) -> list[str]:
    missing = [f for f in REQUIRED_FIELDS if f not in spec]
    if missing:
        return [f"missing required fields: {', '.join(missing)}"]
    if not isinstance(spec.get("thresholds"), dict) or not spec["thresholds"]:
        return ["thresholds must be a non-empty dict"]
    if not isinstance(spec.get("settlement_rule"), str) or \
            len(spec["settlement_rule"]) < 10:
        return ["settlement_rule must be a precise string (>=10 chars)"]
    return []


def freeze(spec: dict, ledger: Ledger | None = None,
           base_dir: str = STRATEGY_DIR) -> dict:
    errs = validate_spec(spec)
    if errs:
        raise PreRegistrationError("; ".join(errs))
    sid = spec["strategy_id"]
    path = os.path.join(base_dir, f"{sid}.json")
    if os.path.exists(path):
        with open(path) as f:
            old = json.load(f)
        if old.get("revision") == spec["revision"]:
            # identical revision must not silently change content
            # (strip bookkeeping keys added at freeze time)
            old_cmp = {k: v for k, v in old.items()
                       if k not in ("frozen_hash", "frozen_utc")}
            if spec_hash(old_cmp) != spec_hash(spec):
                raise PreRegistrationError(
                    f"{sid} rev{spec['revision']} already frozen with a "
                    f"different payload; bump revision")
            return {"path": path, "hash": spec_hash(old), "status": "already frozen"}
        if int(spec["revision"]) <= int(old.get("revision", 0)):
            raise PreRegistrationError(
                f"revision must increase ({old.get('revision')} -> "
                f"{spec.get('revision')})")
    os.makedirs(base_dir, exist_ok=True)
    h = spec_hash(spec)
    spec = dict(spec)
    spec["frozen_hash"] = h
    spec["frozen_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(path, "w") as f:
        json.dump(spec, f, indent=2, sort_keys=True)
    with open(path + ".sha256", "w") as f:
        f.write(f"{h}  {os.path.basename(path)}\n")
    if ledger is not None:
        ledger.append("strategy_freeze",
                      {"strategy_id": sid, "revision": spec["revision"],
                       "spec_hash": h})
    return {"path": path, "hash": h, "status": "frozen"}


def load_frozen(strategy_id: str, base_dir: str = STRATEGY_DIR) -> dict:
    path = os.path.join(base_dir, f"{strategy_id}.json")
    if not os.path.exists(path):
        raise PreRegistrationError(f"no frozen spec for {strategy_id}")
    with open(path) as f:
        spec = json.load(f)
    h = spec.pop("frozen_hash", None)
    spec.pop("frozen_utc", None)
    if h and spec_hash(spec) != h:
        raise PreRegistrationError(
            f"{strategy_id}: frozen file edited after freeze (hash mismatch)")
    spec["frozen_hash"] = h
    return spec


def assert_can_bet(strategy_id: str, ledger: Ledger,
                   base_dir: str = STRATEGY_DIR) -> dict:
    """Bets may only reference a frozen spec whose hash is in the ledger."""
    spec = load_frozen(strategy_id, base_dir)
    h = spec.get("frozen_hash")
    hits = [e for e in ledger.entries
            if e["type"] == "strategy_freeze"
            and e["payload"].get("spec_hash") == h]
    if not hits:
        raise PreRegistrationError(
            f"{strategy_id}: spec hash {h[:12]}… not found in ledger — "
            f"freeze must be published before first bet")
    return spec
