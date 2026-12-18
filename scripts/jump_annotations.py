#!/usr/bin/env python3
"""Jump annotations: every >= $0.10 price move between consecutive usable
observations of the same market, with timestamps and links (session mandate:
collect price+time data; dashboard needs jump annotations with event links).

Rules (no invented values):
  * usable observation = two-sided mid (0 < yes_bid, yes_ask < 100) or last trade;
  * jump = |delta| >= 0.10 between consecutive usable observations (gap <= 6h);
  * cause field is ALWAYS blank + flagged unverified unless a real link exists —
    causes are never guessed (F-JA-1 covers the blank-cause policy).

Output: data/marketlab/jump_annotations.json
"""
from __future__ import annotations

import datetime as dt
import json
import os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JUMP = 0.10
UNVERIFIED = "unverified — cause not recorded at capture; never inferred"


def main() -> int:
    path = os.path.join(ROOT, "data", "site", "kalshi", "ticks.jsonl")
    series = defaultdict(list)
    titles = {}
    n_rows = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            n_rows += 1
            yb, ya, last = r.get("yes_bid"), r.get("yes_ask"), r.get("last")
            mid = None
            if yb is not None and ya is not None and 0 < yb and ya < 100:
                mid = (yb + ya) / 200.0
            elif last is not None:
                mid = last / 100.0 if last > 1 else last
            if mid is None:
                continue
            series[r["ticker"]].append((r["ts"], mid))
            titles[r["ticker"]] = {"title": r.get("title"), "topic": r.get("topic"),
                                   "close_time": r.get("close_time"),
                                   "market_url": r.get("source_url") or
                                   f"https://external-api.demo.kalshi.co/trade-api/v2/markets/{r['ticker']}"}

    jumps = []
    for ticker, pts in series.items():
        pts = sorted(pts)
        for (t0, p0), (t1, p1) in zip(pts, pts[1:]):
            dt_s = (dt.datetime.fromisoformat(t1.replace("Z", "+00:00"))
                    - dt.datetime.fromisoformat(t0.replace("Z", "+00:00"))).total_seconds()
            if dt_s <= 0 or dt_s > 6 * 3600:
                continue
            d = round(p1 - p0, 4)
            if abs(d) >= JUMP:
                meta = titles[ticker]
                jumps.append({
                    "ticker": ticker,
                    "topic": meta["topic"],
                    "title": meta["title"],
                    "ts_before": t0, "ts_after": t1,
                    "gap_seconds": int(dt_s),
                    "price_before": p0, "price_after": p1,
                    "delta": d,
                    "direction": "up" if d > 0 else "down",
                    "close_time": meta["close_time"],
                    "market_url": meta["market_url"],
                    "cause": None,
                    "cause_status": UNVERIFIED,
                    "event_link": None,
                })

    jumps.sort(key=lambda j: j["ts_after"])
    out = {
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "data/site/kalshi/ticks.jsonl (recorded public Kalshi demo snapshots)",
        "rule": f"|delta mid| >= {JUMP} between consecutive usable observations (gap <= 6h); "
                "usable = two-sided mid or last trade",
        "tick_rows_read": n_rows,
        "jump_count": len(jumps),
        "counts_by_direction": {
            "up": sum(1 for j in jumps if j["direction"] == "up"),
            "down": sum(1 for j in jumps if j["direction"] == "down"),
        },
        "jumps": jumps,
        "flags": [{"id": "F-JA-1",
                   "what": "cause/event_link intentionally blank + flagged on every row until a "
                           "verified event source is attached; causes are never inferred",
                   "source": "no-inference rule"}],
    }
    os.makedirs(os.path.join(ROOT, "data", "marketlab"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "marketlab", "jump_annotations.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print(f"rows={n_rows} jumps={len(jumps)} up={out['counts_by_direction']['up']} down={out['counts_by_direction']['down']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
