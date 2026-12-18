"""Row-level signals: does a frozen strategy fire on an observed market, and
does the measured edge beat the CURRENT ask?

Two signal shapes, both reuse marketlab's frozen signal functions:

  * level rules (longshot_fade) fire on the current two-sided quote alone;
  * move rules (jump_fade, momentum, mean_reversion) need a previous
    reference price — taken from the capture's own recorded history for the
    ticker (the newest point strictly older than the capture itself), with
    the same dollars->cents conversion marketlab's series loader applies and
    the same reference-price preference: last trade -> trade close ->
    bid/ask mid. Both points carry an ISO 'ts' because marketlab's move
    rule enforces a <=120-minute gap between them.

The measured edge is deliberately naive and labelled as such in the output:
p_win is the strategy's pooled win rate over its graded replay trades, and

    ev_cents = p_win * (100 - ask) - (1 - p_win) * ask - taker_fee(ask)

is the expected profit per contract if that pooled rate held at today's ask.
It is a price comparison, not a per-market model: the row says whether the
numbers beat THIS price, conditioned on the strategy's own recorded history.

Verdicts (deterministic):
  published — row checks pass, EV >= min_ev, strategy G1-G5 pass AND robust
              (Bonferroni lower bound > 0);
  candidate — row checks pass, EV >= min_ev, strategy promising but not yet
              robust: a watchlist row, explicitly not a bet;
  blocked   — everything else, with blockers spelled out (fail closed).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from marketlab.fees import taker_fee_cents
from marketlab.strategies import signal_for

from .capture import parse_iso

# Row checks for any publish/candidate verdict.
MAX_SPREAD_CENTS = 5.0
MIN_EV_CENTS = 1.0
MIN_GRADED_FOR_EV = 10

# A history point within this many seconds of the capture timestamp is treated
# as "the same snapshot as the current quote" and skipped when picking prev.
SAME_SNAPSHOT_S = 300

ROW_BLOCKER_CODES = frozenset({
    "capture_stale", "not_active", "already_decided", "no_close_time",
    "bad_close_time", "closed", "one_sided_quote", "crossed_quote",
    "spread_too_wide", "entry_ask_missing", "no_liquidity",
    "ask_size_unverified", "does_not_beat_price", "draftkings_price_unverified",
    "insufficient_measured_sample", "signal_error", "no_history_point",
})


def _iso_from_unix(t) -> Optional[str]:
    try:
        return datetime.fromtimestamp(int(t), tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, OSError):
        return None


def market_point(m: dict, ts_iso: str) -> dict:
    """Observed market row -> point in CENTS for marketlab's signal functions."""
    def c(v):
        return None if v is None else round(float(v) * 100, 4)
    return {
        "ts": ts_iso,
        "yes_bid": c(m.get("yes_bid")),
        "yes_ask": c(m.get("yes_ask")),
        "no_bid": c(m.get("no_bid")),
        "no_ask": c(m.get("no_ask")),
        "yes_ask_size": m.get("yes_ask_size"),
        "no_ask_size": m.get("no_ask_size"),
        "status": m.get("status"),
    }


def history_prev(doc: dict, ticker: str, capture_unix: float) -> Optional[dict]:
    """Newest recorded reference point strictly older than the capture, in cents.

    The capture's history array is in dollars; conversion mirrors marketlab's
    series loader (last trade only when px_src says the point IS a trade,
    otherwise bid/ask mid via reference_price's preference order).
    """
    points = (doc.get("history") or {}).get(ticker) or []
    for p in reversed(points):
        t = p.get("t")
        if t is None:
            continue
        if float(t) > capture_unix - SAME_SNAPSHOT_S:
            continue  # same snapshot as the current quote — not a "previous" point
        ts = _iso_from_unix(t)
        if ts is None:
            continue
        bid, ask, px = p.get("bid"), p.get("ask"), p.get("px")
        return {
            "ts": ts,
            "yes_bid": None if bid is None else round(float(bid) * 100, 4),
            "yes_ask": None if ask is None else round(float(ask) * 100, 4),
            "last": (round(float(px) * 100, 4)
                     if px is not None and p.get("px_src") == "trade" else None),
            "trade_close": None,
            "status": None,
        }
    return None


