#!/usr/bin/env python3
"""Build the published DraftKings price feed (session arena-1242aca9, task 1242-4).

Reads the committed capture written by ``pipeline/collectors/dk_sportscontent.py``
(``data/dk/dk_*.json``) plus the change-only price history
(``data/dk/history/<league>.jsonl``), and publishes ``docs/data/dk_feed.json`` for
the projection-surface page ``docs/dk-feed.html``.

Rules:
  * every published row keeps its own ``source_url``, ``retrieved_at`` and
    ``doc_sha256`` — the row auditor must classify it sourced, never missing;
  * a league with no committed capture is reported under ``unobserved`` with a
    reason, and its rows stay absent (blank, never zero-filled);
  * freshness is computed from the capture timestamp, not from when this script ran;
  * the history block only reports what the JSONL files literally contain.

Usage:
    python scripts/build_dk_feed.py            # build
    python scripts/build_dk_feed.py --check    # validate the committed document
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DK_DIR = os.path.join(ROOT, "data", "dk")
HISTORY_DIR = os.path.join(DK_DIR, "history")
OUT_DEFAULT = os.path.join(ROOT, "docs", "data", "dk_feed.json")
SCHEMA = "1242aca9/dk-feed/1"
FRESH_MINUTES = 180
HISTORY_WINDOW_HOURS = 24
MAX_ROWS = 8000
MAX_HISTORY_EVENTS = 150

LEAGUE_ORDER = ("nba", "nfl", "ncaaf", "ncaab_m", "ncaab_w")
GAME_LINE_MARKETS = ("Moneyline", "Spread", "Total")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(raw: str | None) -> datetime | None:
    if not raw:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(raw[:19], fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def newest_daily(dk_dir: str = DK_DIR) -> str | None:
    files = sorted(glob.glob(os.path.join(dk_dir, "dk_*.json")))
    if not files:
        return None
    # prefer the newest capture timestamp across the newest date file(s)
    best_path, best_ts = None, ""
    for path in files[-3:]:
        try:
            doc = json.load(open(path, encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        ts = str(((doc.get("latest") or {}).get("captured_at")) or "")
        if ts >= best_ts:
            best_path, best_ts = path, ts
    return best_path


def history_stats(history_dir: str = HISTORY_DIR, window_hours: int = HISTORY_WINDOW_HOURS,
                  events_limit: int = MAX_HISTORY_EVENTS) -> tuple[list[dict], list[dict]]:
    """Per-league change counts plus the most recent price-move events (for the page)."""
    stats: list[dict] = []
    events: list[dict] = []
    if not os.path.isdir(history_dir):
        return stats, events
    cutoff = datetime.now(timezone.utc).timestamp() - window_hours * 3600
    for path in sorted(glob.glob(os.path.join(history_dir, "*.jsonl"))):
        league = os.path.basename(path)[: -len(".jsonl")]
        total = recent = 0
        first_ts = last_ts = None
        max_abs_delta = 0.0
        max_row = None
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                total += 1
                ts = str(rec.get("captured_at") or "")
                if first_ts is None:
                    first_ts = ts
                last_ts = ts
                dt = parse_ts(ts)
                in_window = bool(dt and dt.timestamp() >= cutoff)
                if in_window:
                    recent += 1
                if rec.get("change") == "price":
                    delta = rec.get("delta_true_odds")
                    if in_window and isinstance(delta, (int, float)) and abs(delta) > max_abs_delta:
                        max_abs_delta = abs(delta)
                        max_row = {"captured_at": ts, "event": rec.get("event"),
                                   "market": rec.get("market"),
                                   "selection": rec.get("selection"),
                                   "delta_true_odds": delta,
                                   "prev_true_odds": rec.get("prev_true_odds"),
                                   "true_odds": rec.get("true_odds"),
                                   "source_url": rec.get("source_url")}
                    events.append({
                        "captured_at": ts,
                        "league": rec.get("league", league),
                        "event": rec.get("event"),
                        "start": rec.get("start"),
                        "status": rec.get("status"),
                        "market": rec.get("market"),
                        "selection": rec.get("selection"),
                        "points": rec.get("points"),
                        "prev_true_odds": rec.get("prev_true_odds"),
                        "true_odds": rec.get("true_odds"),
                        "delta_true_odds": delta,
                        "american": rec.get("american"),
                        "source_url": rec.get("source_url"),
                        "doc_sha256": rec.get("doc_sha256"),
                    })
        stats.append({
            "league": league,
            "lines": total,
            "first_ts": first_ts,
            "last_ts": last_ts,
            "changes_last_window": recent,
            "window_hours": window_hours,
            "max_abs_delta_last_window": round(max_abs_delta, 6) if max_abs_delta else 0.0,
            "max_delta_row": max_row,
            "source_file": f"data/dk/history/{league}.jsonl",
        })
    events.sort(key=lambda e: str(e.get("captured_at") or ""), reverse=True)
    return stats, events[:events_limit]


def cap_rows(rows: list[dict]) -> tuple[list[dict], dict]:
    observed = len(rows)
    truncated = False
    kept = [r for r in rows if r.get("market") in GAME_LINE_MARKETS]
    reason = None
    if len(kept) > MAX_ROWS:
        kept = kept[:MAX_ROWS]
        truncated = True
        reason = f"more than {MAX_ROWS} game-line rows observed; published the first {MAX_ROWS} in sort order"
    elif len(rows) > MAX_ROWS:
        # non-game-line markets pushed us over: publish game lines only
        truncated = True
        reason = f"more than {MAX_ROWS} rows observed; published game-line markets only ({len(kept)} rows)"
    if not truncated:
        kept = rows
    return kept, {"rows_observed": observed, "rows_published": len(kept),
                  "truncated": truncated, "truncation_reason": reason}


def build(dk_dir: str = DK_DIR, history_dir: str = HISTORY_DIR,
          out_path: str = OUT_DEFAULT) -> dict:
    path = newest_daily(dk_dir)
    generated_at = now_iso()
    doc: dict = {
        "schema": SCHEMA,
        "generated_at": generated_at,
        "data_class": "OBSERVED",
        "surface": "PROJECTION",
        "source": {
            "host": "sportsbook-nash.draftkings.com",
            "site": "dkusva",
            "document": "DraftKings public sportscontent JSON, read logged-out (no credentials)",
            "region_note": "Lines are the US-Virginia (dkusva) experience; other states can differ.",
            "collector": "pipeline/collectors/dk_sportscontent.py",
            "capture_evidence": "data/verification/",
        },
        "freshness": {"captured_at": None, "age_minutes": None, "fresh": False,
                      "threshold_minutes": FRESH_MINUTES},
        "leagues": [],
        "counts": {"leagues": 0, "rows": 0, "events": 0},
        "rows": [],
        "history_stats": [],
        "history_events": [],
        "limits": {
            "freshness_threshold_minutes": FRESH_MINUTES,
            "history_window_hours": HISTORY_WINDOW_HOURS,
            "row_cap": MAX_ROWS,
            "history_events_cap": MAX_HISTORY_EVENTS,
            "daily_capture_cap": 48,
            "note": "Only game lines (Moneyline / Spread / Total) with a posted "
                    "price are published; player props and alternate lines are not "
                    "part of this feed yet.",
        },
        "unobserved": [],
        "truncation": None,
        "limitations": [
            "Prices are DraftKings' posted prices for the Virginia experience, captured "
            "at one instant; they move and are not a guarantee of availability.",
            "A row is published only when its price appeared verbatim in the fetched "
            "document. Missing prices are dropped, never zero-filled.",
            "This is a projection surface: it shows what the book is offering. It does "
            "not by itself establish an edge against any model or exchange.",
        ],
    }

    if path is None:
        doc["unobserved"] = [{"league": k, "reason": "no capture committed under data/dk/ yet"}
                             for k in LEAGUE_ORDER]
        doc["freshness"]["reason"] = "no capture file found"
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
        return doc

    daily = json.load(open(path, encoding="utf-8"))
    latest = daily.get("latest") or {}
    captured_at = latest.get("captured_at")
    rows = [r for r in latest.get("rows", []) if isinstance(r, dict)]

    cap_ts = parse_ts(captured_at)
    if cap_ts:
        age = round((datetime.now(timezone.utc) - cap_ts).total_seconds() / 60.0, 1)
        doc["freshness"] = {"captured_at": captured_at, "age_minutes": age,
                            "fresh": age <= FRESH_MINUTES,
                            "threshold_minutes": FRESH_MINUTES,
                            "capture_file": os.path.relpath(path, ROOT)}

    league_counts = latest.get("league_counts") or {}
    captures = daily.get("captures") or []
    last_meta = (captures[-1].get("leagues") if captures else {}) or {}

    seen = []
    seen_keys: set[str] = set()
    for key in LEAGUE_ORDER:
        counts = league_counts.get(key)
        meta = last_meta.get(key) or {}
        if not counts and key not in (daily.get("league_counts") or {}):
            doc["unobserved"].append({"league": key,
                                      "reason": "not present in the latest capture"})
            continue
        seen_keys.add(key)
        league_rows = [r for r in rows if r.get("league") == key]
        seen.append({
            "league": key,
            "league_id": (league_rows[0].get("league_id") if league_rows else meta.get("league_id")),
            "league_name": (league_rows[0].get("league_name") if league_rows else None),
            "source_url": meta.get("source_url") or (league_rows[0].get("source_url") if league_rows else None),
            "retrieved_at": meta.get("retrieved_at"),
            "doc_sha256": meta.get("doc_sha256"),
            "http_status": meta.get("http_status"),
            "counts": counts,
            "rows": len(league_rows),
        })

    # A league whose capture existed in an earlier run but is absent now stays visible.
    for key in LEAGUE_ORDER:
        if key not in seen_keys and not any(u["league"] == key for u in doc["unobserved"]):
            doc["unobserved"].append({"league": key,
                                      "reason": "not present in the latest capture"})

    published, trunc = cap_rows(rows)
    doc["truncation"] = trunc if trunc["truncated"] else None
    doc["rows"] = published
    doc["leagues"] = seen
    doc["counts"] = {
        "leagues": len(seen),
        "rows": len(published),
        "events": len({(r.get("league"), r.get("event_id")) for r in published}),
        "game_line_rows": sum(1 for r in published if r.get("market") in GAME_LINE_MARKETS),
    }
    doc["history_stats"], doc["history_events"] = history_stats(history_dir)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    return doc


def check(path: str = OUT_DEFAULT) -> int:
    problems: list[str] = []
    try:
        doc = json.load(open(path, encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"dk feed check: cannot read {path}: {exc}")
        return 1
    if doc.get("schema") != SCHEMA:
        problems.append(f"schema {doc.get('schema')!r} != {SCHEMA!r}")
    if doc.get("data_class") != "OBSERVED":
        problems.append("data_class must be OBSERVED")
    rows = doc.get("rows") or []
    for i, row in enumerate(rows):
        for key in ("source_url", "retrieved_at", "doc_sha256", "true_odds",
                    "event_id", "market_id", "selection_id", "league"):
            if not row.get(key) and row.get(key) != 0:
                problems.append(f"rows[{i}]: missing {key}")
                break
        url = str(row.get("source_url") or "")
        if url and not url.startswith("https://sportsbook-nash.draftkings.com/"):
            problems.append(f"rows[{i}]: unexpected source host: {url}")
        if not isinstance(row.get("true_odds"), (int, float)):
            problems.append(f"rows[{i}]: true_odds is not numeric")
        if not (0 < float(row.get("true_odds") or 0)):
            problems.append(f"rows[{i}]: true_odds not a positive price")
    if doc.get("freshness", {}).get("captured_at") is None and rows:
        problems.append("rows published without a capture timestamp")
    if not rows and not doc.get("unobserved"):
        problems.append("no rows and no unobserved explanation")
    if not isinstance(doc.get("history_stats"), list):
        problems.append("history_stats missing (page renders the moves table from it)")
    if not isinstance(doc.get("limits"), dict):
        problems.append("limits missing (page renders the limits table from it)")
    if problems:
        print(f"dk feed check FAILED ({len(problems)}):")
        for p in problems[:20]:
            print(f"  - {p}")
        return 1
    print(f"dk feed check OK: {len(rows)} rows, "
          f"{len(doc.get('leagues') or [])} leagues, "
          f"captured_at={doc.get('freshness', {}).get('captured_at')}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the published DK price feed")
    ap.add_argument("--check", action="store_true", help="validate the committed document")
    ap.add_argument("--out", default=OUT_DEFAULT)
    ap.add_argument("--dk-dir", default=DK_DIR)
    ap.add_argument("--history-dir", default=HISTORY_DIR)
    args = ap.parse_args(argv)
    if args.check:
        return check(args.out)
    doc = build(args.dk_dir, args.history_dir, args.out)
    print(json.dumps({"out": args.out, "counts": doc["counts"],
                      "captured_at": doc["freshness"].get("captured_at"),
                      "fresh": doc["freshness"].get("fresh"),
                      "unobserved": [u["league"] for u in doc["unobserved"]]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
