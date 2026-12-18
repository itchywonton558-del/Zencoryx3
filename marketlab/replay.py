"""Replay engine: frozen strategies over recorded series -> simulated trades.

Fill model (frozen in every spec's `entry_model`):
  * signal is evaluated at point i using only points <= i (no look-ahead);
  * entry at point i's quoted ask of the chosen side (taker), 1 contract;
  * the ask size must be >= 1 contract when a size is recorded — a size-0 ask
    is no displayed liquidity and the signal is skipped (reason recorded);
  * when no size is recorded (candle points, null sizes) the fill proceeds and
    is marked `liquidity_unverified` — the report splits on fill quality;
  * one position per (strategy, ticker): the first qualifying pre-close signal wins;
    when the exchange supplies `close_time`, a signal at or after it is rejected;
    missing close evidence stays `entry_before_close: null` and is not promoted
    by the independent audit;
  * hold to settlement; graded only when an official `result` ('yes'/'no') is
    recorded for the market (backfill GET /markets/{ticker} or the snapshot's
    own result field). When an observation timestamp exists it must be strictly
    after entry; explicit invalid ordering withholds grading and preserves the
    raw `observed_result` for review. Missing observation time remains explicitly
    unverified and cannot pass the independent audit. Open trades never carry P&L.

Nothing here places an order. No credentials are read.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from .fees import settlement_pnl_cents, taker_fee_cents
from .strategies import load_specs, signal_for

MAX_TRADES_PER_STRATEGY = 10_000  # hard cap; report notes if hit


def _parse_timestamp(value, field: str) -> datetime:
    """Return an aware UTC datetime; malformed/naive evidence fails closed."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} requires a timezone")
    return parsed.astimezone(timezone.utc)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def replay_strategy(spec: dict, series: dict[str, list[dict]],
                    resolutions: dict[str, dict]) -> dict:
    """Replay one frozen spec across every recorded series.

    Returns {"trades": [...], "skips": [...], "spec": spec}.
    """
    fn = signal_for(spec)
    universe = spec.get("universe") or {}
    allowed_topics = universe.get("topics")  # None = all topics
    trades: list[dict] = []
    skips: list[dict] = []

    for ticker in sorted(series):
        points = series[ticker]
        if not points:
            continue
        topic = points[0].get("topic") or "UNKNOWN"
        if allowed_topics and topic not in allowed_topics:
            continue
        res = resolutions.get(ticker) or {}
        close_raw = res.get("close_time")
        close_dt = None
        if close_raw is not None:
            try:
                close_dt = _parse_timestamp(close_raw, "close_time")
            except ValueError as exc:
                skips.append({"ticker": ticker, "ts": points[0].get("ts"),
                              "reason": f"invalid_close_time: {exc}"})
                continue
        entered = False
        for i, cur in enumerate(points):
            if entered:
                break
            if len(trades) >= MAX_TRADES_PER_STRATEGY:
                break
            prev = points[i - 1] if i > 0 else None
            # A recorded non-active status at the signal point means the
            # market was not tradable then: skip the whole market.
            if cur.get("status") not in (None, "active"):
                skips.append({"ticker": ticker, "ts": cur["ts"],
                              "reason": f"status_{cur.get('status')}"})
                break
            sig = fn(spec, prev, cur)
            if not sig:
                continue
            if close_dt is not None:
                try:
                    entry_dt = _parse_timestamp(cur.get("ts"), "entry_ts")
                except ValueError as exc:
                    skips.append({"ticker": ticker, "ts": cur.get("ts"),
                                  "reason": f"invalid_entry_ts: {exc}"})
                    break
                # Candle end and exchange close can be the same instant. The
                # close print is not an executable pre-close quote, so equality
                # is rejected as well as timestamps strictly after close.
                if entry_dt >= close_dt:
                    skips.append({"ticker": ticker, "ts": cur.get("ts"),
                                  "close_time": close_raw,
                                  "reason": "entry_at_or_after_close"})
                    break
            side = sig["side"]
            price = cur.get("yes_ask") if side == "yes" else cur.get("no_ask")
            if price is None or not (0 < float(price) < 100):
                skips.append({"ticker": ticker, "ts": cur["ts"],
                              "reason": "no_valid_ask"})
                continue
            size = cur.get("yes_ask_size") if side == "yes" else cur.get("no_ask_size")
            if size is not None and float(size) < 1:
                skips.append({"ticker": ticker, "ts": cur["ts"],
                              "reason": "no_displayed_liquidity"})
                continue   # no fill at this point; a later signal may still fill
            price = float(price)
            fill_quality = ("liquidity_checked" if size is not None and float(size) >= 1
                            else "liquidity_unverified")
            fee = taker_fee_cents(price, 1)
            observed_result = res.get("result")
            result_from_resolution = observed_result in ("yes", "no")
            if not result_from_resolution:
                # Fall back to a result recorded directly in the snapshot. Keep
                # this raw observation separate from the gradeable `result` below.
                observed_result = None
                for p in reversed(points):
                    if p.get("recorded_result") in ("yes", "no"):
                        observed_result = p["recorded_result"]
                        break
            # When was the official result first OBSERVED by our pipeline?
            # resolutions.json records per-ticker fetched_at; snapshot-sourced
            # results stamp the snapshot time. Never invented: None when the
            # observation time is unknown.
            observed = None
            if observed_result in ("yes", "no"):
                if result_from_resolution:
                    # A resolution result may use only its own retrieval time;
                    # never borrow a different snapshot result's timestamp.
                    observed = res.get("fetched_at")
                else:
                    for p in reversed(points):
                        if p.get("recorded_result") == observed_result:
                            observed = p.get("ts")
                            break

            # A final observed before/at entry is look-ahead evidence, not a
            # valid settlement for this replay. Withhold only explicit invalid
            # ordering; missing evidence stays visible as UNVERIFIED_MISSING and
            # is rejected by the independent promotion audit.
            result = observed_result
            observation_status = "NOT_SETTLED"
            observation_error = None
            if observed_result in ("yes", "no"):
                observation_status = "UNVERIFIED_MISSING"
                if observed:
                    try:
                        entry_for_observation = _parse_timestamp(cur.get("ts"), "entry_ts")
                        observed_dt = _parse_timestamp(observed, "settlement_observed_at")
                        if observed_dt <= entry_for_observation:
                            observation_status = "INVALID_NOT_AFTER_ENTRY"
                            observation_error = "settlement observation must be strictly after entry"
                        else:
                            observation_status = "VERIFIED_AFTER_ENTRY"
                    except ValueError as exc:
                        observation_status = "UNVERIFIED_INVALID"
                        observation_error = str(exc)
                if observation_status in ("INVALID_NOT_AFTER_ENTRY", "UNVERIFIED_INVALID"):
                    result = None

            trade = {
                "strategy_id": spec["id"],
                "ticker": ticker,
                "topic": topic,
                "event_ticker": cur.get("event_ticker"),
                "entry_ts": cur["ts"],
                "entry_source": cur["source"],
                "close_time": close_raw,
                "entry_before_close": True if close_dt is not None else None,
                "close_time_source": res.get("source_url"),
                "side": side,
                "entry_price_cents": price,
                "fee_cents": fee,
                "contracts": 1,
                "fill_quality": fill_quality,
                "size_at_ask": size,
                "reason": sig["reason"],
                "provenance": cur.get("provenance"),
                "result": result if result in ("yes", "no") else None,
                "observed_result": observed_result,
                "settlement_source": (res.get("source_url") or
                                      ("snapshot_result_field" if observed_result else None)),
                "settlement_observed_at": observed,
                "settlement_observation_status": observation_status,
                "settlement_observation_error": observation_error,
                "graded": result in ("yes", "no"),
            }
            if trade["graded"]:
                trade["pnl_cents"] = settlement_pnl_cents(side, price, fee, result)
                trade["state"] = "won" if trade["pnl_cents"] > 0 else (
                    "push" if trade["pnl_cents"] == 0 else "lost")
            else:
                trade["pnl_cents"] = None
                trade["state"] = "open"
            trades.append(trade)
            entered = True

    return {"spec": spec, "trades": trades, "skips": skips,
            "replayed_at": _now()}


def replay_all(specs: Optional[list[dict]] = None, series: Optional[dict] = None,
               resolutions: Optional[dict] = None) -> dict:
    if specs is None:
        specs = load_specs()
    if series is None or resolutions is None:
        from .series import build_series, load_resolutions
        built, series_stats = build_series()
        series = built if series is None else series
        resolutions = load_resolutions() if resolutions is None else resolutions
    else:
        series_stats = None
    results = [replay_strategy(s, series, resolutions) for s in specs]
    total_trades = sum(len(r["trades"]) for r in results)
    graded = sum(1 for r in results for t in r["trades"] if t["graded"])
    out = {
        "data_class": "RECORDED-REPLAY",
        "replayed_at": _now(),
        "n_strategies": len(results),
        "n_trades": total_trades,
        "n_graded": graded,
        "n_open": total_trades - graded,
        "series_stats": series_stats,
        "results": results,
    }
    return out
