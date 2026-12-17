"""Freshness + provenance gates for every dataset before a rebuild/publish.

Rules (user requirement): the scheduled job refreshes the official schedule,
standings, team statistics and injury report for each rolling slate, then
rebuilds the site ONLY after freshness and provenance gates pass.

A dataset directory contains:
  <name>.json            payload
  <name>.meta.json       {fetched_at, source_url, source_tier, sha256, rows}

Gate = schema valid  AND  age <= ttl_hours  AND  sha256 matches payload
       AND  source_url present (provenance)  AND  tier in allowed tiers.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional

TIER_OFFICIAL = "official"      # league-owned property (nba.com, nfl.com, ncaa.com)
TIER_PARTNER = "partner"        # licensed data partner / ESPN media partner
TIER_WIRE = "wire"             # aggregators — cross-check only, never sole source
ALLOWED_TIERS = {TIER_OFFICIAL, TIER_PARTNER}

# default TTLs (hours) per dataset kind
TTL_HOURS = {
    "schedule": 24,
    "standings": 12,
    "team_stats": 12,
    "injury_report": 4,
    "results": 2,
    "player_logs": 12,
    "arena_coords": 24 * 365,   # effectively static, re-checked yearly
    "signals": 6,
}


@dataclass
class GateResult:
    dataset: str
    passed: bool
    age_hours: Optional[float]
    reasons: List[str]

    def to_dict(self) -> dict:
        return asdict(self)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_dataset(path: str, payload: dict, source_url: str, source_tier: str,
                  rows: Optional[int] = None, extra: Optional[dict] = None) -> dict:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        json.dump(payload, f, sort_keys=True)
    meta = {
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source_url": source_url,
        "source_tier": source_tier,
        "sha256": sha256_file(path),
        "rows": rows if rows is not None else _count_rows(payload),
    }
    if extra:
        meta.update(extra)
    with open(path + ".meta.json", "w") as f:
        json.dump(meta, f, indent=2, sort_keys=True)
    return meta


def _count_rows(payload) -> Optional[int]:  # noqa: ANN001
    if isinstance(payload, list):
        return len(payload)
    if isinstance(payload, dict):
        for key in ("games", "rows", "items", "teams", "players"):
            if key in payload and isinstance(payload[key], list):
                return len(payload[key])
    return None


def gate(path: str, kind: str, allowed_tiers: Optional[set] = None,
         now: Optional[float] = None) -> GateResult:
    """Check one dataset; returns GateResult with every failing reason."""
    reasons: List[str] = []
    age = None
    tiers = allowed_tiers or ALLOWED_TIERS
    meta_path = path + ".meta.json"
    if not os.path.exists(path):
        reasons.append("payload missing")
    if not os.path.exists(meta_path):
        reasons.append("meta missing (no provenance)")
        return GateResult(os.path.basename(path), False, None, reasons)
    with open(meta_path) as f:
        meta = json.load(f)
    if not meta.get("source_url"):
        reasons.append("source_url missing (provenance)")
    if meta.get("source_tier") not in tiers:
        reasons.append(f"tier '{meta.get('source_tier')}' not allowed "
                       f"({sorted(tiers)})")
    if os.path.exists(path):
        if meta.get("sha256") != sha256_file(path):
            reasons.append("sha256 mismatch (payload edited after fetch)")
        try:
            with open(path) as f:
                json.load(f)
        except Exception as exc:  # noqa: BLE001
            reasons.append(f"schema invalid: {exc.__class__.__name__}")
        try:
            fetched = time.mktime(time.strptime(meta["fetched_at"],
                                                "%Y-%m-%dT%H:%M:%SZ"))
            age_sec = (now or time.time()) - fetched
            age = age_sec / 3600.0          # report hours
            ttl_h = TTL_HOURS.get(kind, 24)
            if age_sec > ttl_h * 3600:
                reasons.append(f"stale: age {age:.1f}h > ttl {ttl_h}h")
        except Exception as exc:  # noqa: BLE001
            reasons.append(f"fetched_at unparsable: {exc}")
    return GateResult(os.path.basename(path), not reasons, age, reasons)


def gate_all(spec: Dict[str, str], allowed_tiers: Optional[set] = None) -> List[GateResult]:
    """spec: {path: kind}"""
    return [gate(p, k, allowed_tiers) for p, k in spec.items()]


def all_passed(results: List[GateResult]) -> bool:
    return all(r.passed for r in results)


def format_report(results: List[GateResult]) -> str:
    lines = ["| dataset | passed | age_h | reasons |", "|---|---|---:|---|"]
    for r in results:
        age = f"{r.age_hours:.1f}" if r.age_hours is not None else "-"
        lines.append(f"| {r.dataset} | {'YES' if r.passed else 'NO'} | {age} | "
                     f"{'; '.join(r.reasons) or 'ok'} |")
    return "\n".join(lines) + "\n"
