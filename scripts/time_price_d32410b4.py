#!/usr/bin/env python3
"""Time x price study (session d32410b4, task D2).

FROZEN RULES — written before any aggregate was computed, not tuned after:
  Universe    : data/demo/ticks.jsonl (OBSERVED Kalshi demo snapshots polled by
                scripts/demo_trade_run.py) grouped by ticker, sorted by ts.
  Reference px: `last` (cents) when > 0, else bid/ask mid.
  Jump        : |dRef| >= 10c between consecutive ticks of the same ticker,
                gap <= 35 min (frozen kalshi_jump_reversion_v2 thresholds,
                data/strategies/kalshi_jump_reversion_v2.json).
  Fade entry  : dRef > 0 -> buy NO at no_ask; dRef < 0 -> buy YES at yes_ask.
                1 contract. Momentum control takes the opposite side.
  Fee         : Kalshi taker fee = ceil-to-centicent(0.07 * C * P * (1-P)),
                P in dollars (marketlab/fees.py; fee schedule
                https://kalshi.com/docs/kalshi-fee-schedule.pdf).
  Settlement  : market `result` (yes/no) from ticks, else
                data/marketlab/resolutions.json. Unresolved jumps are counted
                as open, never graded.
  Buckets     : hours from jump tick to close_time: <1h, 1-6h, 6-24h, >24h,
                unknown (no close_time).

Hypothesis H-TP1: >=10c jumps revert (fade wins) more often far from close
and overreact near close. Falsification: if no bucket shows positive net
PnL after fees with Wilson-95 win-rate lower bound above the bucket's
fee-inclusive break-even, H-TP1 is rejected for this tape.

Output: data/time_price_d32410b4.json (machine) + printed summary.
This is RECORDED-REPLAY on observed demo ticks, not evidence of profit.
"""
import json, math, sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TICKS = ROOT / "data/demo/ticks.jsonl"
RES = ROOT / "data/marketlab/resolutions.json"
OUT = ROOT / "data/time_price_d32410b4.json"
JUMP_C = 10.0
MAX_GAP_MIN = 35.0
BUCKETS = ["<1h", "1-6h", "6-24h", ">24h", "unknown"]


def parse_ts(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def ref_price(r):
    last = r.get("last")
    if last is not None and float(last) > 0:
        return float(last)
    b, a = r.get("yes_bid"), r.get("yes_ask")
    if b is not None and a is not None:
        return (float(b) + float(a)) / 2.0
    return None


def fee_cents(price_c):
    p = price_c / 100.0
    raw = 0.07 * 1 * p * (1 - p) * 100  # cents
    return math.ceil(raw * 100) / 100.0  # ceil to centicent, per frozen spec


def bucket(close_ts, tick_ts):
    if close_ts is None or tick_ts is None:
        return "unknown", None
    h = (close_ts - tick_ts).total_seconds() / 3600.0
    if h < 1:
        return "<1h", h
    if h < 6:
        return "1-6h", h
    if h < 24:
        return "6-24h", h
    return ">24h", h


def wilson(k, n, z=1.959964):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(max(0.0, (c - m) / d), 4), round(min(1.0, (c + m) / d), 4)]


