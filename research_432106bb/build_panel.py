"""Build the merged time-price panel from committed Kalshi sports captures.

Reads the 15 capture blobs fetched from github.com (see README.md for the exact
`gh api` commands), merges per-ticker history points with later-capture-wins
dedup on (ticker, t), and writes derived, sized outputs under research_432106bb/data/.

Fail-closed: unparseable captures are counted and skipped, never imputed.
No network access at run time; raw blobs must already exist in .raw/.
"""
from __future__ import annotations

import csv
import glob
import gzip
import hashlib
import json
import os
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
RAW = os.path.join(HERE, ".raw")
OUT = os.path.join(HERE, "data")

GAME_SERIES = {"KXNBAGAME", "KXNFLGAME", "KXNCAAFGAME", "KXNCAAMBGAME", "KXNCAAWBGAME"}


def parse_ts(s: str | None) -> int | None:
    if not s:
        return None
    try:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=timezone.utc).timestamp())
    except ValueError:
        return None


def _capture_from_git(commit_prefix: str) -> bytes | None:
    """CI fallback: full-history checkout can read the blob straight from git."""
    import subprocess
    try:
        out = subprocess.run(
            ["git", "show", f"{commit_prefix}:docs/data/kalshi_sports.json"],
            capture_output=True, check=True, cwd=ROOT)
        return out.stdout
    except (subprocess.CalledProcessError, OSError):
        return None


