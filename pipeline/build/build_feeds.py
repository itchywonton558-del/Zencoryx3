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
import re
import time
from urllib.parse import urlparse

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RESULTS = os.path.join(ROOT, "data", "results")
LOGS = os.path.join(ROOT, "data", "game_logs")
OUT = os.path.join(ROOT, "docs", "data", "collected_feeds.json")

# Official publisher domains used by the NCAA/NFL collectors. Keep this list
# deliberately narrow; expanding it requires a source-review change.
OFFICIAL_HOST_SUFFIXES = ("ncaa.com", "nfl.com")
PAYLOAD_PROVENANCE_GROUPS = (
    ("box_source_url", "box_sha256", "box_retrieved_at"),
    ("pdf_source_url", "pdf_sha256", "pdf_retrieved_at"),
)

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


def _official_https_url(value: object) -> bool:
    """Accept HTTPS links on the NCAA/NFL publisher domains only."""
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower().rstrip(".")
    return (
        parsed.scheme == "https"
        and any(host == suffix or host.endswith("." + suffix)
                for suffix in OFFICIAL_HOST_SUFFIXES)
    )


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value) is not None


def _normalize_source_row(row: dict) -> dict:
    """Map the NFL collector's visitor/home names into the shared away/home schema."""
    normalized = dict(row)
    if row.get("league") == "nfl":
        for canonical, source_key in (
            ("away_team", "visitor"), ("away_final", "visitor_final"),
            ("away_periods", "visitor_periods"), ("away_ot", "visitor_ot"),
            ("home_team", "home"),
        ):
            if normalized.get(canonical) is None and row.get(source_key) is not None:
                normalized[canonical] = row[source_key]
    return normalized


def _scores_reconcile(row: dict) -> bool:
    """Require final scores to match sourced period scores (or explicit OT points)."""
    for side in ("away", "home"):
        score = row.get(f"{side}_final")
        periods = row.get(f"{side}_periods")
        overtime = row.get(f"{side}_ot")
        if (not isinstance(score, int) or isinstance(score, bool)
                or not isinstance(periods, list) or not periods
                or any(not isinstance(p, int) or isinstance(p, bool) or p < 0
                       for p in periods)):
            return False
        period_total = sum(periods)
        if period_total == score:
            continue
        if (isinstance(overtime, int) and not isinstance(overtime, bool)
                and overtime >= 0 and period_total + overtime == score):
            continue
        return False
    return True


def _compact(row: dict) -> dict | None:
    """Keep rows with canonical final scores and complete official provenance."""
    row = _normalize_source_row(row)
    base_fields = ("game_id", "date", "league", "status", "away_team", "home_team",
                   "schedule_source", "verified_source", "retrieved_at")
    if not all(row.get(k) for k in base_fields) or row.get("status") != "FINAL":
        return None
    if not all(_official_https_url(row.get(k))
               for k in ("schedule_source", "verified_source")):
        return None
    if not _scores_reconcile(row):
        return None

    # A payload is evidence only as the full source URL + cryptographic digest +
    # retrieval-time tuple. Reject partial tuples rather than allowing the row's
    # unrelated top-level timestamp/source to imply provenance for that payload.
    complete_payloads = 0
    for url_key, sha_key, time_key in PAYLOAD_PROVENANCE_GROUPS:
        present = (bool(row.get(url_key)), bool(row.get(sha_key)), bool(row.get(time_key)))
        if any(present) and not all(present):
            return None
        if all(present):
            if not _official_https_url(row[url_key]) or not _is_sha256(row[sha_key]):
                return None
            complete_payloads += 1
    if complete_payloads == 0:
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
