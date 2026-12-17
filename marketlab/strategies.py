"""Frozen, pre-registered strategy specs and their signal functions.

Every strategy is frozen in marketlab/specs/<id>.json with a SHA-256 sidecar
BEFORE its first replay run (pre-registration: signal, thresholds, universe and
the exact settlement rule). `load_specs()` verifies every sidecar and refuses
to run if one is missing or does not match — a strategy cannot be quietly
edited after its results are seen.

Signals are pure functions of (prev_point, cur_point) — they see nothing after
`cur_point`, which is what makes the replay free of look-ahead by construction.
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Optional

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SPECS_DIR = os.path.join(os.path.dirname(__file__), "specs")

# Gap limit between the two points a move signal may span. 120 minutes covers
# the 30-minute snapshot cadence (with runner delay) and the hourly candles.
MAX_GAP_MIN = 120.0


class SpecError(RuntimeError):
    """A spec file is missing, malformed, or its hash does not verify."""


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_spec(path: str) -> dict:
    spec = json.load(open(path, encoding="utf-8"))
    sidecar = path + ".sha256"
    if not os.path.exists(sidecar):
        raise SpecError(f"{os.path.basename(path)}: missing .sha256 sidecar "
                        "(spec was not frozen)")
    want = open(sidecar, encoding="utf-8").read().strip().split()[0]
    got = sha256_file(path)
    if got != want:
        raise SpecError(f"{os.path.basename(path)}: hash mismatch "
                        f"(sidecar {want[:12]}…, file {got[:12]}…) — frozen spec tampered")
    for key in ("id", "frozen_at", "signal", "thresholds", "universe",
                "settlement_rule", "entry_model", "gates"):
        if key not in spec:
            raise SpecError(f"{os.path.basename(path)}: missing required key {key!r}")
    return spec


def load_specs(specs_dir: str = SPECS_DIR) -> list[dict]:
    specs = []
    for fn in sorted(os.listdir(specs_dir)):
        if fn.endswith(".json") and not fn.endswith(".sha256") and fn != "LOCKFILE.json":
            specs.append(load_spec(os.path.join(specs_dir, fn)))
    if not specs:
        raise SpecError(f"no strategy specs found in {specs_dir}")
    return specs


def gap_minutes(prev: dict, cur: dict) -> Optional[float]:
    from .series import parse_ts
    try:
        d = (parse_ts(cur["ts"]) - parse_ts(prev["ts"])).total_seconds() / 60.0
    except (KeyError, ValueError):
        return None
    return d if d > 0 else None


def _ref(point: dict) -> Optional[float]:
    from .series import reference_price
    return reference_price(point)


def _move(prev: dict, cur: dict) -> Optional[tuple[float, float]]:
    """(delta_cents, gap_minutes) or None when either side is unusable."""
    g = gap_minutes(prev, cur)
    if g is None or g > MAX_GAP_MIN:
        return None
    a, b = _ref(prev), _ref(cur)
    if a is None or b is None:
        return None
    return round(b - a, 4), round(g, 2)


def _ask_for(point: dict, side: str) -> Optional[float]:
    px = point.get("yes_ask") if side == "yes" else point.get("no_ask")
    if px is None:
        return None
    px = float(px)
    if not (0 < px < 100):
        return None
    return px


def _size_for(point: dict, side: str) -> Optional[float]:
    return point.get("yes_ask_size") if side == "yes" else point.get("no_ask_size")


# --------------------------------------------------------------------------
# Signal functions: return {"side": "yes"|"no", "reason": str} or None.
# --------------------------------------------------------------------------

def signal_jump_fade(spec: dict, prev: Optional[dict], cur: dict) -> Optional[dict]:
    """Jump >= threshold against the move: buy the opposite side at the ask."""
    if prev is None:
        return None
    mv = _move(prev, cur)
    if mv is None:
        return None
    delta, _ = mv
    thr = float(spec["thresholds"]["jump_cents"])
    if abs(delta) < thr:
        return None
    side = "no" if delta > 0 else "yes"   # fade the jump
    if _ask_for(cur, side) is None:
        return None
    return {"side": side, "reason": f"jump_fade {delta:+.1f}c >= {thr}c"}


def signal_momentum(spec: dict, prev: Optional[dict], cur: dict) -> Optional[dict]:
    """Move >= threshold in one direction: buy the same side at the ask."""
    if prev is None:
        return None
    mv = _move(prev, cur)
    if mv is None:
        return None
    delta, _ = mv
    thr = float(spec["thresholds"]["move_cents"])
    if abs(delta) < thr:
        return None
    side = "yes" if delta > 0 else "no"
    if _ask_for(cur, side) is None:
        return None
    return {"side": side, "reason": f"momentum {delta:+.1f}c >= {thr}c"}


def signal_mean_reversion(spec: dict, prev: Optional[dict], cur: dict) -> Optional[dict]:
    """Large overshoot >= threshold: fade it (buy the opposite side)."""
    if prev is None:
        return None
    mv = _move(prev, cur)
    if mv is None:
        return None
    delta, _ = mv
    thr = float(spec["thresholds"]["overshoot_cents"])
    if abs(delta) < thr:
        return None
    side = "no" if delta > 0 else "yes"
    if _ask_for(cur, side) is None:
        return None
    return {"side": side, "reason": f"overshoot {delta:+.1f}c >= {thr}c"}


def signal_longshot_fade(spec: dict, prev: Optional[dict], cur: dict) -> Optional[dict]:
    """Longshot side ask <= threshold -> buy the favorite side at its ask.

    `prev` is unused: this is a level rule, not a move rule.
    """
    del prev
    thr = float(spec["thresholds"]["longshot_ask_cents"])
    yes_ask, no_ask = _ask_for(cur, "yes"), _ask_for(cur, "no")
    # NO is the longshot when the YES ask (favorite ask) is expensive.
    if no_ask is not None and no_ask <= thr and yes_ask is not None:
        return {"side": "yes", "reason": f"NO longshot ask {no_ask}c <= {thr}c"}
    if yes_ask is not None and yes_ask <= thr and no_ask is not None:
        return {"side": "no", "reason": f"YES longshot ask {yes_ask}c <= {thr}c"}
    return None


SIGNALS = {
    "jump_fade": signal_jump_fade,
    "momentum": signal_momentum,
    "mean_reversion": signal_mean_reversion,
    "longshot_fade": signal_longshot_fade,
}


def signal_for(spec: dict):
    name = spec.get("signal", {}).get("rule")
    fn = SIGNALS.get(name)
    if fn is None:
        raise SpecError(f"{spec.get('id')}: unknown signal rule {name!r}")
    return fn
