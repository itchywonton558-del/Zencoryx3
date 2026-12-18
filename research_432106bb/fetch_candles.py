"""Fetch per-ticker candlesticks from the official Kalshi demo public endpoint.

Implements amendment A1-U2 of research_432106bb/PREREG_432106bb.json:
  hourly bars for [anchor-48h, anchor] and minute bars for [anchor-24h, anchor]
  for every resolved ticker in the union universe (capture resolutions U
  marketlab resolutions U capture panel results).

No credentials. Read-only GETs only. Response parsing mirrors the proven
shape used by marketlab/backfill.py (body["markets"][i]["candlesticks"] with
yes_bid/yes_ask/price close_dollars strings; period_interval is MINUTES and
the endpoint caps 10,000 periods per request - batches stay below it).

Every stored row carries source_url + retrieved_at; the manifest carries
sha256 per file. Failures are recorded, never guessed around. This module
needs network access (GitHub Actions); the sandbox has none.
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
OUT_DIR = os.path.join(HERE, "data", "fetched")
DEMO_BASE = "https://demo-api.kalshi.co/trade-api/v2"
SPEC_EVIDENCE_URL = ("https://github.com/Foxnet-Lab/kalshi/blob/main/"
                     "specs/openapi.yaml")
PAUSE_S = 0.3
HOURLY_BATCH = 25   # 25 x 48 periods  = 1,200 <= 10,000
MINUTE_BATCH = 5    # 5 x 1,440 periods = 7,200 <= 10,000


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _epoch(s) -> int | None:
    if not s:
        return None
    try:
        return int(datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def build_universe() -> dict[str, dict]:
    """Resolved tickers -> {anchor_ts, anchor_src, result, league}. Deterministic."""
    universe: dict[str, dict] = {}

    # source 1: capture resolutions (committed panel build output)
    # anchor per prereg: expected_expiration_time (source 2) else settlement_ts
    res_path = os.path.join(HERE, "data", "resolutions.csv")
    if os.path.exists(res_path):
        with open(res_path, newline="") as fh:
            for row in csv.DictReader(fh):
                if row.get("result") not in ("yes", "no"):
                    continue
                anchor = _epoch(row.get("settlement_ts")) or _epoch(row.get("close_time"))
                if anchor is None:
                    continue
                src = ("settlement_ts" if _epoch(row.get("settlement_ts"))
                       else "capture_close_time")
                universe[row["ticker"]] = {
                    "anchor_ts": anchor,
                    "anchor_src": src,
                    "settlement_ts": row.get("settlement_ts"),
                    "result": row["result"],
                    "league": row.get("league"),
                }

    # source 2: capture panel meta (expected_expiration_time else settlement_ts)
    meta_path = os.path.join(HERE, "data", "panel_meta.json")
    if os.path.exists(meta_path):
        meta = json.load(open(meta_path))
        for tk, m in meta.items():
            if m.get("result") not in ("yes", "no"):
                continue
            exp = _epoch(m.get("expected_expiration_time"))
            settle = _epoch(m.get("settlement_ts"))
            anchor, src = (exp, "expected_expiration_time") if exp else (
                (settle, "settlement_ts") if settle else (None, None))
            if anchor is None:
                continue
            entry = universe.setdefault(tk, {})
            entry.update({"anchor_ts": anchor, "anchor_src": src,
                          "settlement_ts": m.get("settlement_ts"),
                          "result": m["result"],
                          "league": m.get("league") or entry.get("league")})

    # source 3: marketlab resolutions (close_time anchor, amendment T3)
    ml_path = os.path.join(ROOT, "data", "marketlab", "resolutions.json")
    if os.path.exists(ml_path):
        for tk, m in (json.load(open(ml_path)).get("markets") or {}).items():
            if m.get("result") not in ("yes", "no"):
                continue
            anchor = _epoch(m.get("close_time"))
            if anchor is None:
                continue
            entry = universe.setdefault(tk, {})
            if "anchor_ts" not in entry:
                entry.update({"anchor_ts": anchor, "anchor_src": "marketlab_close_time",
                              "settlement_ts": m.get("close_time"),
                              "result": m["result"], "league": None})
    # drop tickers with no anchor at all
    return {tk: v for tk, v in universe.items() if v.get("anchor_ts")}


def _transport(url: str, params: dict, timeout: float = 30.0):
    import requests
    try:
        resp = requests.get(url, params=params, timeout=timeout,
                            headers={"User-Agent": "zencoryx3-432106bb/1.0"})
    except Exception as exc:  # network failure is evidence, not a crash
        return None, None, f"{type(exc).__name__}: {exc}"
    if resp.status_code == 200:
        try:
            return 200, resp.json(), None
        except ValueError:
            return 200, None, "response was not JSON"
    return resp.status_code, None, f"HTTP {resp.status_code}: {resp.text[:200]}"


def _cents_to_dollars(v) -> float | None:
    """close_dollars arrives as a dollars string; keep dollars (amendment T2)."""
    if v is None or v == "":
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if 0.0 < x < 1.0 else (1.0 if x == 1.0 else None)


def fetch_batch(tickers: list[str], anchors: dict[str, int], period: int,
                window_s: int, transport=_transport) -> tuple[dict, list[dict]]:
    """One candlesticks request for a batch -> {ticker: rows}, plus error rows."""
    url = f"{DEMO_BASE}/markets/candlesticks"
    start = min(anchors[t] for t in tickers) - window_s
    end = max(anchors[t] for t in tickers)
    params = {"market_tickers": ",".join(tickers),
              "start_ts": start, "end_ts": end,
              "period_interval": period}
    status, body, err = transport(url, params)
    if err or not isinstance(body, dict) or "markets" not in body:
        return {}, [{"batch": tickers, "period": period,
                     "error": err or f"unexpected shape keys={list(body)[:8] if isinstance(body, dict) else type(body).__name__}",
                     "http_status": status}]
    out: dict[str, list[dict]] = {}
    fetched_at = _now()
    for entry in body.get("markets") or []:
        tk = entry.get("market_ticker")
        if not tk or tk not in anchors:
            continue
        rows = []
        for c in entry.get("candlesticks") or []:
            ets = c.get("end_period_ts")
            if ets is None:
                continue
            ya = c.get("yes_ask") or {}
            yb = c.get("yes_bid") or {}
            pr = c.get("price") or {}
            row = {
                "end_period_ts": int(ets),
                "yes_bid_close": _cents_to_dollars(yb.get("close_dollars")),
                "yes_ask_close": _cents_to_dollars(ya.get("close_dollars")),
                "trade_close": _cents_to_dollars(pr.get("close_dollars")),
                "volume": c.get("volume_fp"),
                "period_interval_min": period,
                "source_url": url,
                "fetched_at": fetched_at,
            }
            if row["yes_bid_close"] is None and row["yes_ask_close"] is None \
                    and row["trade_close"] is None:
                continue  # no usable quote: drop, never guess
            rows.append(row)
        if rows:
            out.setdefault(tk, []).extend(rows)
    return out, []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="debug: only N tickers")
    ap.add_argument("--skip-existing", action="store_true")
    args = ap.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    universe = build_universe()
    tickers = sorted(universe)
    if args.limit:
        tickers = tickers[: args.limit]
    anchors = {t: universe[t]["anchor_ts"] for t in tickers}

    manifest = {
        "generated_at": _now(),
        "endpoint": f"{DEMO_BASE}/markets/candlesticks",
        "spec_evidence": SPEC_EVIDENCE_URL,
        "universe_size": len(tickers),
        "windows": {"hourly": "[anchor-48h, anchor] period_interval=60",
                    "minute": "[anchor-24h, anchor] period_interval=1"},
        "files": [], "errors": [], "points": 0,
        "data_class": "LIVE (official public demo GETs, no auth)",
    }

    # ---- hourly ----
    for i in range(0, len(tickers), HOURLY_BATCH):
        batch = tickers[i:i + HOURLY_BATCH]
        if args.skip_existing and all(
                os.path.exists(os.path.join(OUT_DIR, f"{t}.jsonl")) for t in batch):
            continue
        rows_by_tk, errs = fetch_batch(batch, anchors, period=60, window_s=48 * 3600)
        manifest["errors"].extend(errs)
        for tk, rows in rows_by_tk.items():
            _append_rows(tk, rows, manifest, period=60)
        time.sleep(PAUSE_S)

    # ---- minute ----
    for i in range(0, len(tickers), MINUTE_BATCH):
        batch = tickers[i:i + MINUTE_BATCH]
        rows_by_tk, errs = fetch_batch(batch, anchors, period=1, window_s=24 * 3600)
        manifest["errors"].extend(errs)
        for tk, rows in rows_by_tk.items():
            _append_rows(tk, rows, manifest, period=1, merge=True)
        time.sleep(PAUSE_S)

    # re-read files for final manifest (dedup on end_period_ts+period)
    files = []
    total = 0
    for path in sorted(glob.glob(os.path.join(OUT_DIR, "*.jsonl"))):
        data = open(path, "rb").read()
        n = sum(1 for line in data.split(b"\n") if line.strip()) - 1  # minus meta
        files.append({"file": os.path.basename(path),
                      "bytes": len(data), "rows": max(n, 0),
                      "sha256": hashlib.sha256(data).hexdigest()})
        total += max(n, 0)
    manifest["files"] = files
    manifest["points"] = total
    with open(os.path.join(OUT_DIR, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    print(json.dumps({k: manifest[k] for k in
                      ("generated_at", "universe_size", "points", "errors")},
                     indent=1)[:2000])
    # errors are reported, not fatal: partial data is analysed as-is
    return 0


def _append_rows(tk: str, rows: list[dict], manifest: dict, period: int,
                 merge: bool = False) -> None:
    path = os.path.join(OUT_DIR, f"{tk}.jsonl")
    existing: dict[tuple[int, int], dict] = {}
    if merge and os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            if d.get("_meta"):
                continue
            existing[(int(d["end_period_ts"]), int(d.get("period_interval_min") or 0))] = d
    for r in rows:
        existing[(int(r["end_period_ts"]), int(r["period_interval_min"]))] = r
    with open(path, "w") as fh:
        fh.write(json.dumps({
            "_meta": True, "ticker": tk,
            "source_url": f"{DEMO_BASE}/markets/candlesticks",
            "fetched_at": _now(), "spec_evidence": SPEC_EVIDENCE_URL,
            "note": "amendment A1-U2 fetch; dollars, provenance per row",
        }) + "\n")
        for key in sorted(existing):
            fh.write(json.dumps(existing[key], separators=(",", ":")) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
