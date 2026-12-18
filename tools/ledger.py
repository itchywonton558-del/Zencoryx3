#!/usr/bin/env python3
"""Append-only, hash-chained pick ledger helpers.

A pick record is sealed before the scheduled start. Settlement is stored in a
separate append-only file and may only reference a sealed pick hash.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evidence_engine import is_official_https_url, parse_utc

GENESIS_HASH = "0" * 64


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    if not path.exists():
        return entries
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"{path}:{line_number}: ledger row must be an object")
        entries.append(value)
    return entries


def seal_pick(*, pick: Mapping[str, Any], registration_sha256: str,
              published_at_utc: str, scheduled_start_utc: str,
              source_records: list[Mapping[str, Any]], previous_entry_sha256: str = GENESIS_HASH) -> dict[str, Any]:
    """Create a deterministic ledger entry, refusing late or unprovenanced picks."""
    published = parse_utc(published_at_utc)
    scheduled = parse_utc(scheduled_start_utc)
    if published is None or scheduled is None or published >= scheduled:
        raise ValueError("Pick must be sealed at a timezone-aware time strictly before scheduled start")
    if not isinstance(registration_sha256, str) or len(registration_sha256) != 64:
        raise ValueError("A 64-character strategy-registration SHA-256 is required")
    try:
        int(registration_sha256, 16)
    except ValueError as exc:
        raise ValueError("Registration hash must be hexadecimal") from exc
    if not isinstance(previous_entry_sha256, str) or len(previous_entry_sha256) != 64:
        raise ValueError("Previous-entry hash must be 64-character SHA-256")
    if not source_records:
        raise ValueError("At least one verified source record is required")
    normalized_sources = []
    for record in source_records:
        source_url = record.get("url")
        timestamp = parse_utc(record.get("retrieved_at_utc"))
        digest = record.get("sha256")
        if not isinstance(source_url, str) or not is_official_https_url(source_url):
            raise ValueError("Every source record must use an HTTPS URL on an approved official domain")
        if timestamp is None or timestamp >= scheduled:
            raise ValueError("Every source record must have a timezone-aware pre-start retrieval time")
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError("Every source record must include a SHA-256 content hash")
        try:
            int(digest, 16)
        except ValueError as exc:
            raise ValueError("Source content hashes must be hexadecimal") from exc
        if record.get("verified_official") is not True:
            raise ValueError("Source record must be explicitly verified before it can seal a pick")
        normalized_sources.append(dict(record))

    sealed_payload = {
        "pick": dict(pick),
        "registration_sha256": registration_sha256.lower(),
        "source_records": normalized_sources,
    }
    entry = {
        "schema_version": 1,
        "previous_entry_sha256": previous_entry_sha256.lower(),
        "published_at_utc": published.isoformat().replace("+00:00", "Z"),
        "scheduled_start_utc": scheduled.isoformat().replace("+00:00", "Z"),
        **sealed_payload,
        "pick_sha256": sha256_json(sealed_payload),
    }
    entry["entry_sha256"] = sha256_json(entry)
    return entry


def verify_pick_entry(entry: Mapping[str, Any], expected_previous: str = GENESIS_HASH) -> tuple[bool, str]:
    if entry.get("previous_entry_sha256") != expected_previous:
        return False, "previous-entry hash does not match the chain"
    published = parse_utc(entry.get("published_at_utc"))
    scheduled = parse_utc(entry.get("scheduled_start_utc"))
    if published is None or scheduled is None or published >= scheduled:
        return False, "pick was not sealed before the scheduled start"
    source_records = entry.get("source_records")
    if not isinstance(source_records, list) or not source_records:
        return False, "no source records"
    for source in source_records:
        if not isinstance(source, dict):
            return False, "invalid source record"
        if not is_official_https_url(str(source.get("url", ""))):
            return False, "source URL is not on an approved official HTTPS domain"
        if source.get("verified_official") is not True:
            return False, "source record is not marked verified"
        retrieved = parse_utc(source.get("retrieved_at_utc"))
        if retrieved is None or retrieved >= scheduled:
            return False, "source retrieval is missing or after start"
        digest = source.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            return False, "source content hash is missing"
        try:
            int(digest, 16)
        except ValueError:
            return False, "source content hash is not hexadecimal"

    payload = {
        "pick": entry.get("pick"),
        "registration_sha256": entry.get("registration_sha256"),
        "source_records": source_records,
    }
    if entry.get("pick_sha256") != sha256_json(payload):
        return False, "pick payload hash mismatch"
    without_entry_hash = dict(entry)
    claimed_entry_hash = without_entry_hash.pop("entry_sha256", None)
    if claimed_entry_hash != sha256_json(without_entry_hash):
        return False, "entry hash mismatch"
    return True, "ok"


def verify_pick_ledger(path: Path) -> dict[str, Any]:
    entries = _load_jsonl(path)
    previous = GENESIS_HASH
    for index, entry in enumerate(entries, start=1):
        valid, reason = verify_pick_entry(entry, previous)
        if not valid:
            return {"valid": False, "entries": index - 1, "error_at": index, "reason": reason}
        previous = str(entry["entry_sha256"])
    return {"valid": True, "entries": len(entries), "head_sha256": previous}


def verify_settlement_ledger(path: Path, known_pick_hashes: set[str]) -> dict[str, Any]:
    """Check settlement records reference sealed picks and form their own hash chain."""
    entries = _load_jsonl(path)
    previous = GENESIS_HASH
    for index, entry in enumerate(entries, start=1):
        if entry.get("previous_entry_sha256") != previous:
            return {"valid": False, "entries": index - 1, "error_at": index, "reason": "settlement chain mismatch"}
        pick_hash = entry.get("pick_sha256")
        if pick_hash not in known_pick_hashes:
            return {"valid": False, "entries": index - 1, "error_at": index, "reason": "settlement references unknown pick"}
        result_source = entry.get("official_source_url")
        if not isinstance(result_source, str) or not is_official_https_url(result_source):
            return {"valid": False, "entries": index - 1, "error_at": index, "reason": "settlement source is not official HTTPS"}
        retrieved = parse_utc(entry.get("source_retrieved_at_utc"))
        settled = parse_utc(entry.get("settled_at_utc"))
        if retrieved is None or settled is None or settled < retrieved:
            return {"valid": False, "entries": index - 1, "error_at": index, "reason": "invalid settlement timestamps"}
        digest = entry.get("source_sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            return {"valid": False, "entries": index - 1, "error_at": index, "reason": "missing settlement source hash"}
        try:
            int(digest, 16)
        except ValueError:
            return {"valid": False, "entries": index - 1, "error_at": index, "reason": "settlement source hash is not hexadecimal"}
        if entry.get("final_verified") is not True:
            return {"valid": False, "entries": index - 1, "error_at": index, "reason": "settlement is not marked as an official final"}
        resolution = entry.get("resolution", entry.get("outcome"))
        if resolution not in {"yes", "no", "win", "loss", "push", "void"}:
            return {"valid": False, "entries": index - 1, "error_at": index, "reason": "missing or unsupported resolution"}
        claimed = entry.get("entry_sha256")
        without_hash = dict(entry)
        without_hash.pop("entry_sha256", None)
        if claimed != sha256_json(without_hash):
            return {"valid": False, "entries": index - 1, "error_at": index, "reason": "settlement entry hash mismatch"}
        previous = str(claimed)
    return {"valid": True, "entries": len(entries), "head_sha256": previous}


def append_jsonl(path: Path, entry: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")


def _cli() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    verify = subparsers.add_parser("verify", help="Verify the pick and settlement ledger chains")
    verify.add_argument("--picks", type=Path, default=Path("data/ledger/picks.jsonl"))
    verify.add_argument("--settlements", type=Path, default=Path("data/ledger/settlements.jsonl"))
    args = parser.parse_args()
    picks = verify_pick_ledger(args.picks)
    print(json.dumps({"picks": picks}, indent=2))
    if not picks["valid"]:
        return 1
    pick_entries = _load_jsonl(args.picks)
    known = {str(entry["pick_sha256"]) for entry in pick_entries}
    settlements = verify_settlement_ledger(args.settlements, known)
    print(json.dumps({"settlements": settlements}, indent=2))
    return 0 if settlements["valid"] else 1


if __name__ == "__main__":
    sys.exit(_cli())
