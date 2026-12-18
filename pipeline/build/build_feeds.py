"""Publish the collected NCAA/NFL feeds to docs/data/collected_feeds.json (24596-5).

New files only: reads ``data/results/{ncaa,nfl}_results_web.json`` (the
three-source verified collector outputs), the flags jsonl files and the
game-log directories, and writes one static JSON consumed by
``docs/collected-feeds.html``. Every published row keeps its schedule URL,
verifying-source URL, payload SHA-256 and retrieval timestamp; rows are never
re-derived here — if a field is missing in the source feed the row is dropped
and counted under ``dropped_incomplete`` rather than filled in.
"""

from __future__ import annotations

import glob
import json
import os
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RESULTS = os.path.join(ROOT, "data", "results")
LOGS = os.path.join(ROOT, "data", "game_logs")
OUT = os.path.join(ROOT, "docs", "data", "collected_feeds.json")

ROW_KEYS = (
    "game_id", "date", "league", "status",
    "away_team", "away_final", "away_periods", "away_ot",
    "home_team", "home_final", "home_periods", "home_ot",
    "ot", "period_labels",
    "schedule_source", "verified_source", "retrieved_at",
    "box_source_url", "box_sha256", "box_retrieved_at",
    "pdf_source_url", "pdf_sha256", "pdf_retrieved_at",
    "scoreboard_sha256", "game_gql_sha256",
)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _load(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _load_flags(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def _compact(row: dict) -> dict | None:
    """Keep provenance-complete rows only; never infer a missing field."""
    prov_ok = all(
        row.get(k)
        for k in ("game_id", "date", "league", "schedule_source",
                  "verified_source", "retrieved_at")
    )
    payload_sha = row.get("box_sha256") or row.get("pdf_sha256")
    if not prov_ok or not payload_sha:
        return None
    out = {k: row[k] for k in ROW_KEYS if k in row and row[k] is not None}
    return out


def _log_counts() -> dict[str, int]:
    counts: dict[str, int] = {}
    for path in sorted(glob.glob(os.path.join(LOGS, "*", "*.jsonl"))):
        league = os.path.basename(os.path.dirname(path))
        with open(path, encoding="utf-8") as fh:
            counts[league] = counts.get(league, 0) + sum(
                1 for line in fh if line.strip()
            )
    counts["total"] = sum(v for k, v in counts.items() if k != "total")
    return counts


def build() -> dict:
    feeds: dict[str, dict] = {}
    rows: list[dict] = []
    dropped = 0
    for name, fname in (("ncaa", "ncaa_results_web.json"),
                        ("nfl", "nfl_results_web.json")):
        doc = _load(os.path.join(RESULTS, fname))
        if not doc:
            feeds[name] = {"available": False}
            continue
        src_rows = doc.get("rows", [])
        kept = []
        for r in src_rows:
            c = _compact(r)
            if c is None:
                dropped += 1
            else:
                kept.append(c)
        rows.extend(kept)
        dates = sorted({r.get("date", "") for r in kept if r.get("date")})
        feeds[name] = {
            "available": True,
            "rows": len(kept),
            "dropped_incomplete": len(src_rows) - len(kept),
            "upcoming": len(doc.get("upcoming", [])),
            "upcoming_rows": doc.get("upcoming", []),
            "counts": doc.get("counts", {}),
            "date_range": [dates[0], dates[-1]] if dates else [],
            "source_urls": doc.get("source_urls", []),
        }
    flags = (_load_flags(os.path.join(RESULTS, "ncaa_web_flags.jsonl"))
             + _load_flags(os.path.join(RESULTS, "nfl_web_flags.jsonl")))
    rows.sort(key=lambda r: (r.get("date", ""), r.get("game_id", "")))
    out = {
        "generated_at": _now(),
        "policy": ("Three-source verified official rows only: ncaa.com "
                   "scoreboard + gamecenter GraphQL/linescore, and nfl.com "
                   "schedule + Game Book PDF + flight. Every row carries its "
                   "source URLs, payload SHA-256 and retrieval time. Rows "
                   "missing provenance are dropped, never filled in; "
                   "unconfirmable games go to the flags list."),
        "feeds": feeds,
        "game_logs": _log_counts(),
        "flags": flags,
        "flag_count": len(flags),
        "rows_total": len(rows),
        "dropped_incomplete": dropped,
        "rows": rows,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
        fh.write("\n")
    os.replace(tmp, OUT)
    return out


if __name__ == "__main__":
    res = build()
    print(f"collected_feeds.json: rows={res['rows_total']} "
          f"dropped={res['dropped_incomplete']} flags={res['flag_count']} "
          f"logs={res['game_logs'].get('total', 0)}")
