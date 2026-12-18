"""Frozen-spec and pinned-input verification; no replay is allowed on mismatch."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPECS_DIR = Path(__file__).resolve().parent / "specs"


class SpecError(RuntimeError):
    pass


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_spec(path: str | Path) -> dict:
    path = Path(path)
    spec = json.loads(path.read_text(encoding="utf-8"))
    sidecar = Path(str(path) + ".sha256")
    if not sidecar.exists():
        raise SpecError(f"{path.name}: missing SHA-256 sidecar")
    expected = sidecar.read_text(encoding="utf-8").split()[0]
    actual = sha256_file(path)
    if actual != expected:
        raise SpecError(f"{path.name}: frozen-spec hash mismatch")
    required = (
        "id", "frozen_at", "hypothesis", "signal", "thresholds", "universe",
        "entry_model", "settlement_rule", "gates", "analysis",
    )
    for key in required:
        if key not in spec:
            raise SpecError(f"{path.name}: missing {key}")
    if spec.get("created_before_first_replay") is not True:
        raise SpecError(f"{path.name}: pre-replay freeze is not asserted")
    universe = spec["universe"]
    for key in ("ticks_path", "ticks_sha256", "resolutions_path", "resolutions_sha256",
                "fee_schedule_path", "fee_schedule_sha256"):
        if not isinstance(universe.get(key), str) or not universe[key]:
            raise SpecError(f"{path.name}: missing universe.{key}")
    included = universe.get("include_series")
    if (not isinstance(included, list) or not included
            or any(not isinstance(row, str) or not row for row in included)
            or len(set(included)) != len(included)):
        raise SpecError(f"{path.name}: include_series must be a non-empty unique string list")
    return spec


def verify_lockfile(specs_dir: str | Path = SPECS_DIR) -> dict:
    specs_dir = Path(specs_dir)
    lock_path = specs_dir / "LOCKFILE.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    if lock.get("created_before_first_replay") is not True:
        raise SpecError("lockfile is not pre-replay")
    records = {row["id"]: row for row in lock.get("specs", [])}
    paths = sorted(p for p in specs_dir.glob("*.json") if p.name != "LOCKFILE.json")
    if {p.stem for p in paths} != set(records):
        raise SpecError("lockfile/spec universe mismatch")
    fee_record = lock.get("pinned_fee_evidence") or {}
    if not fee_record.get("path") or not fee_record.get("sha256"):
        raise SpecError("lockfile lacks pinned fee evidence")
    for path in paths:
        spec = load_spec(path)
        record = records[spec["id"]]
        if record.get("sha256") != sha256_file(path):
            raise SpecError(f"{path.name}: lockfile hash mismatch")
        universe = spec["universe"]
        if (universe["fee_schedule_path"] != fee_record["path"]
                or universe["fee_schedule_sha256"] != fee_record["sha256"]):
            raise SpecError(f"{path.name}: lockfile fee-evidence mismatch")
    return lock


def verify_pinned_inputs(spec: dict, root: str | Path = ROOT) -> list[dict]:
    root = Path(root)
    universe = spec["universe"]
    rows = []
    for key, path_key, hash_key in (
        ("ticks", "ticks_path", "ticks_sha256"),
        ("resolutions", "resolutions_path", "resolutions_sha256"),
        ("fee_schedule", "fee_schedule_path", "fee_schedule_sha256"),
    ):
        relative = universe[path_key]
        path = root / relative
        actual = sha256_file(path)
        expected = universe[hash_key]
        if actual != expected:
            raise SpecError(
                f"{spec['id']}: pinned {key} input changed: {actual} != {expected}"
            )
        rows.append({"role": key, "path": relative, "sha256": actual})
    return rows


def load_specs(root: str | Path = ROOT,
               specs_dir: str | Path = SPECS_DIR) -> tuple[list[dict], list[dict]]:
    verify_lockfile(specs_dir)
    specs = [load_spec(p) for p in sorted(Path(specs_dir).glob("*.json"))
             if p.name != "LOCKFILE.json"]
    if not specs:
        raise SpecError("no frozen specs")
    inputs = []
    for spec in specs:
        for row in verify_pinned_inputs(spec, root):
            if row not in inputs:
                inputs.append(row)
    return specs, inputs