def fire(spec: dict, prev: Optional[dict], cur: dict) -> Optional[dict]:
    """Run the spec's frozen signal; None = does not fire on this row."""
    fn = signal_for(spec)
    return fn(spec, prev, cur)


def ev_cents(p_win: float, entry_ask_cents: float) -> dict:
    """Expected profit per contract at the current ask, in cents (with fee)."""
    ask = float(entry_ask_cents)
    fee = taker_fee_cents(ask, 1)
    win = round(p_win * (100.0 - ask), 4)
    lose = round((1.0 - p_win) * ask, 4)
    return {
        "p_win": round(float(p_win), 4),
        "entry_ask_cents": round(ask, 4),
        "win_leg_cents": win,
        "lose_leg_cents": lose,
        "fee_cents": fee,
        "ev_cents": round(win - lose - fee, 4),
    }


def row_checks(m: dict, freshness: dict,
               now: Optional[datetime] = None) -> list[dict]:
    """Blockers common to every signal on this row (empty = row is tradable).

    ``now`` is injectable so a build is deterministic for its explicit evaluation
    timestamp; production callers default to the current UTC time.
    """
    evaluation_now = now or datetime.now(timezone.utc)
    if evaluation_now.tzinfo is None:
        evaluation_now = evaluation_now.replace(tzinfo=timezone.utc)
    blockers = []
    if not freshness.get("fresh"):
        blockers.append({
            "code": "capture_stale",
            "detail": f"capture age {freshness.get('age_minutes')}m > "
                      f"{freshness.get('limit_minutes')}m — fail closed",
        })
    if m.get("status") != "active":
        blockers.append({"code": "not_active", "detail": f"status={m.get('status')!r}"})
    if m.get("result") in ("yes", "no"):
        blockers.append({"code": "already_decided",
                         "detail": f"exchange result={m.get('result')!r}"})
    close = m.get("close_time")
    if not close:
        blockers.append({"code": "no_close_time",
                         "detail": "cannot verify the market is still open"})
    else:
        try:
            close_unix = parse_iso(close).timestamp()
            now_unix = evaluation_now.timestamp()
            if close_unix <= now_unix:
                blockers.append({"code": "closed",
                                 "detail": f"close_time {close} <= now"})
        except ValueError:
            blockers.append({"code": "bad_close_time", "detail": close})
    yb, ya = m.get("yes_bid"), m.get("yes_ask")
    if yb is None or ya is None:
        blockers.append({"code": "one_sided_quote",
                         "detail": "yes bid/ask both required"})
    else:
        spread = round((float(ya) - float(yb)) * 100, 4)
        if spread <= 0:
            blockers.append({"code": "crossed_quote",
                             "detail": f"bid {yb} >= ask {ya}"})
        elif spread > MAX_SPREAD_CENTS:
            blockers.append({"code": "spread_too_wide",
                             "detail": f"spread {spread}c > {MAX_SPREAD_CENTS}c"})
    return blockers


