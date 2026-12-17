"""Frozen-strategy family: load, replay, gate.

Reuses marketlab's replay engine, fee model and gate stack read-only (that
testbed stays owned by its session; nothing there is edited). What this module
adds:

  * loads BOTH spec directories — marketlab/specs (4) and edgeboard/specs (3) —
    so the Bonferroni multiple-testing correction counts the whole family
    (k = 7), including the post-hoc variants declared in each edgeboard spec;
  * expands `universe.topic_prefixes` (edgeboard's declarative sports filter)
    into the exact observed topic strings before replay — marketlab's replay
    matches topics exactly and the recorded data uses both 'KX'-prefixed and
    stripped forms ('KXNBAPTS' and 'NBAPTS' are separate topics there), so the
    expansion rule is: a topic matches when its form with a leading 'KX'
    stripped starts with one of the prefixes. The expansion is computed from
    the data and recorded verbatim in the output document;
  * patches strategy summaries with the real spec-file SHA-256 for edgeboard
    specs (marketlab's summary only looks in its own specs directory).

Every strategy's spec was frozen with a .sha256 sidecar BEFORE its first
replay; load_spec refuses a missing or mismatched sidecar.
"""
from __future__ import annotations

import hashlib
import os
from typing import Optional

from marketlab.replay import replay_strategy
from marketlab.report import strategy_summary
from marketlab.series import build_series, load_resolutions
from marketlab.strategies import load_spec

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MARKETLAB_SPECS = os.path.join(ROOT, "marketlab", "specs")
EDGEBORD_SPECS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "specs")

# Declarative sports filter used by edgeboard specs with topic_prefixes.
# Normalised topic = topic with a leading 'KX' stripped; match = startswith.
SPORT_TOPIC_PREFIXES = (
    "NBA", "NFL", "NCAAF", "NCAAMB", "NCAAWB", "NCAAB", "NHL",
    "EPL", "ESOCCER", "BUNDESLIGA", "SERIEA", "LALIGA",
    "ITF", "ATP", "WTA", "MLB", "UFC", "PGA",
)


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_family(spec_dirs: Optional[list[str]] = None) -> list[tuple[dict, str]]:
    """All frozen specs as (spec, path) pairs — marketlab first, edgeboard second."""
    dirs = spec_dirs or [MARKETLAB_SPECS, EDGEBORD_SPECS]
    out: list[tuple[dict, str]] = []
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".json") or fn.endswith(".sha256") or fn == "LOCKFILE.json":
                continue
            path = os.path.join(d, fn)
            out.append((load_spec(path), path))
    if not out:
        raise RuntimeError("no frozen strategy specs found")
    return out


def normalise_topic(topic: Optional[str]) -> str:
    t = str(topic or "")
    return t[2:] if t.startswith("KX") else t


def expand_topics(series: dict, prefixes) -> list[str]:
    """Exact observed topic strings matching the prefixes (both topic forms)."""
    if not prefixes:
        return []
    seen = set()
    for points in series.values():
        for p in points:
            t = p.get("topic")
            if t and normalise_topic(t).startswith(tuple(prefixes)):
                seen.add(t)
    return sorted(seen)


def apply_universe(spec: dict, series: dict) -> tuple[dict, Optional[list[str]]]:
    """Return (spec copy for replay, expanded topic list or None)."""
    uni = dict(spec.get("universe") or {})
    prefixes = uni.get("topic_prefixes")
    if not prefixes or uni.get("topics"):
        return dict(spec, universe=uni), None
    expanded = expand_topics(series, prefixes)
    if not expanded:
        # No observed topic matches the filter: replay over an empty universe
        # would silently produce zero trades. Keep it explicit instead.
        expanded = ["__no_matching_topic__"]
    uni = dict(uni, topics=expanded,
               topics_expanded_from_prefixes=list(prefixes))
    return dict(spec, universe=uni), expanded


def inputs_fingerprint() -> dict:
    """Cheap content hash of every replay input (ticks, resolutions, candles)."""
    ticks = os.path.join(ROOT, "data", "site", "kalshi", "ticks.jsonl")
    resolutions = os.path.join(ROOT, "data", "marketlab", "resolutions.json")
    candles = os.path.join(ROOT, "data", "marketlab", "candles")
    h = hashlib.sha256()
    parts: dict = {}
    for path in (ticks, resolutions):
        if os.path.exists(path):
            digest = _sha256_file(path)
            parts[os.path.relpath(path, ROOT)] = digest
            h.update(digest.encode())
    candle_files = sorted(f for f in os.listdir(candles)) if os.path.isdir(candles) else []
    for fn in candle_files:
        p = os.path.join(candles, fn)
        st = os.stat(p)
        h.update(f"{fn}:{st.st_size}".encode())
    parts["candles"] = {"files": len(candle_files),
                        "names_sha256": hashlib.sha256(
                            "|".join(candle_files).encode()).hexdigest()}
    return {"sha256": h.hexdigest(), "parts": parts}


def replay_family(specs: Optional[list[tuple[dict, str]]] = None) -> dict:
    """Replay the whole frozen family over recorded history and gate every spec.

    Returns {k, summaries, results, series_stats, inputs, expanded_topics}.
    """
    specs = specs if specs is not None else load_family()
    series, series_stats = build_series()
    resolutions = load_resolutions()

    results = []
    expanded_topics: dict[str, list[str]] = {}
    for spec, _path in specs:
        patched, expanded = apply_universe(spec, series)
        if expanded is not None:
            expanded_topics[spec["id"]] = expanded
        results.append(replay_strategy(patched, series, resolutions))

    k = len(results)
    summaries = [strategy_summary(r, k) for r in results]
    # Patch spec SHA-256 with the real path (marketlab's summary only checks
    # its own specs directory, so edgeboard specs would come back None).
    by_id = {spec["id"]: path for spec, path in specs}
    for s in summaries:
        path = by_id.get(s["id"])
        if path and os.path.exists(path):
            s["spec_sha256"] = _sha256_file(path)
    return {
        "k": k,
        "specs": [spec for spec, _path in specs],
        "summaries": summaries,
        "results": results,
        "series_stats": series_stats,
        "inputs": inputs_fingerprint(),
        "expanded_topics": expanded_topics,
    }
