#!/usr/bin/env python3
"""Offline, fail-closed reconciliation of committed Kalshi demo artifacts.

This tool does not contact Kalshi and does not place orders.  It separates:

* local arithmetic that can be recomputed from the committed ledger/trades; and
* account-verified performance, which requires independent exchange evidence.

A source URL is only a manual-review pointer.  It is not treated as proof that
the endpoint was fetched, that a fill occurred, or that a fee/result is official.
Every trade row receives a classification; adopted, rejected, resting, no-fill,
and malformed rows are never silently dropped.

Default CLI behavior is strict: exit 2 on any blocker **or whenever account
verification is not established**.  This offline version never establishes
account verification by itself.  ``--audit-only`` writes the same FAIL_CLOSED
or LOCAL_ARITHMETIC_ONLY evidence but returns zero so an audit artifact can be
published without representing it as a passing reconciliation.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote, urlparse

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "demo"
DEMO_BASE = "https://external-api.demo.kalshi.co/trade-api/v2"
GITHUB_REPO = "https://github.com/itchywonton558-del/Zencoryx3"
ZERO_HASH = "0" * 64
EXECUTED_STATUSES = {"executed", "filled", "partially_filled", "partial"}
OFFICIAL_HOSTS = {
    "external-api.demo.kalshi.co",
    "demo-api.kalshi.co",
    "docs.kalshi.com",
    "kalshi.com",
}
KNOWN_LEDGER_TYPES = {
    "pick", "order", "order_error", "order_skipped", "settlement",
    "no_fill", "adoption",
}


class ReconciliationError(ValueError):
    """Malformed input or a broken hash chain."""


def require(condition: bool, label: str) -> None:
    if not condition:
        raise ReconciliationError(label)


def dec(value: Any, label: str) -> Decimal:
    require(value is not None and not isinstance(value, bool), f"{label}: missing")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ReconciliationError(f"{label}: invalid decimal") from exc
    require(result.is_finite(), f"{label}: non-finite decimal")
    return result


def money(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format(value.normalize(), "f")


def usd(value: Any) -> str:
    if value is None:
        return "—"
    amount = Decimal(str(value))
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):.2f}"


def iso_parse(value: Any) -> dt.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def official_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and parsed.hostname in OFFICIAL_HOSTS


def market_url(ticker: Any) -> str:
    return f"{DEMO_BASE}/markets/{quote(str(ticker or ''), safe='')}"


def unique_urls(*values: Any) -> list[str]:
    result: list[str] = []
    for value in values:
        if official_url(value) and value not in result:
            result.append(value)
    return result


def issue(bucket: list[dict], code: str, severity: str, detail: str,
          sources: Iterable[Any] = (), **evidence: Any) -> None:
    row = {
        "code": code,
        "severity": severity,
        "detail": detail,
        "sources": unique_urls(*sources),
    }
    row.update({k: v for k, v in evidence.items() if v is not None})
    bucket.append(row)


def ledger_core(row: dict) -> dict:
    return {k: row[k] for k in ("seq", "ts", "type", "payload", "prev")}


def verify_ledger(rows: list[dict]) -> dict:
    """Verify both historical ledger formats and index semantic records."""
    require(isinstance(rows, list), "ledger must be a list")
    context: dict = {
        "issues": [], "picks": {}, "adoptions": {}, "orders": {},
        "settlements": {}, "no_fills": {}, "order_errors": {},
        "order_skipped": {}, "types": collections.Counter(), "formats": collections.Counter(),
        "entries": {},
    }
    previous = ZERO_HASH
    seen_hashes: set[str] = set()
    for index, row in enumerate(rows, 1):
        require(isinstance(row, dict), f"ledger row {index}: not an object")
        require(row.get("seq") == index, f"ledger row {index}: sequence")
        require(row.get("prev") == previous, f"ledger row {index}: previous hash")
        require(isinstance(row.get("payload"), dict), f"ledger row {index}: payload")
        require(isinstance(row.get("type"), str), f"ledger row {index}: type")
        core = json.dumps(ledger_core(row), sort_keys=True, separators=(",", ":"))
        body = row.get("body")
        if body is None:
            body = core
            context["formats"]["v1_recomputed"] += 1
        else:
            require(body == core, f"ledger row {index}: stored body differs from core")
            context["formats"]["v2_stored_body"] += 1
        digest = hashlib.sha256(body.encode()).hexdigest()
        require(row.get("hash") == digest, f"ledger row {index}: hash")
        require(digest not in seen_hashes, f"ledger row {index}: duplicate hash")
        seen_hashes.add(digest)
        previous = digest
        context["entries"][digest] = row
        kind = row["type"]
        payload = row["payload"]
        context["types"][kind] += 1
        if kind not in KNOWN_LEDGER_TYPES:
            issue(context["issues"], "UNKNOWN_LEDGER_TYPE", "BLOCKER",
                  f"Unsupported ledger type {kind!r} at seq {index}.",
                  ledger_seq=index, ledger_hash=digest)
            continue
        if kind in ("pick", "adoption"):
            target = context["picks" if kind == "pick" else "adoptions"]
            require(digest not in target, f"ledger row {index}: duplicate {kind}")
            target[digest] = row
            if kind == "adoption":
                require(payload.get("order_id"), f"ledger row {index}: adoption order_id")
            continue
        key = payload.get("pick_hash")
        target_name = {
            "order": "orders", "settlement": "settlements", "no_fill": "no_fills",
            "order_error": "order_errors", "order_skipped": "order_skipped",
        }[kind]
        target = context[target_name]
        if not isinstance(key, str) or not key:
            issue(context["issues"], "LEDGER_REFERENCE_MISSING", "BLOCKER",
                  f"{kind} at seq {index} has no pick_hash.", ledger_seq=index)
            continue
        if key in target:
            issue(context["issues"], "DUPLICATE_LEDGER_RECORD", "BLOCKER",
                  f"Duplicate {kind} for {key}.", ledger_seq=index, pick_hash=key)
            continue
        target[key] = row
    context["chain"] = {
        "valid": True,
        "entries": len(rows),
        "head": previous,
        "formats": dict(context["formats"]),
        "types": dict(context["types"]),
    }
    return context


def _origin_sources(trade: dict, origin: dict | None, order: dict | None) -> tuple[list[str], str, str]:
    payload = (origin or {}).get("payload", {})
    order_payload = order or {}
    ticker = trade.get("ticker") or payload.get("ticker")
    market = (trade.get("settlement_source") or trade.get("source")
              or payload.get("source") or market_url(ticker))
    account = (order_payload.get("endpoint") or payload.get("source")
               or f"{DEMO_BASE}/portfolio/orders")
    settlement = trade.get("settlement_source") or market
    return unique_urls(market, account, settlement), market, settlement


def _position_map(portfolio: dict | None, issues: list[dict]) -> dict[str, list[dict]]:
    result: dict[str, list[dict]] = collections.defaultdict(list)
    if not portfolio:
        return result
    positions = portfolio.get("positions")
    if positions is None:
        issue(issues, "PORTFOLIO_POSITIONS_MISSING", "BLOCKER",
              "Portfolio snapshot has no positions array; exposure cannot be reconciled.",
              [portfolio.get("source") or f"{DEMO_BASE}/portfolio/positions"])
        return result
    require(isinstance(positions, list), "portfolio positions must be a list")
    for index, position in enumerate(positions, 1):
        if not isinstance(position, dict) or not position.get("ticker"):
            issue(issues, "POSITION_INVALID", "BLOCKER",
                  f"Portfolio position row {index} is malformed.",
                  [portfolio.get("source") or f"{DEMO_BASE}/portfolio/positions"],
                  portfolio_row=index)
            continue
        try:
            quantity = dec(position.get("position_fp"), f"position row {index}")
        except ReconciliationError as exc:
            issue(issues, "POSITION_INVALID", "BLOCKER", str(exc),
                  [portfolio.get("source") or f"{DEMO_BASE}/portfolio/positions"],
                  portfolio_row=index)
            continue
        enriched = dict(position)
        enriched["_quantity"] = quantity
        result[str(position["ticker"])].append(enriched)
    return result


def _fill_map(fills: list[dict] | None, issues: list[dict]) -> dict[str, dict]:
    """Aggregate independent fill rows without assuming their schema is valid."""
    result: dict[str, dict] = {}
    if fills is None:
        return result
    require(isinstance(fills, list), "fills must be a list")
    seen_trade_ids: set[str] = set()
    for index, fill in enumerate(fills, 1):
        source = fill.get("source") if isinstance(fill, dict) else None
        sources = [source or f"{DEMO_BASE}/portfolio/fills"]
        try:
            require(isinstance(fill, dict), f"fill row {index}: not an object")
            order_id = fill.get("order_id")
            require(isinstance(order_id, str) and bool(order_id), f"fill row {index}: order_id")
            trade_id = fill.get("trade_id")
            require(isinstance(trade_id, str) and bool(trade_id), f"fill row {index}: trade_id")
            require(trade_id not in seen_trade_ids, f"fill row {index}: duplicate trade_id")
            seen_trade_ids.add(trade_id)
            side = str(fill.get("side") or "").lower()
            require(side in ("yes", "no"), f"fill row {index}: side")
            quantity = dec(fill.get("count_fp", fill.get("count")), f"fill row {index} quantity")
            require(quantity > 0, f"fill row {index}: non-positive quantity")
            if fill.get("price_cents") is not None:
                price = dec(fill["price_cents"], f"fill row {index} price") / 100
            else:
                price = dec(fill.get(f"{side}_price_fixed"), f"fill row {index} price")
            require(0 < price < 1, f"fill row {index}: price outside (0,1)")
            fee = None
            if fill.get("fee_dollars", fill.get("fee_usd")) is not None:
                fee = dec(fill.get("fee_dollars", fill.get("fee_usd")), f"fill row {index} fee")
                require(fee >= 0, f"fill row {index}: negative fee")
            ticker = fill.get("ticker")
            require(isinstance(ticker, str) and bool(ticker), f"fill row {index}: ticker")
        except ReconciliationError as exc:
            issue(issues, "FILL_EVIDENCE_INVALID", "BLOCKER", str(exc), sources,
                  fill_row=index)
            continue
        aggregate = result.setdefault(order_id, {
            "order_id": order_id, "quantity": Decimal(0), "cost": Decimal(0),
            "fees": Decimal(0), "all_fees_present": True, "trade_ids": [],
            "tickers": set(), "sides": set(), "sources": [],
        })
        aggregate["quantity"] += quantity
        aggregate["cost"] += quantity * price
        if fee is None:
            aggregate["all_fees_present"] = False
        else:
            aggregate["fees"] += fee
        aggregate["trade_ids"].append(trade_id)
        aggregate["tickers"].add(ticker)
        aggregate["sides"].add(side)
        for url in unique_urls(*sources):
            if url not in aggregate["sources"]:
                aggregate["sources"].append(url)
    for order_id, aggregate in result.items():
        if len(aggregate["tickers"]) != 1 or len(aggregate["sides"]) != 1:
            issue(issues, "FILL_IDENTITY_CONFLICT", "BLOCKER",
                  f"Fills for {order_id} disagree on ticker or side.",
                  aggregate["sources"], order_id=order_id)
        aggregate["vwap"] = aggregate["cost"] / aggregate["quantity"]
        aggregate["ticker"] = next(iter(aggregate["tickers"]))
        aggregate["side"] = next(iter(aggregate["sides"]))
        aggregate["fee_usd"] = aggregate["fees"] if aggregate["all_fees_present"] else None
        aggregate["tickers"] = sorted(aggregate["tickers"])
        aggregate["sides"] = sorted(aggregate["sides"])
    return result


def reconcile(ledger: list[dict], trades: list[dict], *, portfolio: dict | None = None,
              summary: dict | None = None, probe: dict | None = None,
              fills: list[dict] | None = None, source_commit: str | None = None,
              input_sha256: dict | None = None) -> dict:
    """Return a complete audit report; never silently omit an input trade row."""
    require(isinstance(trades, list), "trades must be a list")
    context = verify_ledger(ledger)
    issues: list[dict] = list(context["issues"])
    picks, adoptions = context["picks"], context["adoptions"]
    positions = _position_map(portfolio, issues)
    fill_map = _fill_map(fills, issues)

    pick_counts = collections.Counter(t.get("pick_hash") for t in trades if isinstance(t, dict))
    order_counts = collections.Counter(
        (t.get("order") or {}).get("order_id") for t in trades
        if isinstance(t, dict) and isinstance(t.get("order"), dict)
        and (t.get("order") or {}).get("order_id")
    )
    row_reports: list[dict] = []
    local_settled: list[dict] = []
    referenced_origins: set[str] = set()
    referenced_records: dict[str, set[str]] = collections.defaultdict(set)

    for trade_index, trade in enumerate(trades, 1):
        row_issues: list[dict] = []
        base = {
            "trade_row": trade_index,
            "pick_hash": trade.get("pick_hash") if isinstance(trade, dict) else None,
            "order_id": ((trade.get("order") or {}).get("order_id")
                         if isinstance(trade, dict) and isinstance(trade.get("order"), dict) else None),
            "ticker": trade.get("ticker") if isinstance(trade, dict) else None,
            "status": trade.get("status") if isinstance(trade, dict) else None,
            "classification": "UNRECONCILED_INVALID",
            "included_in_local_settled": False,
            "account_verified": False,
            "issues": [],
        }
        try:
            require(isinstance(trade, dict), f"trade row {trade_index}: not an object")
            key = trade.get("pick_hash")
            require(isinstance(key, str) and bool(key), f"trade row {trade_index}: pick_hash")
            ticker = trade.get("ticker")
            require(isinstance(ticker, str) and bool(ticker), f"trade row {trade_index}: ticker")
            status = trade.get("status")
            require(isinstance(status, str) and bool(status), f"trade row {trade_index}: status")
            order = trade.get("order") if isinstance(trade.get("order"), dict) else {}
            order_id = order.get("order_id")
            pick = picks.get(key)
            adoption = adoptions.get(key)
            origin = pick or adoption
            if pick and adoption:
                issue(row_issues, "AMBIGUOUS_TRADE_ORIGIN", "BLOCKER",
                      "Both pick and adoption records claim this trade.", key=key)
            if not origin:
                issue(row_issues, "MISSING_PICK_OR_ADOPTION", "BLOCKER",
                      "No ledger pick/adoption matches this trade.", pick_hash=key)
            else:
                referenced_origins.add(key)
            sources, market, settlement_source = _origin_sources(trade, origin, order)
            base.update({"sources": sources, "market_source": market,
                         "settlement_source": settlement_source})
            if pick_counts[key] > 1:
                issue(row_issues, "DUPLICATE_PICK_HASH", "BLOCKER",
                      f"pick_hash occurs {pick_counts[key]} times in trades.", pick_hash=key)
            if order_id and order_counts[order_id] > 1:
                issue(row_issues, "DUPLICATE_ORDER_ID", "BLOCKER",
                      f"order_id occurs {order_counts[order_id]} times in trades.", order_id=order_id)
            adoption_payload = (adoption or {}).get("payload", {})
            adoption_status = str(adoption_payload.get("status") or "").lower()
            recorded_fill = Decimal(0)
            if order.get("fill_count") is not None:
                recorded_fill = dec(order["fill_count"], f"trade row {trade_index} fill_count")
                require(recorded_fill >= 0, f"trade row {trade_index}: negative fill")
            actual_fill = fill_map.get(order_id) if order_id else None
            if actual_fill:
                base["fill_evidence"] = {
                    "quantity": money(actual_fill["quantity"]),
                    "vwap": money(actual_fill["vwap"]),
                    "fee_usd": money(actual_fill["fee_usd"]),
                    "trade_ids": actual_fill["trade_ids"],
                    "sources": actual_fill["sources"],
                }
                if actual_fill["ticker"] != ticker or actual_fill["side"] != trade.get("side"):
                    issue(row_issues, "FILL_TRADE_IDENTITY_MISMATCH", "BLOCKER",
                          "Independent fill ticker/side differs from the local trade.",
                          actual_fill["sources"], order_id=order_id)
            base["fill_evidence_present"] = bool(actual_fill)

            # Historical positions are evidence of unresolved exposure, not proof
            # that this particular order caused the position.
            for position in positions.get(ticker, []):
                if position["_quantity"] == 0 or recorded_fill != 0:
                    continue
                position_ts = iso_parse(position.get("last_updated_ts") or (portfolio or {}).get("ts"))
                trade_ts = iso_parse(trade.get("ts"))
                if position_ts and trade_ts and position_ts < trade_ts:
                    continue
                issue(row_issues, "POSITION_WITH_ZERO_RECORDED_FILL", "BLOCKER",
                      "Nonzero stored position coincides with zero recorded fill; obtain fills before classification. "
                      f"Stored position_fp={money(position['_quantity'])}; this does not prove causation by this order.",
                      [(portfolio or {}).get("source") or f"{DEMO_BASE}/portfolio/positions", market],
                      position_fp=money(position["_quantity"]),
                      position_ts=position.get("last_updated_ts") or (portfolio or {}).get("ts"))

            if status in ("rejected", "error", "dry_run"):
                expected_name = "order_skipped" if status == "dry_run" else "order_errors"
                expected_map = context[expected_name]
                record = expected_map.get(key)
                if not record:
                    issue(row_issues, "MISSING_ORDER_OUTCOME_RECORD", "BLOCKER",
                          f"{status} trade lacks its ledger outcome record.", sources, pick_hash=key)
                else:
                    referenced_records[expected_name].add(key)
                if order_id or recorded_fill != 0:
                    issue(row_issues, "NO_ORDER_STATUS_HAS_FILL_EVIDENCE", "BLOCKER",
                          f"{status} trade unexpectedly has order/fill evidence.", sources, order_id=order_id)
                if actual_fill and actual_fill["quantity"] > 0:
                    issue(row_issues, "LATER_FILL_CONTRADICTS_LOCAL_STATUS", "BLOCKER",
                          f"Independent fills exist for a {status} local row.",
                          actual_fill["sources"], order_id=order_id)
                base["classification"] = ("REJECTED_NO_ORDER" if status in ("rejected", "error")
                                          else "DRY_RUN_NO_ORDER")
                if any(i["severity"] == "BLOCKER" for i in row_issues):
                    base["classification"] = "UNRECONCILED_" + status.upper()

            elif status == "no_fill":
                record = context["no_fills"].get(key)
                if not record:
                    issue(row_issues, "MISSING_NO_FILL_RECORD", "BLOCKER",
                          "no_fill trade lacks its ledger no_fill record.", sources, pick_hash=key)
                else:
                    referenced_records["no_fills"].add(key)
                    if record["payload"].get("result") != trade.get("result"):
                        issue(row_issues, "NO_FILL_RESULT_MISMATCH", "BLOCKER",
                              "Trade and ledger no_fill results differ.", sources, pick_hash=key)
                if adoption_status in EXECUTED_STATUSES or recorded_fill > 0:
                    issue(row_issues, "EXECUTED_ORDER_MARKED_NO_FILL", "BLOCKER",
                          f"Adoption status={adoption_status or 'missing'} and recorded fill={money(recorded_fill)}; "
                          "zero P&L/no-fill classification is unsupported.", sources,
                          adoption_status=adoption_status or None,
                          recorded_fill=money(recorded_fill))
                if actual_fill and actual_fill["quantity"] > 0:
                    issue(row_issues, "LATER_FILL_CONTRADICTS_LOCAL_STATUS", "BLOCKER",
                          "Independent fill evidence contradicts no_fill.", actual_fill["sources"],
                          order_id=order_id, fill_quantity=money(actual_fill["quantity"]))
                if dec(trade.get("pnl_usd", 0), f"trade row {trade_index} no_fill pnl") != 0:
                    issue(row_issues, "NO_FILL_NONZERO_PNL", "BLOCKER",
                          "no_fill row carries nonzero P&L.", sources, pick_hash=key)
                base["classification"] = ("UNRECONCILED_NO_FILL" if any(
                    i["severity"] == "BLOCKER" for i in row_issues) else "LOCAL_NO_FILL_UNVERIFIED")

            elif status == "resting":
                if adoption_status in EXECUTED_STATUSES or recorded_fill > 0:
                    issue(row_issues, "EXECUTED_ORDER_MARKED_RESTING", "BLOCKER",
                          f"Adoption status={adoption_status or 'missing'} and recorded fill={money(recorded_fill)}; "
                          "resting/zero-fill classification is unsupported.", sources,
                          adoption_status=adoption_status or None,
                          recorded_fill=money(recorded_fill))
                if actual_fill and actual_fill["quantity"] > 0:
                    issue(row_issues, "LATER_FILL_CONTRADICTS_LOCAL_STATUS", "BLOCKER",
                          "Independent fill evidence contradicts resting.", actual_fill["sources"],
                          order_id=order_id, fill_quantity=money(actual_fill["quantity"]))
                base["classification"] = ("UNRECONCILED_RESTING" if any(
                    i["severity"] == "BLOCKER" for i in row_issues) else "OPEN_RESTING_UNVERIFIED")

            elif status in ("filled", "partial"):
                if trade.get("settled"):
                    issue(row_issues, "OPEN_STATUS_SETTLED_FLAG", "BLOCKER",
                          f"{status} row is also marked settled.", sources, pick_hash=key)
                if not actual_fill:
                    issue(row_issues, "OPEN_FILL_EVIDENCE_MISSING", "WARNING",
                          "Open fill/partial row has no independent fill evidence.", sources,
                          order_id=order_id)
                base["classification"] = "OPEN_FILL_UNVERIFIED"

            elif status == "settled":
                require(trade.get("settled") is True, f"trade row {trade_index}: settled flag")
                require(bool(order_id), f"trade row {trade_index}: settled order_id")
                settlement = context["settlements"].get(key)
                if not settlement:
                    issue(row_issues, "MISSING_SETTLEMENT_RECORD", "BLOCKER",
                          "Settled trade lacks its ledger settlement record.", sources, pick_hash=key)
                else:
                    referenced_records["settlements"].add(key)
                if key in context["no_fills"]:
                    issue(row_issues, "SETTLED_AND_NO_FILL_RECORDS", "BLOCKER",
                          "Both settlement and no_fill records exist.", sources, pick_hash=key)
                if pick:
                    order_record = context["orders"].get(key)
                    if not order_record:
                        issue(row_issues, "MISSING_ORDER_RECORD", "BLOCKER",
                              "Direct settled trade lacks its ledger order record.", sources, pick_hash=key)
                    else:
                        referenced_records["orders"].add(key)
                        if order_record["payload"].get("order_id") != order_id:
                            issue(row_issues, "ORDER_ID_MISMATCH", "BLOCKER",
                                  "Trade and ledger order IDs differ.", sources, order_id=order_id)
                elif adoption:
                    if adoption_payload.get("count") is None:
                        issue(row_issues, "ADOPTED_QUANTITY_MISSING", "BLOCKER",
                              "Adopted settlement lacks an independent quantity in its adoption record.",
                              sources, order_id=order_id)
                require(recorded_fill > 0, f"trade row {trade_index}: settled with zero fill")
                ordered_quantity = dec(trade.get("count"), f"trade row {trade_index} count")
                require(ordered_quantity > 0, f"trade row {trade_index}: non-positive count")
                quantity = recorded_fill
                if ordered_quantity != quantity:
                    issue(row_issues, "SETTLED_COUNT_FILL_MISMATCH", "BLOCKER",
                          f"Ordered count={money(ordered_quantity)} but filled quantity={money(quantity)}; "
                          "only a fully reconciled fill/cancellation can settle the order.",
                          sources, order_id=order_id, ordered_count=money(ordered_quantity),
                          filled_quantity=money(quantity))
                if pick:
                    pick_payload = pick["payload"]
                    require(dec(pick_payload.get("count"), "pick count") == ordered_quantity,
                            f"trade row {trade_index}: pick count mismatch")
                    require(dec(pick_payload.get("ask_price_cents"), "pick price") ==
                            dec(trade.get("price_cents"), "trade price"),
                            f"trade row {trade_index}: quoted price mismatch")
                    require(dec(pick_payload.get("fee_usd"), "pick fee") ==
                            dec(trade.get("fee_usd"), "trade fee"),
                            f"trade row {trade_index}: fee mismatch")
                    require(pick_payload.get("prop_side") == trade.get("side"),
                            f"trade row {trade_index}: side mismatch")
                    require(pick_payload.get("ticker") == ticker,
                            f"trade row {trade_index}: ticker mismatch")
                remaining = dec(order.get("remaining_count", 0), f"trade row {trade_index} remaining")
                if remaining != 0:
                    issue(row_issues, "SETTLED_WITH_REMAINING_CONTRACTS", "BLOCKER",
                          f"Settlement has remaining_count={money(remaining)}; cancellation/final fill is unproven.",
                          sources, order_id=order_id, remaining_count=money(remaining))
                price = dec(trade.get("price_cents"), f"trade row {trade_index} price") / 100
                require(0 < price < 1, f"trade row {trade_index}: price outside (0,1)")
                fee = dec(trade.get("fee_usd"), f"trade row {trade_index} fee")
                require(fee >= 0, f"trade row {trade_index}: negative fee")
                side, result = trade.get("side"), trade.get("result")
                require(side in ("yes", "no") and result in ("yes", "no"),
                        f"trade row {trade_index}: invalid side/result")
                won = int(side == result)
                if trade.get("won") != won:
                    issue(row_issues, "WIN_FLAG_MISMATCH", "BLOCKER",
                          "Recorded won flag differs from side/result.", sources, pick_hash=key)
                if settlement and (settlement["payload"].get("result") != result or
                                   settlement["payload"].get("won") != won):
                    issue(row_issues, "SETTLEMENT_IDENTITY_MISMATCH", "BLOCKER",
                          "Ledger settlement result/won differs from trade.", sources, pick_hash=key)
                expected = quantity * ((Decimal(1) if won else Decimal(0)) - price) - fee
                recorded_pnl = dec(trade.get("pnl_usd"), f"trade row {trade_index} pnl")
                if abs(expected - recorded_pnl) > Decimal("0.00005"):
                    issue(row_issues, "PAYOFF_ARITHMETIC_MISMATCH", "BLOCKER",
                          f"Expected quantity-aware net {money(expected)} but recorded {money(recorded_pnl)}.",
                          sources, pick_hash=key, expected_pnl_usd=money(expected),
                          recorded_pnl_usd=money(recorded_pnl))
                if settlement:
                    ledger_pnl = dec(settlement["payload"].get("pnl_usd"), "ledger settlement pnl")
                    if abs(ledger_pnl - recorded_pnl) > Decimal("0.00005"):
                        issue(row_issues, "SETTLEMENT_PNL_MISMATCH", "BLOCKER",
                              "Trade and ledger settlement P&L differ.", sources, pick_hash=key)
                if not official_url(settlement_source):
                    issue(row_issues, "SETTLEMENT_SOURCE_MISSING", "BLOCKER",
                          "No valid Kalshi HTTPS settlement source URL; result was not independently verified.",
                          sources, pick_hash=key)
                if actual_fill:
                    if actual_fill["quantity"] != quantity:
                        issue(row_issues, "LOCAL_FILL_QUANTITY_MISMATCH", "BLOCKER",
                              f"Independent fill quantity {money(actual_fill['quantity'])} != local {money(quantity)}.",
                              actual_fill["sources"], order_id=order_id)
                    if abs(actual_fill["vwap"] - price) > Decimal("0.000001"):
                        issue(row_issues, "EXECUTION_PRICE_DIFFERS_FROM_FILL", "BLOCKER",
                              f"Independent fill VWAP {money(actual_fill['vwap'])} != recorded price {money(price)}.",
                              actual_fill["sources"], order_id=order_id)
                    if actual_fill["fee_usd"] is None:
                        issue(row_issues, "ACTUAL_FEE_MISSING", "BLOCKER",
                              "Independent fills do not include a complete actual fee total.",
                              actual_fill["sources"], order_id=order_id)
                    elif actual_fill["fee_usd"] != fee:
                        issue(row_issues, "ACTUAL_FEE_MISMATCH", "BLOCKER",
                              f"Independent fee {money(actual_fill['fee_usd'])} != recorded {money(fee)}.",
                              actual_fill["sources"], order_id=order_id)
                base.update({
                    "quantity": money(quantity), "ordered_quantity": money(ordered_quantity),
                    "price_usd": money(price),
                    "recorded_fee_usd": money(fee), "expected_pnl_usd": money(expected),
                    "recorded_pnl_usd": money(recorded_pnl), "won": won,
                    "price_basis": "INDEPENDENT_FILL_VWAP" if actual_fill else "RECORDED_QUOTE_NOT_FILL",
                    "fee_basis": "INDEPENDENT_FILL_TOTAL" if actual_fill and actual_fill["fee_usd"] is not None
                                 else "RECORDED_TOTAL_FEE_ORIGIN_UNVERIFIED",
                    "settlement_evidence": "URL_NOT_REFETCHED",
                })
                if not any(i["severity"] == "BLOCKER" for i in row_issues):
                    base["classification"] = "LOCAL_SETTLED_ARITHMETIC"
                    base["included_in_local_settled"] = True
                    local_settled.append({
                        "trade_row": trade_index, "pick_hash": key, "order_id": order_id,
                        "ticker": ticker, "topic": trade.get("topic"), "side": side,
                        "result": result, "won": won, "quantity": quantity, "price": price,
                        "fee": fee, "net": recorded_pnl, "sources": sources,
                        "market_source": market, "settlement_source": settlement_source,
                        "account_verified": False,
                    })
                else:
                    base["classification"] = "UNRECONCILED_SETTLED"
            else:
                issue(row_issues, "UNKNOWN_TRADE_STATUS", "BLOCKER",
                      f"Unsupported trade status {status!r}.", sources, pick_hash=key)
                base["classification"] = "UNRECONCILED_UNKNOWN_STATUS"
        except ReconciliationError as exc:
            issue(row_issues, "INVALID_TRADE_RECORD", "BLOCKER", str(exc),
                  base.get("sources", []), trade_row=trade_index)
            base["classification"] = "UNRECONCILED_INVALID"
            base["included_in_local_settled"] = False

        for item in row_issues:
            item.setdefault("trade_row", trade_index)
            for field in ("pick_hash", "order_id", "ticker"):
                if base.get(field) is not None:
                    item.setdefault(field, base[field])
            issues.append(item)
        base["issues"] = [i["code"] for i in row_issues]
        base["blocking"] = any(i["severity"] == "BLOCKER" for i in row_issues)
        row_reports.append(base)

    # Semantic coverage: every ledger record must be linked to a trade row.
    for key in set(picks) | set(adoptions):
        if key not in referenced_origins:
            origin = picks.get(key) or adoptions.get(key)
            issue(issues, "ORIGIN_WITHOUT_TRADE_ROW", "BLOCKER",
                  "Ledger pick/adoption has no corresponding trade row.",
                  [(origin or {}).get("payload", {}).get("source")],
                  pick_hash=key, ledger_seq=(origin or {}).get("seq"))
    for map_name in ("orders", "settlements", "no_fills", "order_errors", "order_skipped"):
        mapping = context[map_name]
        for key, record in mapping.items():
            if key not in referenced_records[map_name]:
                # Records on malformed/unknown rows are still reported here rather than dropped.
                if not any(r.get("pick_hash") == key for r in row_reports):
                    issue(issues, "LEDGER_RECORD_WITHOUT_TRADE_ROW", "BLOCKER",
                          f"{map_name} record has no corresponding trade row.",
                          [record.get("payload", {}).get("source")], pick_hash=key,
                          ledger_seq=record.get("seq"), record_type=map_name)

    # Summary concordance uses raw recorded settled rows, then separately compares
    # the stricter locally consistent subset.
    raw_settled = [t for t in trades if isinstance(t, dict) and t.get("status") == "settled"]
    raw_net = Decimal(0)
    for trade in raw_settled:
        try:
            raw_net += dec(trade.get("pnl_usd"), "raw settled pnl")
        except ReconciliationError as exc:
            issue(issues, "RAW_SETTLED_PNL_INVALID", "BLOCKER", str(exc),
                  [trade.get("settlement_source") or trade.get("source")])
    local_net = sum((r["net"] for r in local_settled), Decimal(0))
    local_fees = sum((r["fee"] for r in local_settled), Decimal(0))
    local_quantity = sum((r["quantity"] for r in local_settled), Decimal(0))
    open_statuses = {"filled", "partial", "resting"}
    raw_open = [t for t in trades if isinstance(t, dict) and not t.get("settled")
                and t.get("status") in open_statuses]
    account_sources = [f"{DEMO_BASE}/portfolio/orders", f"{DEMO_BASE}/portfolio/fills",
                       f"{DEMO_BASE}/portfolio/balance"]
    snapshot_concordance: dict[str, bool | None] = {
        "portfolio_matches_summary": None,
        "probe_matches_summary": None,
    }
    if summary:
        if portfolio is not None:
            matches = summary.get("portfolio") == portfolio
            snapshot_concordance["portfolio_matches_summary"] = matches
            if not matches:
                issue(issues, "SUMMARY_PORTFOLIO_MISMATCH", "BLOCKER",
                      "Separate portfolio.json differs from summary.portfolio; identify the authoritative snapshot.",
                      [(portfolio.get("source") or f"{DEMO_BASE}/portfolio/balance")],
                      summary_portfolio=summary.get("portfolio"), separate_portfolio=portfolio)
        if probe is not None:
            matches = summary.get("probe") == probe
            snapshot_concordance["probe_matches_summary"] = matches
            if not matches:
                issue(issues, "SUMMARY_PROBE_MISMATCH", "BLOCKER",
                      "Separate probe.json differs from summary.probe; authentication evidence is not concordant.",
                      account_sources, summary_probe=summary.get("probe"), separate_probe=probe)
        comparisons = [
            ("trades_total", len(trades), "SUMMARY_TRADE_COUNT_MISMATCH"),
            ("settled_total", len(raw_settled), "SUMMARY_SETTLED_COUNT_MISMATCH"),
            ("open_total", len(raw_open), "SUMMARY_OPEN_TOTAL_MISMATCH"),
        ]
        for field, actual, code in comparisons:
            if summary.get(field) != actual:
                issue(issues, code, "BLOCKER",
                      f"summary {field}={summary.get(field)!r}; recomputed raw count={actual}.",
                      account_sources, summary_field=field, summary_value=summary.get(field),
                      recomputed_value=actual)
        if dec(summary.get("net_pnl_usd_settled"), "summary net") != raw_net:
            issue(issues, "SUMMARY_NET_PNL_MISMATCH", "BLOCKER",
                  f"summary net={money(dec(summary.get('net_pnl_usd_settled'), 'summary net'))}; "
                  f"raw recorded settled net={money(raw_net)}.", account_sources,
                  summary_value=money(dec(summary.get("net_pnl_usd_settled"), "summary net")),
                  recomputed_value=money(raw_net))
        chain = context["chain"]
        ledger_summary = summary.get("ledger") or {}
        if (ledger_summary.get("entries") != chain["entries"] or
                ledger_summary.get("head") != chain["head"] or
                ledger_summary.get("verifies") is not True):
            issue(issues, "SUMMARY_LEDGER_MISMATCH", "BLOCKER",
                  "Summary ledger count/head/verification differs from recomputation.",
                  account_sources, summary_ledger=ledger_summary, recomputed_chain=chain)
        if (summary.get("probe") or {}).get("auth_ok") is not True:
            issue(issues, "ACCOUNT_AUTHENTICATION_NOT_ESTABLISHED", "BLOCKER",
                  "Latest summary does not establish authenticated account access; local P&L is not account-verified.",
                  account_sources, auth_ok=(summary.get("probe") or {}).get("auth_ok"))
        reconcile_info = (summary.get("run") or {}).get("reconcile") or {}
        if reconcile_info.get("skipped"):
            issue(issues, "ACCOUNT_RECONCILIATION_SKIPPED", "BLOCKER",
                  f"Latest summary skipped account reconciliation: {reconcile_info['skipped']}.",
                  account_sources, skipped=reconcile_info["skipped"])
        summary_ts = iso_parse(summary.get("generated_at"))
        portfolio_ts = iso_parse((portfolio or {}).get("ts"))
        if portfolio and summary_ts and portfolio_ts and portfolio_ts < summary_ts:
            issue(issues, "HISTORICAL_PORTFOLIO_SNAPSHOT", "WARNING",
                  f"Stored portfolio ts={portfolio_ts.isoformat()} predates summary generated_at={summary_ts.isoformat()}; "
                  "it is historical evidence only.", [(portfolio or {}).get("source")],
                  portfolio_ts=(portfolio or {}).get("ts"), summary_generated_at=summary.get("generated_at"))
    else:
        issue(issues, "SUMMARY_NOT_PROVIDED", "WARNING",
              "No summary supplied; account concordance cannot be checked.", account_sources)

    # Positions with no local trade row are separate from zero-fill contradictions.
    traded_tickers = {t.get("ticker") for t in trades if isinstance(t, dict)}
    for ticker, rows in positions.items():
        if ticker not in traded_tickers and any(r["_quantity"] != 0 for r in rows):
            issue(issues, "POSITION_WITHOUT_TRADE_ROW", "BLOCKER",
                  f"Nonzero stored position for {ticker} has no local trade row.",
                  [(portfolio or {}).get("source") or f"{DEMO_BASE}/portfolio/positions", market_url(ticker)],
                  ticker=ticker,
                  position_fp=money(sum((r["_quantity"] for r in rows), Decimal(0))))

    issue(issues, "EXCHANGE_ENDPOINTS_NOT_REFETCHED", "WARNING",
          "This offline run did not independently fetch orders, fills, balance, positions, or market results.")
    issue(issues, "PRE_TIP_PUBLICATION_NOT_VERIFIED", "WARNING",
          "A local hash chain and later Git commit do not independently prove public pre-tip publication.")
    issue(issues, "FEE_PROVENANCE_UNVERIFIED", "WARNING",
          "Recorded fees are used as totals in arithmetic; their exchange/model provenance is not independently verified.")

    classifications = collections.Counter(r["classification"] for r in row_reports)
    issue_counts = collections.Counter(i["code"] for i in issues)
    blockers = [i for i in issues if i["severity"] == "BLOCKER"]
    warnings = [i for i in issues if i["severity"] == "WARNING"]
    largest_winner = max((r["net"] for r in local_settled
                          if r["won"] and r["net"] > 0), default=Decimal(0))
    by_topic: dict[str, dict] = {}
    for row in local_settled:
        topic = str(row.get("topic") or "UNKNOWN")
        bucket = by_topic.setdefault(topic, {"n": 0, "won": 0, "net_pnl_usd": Decimal(0)})
        bucket["n"] += 1
        bucket["won"] += row["won"]
        bucket["net_pnl_usd"] += row["net"]
    serializable_rows = []
    for row in local_settled:
        serializable_rows.append({
            **{k: v for k, v in row.items() if k not in ("quantity", "price", "fee", "net")},
            "quantity": money(row["quantity"]), "price_usd": money(row["price"]),
            "fee_usd": money(row["fee"]), "net_pnl_usd": money(row["net"]),
        })
    report = {
        "schema_version": "1.0",
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "FAIL_CLOSED" if blockers else "LOCAL_ARITHMETIC_ONLY",
        "promotion_allowed": False,
        "account_verified": False,
        "verification_boundary": "Offline local arithmetic only; no independent exchange/account/result fetch.",
        "snapshot_concordance": snapshot_concordance,
        "source_commit": source_commit,
        "input_sha256": input_sha256 or {},
        "chain": context["chain"],
        "coverage": {
            "ledger_rows_total": len(ledger),
            "ledger_rows_by_type": dict(context["types"]),
            "all_ledger_rows_have_known_type": set(context["types"]).issubset(KNOWN_LEDGER_TYPES),
            "trade_rows_total": len(trades),
            "trade_rows_classified": len(row_reports),
            "all_trade_rows_classified": len(row_reports) == len(trades) and sum(classifications.values()) == len(trades),
            "classifications": dict(sorted(classifications.items())),
            "raw_settled_rows": len(raw_settled),
            "raw_open_rows_including_resting": len(raw_open),
            "local_settled_rows": len(local_settled),
            "blockers": len(blockers),
            "warnings": len(warnings),
            "issues_by_code": dict(sorted(issue_counts.items())),
        },
        "local_settled_arithmetic": {
            "note": "Internally consistent local rows only; not account-verified performance or evidence of profit.",
            "n": len(local_settled),
            "contracts": money(local_quantity),
            "won": sum(r["won"] for r in local_settled),
            "recorded_fees_usd": money(local_fees),
            "net_pnl_usd": money(local_net),
            "largest_positive_net_winner_usd": money(largest_winner) if local_settled else None,
            "excluding_largest_winner_usd": money(local_net - largest_winner) if local_settled else None,
            "raw_recorded_settled_net_usd": money(raw_net),
            "by_topic": {k: {"n": v["n"], "won": v["won"], "net_pnl_usd": money(v["net_pnl_usd"])}
                         for k, v in sorted(by_topic.items())},
            "rows": serializable_rows,
        },
        "trade_rows": row_reports,
        "issues": issues,
        "required_evidence": [
            "Authenticated, paginated raw orders and every individual fill with order_id/trade_id, quantity, price and actual fee.",
            "Raw market-result responses with retrieval timestamps and payload hashes for each settlement.",
            "Independent public commitment timestamps proving each pick existed before order placement and tip/close.",
            "Current balance/positions reconciled to all local and exchange-side orders, including resting and partial fills.",
            "A rotated credential stored only in an approved secret manager; the chat-exposed key must not be used.",
            "Held-out chronological samples and uncertainty/multiple-testing gates before any strategy promotion.",
        ],
    }
    return report


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text())


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _read_fills(path: Path | None) -> list[dict] | None:
    if path is None:
        return None
    if path.suffix == ".jsonl":
        return _read_jsonl(path)
    value = _read_json(path)
    if isinstance(value, dict):
        value = value.get("fills") or value.get("trades") or value.get("market_trades")
    require(isinstance(value, list), "fills JSON must be a list or contain fills/trades/market_trades")
    return value


def build_markdown(report: dict, *, output_json: str | None = None,
                   output_href: str | None = None) -> str:
    """Render a source-linked human review report from the JSON report only."""
    coverage = report["coverage"]
    local = report["local_settled_arithmetic"]
    commit = report.get("source_commit")
    lines = [
        f"# Demo reconciliation — {report['status'].replace('_', ' ')}",
        "",
        "> **Not account-verified performance and not evidence of profitability.** "
        "This offline reconciler placed no orders and did not fetch Kalshi or sports endpoints. "
        "URLs below are manual-review pointers, not claims of fresh official verification.",
        "",
    ]
    lines += [f"Report generated at `{report['generated_at']}` (local report time). "
              "Input hashes below identify the exact bytes; the commit is the declared source snapshot.", ""]
    if commit:
        lines += [f"Declared input snapshot: [`{commit[:12]}`]({GITHUB_REPO}/tree/{commit}/data/demo).", ""]
    if output_json:
        lines += [f"Full row-level evidence: [`{output_json}`]({output_href or output_json}).", ""]
    if report.get("input_sha256"):
        lines += [
            "## Input integrity",
            "",
            "| Input | SHA-256 | Evidence / manual review |",
            "|---|---|---|",
        ]
        for name, digest in sorted(report["input_sha256"].items()):
            if commit and name in {"ledger.jsonl", "trades.jsonl", "portfolio.json", "summary.json", "probe.json"}:
                evidence = f"[committed file]({GITHUB_REPO}/blob/{commit}/data/demo/{name})"
            elif "fill" in name.lower():
                evidence = f"[supplied fill evidence]({DEMO_BASE}/portfolio/fills)"
            else:
                evidence = f"[repository]({GITHUB_REPO})"
            lines.append(f"| `{name}` | `{digest}` | {evidence} |")
        lines.append("")
    lines += [
        "## Decision",
        "",
        f"**{report['status']}**; promotion allowed: **{str(report['promotion_allowed']).lower()}**; "
        f"account verified: **{str(report['account_verified']).lower()}**. "
        f"The report contains **{coverage['blockers']} blockers** and **{coverage['warnings']} warnings**.",
        "",
        f"The hash chain recomputes for **{report['chain']['entries']} entries** with head "
        f"`{report['chain']['head']}`. This proves internal chain consistency only; it does not prove "
        "exchange execution, actual fees, official settlement, or independent pre-tip publication.",
        "",
        "## Coverage and concordance",
        "",
        "| Measure | Recomputed value | Committed evidence | Official manual-review endpoint |",
        "|---|---:|---|---|",
    ]
    ledger_link = f"{GITHUB_REPO}/blob/{commit}/data/demo/ledger.jsonl" if commit else f"{GITHUB_REPO}/blob/main/data/demo/ledger.jsonl"
    trades_link = f"{GITHUB_REPO}/blob/{commit}/data/demo/trades.jsonl" if commit else f"{GITHUB_REPO}/blob/main/data/demo/trades.jsonl"
    summary_link = f"{GITHUB_REPO}/blob/{commit}/data/demo/summary.json" if commit else f"{GITHUB_REPO}/blob/main/data/demo/summary.json"
    portfolio_link = f"{GITHUB_REPO}/blob/{commit}/data/demo/portfolio.json" if commit else f"{GITHUB_REPO}/blob/main/data/demo/portfolio.json"
    probe_link = f"{GITHUB_REPO}/blob/{commit}/data/demo/probe.json" if commit else f"{GITHUB_REPO}/blob/main/data/demo/probe.json"
    rows = [
        ("Ledger entries", coverage["ledger_rows_total"], ledger_link, f"{DEMO_BASE}/markets"),
        ("Trade rows classified", f"{coverage['trade_rows_classified']}/{coverage['trade_rows_total']}", trades_link, f"{DEMO_BASE}/portfolio/orders"),
        ("Raw settled rows", coverage["raw_settled_rows"], summary_link, f"{DEMO_BASE}/portfolio/fills"),
        ("Locally consistent settled arithmetic", coverage["local_settled_rows"], trades_link, f"{DEMO_BASE}/portfolio/fills"),
        ("Raw open rows including resting", coverage["raw_open_rows_including_resting"], summary_link, f"{DEMO_BASE}/portfolio/orders"),
        ("Executed orders marked no_fill", coverage["issues_by_code"].get("EXECUTED_ORDER_MARKED_NO_FILL", 0), trades_link, f"{DEMO_BASE}/portfolio/fills"),
        ("Executed orders marked resting", coverage["issues_by_code"].get("EXECUTED_ORDER_MARKED_RESTING", 0), trades_link, f"{DEMO_BASE}/portfolio/orders"),
        ("Zero-fill rows with nonzero stored position", coverage["issues_by_code"].get("POSITION_WITH_ZERO_RECORDED_FILL", 0), portfolio_link, f"{DEMO_BASE}/portfolio/positions"),
        ("Summary open-total mismatches", coverage["issues_by_code"].get("SUMMARY_OPEN_TOTAL_MISMATCH", 0), summary_link, f"{DEMO_BASE}/portfolio/orders"),
    ]
    for label, value, evidence, official in rows:
        lines.append(f"| {label} | {value} | [artifact]({evidence}) | [manual review]({official}) |")
    for key, label, evidence, official in (
        ("portfolio_matches_summary", "Separate portfolio matches summary", portfolio_link,
         f"{DEMO_BASE}/portfolio/balance"),
        ("probe_matches_summary", "Separate probe matches summary", probe_link,
         f"{DEMO_BASE}/portfolio/balance"),
    ):
        value = report.get("snapshot_concordance", {}).get(key)
        rendered = "not supplied" if value is None else str(value).lower()
        lines.append(f"| {label} | {rendered} | [artifact]({evidence}) | [manual review]({official}) |")
    excluded = coverage["trade_rows_total"] - coverage["local_settled_rows"]
    lines += [
        "",
        f"**Included in local settled arithmetic: {coverage['local_settled_rows']} rows. "
        f"Excluded: {excluded} rows.** Exclusions remain visible below and in the row-level JSON; "
        "exclusion is not proof that no trade occurred.",
        "",
        "| Classification | Rows | Included in local arithmetic |",
        "|---|---:|---:|",
    ]
    for classification, count in coverage["classifications"].items():
        included = count if classification == "LOCAL_SETTLED_ARITHMETIC" else 0
        lines.append(f"| `{classification}` | {count} | {included} |")
    lines += [
        "",
        "Every trade row is classified in the JSON. Rejected, dry-run, open, adopted, no-fill, "
        "malformed, and contradictory rows are explicitly excluded from the local settled subset "
        "when their evidence is insufficient; none disappears silently.",
        "",
        "## Locally consistent settled arithmetic only",
        "",
        f"Recorded net: **{usd(local['net_pnl_usd'])}** across **{local['n']}** rows and "
        f"**{local['contracts']}** contracts; recorded fees: **{usd(local['recorded_fees_usd'])}**. "
        f"Largest positive-net winner: **{usd(local.get('largest_positive_net_winner_usd'))}**. "
        f"Excluding that row: **{usd(local['excluding_largest_winner_usd'])}**. "
        "These are recomputed recorded values, not expected returns or authenticated account P&L.",
        "",
        "| Row | Market | Side → result | Contracts | Recorded price | Recorded fee | Recomputed net | Price / result manual review |",
        "|---:|---|---|---:|---:|---:|---:|---|",
    ]
    if local["rows"]:
        for row in local["rows"]:
            lines.append(
                f"| {row['trade_row']} | `{row['ticker']}` | {row['side']} → {row['result']} | "
                f"{row['quantity']} | {usd(row['price_usd'])} | {usd(row['fee_usd'])} | {usd(row['net_pnl_usd'])} | "
                f"[market]({row['market_source']}) · [result]({row['settlement_source']}) |"
            )
    else:
        lines.append(f"| — | No locally consistent settled rows | — | — | — | — | — | [fills]({DEMO_BASE}/portfolio/fills) |")
    lines += [
        "",
        "### By topic — local arithmetic only",
        "",
        f"Source: [committed trades]({trades_link}); these are not authenticated account results.",
        "",
        "| Topic | Rows | Wins | Net |",
        "|---|---:|---:|---:|",
    ]
    for topic, values in local["by_topic"].items():
        lines.append(f"| `{topic}` | {values['n']} | {values['won']} | {usd(values['net_pnl_usd'])} |")
    if not local["by_topic"]:
        lines.append("| — | 0 | 0 | — |")
    lines += [
        "",
        "Price is the recorded quote unless independent fill evidence is explicitly present. "
        "Fees are subtracted once as recorded totals; contract quantity multiplies price and payout. "
        "The fee model/actual-fee provenance and result payloads remain unverified.",
        "",
        "## Findings requiring remediation",
        "",
        "| Code | Severity | Count | Example | Source for manual review |",
        "|---|---|---:|---|---|",
    ]
    grouped: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
    for item in report["issues"]:
        grouped[(item["code"], item["severity"])].append(item)
    for (code, severity), items in sorted(grouped.items()):
        first = items[0]
        example = first.get("ticker") or first.get("order_id") or first.get("pick_hash") or first.get("summary_field") or "global"
        source = next((s for s in first.get("sources", []) if official_url(s)), f"{DEMO_BASE}/portfolio/orders")
        lines.append(f"| `{code}` | {severity} | {len(items)} | `{example}` | [manual review]({source}) |")
    lines += [
        "",
        "## Questions that must be answered before any decision",
        "",
    ]
    for index, text in enumerate(report["required_evidence"], 1):
        lines.append(f"{index}. {text}")
    lines += [
        "",
        "## Suggested changes for owner review",
        "",
        "1. **Demo-runner owner:** stop treating an `executed` adoption as a zero-fill resting order; "
        "fetch and reconcile every fill before no-fill/resting/settled classification. Preserve actual "
        "quantity, VWAP, remaining count, and actual fee rather than inferring them. "
        f"[Code for review]({GITHUB_REPO}/blob/main/scripts/demo_trade_run.py).",
        "2. **Demo-runner owner:** make settlement quantity-aware, reject settlement with nonzero "
        "remaining contracts absent cancellation evidence, and include resting orders in open totals. "
        f"[Official orders manual review]({DEMO_BASE}/portfolio/orders) · "
        f"[Official fills manual review]({DEMO_BASE}/portfolio/fills).",
        "3. **Integration owner:** publish this report and its row-level JSON on Flagged for Review; "
        "shared navigation/generated surfaces were deliberately not edited in this handoff.",
        "4. **Account owner:** rotate the exposed credential and supply authenticated raw evidence "
        "through an approved secret/evidence channel before any performance or strategy-promotion claim.",
        "",
        "## Connected-tool and verification limitations",
        "",
        "- GitHub and repository-local artifacts only for this handoff. Supabase, Vercel, Linear, "
        "Notion, Google Docs/Drive/Sheets/Slides were not called; no sync or connector write is claimed.",
        "- No external official page was fetched in this run. Committed `OBSERVED` labels are source "
        "labels, not this reconciler's verification. Blank/unavailable account evidence remains unverified.",
        "- The chat-exposed private key was not read, reproduced, stored, or used. Rotate it before any "
        "future account work and use only an approved secret manager.",
        "- Original stale PR: [#140](https://github.com/itchywonton558-del/Zencoryx3/pull/140). "
        "This report supersedes its single-contract-only, silent-exclusion approach under the recorded handoff.",
        "",
        "## Reproduce",
        "",
        "```bash",
        "python scripts/demo_reconcile.py --audit-only \\",
        f"  --output {output_json or 'data/review/84129a8f/reconciliation.json'} \\",
        "  --markdown reports/demo-reconciliation.md" + (f" \\{chr(10)}  --commit {commit}" if commit else ""),
        "```",
        "",
        "Omit `--audit-only` for strict automation: any blocker **or missing account verification** "
        "returns exit code 2. A zero exit code in audit-only mode means the evidence was written, "
        "**not** that reconciliation passed.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--fills", type=Path, help="Optional independent fills JSON/JSONL evidence")
    parser.add_argument("--output", type=Path, help="Write the full JSON report")
    parser.add_argument("--markdown", type=Path, help="Write the source-linked Markdown report")
    parser.add_argument("--commit", help="Git commit containing the input snapshot, for permalinks")
    parser.add_argument("--audit-only", action="store_true",
                        help="Write/print findings and return 0 even when blockers exist; never means PASS")
    args = parser.parse_args(argv)
    try:
        ledger_path = args.data_dir / "ledger.jsonl"
        trades_path = args.data_dir / "trades.jsonl"
        portfolio_path = args.data_dir / "portfolio.json"
        summary_path = args.data_dir / "summary.json"
        probe_path = args.data_dir / "probe.json"
        ledger = _read_jsonl(ledger_path)
        trades = _read_jsonl(trades_path)
        portfolio = _read_json(portfolio_path) if portfolio_path.exists() else None
        summary = _read_json(summary_path) if summary_path.exists() else None
        probe = _read_json(probe_path) if probe_path.exists() else None
        fills = _read_fills(args.fills)
        paths = {"ledger.jsonl": ledger_path, "trades.jsonl": trades_path}
        if portfolio is not None:
            paths["portfolio.json"] = portfolio_path
        if summary is not None:
            paths["summary.json"] = summary_path
        if probe is not None:
            paths["probe.json"] = probe_path
        if args.fills:
            paths[args.fills.name] = args.fills
        hashes = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()}
        report = reconcile(ledger, trades, portfolio=portfolio, summary=summary, probe=probe,
                           fills=fills, source_commit=args.commit, input_sha256=hashes)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        if args.markdown:
            args.markdown.parent.mkdir(parents=True, exist_ok=True)
            output_name = str(args.output) if args.output else None
            output_href = (os.path.relpath(args.output, start=args.markdown.parent)
                           if args.output else None)
            args.markdown.write_text(build_markdown(
                report, output_json=output_name, output_href=output_href))
        print(json.dumps({
            "status": report["status"],
            "promotion_allowed": report["promotion_allowed"],
            "account_verified": report["account_verified"],
            "snapshot_concordance": report["snapshot_concordance"],
            "coverage": report["coverage"],
            "local_settled_arithmetic": {
                k: v for k, v in report["local_settled_arithmetic"].items() if k != "rows"
            },
            "audit_only": bool(args.audit_only),
            "output": str(args.output) if args.output else None,
            "markdown": str(args.markdown) if args.markdown else None,
        }, indent=2, sort_keys=True))
        account_pass = report["account_verified"] and report["coverage"]["blockers"] == 0
        return 0 if args.audit_only or account_pass else 2
    except (ReconciliationError, OSError, json.JSONDecodeError) as exc:
        print(f"RECONCILIATION ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