def main():
    resolutions = {}
    if RES.exists():
        doc = json.loads(RES.read_text())
        mk = doc.get("markets", {})
        items = mk.items() if isinstance(mk, dict) else [(m.get("ticker"), m) for m in mk]
        for t, m in items:
            if isinstance(m, dict) and m.get("result"):
                resolutions[t] = str(m["result"]).lower()
    rows = [json.loads(l) for l in TICKS.read_text().splitlines() if l.strip()]
    by_ticker = defaultdict(list)
    for r in rows:
        by_ticker[r["ticker"]].append(r)

    move_stats = defaultdict(lambda: {"pairs": 0, "abs_sum_c": 0.0, "jumps": 0})
    trades = []  # graded + open jump trades
    n_pairs = 0
    for ticker, s in sorted(by_ticker.items()):
        s.sort(key=lambda r: r.get("ts") or "")
        result = None
        for r in s:
            if r.get("result"):
                result = str(r["result"]).lower()
        result = result or resolutions.get(ticker)
        for prev, cur in zip(s, s[1:]):
            p0, p1 = ref_price(prev), ref_price(cur)
            t0, t1 = parse_ts(prev.get("ts")), parse_ts(cur.get("ts"))
            if p0 is None or p1 is None or t0 is None or t1 is None:
                continue
            gap_min = (t1 - t0).total_seconds() / 60.0
            if gap_min <= 0 or gap_min > 24 * 60:
                continue
            n_pairs += 1
            b, hrs = bucket(parse_ts(cur.get("close_time")), t1)
            ms = move_stats[b]
            ms["pairs"] += 1
            ms["abs_sum_c"] += abs(p1 - p0)
            delta = p1 - p0
            if abs(delta) < JUMP_C or gap_min > MAX_GAP_MIN:
                continue
            ms["jumps"] += 1
            if delta > 0:
                side, px = "no", cur.get("no_ask")
            else:
                side, px = "yes", cur.get("yes_ask")
            if px is None:
                continue
            px = float(px)
            rec = {
                "ticker": ticker, "topic": cur.get("topic"), "ts": cur.get("ts"),
                "delta_c": round(delta, 2), "gap_min": round(gap_min, 2),
                "bucket": b, "hours_to_close": (round(hrs, 3) if hrs is not None else None),
                "fade_side": side, "fade_price_c": px,
                "fee_c": fee_cents(px), "result": result,
            }
            if result in ("yes", "no"):
                win = (side == result)
                rec["fade_win"] = win
                rec["fade_pnl_c"] = round(((100.0 if win else 0.0) - px) - rec["fee_c"], 4)
                rec["momentum_pnl_c"] = round(((100.0 if not win else 0.0) - (100.0 - px)) - fee_cents(100.0 - px), 4)
            trades.append(rec)

    def agg(sub):
        g = [t for t in sub if t.get("fade_win") is not None]
        wins = sum(1 for t in g if t["fade_win"])
        be = (sum(t["fade_price_c"] + t["fee_c"] for t in g) / len(g) / 100.0) if g else None
        return {
            "n_jumps": len(sub), "n_graded": len(g), "wins": wins,
            "win_rate": round(wins / len(g), 4) if g else None,
            "wilson95": wilson(wins, len(g)),
            "breakeven_win_rate_at_fill": (round(be, 4) if be is not None else None),
            "fade_net_pnl_c": round(sum(t["fade_pnl_c"] for t in g), 2),
            "momentum_net_pnl_c": round(sum(t["momentum_pnl_c"] for t in g), 2),
            "staked_c": round(sum(t["fade_price_c"] + t["fee_c"] for t in g), 2),
        }

    by_bucket = {b: agg([t for t in trades if t["bucket"] == b]) for b in BUCKETS}
    sports = [t for t in trades if str(t.get("topic") or "").startswith(("KXNBA", "KXNFL", "KXNCAA"))]
    verdicts = {}
    for b, a in by_bucket.items():
        lo = a["wilson95"][0]
        be = a["breakeven_win_rate_at_fill"]
        verdicts[b] = ("PASS" if (a["fade_net_pnl_c"] > 0 and lo is not None and be is not None and lo > be)
                       else "fail")
    out = {
        "schema": "time_price_d32410b4/1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "data_class": "RECORDED-REPLAY on OBSERVED demo ticks (not live profit evidence)",
        "frozen_rules": {"jump_cents": JUMP_C, "max_gap_min": MAX_GAP_MIN,
                         "fee": "ceil_centicent(0.07*C*P*(1-P))", "buckets": BUCKETS},
        "sources": {
            "ticks": "data/demo/ticks.jsonl",
            "resolutions": "data/marketlab/resolutions.json",
            "fee_schedule": "https://kalshi.com/docs/kalshi-fee-schedule.pdf",
            "frozen_strategy": "data/strategies/kalshi_jump_reversion_v2.json",
        },
        "counts": {"ticks": len(rows), "tickers": len(by_ticker), "consecutive_pairs": n_pairs,
                   "jumps": len(trades), "graded": sum(1 for t in trades if t.get("fade_win") is not None)},
        "movement_by_bucket": {
            b: {"pairs": move_stats[b]["pairs"],
                "mean_abs_move_c": round(move_stats[b]["abs_sum_c"] / move_stats[b]["pairs"], 3) if move_stats[b]["pairs"] else None,
                "jumps_per_100_pairs": round(100 * move_stats[b]["jumps"] / move_stats[b]["pairs"], 3) if move_stats[b]["pairs"] else None}
            for b in BUCKETS},
        "fade_by_bucket": by_bucket,
        "fade_overall": agg(trades),
        "fade_sports_only": agg(sports),
        "bucket_verdicts": verdicts,
        "hypothesis_H_TP1": ("not rejected" if any(v == "PASS" for v in verdicts.values())
                             else "REJECTED on this tape: no time-to-close bucket is positive after fees with Wilson LB above break-even"),
        "trades": trades,
    }
    OUT.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: out[k] for k in ("counts", "movement_by_bucket", "fade_by_bucket",
                                          "fade_overall", "fade_sports_only", "bucket_verdicts",
                                          "hypothesis_H_TP1")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
