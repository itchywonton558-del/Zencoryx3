"""Strict readers for pinned snapshots, resolutions, and fee evidence."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import quote


class DataError(RuntimeError):
    pass


def parse_ts(value: object) -> datetime:
    if not isinstance(value, str) or not value:
        raise DataError(f"invalid timestamp: {value!r}")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DataError(f"invalid timestamp: {value!r}") from exc
    if parsed.tzinfo is None:
        raise DataError(f"timestamp lacks timezone: {value!r}")
    return parsed.astimezone(timezone.utc)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def series_ticker(ticker: str) -> str:
    return ticker.split("-", 1)[0]


def load_ticks(path: str | Path) -> tuple[dict[str, list[dict]], dict]:
    """Load and time-order rows; malformed JSON/timestamps/duplicates fail closed."""
    path = Path(path)
    by_ticker: dict[str, list[dict]] = {}
    seen: set[tuple[str, datetime]] = set()
    count = 0
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise DataError(f"{path}:{line_number}: malformed JSON") from exc
            if not isinstance(row, dict):
                raise DataError(f"{path}:{line_number}: row is not an object")
            ticker = row.get("ticker")
            if not isinstance(ticker, str) or not ticker:
                raise DataError(f"{path}:{line_number}: missing ticker")
            parsed = parse_ts(row.get("ts"))
            identity = (ticker, parsed)
            if identity in seen:
                raise DataError(f"{path}:{line_number}: duplicate ticker/timestamp")
            seen.add(identity)
            row = dict(row)
            row["_input_line"] = line_number
            row["_dt"] = parsed
            by_ticker.setdefault(ticker, []).append(row)
            count += 1
    for rows in by_ticker.values():
        rows.sort(key=lambda row: row["_dt"])
    timestamps = [row["_dt"] for rows in by_ticker.values() for row in rows]
    return by_ticker, {
        "path": str(path), "rows": count, "tickers": len(by_ticker),
        "multi_point_tickers": sum(len(rows) >= 2 for rows in by_ticker.values()),
        "first_ts": iso(min(timestamps)) if timestamps else None,
        "last_ts": iso(max(timestamps)) if timestamps else None,
    }


def load_resolutions(path: str | Path) -> tuple[dict[str, dict], dict]:
    path = Path(path)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DataError(f"cannot read resolutions: {path}") from exc
    markets = document.get("markets") if isinstance(document, dict) else None
    if not isinstance(markets, dict):
        raise DataError("resolutions document lacks a markets object")
    for ticker, row in markets.items():
        if not isinstance(ticker, str) or not isinstance(row, dict):
            raise DataError("invalid resolution row")
    return markets, {
        "path": str(path), "rows": len(markets),
        "document_fetched_at": document.get("fetched_at"),
        "base": document.get("base"),
    }


def _multiplier(value: object) -> Decimal:
    if value is None or isinstance(value, bool):
        raise DataError("fee multiplier is missing or boolean")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise DataError("invalid fee multiplier") from exc
    if not result.is_finite() or result < 0:
        raise DataError("fee multiplier must be finite and non-negative")
    return result


def load_fee_schedule(path: str | Path, include_series: set[str] | None = None
                      ) -> tuple[dict, dict]:
    """Validate the curated official evidence and its internal change inventory."""
    path = Path(path)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DataError(f"cannot read fee evidence: {path}") from exc
    if not isinstance(document, dict) or document.get("schema") != "research_2f6d5539/fee-evidence/v1":
        raise DataError("unsupported fee evidence schema")
    series = document.get("series")
    if not isinstance(series, dict) or not series:
        raise DataError("fee evidence lacks series metadata")
    included = set(series if include_series is None else include_series)
    if included != set(series):
        raise DataError("frozen include_series and fee evidence series differ")
    for ticker in sorted(included):
        row = series.get(ticker)
        if not isinstance(row, dict):
            raise DataError(f"missing fee metadata for {ticker}")
        if row.get("fee_type") != "quadratic":
            raise DataError(f"unsupported fee type for {ticker}")
        _multiplier(row.get("taker_multiplier"))
        parse_ts(row.get("last_updated_ts"))
        expected = f"https://external-api.demo.kalshi.co/trade-api/v2/series/{quote(ticker, safe='')}"
        if row.get("source_url") != expected:
            raise DataError(f"invalid official fee source for {ticker}")
    schedule = document.get("schedule") or {}
    if schedule.get("taker_coefficient") != "0.07" or schedule.get("centicent_dollars") != "0.0001":
        raise DataError("fee coefficient or centicent definition changed")
    if schedule.get("url") != "https://kalshi.com/docs/kalshi-fee-schedule.pdf":
        raise DataError("invalid official fee schedule URL")
    changes = document.get("series_fee_changes") or {}
    if changes.get("source_url") != ("https://external-api.demo.kalshi.co/trade-api/v2/"
                                     "series/fee_changes?show_historical=true"):
        raise DataError("invalid series fee-change source URL")
    records = changes.get("records")
    if not isinstance(records, list) or changes.get("response_record_count") != len(records):
        raise DataError("series fee-change inventory is incomplete")
    for row in records:
        if not isinstance(row, dict) or not isinstance(row.get("series_ticker"), str):
            raise DataError("invalid series fee-change row")
        parse_ts(row.get("scheduled_ts"))
        _multiplier(row.get("fee_multiplier"))
    actual_changes = sorted({row["series_ticker"] for row in records} & included)
    if changes.get("eligible_series_with_changes") != actual_changes:
        raise DataError("eligible series fee-change declaration does not match records")
    events = document.get("event_fee_changes") or {}
    if events.get("source_url") != ("https://external-api.demo.kalshi.co/trade-api/v2/"
                                    "events/fee_changes?limit=1000"):
        raise DataError("invalid event fee-change source URL")
    if not isinstance(events.get("records"), list) or not isinstance(events.get("cursor"), str):
        raise DataError("invalid event fee-change inventory")
    parse_ts(document.get("retrieved_at"))
    window = document.get("entry_window") or {}
    parse_ts(window.get("start"))
    parse_ts(window.get("end"))
    return document, {
        "path": str(path), "series": len(series),
        "series_fee_change_records": len(records),
        "eligible_series_with_changes": actual_changes,
        "event_fee_change_records": len(events["records"]),
        "retrieved_at": document["retrieved_at"],
    }


def validate_fee_window(document: dict, series: dict[str, list[dict]]) -> None:
    timestamps = [row["_dt"] for rows in series.values() for row in rows]
    if not timestamps:
        raise DataError("cannot validate fee window against empty ticks")
    window = document["entry_window"]
    if min(timestamps) != parse_ts(window["start"]) or max(timestamps) != parse_ts(window["end"]):
        raise DataError("fee evidence entry window does not match pinned ticks")


def _depth_counts(points: list[dict], side: str) -> dict:
    counts = {"positive": 0, "zero": 0, "negative": 0, "missing": 0, "invalid": 0}
    key = f"{side}_ask_size"
    for row in points:
        value = row.get(key)
        if value is None:
            counts["missing"] += 1
            continue
        try:
            number = Decimal(str(value))
        except (InvalidOperation, ValueError):
            counts["invalid"] += 1
            continue
        if not number.is_finite():
            counts["invalid"] += 1
        elif number > 0:
            counts["positive"] += 1
        elif number == 0:
            counts["zero"] += 1
        else:
            counts["negative"] += 1
    return counts


def coverage_summary(series: dict[str, list[dict]], resolutions: dict[str, dict],
                     fee_schedule: dict, include_series: set[str]) -> dict:
    """Describe eligibility, depth, and settlement coverage; this is not PnL."""
    rows = []
    for name in sorted(include_series):
        selected = {ticker: points for ticker, points in series.items()
                    if series_ticker(ticker) == name}
        points = [row for ticker_points in selected.values() for row in ticker_points]
        multi = {ticker: ticker_points for ticker, ticker_points in selected.items()
                 if len(ticker_points) >= 2}
        verified = sum(
            (resolutions.get(ticker) or {}).get("verified") is True
            and (resolutions.get(ticker) or {}).get("status") == "finalized"
            and (resolutions.get(ticker) or {}).get("result") in ("yes", "no")
            for ticker in multi
        )
        rows.append({
            "series_ticker": name,
            "title": fee_schedule["series"][name].get("title"),
            "rows": len(points),
            "tickers": len(selected),
            "multi_point_tickers": len(multi),
            "multi_point_verified_final_yes_no": verified,
            "yes_ask_size": _depth_counts(points, "yes"),
            "no_ask_size": _depth_counts(points, "no"),
            "fee_source_url": fee_schedule["series"][name]["source_url"],
        })
    totals = {
        "selection_basis": "pre-outcome raw coverage only; at least one multi-snapshot ticker",
        "series": rows,
        "rows": sum(row["rows"] for row in rows),
        "tickers": sum(row["tickers"] for row in rows),
        "multi_point_tickers": sum(row["multi_point_tickers"] for row in rows),
        "multi_point_verified_final_yes_no": sum(
            row["multi_point_verified_final_yes_no"] for row in rows
        ),
    }
    for side in ("yes", "no"):
        key = f"{side}_ask_size"
        totals[key] = {
            field: sum(row[key][field] for row in rows)
            for field in ("positive", "zero", "negative", "missing", "invalid")
        }
    return totals
