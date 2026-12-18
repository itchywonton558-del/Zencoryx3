#!/usr/bin/env python3
"""Bounded, read-only raw Kalshi DEMO public-market capture for arena-beb60113.

Every response body within the configured size cap is preserved byte-for-byte
under a session-owned directory; an oversize body is rejected and flagged rather
than silently truncated. A JSONL manifest records method, URL, UTC timestamps,
HTTP status, byte count, and SHA-256. Only public GET endpoints are used; no credential environment
variable is read and no order/account endpoint exists in this module.

Candidate series labels come from the repository's existing ``kalshi_sports.py``
candidate list. They are not official league classification: every candidate is
labelled UNVERIFIED and its raw exchange metadata is saved separately. A present
mismatched raw series skips detail. An absent raw series remains null; only the
explicit candidate query may route the detail URL, and that basis is disclosed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

DEMO_BASES = (
    "https://external-api.demo.kalshi.co/trade-api/v2",
    "https://demo-api.kalshi.co/trade-api/v2",
)
SESSION_PARTS = ("data", "session_beb60113")
CAPTURE_SCHEMA = "beb60113-public-capture/2"
CANDIDATE_SOURCE = "scripts/kalshi_sports.py LEAGUES (repository candidates, not official verification)"
USER_AGENT = "zencoryx3-beb60113-public-capture/1.0 (read-only public demo data)"
REQUEST_INTERVAL_SECONDS = 0.12
MARKET_KINDS = {"open_markets_global", "open_markets", "settled_markets"}
DETAIL_KINDS = {"orderbook", "candlesticks_fine", "candlesticks_coarse"}
REQUEST_KINDS = MARKET_KINDS | DETAIL_KINDS | {"series_metadata"}


@dataclass(frozen=True)
class Candidate:
    series_ticker: str
    repo_candidate_league: str


DEFAULT_CANDIDATES = (
    Candidate("KXNBAGAME", "nba_candidate"),
    Candidate("KXNBAPTS", "nba_candidate"),
    Candidate("KXNBAREB", "nba_candidate"),
    Candidate("KXNBAAST", "nba_candidate"),
    Candidate("KXNBAPRA", "nba_candidate"),
    Candidate("KXNBATHREES", "nba_candidate"),
    Candidate("KXNFLGAME", "nfl_candidate"),
    Candidate("KXNFLPASSYDS", "nfl_candidate"),
    Candidate("KXNFLRUSHYDS", "nfl_candidate"),
    Candidate("KXNFLRECYDS", "nfl_candidate"),
    Candidate("KXNFLRECEPTIONS", "nfl_candidate"),
    Candidate("KXNCAAFGAME", "ncaaf_candidate"),
    Candidate("KXNCAABGAME", "ncaab_candidate"),
    Candidate("KXNCAABPTS", "ncaab_candidate"),
    Candidate("KXNCAAWBGAME", "ncaawb_candidate"),
    Candidate("KXNCAAWBPTS", "ncaawb_candidate"),
)


def utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("clock must return a timezone-aware datetime")
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_base(value: str) -> str:
    normalized = value.rstrip("/")
    if normalized not in DEMO_BASES:
        raise ValueError("only the two explicit Kalshi DEMO trade-api bases are allowed")
    return normalized


def validate_output_dir(value: str | Path) -> Path:
    path = Path(value).resolve()
    parts = path.parts
    if not any(parts[index : index + 2] == SESSION_PARTS for index in range(len(parts) - 1)):
        raise ValueError("output must be inside data/session_beb60113/")
    return path


def _bounded_int(value: int, name: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer from {minimum} to {maximum}")
    return value


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: N802
        return None


def _quoted_component(value: str | None, name: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 256 or any(ord(c) < 33 for c in value):
        raise ValueError(f"{name} must be a non-empty, bounded path component")
    return urllib.parse.quote(value, safe="")


def _payload_schema_valid(kind: str, payload: Any) -> bool:
    """Recognize only the raw public schemas this capture claims to understand."""
    if not isinstance(payload, dict):
        return False
    if kind in MARKET_KINDS:
        return isinstance(payload.get("markets"), list)
    if kind == "series_metadata":
        return isinstance(payload.get("series"), dict)
    if kind == "orderbook":
        return isinstance(payload.get("orderbook"), dict) or isinstance(
            payload.get("orderbook_fp"), dict
        )
    return isinstance(payload.get("candlesticks"), list)


def _coverage_values(kind: str, payload: Any) -> dict[str, Any]:
    """Count raw levels/points without interpreting prices or filling missing data."""
    if kind == "orderbook":
        book = None
        if isinstance(payload, dict):
            candidate = payload.get("orderbook") or payload.get("orderbook_fp")
            if isinstance(candidate, dict):
                book = candidate
        levels = (
            {key: len(value) for key, value in book.items() if isinstance(value, list)}
            if book is not None
            else None
        )
        return {
            "levels_by_raw_field": levels,
            "total_levels": sum(levels.values()) if levels is not None else None,
        }
    candles = payload.get("candlesticks") if isinstance(payload, dict) else None
    if not isinstance(candles, list):
        return {"points": None, "min_end_period_ts": None, "max_end_period_ts": None}
    timestamps = [
        row.get("end_period_ts")
        for row in candles
        if isinstance(row, dict)
        and isinstance(row.get("end_period_ts"), (int, float))
        and not isinstance(row.get("end_period_ts"), bool)
    ]
    return {
        "points": len(candles),
        "min_end_period_ts": min(timestamps) if timestamps else None,
        "max_end_period_ts": max(timestamps) if timestamps else None,
    }


def _append_coverage(
    detail: dict[str, Any],
    kind: str,
    record: dict[str, Any],
    payload: Any,
) -> None:
    row = {
        "kind": kind,
        "http_status": record["status"],
        "source_sequence": record["sequence"],
        "source_response": record["file"],
        "source_url": record["url"],
        "source_sha256": record["sha256"],
    }
    row.update(_coverage_values(kind, payload))
    detail.setdefault("coverage", []).append(row)


def _validate_request_path(
    path: str,
    kind: str,
    series_ticker: str | None,
    ticker: str | None,
) -> None:
    """Bind every kind to one public path; kind alone must never authorize a URL."""
    if kind not in REQUEST_KINDS:
        raise ValueError("invalid public capture kind")
    if kind in MARKET_KINDS:
        expected = "/markets"
    elif kind == "series_metadata":
        expected = f"/series/{_quoted_component(series_ticker, 'series_ticker')}"
    elif kind == "orderbook":
        expected = f"/markets/{_quoted_component(ticker, 'ticker')}/orderbook"
    else:
        series = _quoted_component(series_ticker, "series_ticker")
        market = _quoted_component(ticker, "ticker")
        expected = f"/series/{series}/markets/{market}/candlesticks"
    if path != expected:
        raise ValueError("request path is not allowlisted for this capture kind")


class CaptureClient:
    """Public GET client that writes raw responses and an append-only manifest."""

    def __init__(
        self,
        base_url: str,
        output_dir: str | Path,
        *,
        timeout: float = 30.0,
        max_response_bytes: int = 8 * 1024 * 1024,
        opener: Any = None,
        now_fn: Any = None,
        monotonic_fn: Any = None,
        sleep_fn: Any = None,
        request_interval_seconds: float = REQUEST_INTERVAL_SECONDS,
    ) -> None:
        self.base_url = validate_base(base_url)
        self.output_dir = validate_output_dir(output_dir)
        self.timeout = float(timeout)
        if not 0 < self.timeout <= 60:
            raise ValueError("timeout must be greater than 0 and at most 60 seconds")
        self.max_response_bytes = _bounded_int(
            max_response_bytes, "max_response_bytes", 1024, 32 * 1024 * 1024
        )
        self.now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self.monotonic_fn = monotonic_fn or time.monotonic
        self.sleep_fn = sleep_fn or time.sleep
        self.request_interval_seconds = float(request_interval_seconds)
        if not 0 <= self.request_interval_seconds <= 1:
            raise ValueError("request_interval_seconds must be from 0 to 1")
        self.last_request_monotonic: float | None = None
        self.opener = opener or urllib.request.build_opener(_NoRedirect)
        self.output_dir.mkdir(parents=True, exist_ok=False)
        (self.output_dir / "responses").mkdir()
        self.manifest_path = self.output_dir / "manifest.jsonl"
        self.records: list[dict[str, Any]] = []
        self.warnings: list[dict[str, Any]] = []
        self.warning_events = 0
        self.sequence = 0

    def warn(self, code: str, detail: str) -> None:
        self.warning_events += 1
        for row in self.warnings:
            if row["code"] == code and row["detail"] == detail:
                row["count"] += 1
                return
        self.warnings.append({"code": code, "detail": detail, "count": 1})

    def _append_record(self, record: dict[str, Any]) -> None:
        self.records.append(record)
        with self.manifest_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
            handle.flush()

    def get(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        kind: str,
        series_ticker: str | None = None,
        ticker: str | None = None,
        series_basis: str | None = None,
    ) -> tuple[int, Any, dict[str, Any]]:
        _validate_request_path(path, kind, series_ticker, ticker)
        if self.last_request_monotonic is not None:
            elapsed = self.monotonic_fn() - self.last_request_monotonic
            remaining = self.request_interval_seconds - elapsed
            if remaining > 0:
                self.sleep_fn(remaining)
        self.last_request_monotonic = self.monotonic_fn()
        query = urllib.parse.urlencode(params or {})
        url = f"{self.base_url}{path}" + (f"?{query}" if query else "")
        request = urllib.request.Request(
            url,
            headers={"Accept": "application/json", "User-Agent": USER_AGENT},
            method="GET",
        )
        self.sequence += 1
        started = self.now_fn()
        record: dict[str, Any] = {
            "sequence": self.sequence,
            "kind": kind,
            "series_ticker": series_ticker,
            "series_ticker_basis": series_basis,
            "ticker": ticker,
            "method": "GET",
            "url": url,
            "retrieved_at": utc_iso(started),
            "completed_at": None,
            "status": 0,
            "bytes": 0,
            "sha256": None,
            "file": None,
            "json_valid": False,
            "schema_valid": False,
            "error_type": None,
        }
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                status = getattr(response, "status", None) or response.getcode()
                body = response.read(self.max_response_bytes + 1)
        except urllib.error.HTTPError as exc:
            status = exc.code
            try:
                body = exc.read(self.max_response_bytes + 1)
            finally:
                exc.close()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            record["completed_at"] = utc_iso(self.now_fn())
            record["error_type"] = type(exc).__name__
            self._append_record(record)
            return 0, None, record

        record["status"] = status
        record["completed_at"] = utc_iso(self.now_fn())
        if len(body) > self.max_response_bytes:
            record["error_type"] = "response_too_large"
            self._append_record(record)
            return status, None, record

        safe_kind = re.sub(r"[^a-z_]", "", kind)
        relative = Path("responses") / f"{self.sequence:06d}_{safe_kind}.json"
        destination = self.output_dir / relative
        destination.write_bytes(body)
        record["file"] = relative.as_posix()
        record["bytes"] = len(body)
        record["sha256"] = hashlib.sha256(body).hexdigest()
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            record["error_type"] = type(exc).__name__
            self._append_record(record)
            return status, None, record
        record["json_valid"] = True
        record["schema_valid"] = _payload_schema_valid(kind, payload)
        if status == 200 and not record["schema_valid"]:
            self.warn("invalid_response_schema", kind)
        self._append_record(record)
        return status, payload, record


def _market_pages(
    client: CaptureClient,
    *,
    series_ticker: str | None,
    status: str,
    pages: int,
    global_feed: bool = False,
) -> Iterator[tuple[dict[str, Any], dict[str, Any]]]:
    cursor: str | None = None
    for _ in range(pages):
        params: dict[str, Any] = {"status": status, "limit": 200}
        if series_ticker is not None:
            params["series_ticker"] = series_ticker
        if cursor is not None:
            params["cursor"] = cursor
        kind = "open_markets_global" if global_feed else ("open_markets" if status == "open" else "settled_markets")
        http_status, payload, record = client.get(
            "/markets",
            params,
            kind=kind,
            series_ticker=series_ticker,
            series_basis="explicit_query" if series_ticker else "global_unfiltered",
        )
        if http_status != 200 or not isinstance(payload, dict):
            return
        markets = payload.get("markets")
        if not isinstance(markets, list):
            return
        yield payload, record
        next_cursor = payload.get("cursor")
        if not markets or not isinstance(next_cursor, str) or not next_cursor:
            return
        cursor = next_cursor


def run_capture(
    client: CaptureClient,
    *,
    candidates: tuple[Candidate, ...] = DEFAULT_CANDIDATES,
    global_pages: int = 2,
    series_pages: int = 1,
    details_per_series: int = 1,
    fine_hours: int = 24,
    coarse_hours: int = 168,
    now_fn: Any = None,
) -> dict[str, Any]:
    """Capture global and candidate-series public data with hard request bounds."""
    if client.records:
        raise ValueError("a CaptureClient can run only one capture")
    global_pages = _bounded_int(global_pages, "global_pages", 1, 5)
    series_pages = _bounded_int(series_pages, "series_pages", 1, 3)
    details_per_series = _bounded_int(details_per_series, "details_per_series", 0, 5)
    fine_hours = _bounded_int(fine_hours, "fine_hours", 1, 72)
    coarse_hours = _bounded_int(coarse_hours, "coarse_hours", fine_hours, 24 * 90)
    if any(candidate not in DEFAULT_CANDIDATES for candidate in candidates):
        raise ValueError("candidates must be an unchanged subset of DEFAULT_CANDIDATES")
    if len(set(candidates)) != len(candidates):
        raise ValueError("duplicate candidates are not allowed")
    request_bound = global_pages + len(candidates) * (
        1 + series_pages + 1 + details_per_series * 3
    )
    clock = now_fn or client.now_fn
    now = clock()
    started_at = utc_iso(now)  # reject a naive clock before any request
    end_ts = int(now.timestamp())

    # Global open contracts (including non-sports/perpetual-like markets) are
    # preserved without inferring a league or selecting by price/volume.
    for _payload, _record in _market_pages(
        client, series_ticker=None, status="open", pages=global_pages, global_feed=True
    ):
        pass

    series_rows: list[dict[str, Any]] = []
    details: list[dict[str, Any]] = []
    seen_detail_tickers: set[str] = set()
    detail_candidates = 0
    detail_selected = 0
    for candidate in candidates:
        series = candidate.series_ticker
        quoted_series = urllib.parse.quote(series, safe="")
        meta_status, meta, _ = client.get(
            f"/series/{quoted_series}",
            kind="series_metadata",
            series_ticker=series,
            series_basis="explicit_candidate",
        )
        series_rows.append(
            {
                "series_ticker": series,
                "repo_candidate_league": candidate.repo_candidate_league,
                "classification": "UNVERIFIED",
                "http_status": meta_status,
                "exchange_metadata_returned": meta_status == 200 and isinstance(meta, dict),
            }
        )
        if meta_status != 200 or not isinstance(meta, dict):
            continue

        open_markets: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for payload, page_record in _market_pages(
            client, series_ticker=series, status="open", pages=series_pages
        ):
            for row in payload["markets"]:
                if isinstance(row, dict):
                    open_markets.append((row, page_record))
                else:
                    client.warn("detail_skipped_invalid_market_row", series)
        # Settled raw rows preserve exchange YES/NO results; this module does not
        # promote them to independently verified official sports finals.
        for _payload, _record in _market_pages(
            client, series_ticker=series, status="settled", pages=1
        ):
            pass

        eligible: list[dict[str, Any]] = []
        for raw, source_record in open_markets:
            ticker = raw.get("ticker")
            if not isinstance(ticker, str) or not ticker:
                client.warn("detail_skipped_missing_ticker", series)
                continue
            raw_series = raw.get("series_ticker")
            if raw_series is not None and not isinstance(raw_series, str):
                client.warn("detail_skipped_invalid_series", f"{series}:{ticker}")
                continue
            if not raw_series:
                raw_series = None
            if raw_series is not None and raw_series != series:
                client.warn("detail_skipped_series_mismatch", f"{series}:{ticker}")
                continue
            if ticker in seen_detail_tickers:
                client.warn("detail_skipped_duplicate", ticker)
                continue
            basis = (
                "raw_market_row"
                if raw_series is not None
                else "explicit_candidate_query_raw_field_missing"
            )
            if raw_series is None:
                client.warn("detail_series_field_missing", series)
            seen_detail_tickers.add(ticker)
            eligible.append(
                {
                    "ticker": ticker,
                    "series_ticker": raw_series or series,
                    "raw_series_ticker": raw_series,
                    "series_ticker_basis": basis,
                    "repo_candidate_league": candidate.repo_candidate_league,
                    "classification": "UNVERIFIED",
                    "source_market_url": source_record["url"],
                    "source_market_response": source_record["file"],
                    "source_market_sha256": source_record["sha256"],
                    "source_market_retrieved_at": source_record["retrieved_at"],
                }
            )
        detail_candidates += len(eligible)
        for detail in eligible[:details_per_series]:
            detail_selected += 1
            details.append(detail)
            ticker = detail["ticker"]
            route_series = detail["series_ticker"]
            basis = detail["series_ticker_basis"]
            quoted_ticker = urllib.parse.quote(ticker, safe="")
            _status, payload, record = client.get(
                f"/markets/{quoted_ticker}/orderbook",
                {"depth": 10},
                kind="orderbook",
                series_ticker=route_series,
                ticker=ticker,
                series_basis=basis,
            )
            _append_coverage(detail, "orderbook", record, payload)
            path = f"/series/{quoted_series}/markets/{quoted_ticker}/candlesticks"
            _status, payload, record = client.get(
                path,
                {"period_interval": 1, "start_ts": end_ts - fine_hours * 3600, "end_ts": end_ts},
                kind="candlesticks_fine",
                series_ticker=route_series,
                ticker=ticker,
                series_basis=basis,
            )
            _append_coverage(detail, "candlesticks_fine", record, payload)
            _status, payload, record = client.get(
                path,
                {"period_interval": 60, "start_ts": end_ts - coarse_hours * 3600, "end_ts": end_ts},
                kind="candlesticks_coarse",
                series_ticker=route_series,
                ticker=ticker,
                series_basis=basis,
            )
            _append_coverage(detail, "candlesticks_coarse", record, payload)

    if len(client.records) > request_bound:
        raise RuntimeError("internal request bound exceeded")
    status_counts = Counter(str(record["status"]) for record in client.records)
    kind_counts = Counter(record["kind"] for record in client.records)
    ok = any(
        record["status"] == 200 and record["json_valid"] and record["schema_valid"]
        for record in client.records
    )
    complete = bool(client.records) and all(
        record["status"] == 200 and record["json_valid"] and record["schema_valid"]
        for record in client.records
    )
    coverage_rows = [row for detail in details for row in detail.get("coverage", [])]
    orderbooks_with_levels = sum(
        row["kind"] == "orderbook" and (row.get("total_levels") or 0) > 0
        for row in coverage_rows
    )
    fine_with_points = sum(
        row["kind"] == "candlesticks_fine" and (row.get("points") or 0) > 0
        for row in coverage_rows
    )
    coarse_with_points = sum(
        row["kind"] == "candlesticks_coarse" and (row.get("points") or 0) > 0
        for row in coverage_rows
    )
    candlestick_points = sum(
        (row.get("points") or 0)
        for row in coverage_rows
        if row["kind"] in {"candlesticks_fine", "candlesticks_coarse"}
    )
    summary = {
        "schema": CAPTURE_SCHEMA,
        "capture_started_at": started_at,
        "generated_at": utc_iso(clock()),
        "base_url": client.base_url,
        "ok": ok,
        "complete": complete,
        "exhaustive": False,
        "coverage_limit": (
            "Bounded raw sample, not the full market universe; complete only describes attempted "
            "requests with HTTP 200, valid JSON, and a recognized raw schema. detail_truncated "
            "records unselected eligible markets."
        ),
        "request_bound": request_bound,
        "request_interval_seconds": client.request_interval_seconds,
        "credential_read": False,
        "authentication_used": False,
        "orders_placed": 0,
        "request_methods": ["GET"],
        "candidate_classification": "UNVERIFIED",
        "candidate_source": CANDIDATE_SOURCE,
        "detail_selection": "first eligible returned markets; no price/volume ranking",
        "detail_routing_disclosure": (
            "A present mismatched raw series skips detail. If the raw series field is absent, "
            "the explicit candidate query is used only for detail URL routing; raw_series_ticker "
            "stays null and series_ticker_basis records that fact. No league is inferred."
        ),
        "counts": {
            "candidates": len(candidates),
            "requests": len(client.records),
            "raw_files": sum(record["file"] is not None for record in client.records),
            "raw_bytes": sum(record["bytes"] for record in client.records),
            "schema_valid": sum(
                record["status"] == 200 and record["json_valid"] and record["schema_valid"]
                for record in client.records
            ),
            "http_status": dict(sorted(status_counts.items())),
            "kinds": dict(sorted(kind_counts.items())),
            "detail_candidates": detail_candidates,
            "detail_selected": detail_selected,
            "detail_truncated": detail_candidates - detail_selected,
            "detail_coverage_rows": len(coverage_rows),
            "orderbooks_with_levels": orderbooks_with_levels,
            "fine_candlesticks_with_points": fine_with_points,
            "coarse_candlesticks_with_points": coarse_with_points,
            "candlestick_points": candlestick_points,
            "warnings": client.warning_events,
            "warning_groups": len(client.warnings),
        },
        "series": series_rows,
        "details": details,
        "warnings": client.warnings,
        "verification_limit": (
            "Raw public demo responses only. Official documentation, league classification, "
            "official sports finals, fills, and profitability were not independently verified."
        ),
    }
    temporary = client.output_dir / "capture_summary.json.tmp"
    temporary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(client.output_dir / "capture_summary.json")
    return summary


def verify_capture(output_dir: str | Path) -> dict[str, Any]:
    """Check internal manifest/raw-byte consistency, not external truth or coverage."""
    root = validate_output_dir(output_dir)
    summary = json.loads((root / "capture_summary.json").read_text(encoding="utf-8"))
    if summary.get("schema") != CAPTURE_SCHEMA:
        raise ValueError("unsupported capture summary schema")
    base_url = summary.get("base_url")
    if base_url not in DEMO_BASES:
        raise ValueError("summary base URL is not allowlisted")
    if (
        summary.get("credential_read") is not False
        or summary.get("authentication_used") is not False
        or summary.get("orders_placed") != 0
        or summary.get("request_methods") != ["GET"]
        or summary.get("exhaustive") is not False
    ):
        raise ValueError("summary safety/coverage declarations are inconsistent")
    records = [
        json.loads(line)
        for line in (root / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    counts = summary.get("counts") or {}
    if len(records) != counts.get("requests"):
        raise ValueError("manifest/request count mismatch")
    if len(records) > summary.get("request_bound", -1):
        raise ValueError("manifest exceeds the declared request bound")
    raw_files = 0
    raw_bytes = 0
    valid_schema_responses = 0
    manifested_paths: set[str] = set()
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict) or record.get("sequence") != index:
            raise ValueError("manifest sequence is not contiguous")
        if record.get("method") != "GET" or record.get("kind") not in REQUEST_KINDS:
            raise ValueError("non-GET or unknown request in public capture")
        url = record.get("url")
        if not isinstance(url, str) or not url.startswith(base_url + "/"):
            raise ValueError("manifest URL is outside the declared demo base")
        parsed_url = urllib.parse.urlsplit(url)
        base_path = urllib.parse.urlsplit(base_url).path.rstrip("/")
        if not parsed_url.path.startswith(base_path + "/") or parsed_url.fragment:
            raise ValueError("manifest URL path is outside the declared demo API")
        _validate_request_path(
            parsed_url.path[len(base_path) :],
            record["kind"],
            record.get("series_ticker"),
            record.get("ticker"),
        )
        for field in ("retrieved_at", "completed_at"):
            value = record.get(field)
            if not isinstance(value, str):
                raise ValueError(f"missing {field}")
            try:
                datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
            except ValueError as exc:
                raise ValueError(f"invalid {field}") from exc
        relative = record.get("file")
        if relative is None:
            if record.get("sha256") is not None or record.get("bytes") != 0:
                raise ValueError("missing raw file has inconsistent byte metadata")
            if record.get("schema_valid"):
                raise ValueError("missing raw file cannot have a valid schema")
            if not record.get("error_type"):
                raise ValueError("missing raw file has no recorded error")
            continue
        if not isinstance(relative, str):
            raise ValueError("raw response path must be text")
        pure = PurePosixPath(relative)
        if (
            pure.is_absolute()
            or len(pure.parts) != 2
            or pure.parts[0] != "responses"
            or pure.name != f"{index:06d}_{record['kind']}.json"
            or relative in manifested_paths
        ):
            raise ValueError("unsafe, duplicate, or inconsistent raw response path")
        manifested_paths.add(relative)
        responses_root = (root / "responses").resolve()
        target = (root / relative).resolve()
        if not target.is_relative_to(responses_root) or not target.is_file():
            raise ValueError("unsafe or missing raw response path")
        body = target.read_bytes()
        if len(body) != record.get("bytes"):
            raise ValueError(f"byte-count mismatch for {relative}")
        digest = hashlib.sha256(body).hexdigest()
        if digest != record.get("sha256"):
            raise ValueError(f"SHA-256 mismatch for {relative}")
        payload = None
        try:
            payload = json.loads(body)
            json_valid = True
        except (json.JSONDecodeError, UnicodeDecodeError):
            json_valid = False
        if json_valid != record.get("json_valid"):
            raise ValueError(f"JSON-validity mismatch for {relative}")
        schema_valid = json_valid and _payload_schema_valid(record["kind"], payload)
        if schema_valid != record.get("schema_valid"):
            raise ValueError(f"schema-validity mismatch for {relative}")
        if record.get("status") == 200 and json_valid and schema_valid:
            valid_schema_responses += 1
        raw_files += 1
        raw_bytes += len(body)
    actual_paths = {
        path.relative_to(root).as_posix()
        for path in (root / "responses").rglob("*")
        if path.is_file()
    }
    if actual_paths != manifested_paths:
        raise ValueError("unmanifested or missing raw response files")
    if raw_files != counts.get("raw_files") or raw_bytes != counts.get("raw_bytes"):
        raise ValueError("summary raw-file totals do not match manifest")
    if valid_schema_responses != counts.get("schema_valid"):
        raise ValueError("summary schema-valid totals do not match manifest")
    status_counts = Counter(str(record["status"]) for record in records)
    kind_counts = Counter(record["kind"] for record in records)
    if dict(sorted(status_counts.items())) != counts.get("http_status"):
        raise ValueError("summary HTTP-status totals do not match manifest")
    if dict(sorted(kind_counts.items())) != counts.get("kinds"):
        raise ValueError("summary request-kind totals do not match manifest")

    for field in (
        "candidates",
        "detail_candidates",
        "detail_selected",
        "detail_truncated",
        "warnings",
        "warning_groups",
    ):
        value = counts.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"invalid summary count: {field}")
    if counts["detail_candidates"] - counts["detail_selected"] != counts["detail_truncated"]:
        raise ValueError("detail truncation total is inconsistent")
    series_rows = summary.get("series")
    details = summary.get("details")
    warnings = summary.get("warnings")
    if not isinstance(series_rows, list) or len(series_rows) != counts["candidates"]:
        raise ValueError("series rows do not match the candidate count")
    if any(row.get("classification") != "UNVERIFIED" for row in series_rows):
        raise ValueError("a candidate league classification was not left UNVERIFIED")
    if not isinstance(details, list) or len(details) != counts["detail_selected"]:
        raise ValueError("selected detail rows do not match the summary count")
    if not isinstance(warnings, list) or len(warnings) != counts["warning_groups"]:
        raise ValueError("warning groups do not match the summary count")
    for row in warnings:
        count = row.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
            raise ValueError("invalid warning aggregation count")
    if sum(row["count"] for row in warnings) != counts["warnings"]:
        raise ValueError("warning event total is inconsistent")

    records_by_file = {record["file"]: record for record in records if record.get("file")}
    known_series = {candidate.series_ticker for candidate in DEFAULT_CANDIDATES}
    expected_detail_kinds = Counter(
        {"orderbook": 1, "candlesticks_fine": 1, "candlesticks_coarse": 1}
    )
    for detail in details:
        if detail.get("classification") != "UNVERIFIED":
            raise ValueError("a detail league classification was not left UNVERIFIED")
        route_series = detail.get("series_ticker")
        raw_series = detail.get("raw_series_ticker")
        basis = detail.get("series_ticker_basis")
        if route_series not in known_series:
            raise ValueError("detail route is outside the explicit candidate set")
        if basis == "raw_market_row":
            if not isinstance(raw_series, str) or not raw_series or raw_series != route_series:
                raise ValueError("raw-series detail basis is inconsistent")
        elif basis == "explicit_candidate_query_raw_field_missing":
            if raw_series is not None:
                raise ValueError("missing raw series was silently filled")
        else:
            raise ValueError("unknown detail series basis")
        source = records_by_file.get(detail.get("source_market_response"))
        if source is None or source.get("kind") != "open_markets":
            raise ValueError("detail source market response is missing")
        if source.get("series_ticker") != route_series:
            raise ValueError("detail source query does not match its route")
        for detail_field, record_field in (
            ("source_market_url", "url"),
            ("source_market_sha256", "sha256"),
            ("source_market_retrieved_at", "retrieved_at"),
        ):
            if detail.get(detail_field) != source.get(record_field):
                raise ValueError(f"detail provenance mismatch: {detail_field}")
        ticker = detail.get("ticker")
        detail_records = [
            record
            for record in records
            if record.get("ticker") == ticker and record.get("kind") in DETAIL_KINDS
        ]
        if Counter(record["kind"] for record in detail_records) != expected_detail_kinds:
            raise ValueError("selected detail does not have exactly three request records")
        for record in detail_records:
            if (
                record.get("series_ticker") != route_series
                or record.get("series_ticker_basis") != basis
            ):
                raise ValueError("detail request routing basis is inconsistent")
        coverage = detail.get("coverage")
        if "detail_coverage_rows" not in counts and coverage is None:
            continue  # additive coverage fields were absent in earlier /2 captures
        if not isinstance(coverage, list) or len(coverage) != 3:
            raise ValueError("selected detail must have three coverage rows")
        records_by_sequence = {record["sequence"]: record for record in detail_records}
        if Counter(row.get("kind") for row in coverage) != expected_detail_kinds:
            raise ValueError("coverage kinds are inconsistent")
        for row in coverage:
            record = records_by_sequence.get(row.get("source_sequence"))
            if record is None or row.get("kind") != record.get("kind"):
                raise ValueError("coverage source sequence is inconsistent")
            for coverage_field, record_field in (
                ("http_status", "status"),
                ("source_response", "file"),
                ("source_url", "url"),
                ("source_sha256", "sha256"),
            ):
                if row.get(coverage_field) != record.get(record_field):
                    raise ValueError(f"coverage provenance mismatch: {coverage_field}")
            payload = None
            if record.get("file"):
                try:
                    payload = json.loads((root / record["file"]).read_bytes())
                except (json.JSONDecodeError, UnicodeDecodeError):
                    payload = None
            expected_coverage = _coverage_values(record["kind"], payload)
            for field, value in expected_coverage.items():
                if row.get(field) != value:
                    raise ValueError(f"coverage value mismatch: {field}")
    if "detail_coverage_rows" in counts:
        coverage_rows = [row for detail in details for row in detail["coverage"]]
        recomputed = {
            "detail_coverage_rows": len(coverage_rows),
            "orderbooks_with_levels": sum(
                row["kind"] == "orderbook" and (row.get("total_levels") or 0) > 0
                for row in coverage_rows
            ),
            "fine_candlesticks_with_points": sum(
                row["kind"] == "candlesticks_fine" and (row.get("points") or 0) > 0
                for row in coverage_rows
            ),
            "coarse_candlesticks_with_points": sum(
                row["kind"] == "candlesticks_coarse" and (row.get("points") or 0) > 0
                for row in coverage_rows
            ),
            "candlestick_points": sum(
                (row.get("points") or 0)
                for row in coverage_rows
                if row["kind"] in {"candlesticks_fine", "candlesticks_coarse"}
            ),
        }
        for field, value in recomputed.items():
            if counts.get(field) != value:
                raise ValueError(f"coverage total mismatch: {field}")
    return {
        "ok": True,
        "integrity": "manifest-and-raw-bytes-consistent",
        "records": len(records),
        "raw_files": raw_files,
        "raw_bytes": raw_bytes,
        "schema_valid_responses": valid_schema_responses,
        "detail_rows_verified": len(details),
        "coverage_rows_verified": sum(len(detail.get("coverage", [])) for detail in details),
        "warning_events": counts["warnings"],
        "external_truth_verified": False,
        "exhaustive": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", choices=DEMO_BASES, default=DEMO_BASES[0])
    parser.add_argument("--output-dir", required=True, help="new directory inside data/session_beb60113/")
    parser.add_argument("--global-pages", type=int, default=2)
    parser.add_argument("--series-pages", type=int, default=1)
    parser.add_argument("--details-per-series", type=int, default=1)
    parser.add_argument("--fine-hours", type=int, default=24)
    parser.add_argument("--coarse-hours", type=int, default=168)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--series", help="comma-separated subset of the built-in candidate tickers")
    args = parser.parse_args(argv)
    candidates = DEFAULT_CANDIDATES
    if args.series:
        requested = [value.strip() for value in args.series.split(",") if value.strip()]
        known = {candidate.series_ticker for candidate in DEFAULT_CANDIDATES}
        unknown = sorted(set(requested) - known)
        if unknown or not requested:
            parser.error(f"unknown candidate series: {', '.join(unknown) or 'empty subset'}")
        candidates = tuple(c for c in DEFAULT_CANDIDATES if c.series_ticker in requested)
    try:
        client = CaptureClient(args.base, args.output_dir, timeout=args.timeout)
        summary = run_capture(
            client,
            candidates=candidates,
            global_pages=args.global_pages,
            series_pages=args.series_pages,
            details_per_series=args.details_per_series,
            fine_hours=args.fine_hours,
            coarse_hours=args.coarse_hours,
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps({"ok": summary["ok"], "complete": summary["complete"], "counts": summary["counts"]}))
    return 0 if summary["ok"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
