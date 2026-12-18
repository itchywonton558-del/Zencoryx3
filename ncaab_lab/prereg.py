"""Immutable hash verification for this scope's pre-registration only."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pipeline.core.canonical import sha256_obj


class PreregistrationError(ValueError):
    pass


def verify(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or not isinstance(record.get("definition"), dict):
        raise PreregistrationError("pre-registration must contain a definition object")
    body = {key: value for key, value in record.items() if key != "sha256"}
    computed = sha256_obj(body)
    if computed != record.get("sha256"):
        raise PreregistrationError("pre-registration hash mismatch")
    for required in ("universe", "signal", "thresholds", "settlement", "validation"):
        if required not in record["definition"]:
            raise PreregistrationError(f"pre-registration missing {required}")
    return {"ok": True, "strategy_id": record.get("strategy_id"), "sha256": computed,
            "frozen_at": record.get("frozen_at")}
