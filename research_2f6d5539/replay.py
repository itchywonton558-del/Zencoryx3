"""No-look-ahead replay of the frozen next-quote strategies.

The first qualifying jump per market has exactly one entry opportunity: the
immediate next strictly later snapshot. A failed opportunity is never chased.
Future resolution data is used only for grading, never for entry selection.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlparse

from .data import DataError, parse_ts, series_ticker
from .fees import settlement_pnl_cents, taker_fee_cents

OFFICIAL_DEMO_HOSTS = {"demo-api.kalshi.co", "external-api.demo.kalshi.co"}
FEE_API_ROOT = "https://external-api.demo.kalshi.co/trade-api/v2/series/"


def number(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() else None


def valid_price(value: object) -> Decimal | None:
    result = number(value)
    if result is None or not Decimal("0") < result < Decimal("100"):
        return None
    return result


def mid_price(row: dict) -> Decimal | None:
    bid = valid_price(row.get("yes_bid"))
    ask = valid_price(row.get("yes_ask"))
    if bid is None or ask is None or ask < bid:
        return None
    return (bid + ask) / Decimal("2")


def side_price(row: dict, side: str) -> Decimal | None:
    return valid_price(row.get("yes_ask" if side == "yes" else "no_ask"))


def side_size(row: dict, side: str) -> Decimal | None:
    value = row.get("yes_ask_size" if side == "yes" else "no_ask_size")
    if value is None:
        return None
    result = number(value)
    if result is None:
        raise ValueError(f"invalid {side} ask size for {row.get('ticker')}")
    return result


def out_number(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def exact(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def minutes(later: dict, earlier: dict) -> float:
    return (later["_dt"] - earlier["_dt"]).total_seconds() / 60.0


def market_url(ticker: str) -> str:
    return f"https://demo-api.kalshi.co/trade-api/v2/markets/{quote(ticker, safe='')}"


def valid_settlement_url(url: object, ticker: str) -> bool:
    if not isinstance(url, str):
        return False
    parsed = urlparse(url)
    expected_path = f"/trade-api/v2/markets/{quote(ticker, safe='')}"
    return (parsed.scheme == "https" and parsed.netloc in OFFICIAL_DEMO_HOSTS
            and parsed.path == expected_path and not parsed.query and not parsed.fragment)


def fee_multiplier(fee_schedule: dict, ticker: str, event_ticker: object
                   ) -> tuple[Decimal, dict]:
    """Return explicit series metadata or fail closed on incomplete fee history."""
    series = series_ticker(ticker)
    record = (fee_schedule.get("series") or {}).get(series)
    if not isinstance(record, dict):
        raise ValueError(f"missing pinned fee metadata for {series}")
    if record.get("fee_type") != "quadratic":
        raise ValueError(f"unsupported fee type for {series}")
    multiplier = number(record.get("taker_multiplier"))
    if multiplier is None or multiplier < 0:
        raise ValueError(f"invalid fee multiplier for {series}")
    expected_source = f"{FEE_API_ROOT}{quote(series, safe='')}"
    if record.get("source_url") != expected_source:
        raise ValueError(f"invalid official fee source for {series}")
    for change in (fee_schedule.get("series_fee_changes") or {}).get("records", []):
        if change.get("series_ticker") == series:
            raise ValueError(f"unmodeled historical fee change for {series}")
    for change in (fee_schedule.get("event_fee_changes") or {}).get("records", []):
        if (change.get("event_ticker") in (event_ticker, ticker)
                or change.get("market_ticker") == ticker):
            raise ValueError(f"unmodeled event fee override for {ticker}")
    return multiplier, record


def lineage(spec: dict, row: dict) -> dict:
    return {
        "input_file": spec["universe"]["ticks_path"],
        "input_line": row.get("_input_line"),
        "input_sha256": spec["universe"]["ticks_sha256"],
        "market_url": market_url(row["ticker"]),
        "evidence": "committed historical snapshot row; not re-fetched for this replay",
    }


def skip(spec: dict, signal: dict, entry: dict | None, reason: str) -> dict:
    return {
        "strategy_id": spec["id"], "ticker": signal["ticker"],
        "series_ticker": series_ticker(signal["ticker"]),
        "signal_ts": signal["ts"],
        "entry_ts": entry.get("ts") if entry else None,
        "reason": reason,
        "provenance": lineage(spec, signal),
    }


def grade_trade(trade: dict, resolution: dict | None) -> tuple[bool, list[str]]:
    """Attach a verified result or leave PnL null; return (graded, error flags)."""
    if not resolution:
        trade["flags"].append("settlement_unresolved")
        return False, []
    verified = resolution.get("verified") is True
    result = resolution.get("result")
    if not verified or resolution.get("status") != "finalized" or result not in ("yes", "no"):
        trade["flags"].append("settlement_unverified")
        return False, []
    errors: list[str] = []
    required = ("source_url", "fetched_at", "close_time")
    if any(resolution.get(key) in (None, "") for key in required):
        errors.append("verified_settlement_missing_fields")
    if not valid_settlement_url(resolution.get("source_url"), trade["ticker"]):
        errors.append("verified_settlement_bad_source")
    try:
        close = parse_ts(resolution.get("close_time"))
        fetched = parse_ts(resolution.get("fetched_at"))
        entry = parse_ts(trade["entry_ts"])
        if not entry < close <= fetched:
            errors.append("verified_settlement_bad_timing")
    except DataError:
        errors.append("verified_settlement_bad_timestamp")
    if errors:
        trade["flags"].extend(errors)
        return False, errors
    price = Decimal(trade["entry_price_exact_cents"])
    fee = Decimal(trade["fee_exact_cents"])
    pnl = settlement_pnl_cents(
        trade["side"], price, fee, result, int(trade["contracts"])
    )
    trade.update({
        "graded": True,
        "state": "settled",
        "result": result,
        "settlement_win": result == trade["side"],
        "pnl_cents": out_number(pnl),
        "pnl_exact_cents": exact(pnl),
        "profitable": pnl > 0,
        "settlement_source": resolution["source_url"],
        "settlement_observed_at": resolution["fetched_at"],
        "settlement_close_time": resolution["close_time"],
        "settlement_input_sha256": trade["resolution_input_sha256"],
    })
    return True, []


def replay_strategy(spec: dict, series: dict[str, list[dict]],
                    resolutions: dict[str, dict], fee_schedule: dict) -> dict:
    rule = spec["signal"]["rule"]
    if rule not in ("jump_fade_next_quote", "jump_momentum_next_quote"):
        raise ValueError(f"unknown frozen rule: {rule}")
    included = set(spec["universe"].get("include_series") or [])
    if not included or included != set((fee_schedule.get("series") or {})):
        raise ValueError("frozen universe and pinned fee metadata differ")
    thresholds = spec["thresholds"]
    jump_cents = Decimal(str(thresholds["jump_cents"]))
    max_signal_gap = float(thresholds["max_signal_gap_min"])
    max_entry_lag = float(thresholds["max_entry_lag_min"])
    contracts = thresholds["contracts"]
    if isinstance(contracts, bool) or not isinstance(contracts, int) or contracts < 1:
        raise ValueError("contracts must be a positive integer")
    excluded = tuple(spec["universe"].get("exclude_ticker_prefixes") or [])
    trades: list[dict] = []
    skips: list[dict] = []
    errors: list[dict] = []
    qualifying = 0
    scanned = 0
    excluded_markets = 0

    for ticker in sorted(series):
        series_name = series_ticker(ticker)
        if series_name not in included or (excluded and ticker.startswith(excluded)):
            excluded_markets += 1
            continue
        scanned += 1
        points = series[ticker]
        for index in range(1, len(points)):
            previous, signal = points[index - 1], points[index]
            if previous.get("status") != "active" or signal.get("status") != "active":
                continue
            before, after = mid_price(previous), mid_price(signal)
            if before is None or after is None:
                continue
            gap = minutes(signal, previous)
            if not 0 < gap <= max_signal_gap:
                continue
            delta = after - before
            if abs(delta) < jump_cents:
                continue

            # The first qualifying jump consumes this market's only opportunity.
            qualifying += 1
            if rule == "jump_fade_next_quote":
                side = "no" if delta > 0 else "yes"
            else:
                side = "yes" if delta > 0 else "no"
            if index + 1 >= len(points):
                skips.append(skip(spec, signal, None, "no_next_quote"))
                break
            entry = points[index + 1]
            lag = minutes(entry, signal)
            if not 0 < lag <= max_entry_lag:
                skips.append(skip(spec, signal, entry, "entry_lag_out_of_bounds"))
                break
            if entry.get("status") != "active":
                skips.append(skip(spec, signal, entry, "entry_not_active"))
                break
            try:
                snapshot_close = parse_ts(entry.get("close_time"))
                if not entry["_dt"] < snapshot_close:
                    skips.append(skip(spec, signal, entry, "entry_at_or_after_snapshot_close"))
                    break
            except DataError:
                skips.append(skip(spec, signal, entry, "invalid_snapshot_close"))
                errors.append({"ticker": ticker, "error": "invalid_snapshot_close"})
                break
            price = side_price(entry, side)
            if price is None:
                skips.append(skip(spec, signal, entry, "no_valid_ask"))
                break
            size = side_size(entry, side)
            if size is not None and size < 1:
                skips.append(skip(spec, signal, entry, "no_displayed_liquidity"))
                break
            multiplier, fee_record = fee_multiplier(
                fee_schedule, ticker, entry.get("event_ticker")
            )
            fee = taker_fee_cents(price, contracts, multiplier=multiplier)
            position_cost = price * Decimal(contracts)
            total_cost = position_cost + fee
            if (total_cost * Decimal("100")) != (total_cost * Decimal("100")).to_integral_value():
                raise ArithmeticError(f"combined cost is not centicent-aligned for {ticker}")
            trade = {
                "strategy_id": spec["id"],
                "ticker": ticker,
                "series_ticker": series_name,
                "event_ticker": entry.get("event_ticker"),
                "event_cluster": entry.get("event_ticker") or ticker,
                "topic": entry.get("topic") or series_name,
                "title": entry.get("title"),
                "side": side,
                "contracts": contracts,
                "signal_ts": signal["ts"],
                "entry_ts": entry["ts"],
                "entry_lag_min": round(lag, 4),
                "signal_gap_min": round(gap, 4),
                "reference_before_cents": out_number(before),
                "reference_after_cents": out_number(after),
                "jump_delta_cents": out_number(delta),
                "entry_price_cents": out_number(price),
                "entry_price_exact_cents": exact(price),
                "position_cost_cents": out_number(position_cost),
                "position_cost_exact_cents": exact(position_cost),
                "fee_cents": out_number(fee),
                "fee_exact_cents": exact(fee),
                "total_cost_cents": out_number(total_cost),
                "total_cost_exact_cents": exact(total_cost),
                "fee_multiplier": exact(multiplier),
                "fee_type": fee_record["fee_type"],
                "fee_schedule_source": fee_record["source_url"],
                "fee_schedule_sha256": spec["universe"]["fee_schedule_sha256"],
                "size_at_ask": out_number(size),
                "fill_quality": ("liquidity_checked" if size is not None
                                 else "liquidity_unverified"),
                "entry_source": "snapshot_30m",
                "provenance": lineage(spec, entry),
                "resolution_input_sha256": spec["universe"]["resolutions_sha256"],
                "graded": False,
                "state": "open",
                "result": None,
                "settlement_win": None,
                "pnl_cents": None,
                "pnl_exact_cents": None,
                "profitable": None,
                "flags": [],
            }
            _, grade_errors = grade_trade(trade, resolutions.get(ticker))
            for error in grade_errors:
                errors.append({"ticker": ticker, "error": error})
            trades.append(trade)
            break

    reason_counts: dict[str, int] = {}
    for row in skips:
        reason_counts[row["reason"]] = reason_counts.get(row["reason"], 0) + 1
    return {
        "spec": spec,
        "fee_schedule": fee_schedule,
        "trades": trades,
        "skips": skips,
        "errors": errors,
        "stats": {
            "markets_in_input": len(series),
            "markets_scanned": scanned,
            "markets_excluded": excluded_markets,
            "qualifying_signals": qualifying,
            "filled_simulated_trades": len(trades),
            "graded": sum(bool(t["graded"]) for t in trades),
            "open": sum(not bool(t["graded"]) for t in trades),
            "skips": len(skips),
            "skip_reasons": dict(sorted(reason_counts.items())),
            "provenance_errors": len(errors),
        },
    }


def replay_all(specs: list[dict], series: dict[str, list[dict]],
               resolutions: dict[str, dict], fee_schedule: dict) -> list[dict]:
    return [replay_strategy(spec, series, resolutions, fee_schedule) for spec in specs]