def signal_row(spec: dict, summary: dict, m: dict, doc: dict,
               freshness: dict, now: Optional[datetime] = None) -> Optional[dict]:
    """Evaluate one strategy on one observed market. None = does not fire."""
    evaluation_now = now or datetime.now(timezone.utc)
    if evaluation_now.tzinfo is None:
        evaluation_now = evaluation_now.replace(tzinfo=timezone.utc)
    capture_iso = doc.get("generated_at") or ""
    try:
        capture_unix = parse_iso(capture_iso).timestamp()
    except (ValueError, TypeError):
        capture_unix = evaluation_now.timestamp()

    cur = market_point(m, capture_iso)
    prev = history_prev(doc, m.get("ticker") or "", capture_unix)
    try:
        hit = fire(spec, prev, cur)
    except Exception as exc:  # unknown rule etc. — surface, never crash the board
        return {"spec_id": spec["id"], "fired": False, "verdict": "blocked",
                "blockers": [{"code": "signal_error", "detail": str(exc)}]}
    if hit is None:
        return None

    # Move rules need a previous point; level rules ignore prev.
    needs_prev = spec.get("signal", {}).get("rule") in (
        "jump_fade", "momentum", "mean_reversion")
    row_level = row_checks(m, freshness, now=evaluation_now)
    if needs_prev and prev is None:
        row_level.append({"code": "no_history_point",
                          "detail": "no recorded history point before the capture "
                                    "for this ticker — move rule not evaluable"})

    side = hit["side"]
    ask = cur.get(f"{side}_ask")
    size = cur.get(f"{side}_ask_size")
    if ask is None:
        row_level.append({"code": "entry_ask_missing",
                          "detail": f"{side} ask absent at signal point"})
    if size is not None and float(size) < 1:
        row_level.append({"code": "no_liquidity",
                          "detail": f"{side} ask size {size} < 1 contract"})
    if size is None:
        row_level.append({"code": "ask_size_unverified",
                          "detail": "no recorded depth for the entry side"})

    gates = summary.get("gates") or {}
    promo = summary.get("promotion") or {}
    n_graded = summary.get("n_graded") or 0
    win_rate = summary.get("win_rate")
    promising = bool(promo.get("promising"))
    robust = bool(promo.get("robust_to_multiple_testing"))

    measured = {
        "n_graded": n_graded,
        "net_pnl_cents": summary.get("net_pnl_cents"),
        "win_rate": win_rate,
        "gates": {g: (v or {}).get("status") for g, v in gates.items()},
        "promising": promising,
        "robust": robust,
        "bonferroni_lb": promo.get("bonferroni_lb"),
        "bonferroni_k": promo.get("bonferroni_k"),
    }

    # The price test: does the measured edge beat THIS ask?
    ev = None
    if ask is not None and win_rate is not None and n_graded >= MIN_GRADED_FOR_EV:
        ev = ev_cents(win_rate, ask)
        if ev["ev_cents"] < MIN_EV_CENTS:
            row_level.append({
                "code": "does_not_beat_price",
                "detail": f"measured EV {ev['ev_cents']:+.2f}c < {MIN_EV_CENTS}c "
                          f"at ask {ev['entry_ask_cents']:.0f}c "
                          f"(pooled win rate {win_rate:.0%}, n={n_graded})",
            })
    else:
        row_level.append({
            "code": "insufficient_measured_sample",
            "detail": f"graded={n_graded} need >= {MIN_GRADED_FOR_EV} for an EV",
        })

    strategy_blockers = []
    if not promising:
        failed = [g for g, s in measured["gates"].items() if s == "fail"]
        strategy_blockers.append({
            "code": "strategy_gates_failed",
            "detail": "failed gates: " + (", ".join(failed) or "n/a"),
        })
    elif not robust:
        strategy_blockers.append({
            "code": "not_robust",
            "detail": "G1-G5 pass but Bonferroni lower bound "
                      f"{measured['bonferroni_lb']} <= 0 (multiple testing)",
        })

    if m.get("kind") == "prop":
        # The requested sportsbook bet surface requires an exact DraftKings
        # player/stat/line/side price. A Kalshi-ask EV is research evidence,
        # not a substitute for that missing comparison. This build has no
        # verified DK prop-price input, so even an otherwise perfect signal
        # remains blocked rather than becoming a published sportsbook bet.
        row_level.append({
            "code": "draftkings_price_unverified",
            "detail": "no verified DraftKings price matched to this exact player, "
                      "stat, line and side; Kalshi-ask EV is not a DK bet",
        })

    if row_level:
        verdict = "blocked"
    elif strategy_blockers:
        verdict = "candidate" if promising else "blocked"
    else:
        verdict = "published"

    return {
        "spec_id": spec["id"],
        "fired": True,
        "reason": hit.get("reason"),
        "entry_side": side,
        "entry_ask_cents": None if ask is None else round(float(ask), 4),
        "ev": ev,
        "measured": measured,
        "verdict": verdict,
        "blockers": row_level + strategy_blockers,
    }