def load_captures() -> tuple[list, list]:
    # Local runs keep blobs in .raw/ (gitignored); CI has no .raw/, so fall back
    # to the committed provenance manifest and read each blob via `git show`
    # (the workflow checks out full history for exactly this).
    manifest_path = os.path.join(RAW, "manifest.json")
    if not os.path.exists(manifest_path):
        manifest_path = os.path.join(OUT, "captures_manifest.json")
    manifest = json.load(open(manifest_path))
    docs = []
    for entry in manifest:
        fsha = entry["blob_sha"]
        matches = glob.glob(os.path.join(RAW, f"{entry['commit'][:8]}_{fsha[:12]}.json"))
        if matches:
            try:
                raw = open(matches[0], "rb").read()
            except OSError as exc:
                entry["parse_error"] = str(exc)
                continue
        else:
            raw = _capture_from_git(entry["commit"])
            if raw is None:
                entry["parse_error"] = "raw blob missing and git show failed"
                continue
        try:
            doc = json.loads(raw)
        except json.JSONDecodeError as exc:
            entry["parse_error"] = str(exc)
            continue
        entry["_raw_sha256"] = hashlib.sha256(raw).hexdigest()
        entry["_raw_bytes"] = len(raw)
        if not doc.get("generated_at"):
            entry["parse_error"] = "no generated_at (empty capture)"
            continue
        doc["_commit"] = entry["commit"]
        docs.append((entry["commit"], doc))
    docs.sort(key=lambda kv: kv[1]["generated_at"])  # chronological, oldest first
    return docs, manifest


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    docs, manifest = load_captures()

    # ---- merged history: later capture wins on (ticker, t) ----
    panel: dict[tuple[str, int], dict] = {}
    meta: dict[str, dict] = {}
    parse_errors = []
    for commit, doc in docs:
        cap_ts = parse_ts(doc.get("generated_at"))
        for tk, points in (doc.get("history") or {}).items():
            for p in points:
                t = p.get("t")
                if t is None:
                    continue
                panel[(tk, int(t))] = {
                    "ticker": tk, "t": int(t),
                    "bid": p.get("bid"), "ask": p.get("ask"), "px": p.get("px"),
                    "px_src": p.get("px_src"), "v": p.get("v"), "oi": p.get("oi"),
                    "src_capture": commit[:8],
                }
            m = meta.setdefault(tk, {"ticker": tk})
            m.setdefault("history_captures", set()).add(commit[:8])
        for mk in doc.get("markets") or []:
            tk = mk.get("ticker")
            if not tk:
                continue
            m = meta.setdefault(tk, {"ticker": tk})
            for key in ("league", "kind", "series_ticker", "event_ticker", "title",
                        "market_type", "open_time", "close_time",
                        "expected_expiration_time", "occurrence_datetime",
                        "result", "settlement_ts", "settlement_value_dollars",
                        "api_market_url", "status"):
                v = mk.get(key)
                if v is not None:
                    m[key] = v  # later capture wins
            m["last_seen_capture"] = commit[:8]
        if not (doc.get("history") or {}):
            parse_errors.append({"commit": commit[:8], "reason": "no history"})
    # resolutions: flat market list; later capture wins per ticker
    resolutions: dict[str, dict] = {}
    for commit, doc in docs:
        for mk in doc.get("resolutions") or []:
            tk = mk.get("ticker")
            if not tk:
                continue
            resolutions[tk] = {
                "ticker": tk, "league": mk.get("league"),
                "event_ticker": mk.get("event_ticker"),
                "series_ticker": mk.get("series_ticker"),
                "title": mk.get("title"), "result": mk.get("result"),
                "status": mk.get("status"),
                "settlement_ts": mk.get("settlement_ts"),
                "settlement_value_dollars": mk.get("settlement_value_dollars"),
                "close_time": mk.get("close_time"),
                "rules_primary": mk.get("rules_primary"),
                "api_market_url": mk.get("api_market_url"),
                "src_capture": commit[:8],
            }
    # liquidity snapshots (capture time + best quotes/sizes)
    liq_rows = []
    for commit, doc in docs:
        cap_ts = parse_ts(doc.get("generated_at"))
        books = doc.get("liquidity") or {}
        by_ticker = {mk.get("ticker"): mk for mk in doc.get("markets") or []}
        for tk, book in books.items():
            mk = by_ticker.get(tk) or {}
            liq_rows.append({
                "capture_ts": cap_ts, "capture_gen": doc.get("generated_at"),
                "commit": commit[:8], "ticker": tk,
                "event_ticker": mk.get("event_ticker"),
                "series_ticker": mk.get("series_ticker"),
                "league": mk.get("league"),
                "best_bid": book.get("best_bid"), "best_ask": book.get("best_ask"),
                "spread": book.get("spread"),
                "depth_yes": book.get("depth_yes"), "depth_no": book.get("depth_no"),
                "yes_ask": mk.get("yes_ask"), "yes_ask_size": mk.get("yes_ask_size"),
                "yes_bid": mk.get("yes_bid"), "yes_bid_size": mk.get("yes_bid_size"),
                "status": mk.get("status"), "market_type": mk.get("market_type"),
                "expected_expiration_time": mk.get("expected_expiration_time"),
                "close_time": mk.get("close_time"),
                "api_market_url": mk.get("api_market_url"),
            })
    # jumps (union across captures, dedup on ticker+t)
    jumps: dict[tuple[str, int], dict] = {}
    for commit, doc in docs:
        for j in doc.get("jumps") or []:
            tk, t = j.get("ticker"), j.get("t")
            if tk and t is not None:
                jumps[(tk, int(t))] = dict(j, src_capture=commit[:8])

    # ---- attach final results to meta ----
    for tk, r in resolutions.items():
        m = meta.setdefault(tk, {"ticker": tk})
        if r.get("result") is not None:
            m["result"] = r["result"]
        if r.get("settlement_ts"):
            m["settlement_ts"] = r["settlement_ts"]
        m["resolution_status"] = r.get("status")
        m["resolution_src_capture"] = r.get("src_capture")
        m.setdefault("api_market_url", r.get("api_market_url"))
        m.setdefault("league", r.get("league"))
        m.setdefault("event_ticker", r.get("event_ticker"))
        m.setdefault("title", r.get("title"))

    # anchor: expected_expiration_time else settlement_ts (preregistered)
    for m in meta.values():
        anchor = parse_ts(m.get("expected_expiration_time")) or parse_ts(m.get("settlement_ts"))
        m["anchor_ts"] = anchor
        m["anchor_src"] = ("expected_expiration_time" if parse_ts(m.get("expected_expiration_time"))
                           else ("settlement_ts" if parse_ts(m.get("settlement_ts")) else None))
        hc = m.get("history_captures")
        m["history_captures"] = sorted(hc) if isinstance(hc, set) else (hc or [])

    # ---- write outputs ----
    provenance = []
    for entry in manifest:
        sha = entry.get("_raw_sha256")
        if sha is None:
            path = glob.glob(os.path.join(RAW, f"{entry['commit'][:8]}_{entry['blob_sha'][:12]}.json"))
            sha = hashlib.sha256(open(path[0], "rb").read()).hexdigest() if path else None
        provenance.append({
            "commit": entry["commit"], "blob_sha": entry["blob_sha"],
            "generated_at": entry.get("generated_at"),
            "bytes": entry.get("_raw_bytes") or entry.get("bytes"), "raw_sha256": sha,
            "url": f"https://github.com/itchywonton558-del/Zencoryx3/blob/{entry['commit']}/docs/data/kalshi_sports.json",
        })

    with gzip.open(os.path.join(OUT, "panel_full.csv.gz"), "wt", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["ticker", "t", "bid", "ask", "px", "px_src", "v", "oi", "src_capture"])
        w.writeheader()
        for key in sorted(panel):
            w.writerow(panel[key])

    resolved_tickers = {tk for tk, m in meta.items() if m.get("result") in ("yes", "no")}
    with gzip.open(os.path.join(OUT, "panel_resolved.csv.gz"), "wt", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["ticker", "t", "bid", "ask", "px", "px_src", "v", "oi", "src_capture"])
        w.writeheader()
        for key in sorted(panel):
            if key[0] in resolved_tickers:
                w.writerow(panel[key])

    with open(os.path.join(OUT, "liquidity_snapshots.csv"), "w", newline="") as fh:
        fields = list(liq_rows[0].keys()) if liq_rows else []
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(sorted(liq_rows, key=lambda r: (r["capture_ts"] or 0, r["ticker"])))

    with open(os.path.join(OUT, "jumps.csv"), "w", newline="") as fh:
        fields = ["ticker", "t", "from", "to", "delta", "direction", "px_src", "league", "src_capture", "api_market_url"]
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for key in sorted(jumps):
            w.writerow(jumps[key])

    with open(os.path.join(OUT, "resolutions.csv"), "w", newline="") as fh:
        fields = ["ticker", "league", "event_ticker", "series_ticker", "title", "result", "status",
                  "settlement_ts", "settlement_value_dollars", "close_time", "api_market_url", "src_capture"]
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for tk in sorted(resolutions):
            w.writerow(resolutions[tk])

    # meta without non-JSON types
    meta_out = {}
    for tk, m in meta.items():
        meta_out[tk] = {k: v for k, v in m.items()}

    summary = {
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_path": "docs/data/kalshi_sports.json",
        "captures_used": len(docs),
        "captures_skipped": parse_errors,
        "panel_points_unique": len(panel),
        "tickers_in_panel": len({k[0] for k in panel}),
        "tickers_with_result": len(resolved_tickers),
        "resolutions_rows": len(resolutions),
        "liquidity_snapshots": len(liq_rows),
        "jumps_rows": len(jumps),
        "panel_t_min": min((k[1] for k in panel), default=None),
        "panel_t_max": max((k[1] for k in panel), default=None),
        "provenance": provenance,
        "dedup_rule": "later capture wins on (ticker, t)",
        "data_class": "LIVE (committed Kalshi demo public capture)",
    }
    json.dump(summary, open(os.path.join(OUT, "panel_summary.json"), "w"), indent=1)
    json.dump(meta_out, open(os.path.join(OUT, "panel_meta.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != "provenance"}, indent=1))


if __name__ == "__main__":
    main()
