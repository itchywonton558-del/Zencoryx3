"""Offline binary-contract paper simulator. It never calls an exchange API."""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from typing import Any, Mapping

from src.evidence_engine import is_official_https_url, parse_utc


def _canonical_hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class PaperSimulator:
    """In-memory paper portfolio with explicit price, fee, source, and result gates.

    This simulator is not the Kalshi demo account. A caller must persist its
    sealed orders and verified settlements in the separate ledger format.
    """

    def __init__(self, initial_cash: float, max_risk_fraction: float = 0.01, kelly_fraction: float = 0.25):
        if not math.isfinite(initial_cash) or initial_cash <= 0:
            raise ValueError("Initial paper cash must be positive and finite")
        if not 0 < max_risk_fraction <= 1 or not 0 <= kelly_fraction <= 1:
            raise ValueError("Risk fractions must be in valid ranges")
        self.initial_cash = float(initial_cash)
        self.cash = float(initial_cash)
        self.max_risk_fraction = float(max_risk_fraction)
        self.kelly_fraction = float(kelly_fraction)
        self.orders: dict[str, dict[str, Any]] = {}
        self.settlements: list[dict[str, Any]] = []
        self.realized_pnl = 0.0

    def submit(self, candidate: Mapping[str, Any], now_utc: datetime | None = None) -> dict[str, Any]:
        """Create a simulated order only when every pre-trade input is valid."""
        now = now_utc or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError("Simulation time must be timezone-aware")
        if candidate.get("publication_gate_passed") is not True:
            raise ValueError("Candidate did not pass the strategy publication gate")
        if candidate.get("strategy_registration_status") != "locked_pre_bet":
            raise ValueError("A locked pre-bet registration is required")
        registration_hash = candidate.get("registration_sha256")
        if not isinstance(registration_hash, str) or len(registration_hash) != 64:
            raise ValueError("A strategy-registration SHA-256 is required")
        try:
            int(registration_hash, 16)
        except ValueError as exc:
            raise ValueError("Registration hash must be hexadecimal") from exc

        ticker = candidate.get("market_ticker")
        side = candidate.get("side")
        if not isinstance(ticker, str) or not ticker.strip() or side not in {"yes", "no"}:
            raise ValueError("Market ticker and YES/NO side are required")
        order_id = str(candidate.get("paper_order_id") or _canonical_hash({
            "ticker": ticker, "side": side, "published_at_utc": candidate.get("published_at_utc"),
            "registration_sha256": registration_hash,
        }))
        if order_id in self.orders:
            raise ValueError("Duplicate paper order ID")

        published = parse_utc(candidate.get("published_at_utc"))
        close_time = parse_utc(candidate.get("market_close_time_utc"))
        if published is None or close_time is None or published >= close_time or now.astimezone(timezone.utc) >= close_time:
            raise ValueError("Order must be priced and simulated before the market close time")
        if candidate.get("market_status") != "open":
            raise ValueError("Market must be explicitly open")

        source_records = candidate.get("source_records")
        if not isinstance(source_records, list) or not source_records:
            raise ValueError("At least one verified source record is required")
        for record in source_records:
            if not isinstance(record, Mapping) or record.get("verified_official") is not True:
                raise ValueError("Every source must be explicitly verified before paper simulation")
            if not is_official_https_url(str(record.get("url", ""))):
                raise ValueError("Every source must use an official HTTPS domain")
            retrieved = parse_utc(record.get("retrieved_at_utc"))
            if retrieved is None or retrieved >= published:
                raise ValueError("Source retrieval must be timestamped before the pick is published")
            source_hash = record.get("sha256")
            if not isinstance(source_hash, str) or len(source_hash) != 64:
                raise ValueError("Every source needs a SHA-256 hash")
            try:
                int(source_hash, 16)
            except ValueError as exc:
                raise ValueError("Source hash must be hexadecimal") from exc

        market_rule_url = candidate.get("market_rule_url")
        if not isinstance(market_rule_url, str) or not is_official_https_url(market_rule_url):
            raise ValueError("Exact market settlement rule URL is required")
        if not any(record.get("url") == market_rule_url for record in source_records):
            raise ValueError("The exact market-rule page must be included in the source records")
        probability_yes = float(candidate.get("probability_yes"))
        price = float(candidate.get("price_dollars"))
        fee = float(candidate.get("fee_per_contract"))
        if not all(math.isfinite(value) for value in (probability_yes, price, fee)):
            raise ValueError("Probability, price, and fee must be finite")
        if not 0.0 <= probability_yes <= 1.0 or not 0.0 < price < 1.0 or fee < 0.0:
            raise ValueError("Invalid binary-contract probability, price, or fee")
        probability_side = probability_yes if side == "yes" else 1.0 - probability_yes
        edge_per_contract = probability_side - price - fee
        if edge_per_contract <= 0.0:
            raise ValueError("No positive edge remains after the provided fee")

        # Conservative binary-contract Kelly sizing, with the paper loss capped.
        win_profit = 1.0 - price - fee
        cost = price + fee
        if win_profit <= 0 or cost <= 0:
            raise ValueError("Contract price/fee leaves no valid payoff")
        net_odds = win_profit / cost
        full_kelly = (probability_side * net_odds - (1.0 - probability_side)) / net_odds
        if full_kelly <= 0:
            raise ValueError("Kelly stake is non-positive")
        risk_budget = self.cash * self.max_risk_fraction
        kelly_budget = self.cash * full_kelly * self.kelly_fraction
        budget = min(risk_budget, kelly_budget)
        quantity = int(math.floor(budget / cost))
        if quantity < 1:
            raise ValueError("Risk-capped stake is below one contract")
        total_cost = quantity * cost
        if total_cost > self.cash + 1e-9:
            raise ValueError("Insufficient paper cash")

        order = {
            "schema_version": 1,
            "paper_only": True,
            "actual_order_sent": False,
            "order_id": order_id,
            "market_ticker": ticker,
            "side": side,
            "contracts": quantity,
            "entry_price_dollars": price,
            "fee_per_contract": fee,
            "entry_cost_dollars": total_cost,
            "probability_side": probability_side,
            "edge_per_contract_after_fee": edge_per_contract,
            "published_at_utc": published.isoformat().replace("+00:00", "Z"),
            "market_close_time_utc": close_time.isoformat().replace("+00:00", "Z"),
            "registration_sha256": registration_hash.lower(),
            "market_rule_url": market_rule_url,
            "source_records": [dict(item) for item in source_records],
            "status": "open",
        }
        order["paper_pick_sha256"] = _canonical_hash(order)
        self.cash -= total_cost
        self.orders[order_id] = order
        return dict(order)

    def settle(self, order_id: str, *, outcome: str, official_source_url: str,
               source_sha256: str, source_retrieved_at_utc: str,
               settled_at_utc: str, final_verified: bool) -> dict[str, Any]:
        """Settle only from an explicitly final, source-hashed YES/NO/void result."""
        if order_id not in self.orders:
            raise ValueError("Unknown paper order")
        order = self.orders[order_id]
        if order["status"] != "open":
            raise ValueError("Paper order is already settled")
        if final_verified is not True:
            raise ValueError("Official final resolution has not been verified")
        if outcome not in {"yes", "no", "void"}:
            raise ValueError("Outcome must be yes, no, or void")
        if not is_official_https_url(official_source_url):
            raise ValueError("Settlement source must be on an official HTTPS domain")
        if not isinstance(source_sha256, str) or len(source_sha256) != 64:
            raise ValueError("Settlement source SHA-256 is required")
        try:
            int(source_sha256, 16)
        except ValueError as exc:
            raise ValueError("Settlement source hash must be hexadecimal") from exc
        retrieved = parse_utc(source_retrieved_at_utc)
        settled = parse_utc(settled_at_utc)
        close_time = parse_utc(order.get("market_close_time_utc"))
        if retrieved is None or settled is None or settled < retrieved or close_time is None or settled < close_time:
            raise ValueError("Settlement must follow the market close and the official source retrieval")

        cost = float(order["entry_cost_dollars"])
        if outcome == "void":
            payout = cost
            pnl = 0.0
        else:
            won = (order["side"] == outcome)
            payout = float(order["contracts"]) if won else 0.0
            pnl = payout - cost
        self.cash += payout
        self.realized_pnl += pnl
        order["status"] = "settled"
        settlement = {
            "schema_version": 1,
            "paper_only": True,
            "order_id": order_id,
            "paper_pick_sha256": order["paper_pick_sha256"],
            "outcome": outcome,
            "contracts_paid": payout,
            "pnl_dollars": pnl,
            "official_source_url": official_source_url,
            "source_sha256": source_sha256.lower(),
            "source_retrieved_at_utc": retrieved.isoformat().replace("+00:00", "Z"),
            "settled_at_utc": settled.isoformat().replace("+00:00", "Z"),
            "final_verified": True,
        }
        settlement["settlement_sha256"] = _canonical_hash(settlement)
        self.settlements.append(settlement)
        return dict(settlement)

    def summary(self) -> dict[str, Any]:
        open_orders = [order for order in self.orders.values() if order["status"] == "open"]
        return {
            "paper_only": True,
            "actual_orders_sent": 0,
            "initial_cash": self.initial_cash,
            "cash": self.cash,
            "realized_pnl": self.realized_pnl,
            "open_order_count": len(open_orders),
            "settled_order_count": len(self.settlements),
        }
