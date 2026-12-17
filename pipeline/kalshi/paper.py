"""Paper-trading engine (Kalshi demo semantics, simulated fills).

What this does, precisely:

* Takes a quote (price + size resting at that price), a side (YES/NO) and a size, and either
  fills, partially fills against the quoted size, or rejects — never fills more contracts than
  the quote says are available. That is the discipline the live demo account needs, applied
  here so the same code path works when ``--live`` is used on a host with internet egress.
* Charges the documented-but-unverified fee schedule (see ``fees.py``) and keeps a
  fee-sensitivity line so a fee change does not silently invert a "profitable" result.
* Settles only against a VERIFIED resolution, and books the payout as YES→1, NO→0.
* Tags every trade with a strategy id, category, league and market type, so performance can be
  cut by category later (the "categorise trades and build strategies from the type of trade"
  requirement).
* Persists to JSON, so the site can render state without a database.

The engine deliberately has no concept of a "sure thing": every number it publishes is
either measured from its own trade log or absent.
"""

from __future__ import annotations

import json
import math
import os
import uuid
from dataclasses import dataclass, asdict, field
from typing import Any, Iterable

from ..core.provenance import (FRESHNESS_HOURS, SIMULATED, VERIFIED, Cell, Source,
                               freshness_gate, iso, provenance_gate, utcnow)
from ..core.stats import luck_z
from .fees import fee_per_contract, trade_fee_usd

DEFAULT_BANKROLL = 1000.0


@dataclass
class Trade:
    trade_id: str
    ts: str
    ticker: str
    event_ticker: str
    league: str
    market_type: str           # "moneyline" | "spread" | "total" | "player_prop" | "parlay"
    side: str                  # "YES" | "NO"
    price: float               # dollars paid per contract
    contracts: int
    fee: float
    strategy_id: str
    category: str
    quote_size: int | None = None
    partial: bool = False
    state: str = "open"        # open | won | lost | void
    payout: float = 0.0
    settled_at: str | None = None
    model_prob: float | None = None
    seal_hash: str | None = None
    settlement_data_class: str | None = None  # VERIFIED | SIMULATED
    settlement_evidence: dict[str, Any] | None = None
    notes: str = ""

    @property
    def cost(self) -> float:
        return self.price * self.contracts

    def pnl(self) -> float:
        if self.state == "open":
            return 0.0
        return round(self.payout - self.cost - self.fee, 6)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["cost"] = round(self.cost, 6)
        d["pnl"] = self.pnl()
        return d


@dataclass
class PaperAccount:
    starting_cash: float = DEFAULT_BANKROLL
    cash: float | None = None          # defaults to starting_cash

    trades: list[Trade] = field(default_factory=list)
    realized: float = 0.0
    fee_coefficient: float = 0.07
    ledger_entries: int = 0

    def __post_init__(self) -> None:
        if not math.isfinite(self.starting_cash) or self.starting_cash < 0:
            raise ValueError("starting_cash must be finite and non-negative")
        if self.cash is None:
            self.cash = self.starting_cash
        elif not math.isfinite(self.cash) or self.cash < 0:
            raise ValueError("cash must be finite and non-negative")
        if not math.isfinite(self.fee_coefficient) or self.fee_coefficient < 0:
            raise ValueError("fee_coefficient must be finite and non-negative")

    # ---- io ---------------------------------------------------------------------------
    @classmethod
    def load(cls, path: str) -> "PaperAccount":
        if not os.path.exists(path):
            return cls()
        raw = json.load(open(path, encoding="utf-8"))
        acct = cls(starting_cash=raw.get("starting_cash", DEFAULT_BANKROLL),
                   cash=raw.get("cash", DEFAULT_BANKROLL),
                   realized=raw.get("realized", 0.0),
                   fee_coefficient=raw.get("fee_coefficient", 0.07),
                   ledger_entries=raw.get("ledger_entries", 0))
        fields = set(Trade.__dataclass_fields__)
        acct.trades = [Trade(**{k: v for k, v in t.items() if k in fields})
                       for t in raw.get("trades", [])]
        return acct

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        json.dump(self.to_dict(), open(path, "w", encoding="utf-8"), indent=2, sort_keys=True)

    # ---- orders -----------------------------------------------------------------------
    def buy(self, *, ticker: str, event_ticker: str, league: str, market_type: str,
            side: str, price: float, contracts: int, strategy_id: str, category: str,
            quote_size: int | None = None, model_prob: float | None = None,
            seal_hash: str | None = None, ts: str | None = None) -> dict[str, Any]:
        side = side.upper()
        if side not in ("YES", "NO"):
            raise ValueError("side must be YES or NO")
        if (not isinstance(price, (int, float)) or isinstance(price, bool)
                or not math.isfinite(price) or not 0.01 <= price <= 0.99):
            raise ValueError("price must be finite and inside 0.01..0.99 dollars")
        if not isinstance(contracts, int) or isinstance(contracts, bool) or contracts <= 0:
            raise ValueError("contracts must be a positive integer")
        if (model_prob is not None and
                (not isinstance(model_prob, (int, float)) or isinstance(model_prob, bool)
                 or not math.isfinite(model_prob) or not 0 <= model_prob <= 1)):
            raise ValueError("model_prob must be finite and inside 0..1")
        if quote_size is not None and (not isinstance(quote_size, int)
                                       or isinstance(quote_size, bool) or quote_size < 0):
            raise ValueError("quote_size must be a non-negative integer")

        filled, partial = contracts, False
        if quote_size is not None:
            filled = min(contracts, max(quote_size, 0))
            partial = filled < contracts
        if filled <= 0:
            return {"filled": 0, "reason": "no size available at the quoted price",
                    "partial": False}

        fee = trade_fee_usd(filled, price, self.fee_coefficient)
        cost = price * filled
        if cost + fee > self.cash:
            # Find the largest size affordable after fees. The fee is rounded and therefore
            # cannot safely be approximated by dividing cash by price.
            lo, hi = 0, filled
            while lo < hi:
                mid = (lo + hi + 1) // 2
                mid_total = mid * price + trade_fee_usd(mid, price, self.fee_coefficient)
                if mid_total <= self.cash:
                    lo = mid
                else:
                    hi = mid - 1
            filled = lo
            partial = True
            if filled <= 0:
                return {"filled": 0, "reason": "insufficient cash after fees", "partial": False}
            fee = trade_fee_usd(filled, price, self.fee_coefficient)
            cost = price * filled

        t = Trade(
            trade_id=f"t-{uuid.uuid4().hex[:10]}", ts=ts or iso(utcnow()) or "",
            ticker=ticker, event_ticker=event_ticker, league=league,
            market_type=market_type, side=side, price=round(price, 4), contracts=filled,
            fee=round(fee, 4), strategy_id=strategy_id, category=category,
            quote_size=quote_size, partial=partial, model_prob=model_prob,
            seal_hash=seal_hash,
            notes="" if not partial else "partial fill: size-limited",
        )
        self.cash -= cost + fee
        self.trades.append(t)
        return {"filled": filled, "partial": partial, "fee": round(fee, 4),
                "cash_after": round(self.cash, 4), "trade_id": t.trade_id}

    def settle_trade(self, trade_id: str, resolution: str,
                     verified_cells: dict[str, Cell] | None = None,
                     sources: dict[str, Source] | None = None,
                     ts: str | None = None, *,
                     allow_simulated: bool = False) -> dict[str, Any]:
        """Settle with live provenance, or explicitly mark a synthetic simulation.

        Production settlement requires VERIFIED cells backed by live Source records. The
        simulation bypass is intentionally explicit and is recorded on the trade so these
        outcomes cannot be confused with verified account performance.
        """
        if resolution not in {"YES", "NO", "VOID"}:
            return {"settled": False, "reason": "resolution must be YES, NO or VOID"}
        if allow_simulated:
            data_class = SIMULATED
            evidence = {"resolution": resolution, "note": "explicit synthetic settlement"}
        else:
            if not verified_cells:
                return {"settled": False, "reason": "verified settlement evidence is required"}
            if not sources:
                return {"settled": False, "reason": "live source registry is required"}
            check = provenance_gate(verified_cells, sources)
            if not check.passed:
                return {"settled": False,
                        "reason": "settlement provenance rejected: " + "; ".join(check.reasons)}
            outcome = verified_cells.get("market_resolution")
            if outcome is None or str(outcome.value).upper() != resolution:
                return {"settled": False,
                        "reason": "verified market_resolution cell must match the requested result"}
            data_class = VERIFIED
            used_ids = sorted({c.source_id for c in verified_cells.values() if c.source_id})
            stale = []
            for sid in used_ids:
                source = sources[sid]
                if source.dataset not in FRESHNESS_HOURS:
                    stale.append(f"{sid}: no registered freshness window for {source.dataset!r}")
                    continue
                freshness = freshness_gate(source.dataset, source)
                age = source.age_hours()
                if not freshness.passed:
                    stale.append(f"{sid}: " + "; ".join(freshness.reasons))
                elif age is not None and age < 0:
                    stale.append(f"{sid}: retrieval timestamp is in the future")
            if stale:
                return {"settled": False,
                        "reason": "settlement source freshness rejected: " + " | ".join(stale)}
            evidence = {
                "resolution": resolution,
                "cells": {k: c.to_dict() for k, c in sorted(verified_cells.items())},
                "sources": {sid: sources[sid].to_dict() for sid in used_ids},
            }
        t = next((x for x in self.trades if x.trade_id == trade_id), None)
        if t is None:
            return {"settled": False, "reason": "unknown trade_id"}
        if t.state != "open":
            return {"settled": False, "reason": f"already {t.state}"}

        if resolution == "VOID":
            t.state = "void"
            t.payout = t.cost
        else:
            win = (resolution == "YES" and t.side == "YES") or \
                  (resolution == "NO" and t.side == "NO")
            t.state = "won" if win else "lost"
            t.payout = float(t.contracts) if win else 0.0
        t.settled_at = ts or iso(utcnow())
        t.settlement_data_class = data_class
        t.settlement_evidence = evidence
        self.cash += t.payout
        self.realized += t.pnl()
        return {"settled": True, "state": t.state, "payout": t.payout,
                "pnl": t.pnl(), "data_class": data_class}

    def settle_event(self, event_ticker: str, resolution: str,
                     verified_cells: dict[str, Cell] | None = None,
                     sources: dict[str, Source] | None = None, *,
                     allow_simulated: bool = False) -> dict[str, Any]:
        rows = [self.settle_trade(t.trade_id, resolution, verified_cells, sources,
                                  allow_simulated=allow_simulated)
                for t in self.trades if t.event_ticker == event_ticker and t.state == "open"]
        return {"event_ticker": event_ticker, "resolution": resolution,
                "trades": rows,
                "settled": sum(1 for r in rows if r.get("settled"))}

    # ---- analytics --------------------------------------------------------------------
    def open_trades(self) -> list[Trade]:
        return [t for t in self.trades if t.state == "open"]

    def closed_trades(self) -> list[Trade]:
        return [t for t in self.trades if t.state in ("won", "lost", "void")]

    def equity(self, marks: dict[str, float] | None = None) -> float:
        marks = marks or {}
        mtm = 0.0
        for t in self.open_trades():
            px = marks.get(t.ticker, t.price)
            mtm += px * t.contracts
        return round(self.cash + mtm, 4)

    def luck(self) -> dict[str, float]:
        graded = [t for t in self.closed_trades() if t.state in ("won", "lost")]
        probs, wins = [], 0
        for t in graded:
            p = t.model_prob if t.model_prob is not None else t.price
            probs.append(p if t.side == "YES" else 1 - p)
            wins += 1 if t.state == "won" else 0
        return luck_z(wins, probs)

    def by(self, key: str) -> list[dict[str, Any]]:
        buckets: dict[str, list[Trade]] = {}
        for t in self.trades:
            buckets.setdefault(str(getattr(t, key)), []).append(t)
        rows = []
        for k, ts in sorted(buckets.items()):
            closed = [t for t in ts if t.state in ("won", "lost")]
            staked = sum(t.cost for t in ts)
            ret = sum(t.payout for t in ts)
            rows.append({
                key: k, "trades": len(ts), "graded": len(closed),
                "wins": sum(1 for t in closed if t.state == "won"),
                "staked": round(staked, 2), "returned": round(ret, 2),
                "fees": round(sum(t.fee for t in ts), 2),
                "pnl": round(sum(t.pnl() for t in ts), 2),
                "roi": round((ret - staked) / staked, 4) if staked else None,
                "win_rate": round(sum(1 for t in closed if t.state == "won") / len(closed), 4)
                if closed else None,
            })
        return rows

    def report(self, marks: dict[str, float] | None = None) -> dict[str, Any]:
        graded = [t for t in self.closed_trades() if t.state in ("won", "lost")]
        staked = sum(t.cost + t.fee for t in self.trades)
        returned = sum(t.payout for t in self.trades)
        return {
            "starting_cash": self.starting_cash,
            "cash": round(self.cash, 4),
            "equity": self.equity(marks),
            "trades": len(self.trades),
            "open_trades": len(self.open_trades()),
            "graded_trades": len(graded),
            "wins": sum(1 for t in graded if t.state == "won"),
            "staked": round(staked, 4),
            "returned": round(returned, 4),
            "realized_pnl": round(self.realized, 4),
            "roi": round((returned - staked) / staked, 4) if staked else None,
            "total_fees": round(sum(t.fee for t in self.trades), 4),
            "partial_fills": sum(1 for t in self.trades if t.partial),
            "luck": self.luck(),
            "by_strategy": self.by("strategy_id"),
            "by_category": self.by("category"),
            "by_settlement_data_class": self.by("settlement_data_class"),
            "by_market_type": self.by("market_type"),
            "by_league": self.by("league"),
            "fee_breakdown": self.fee_breakdown(),
        }

    def fee_breakdown(self) -> list[dict[str, Any]]:
        """How much of any 'profit' is a fee assumption rather than a market view."""
        rows = []
        for coef in (0.0, 0.035, 0.07):
            alt_fees = sum(trade_fee_usd(t.contracts, t.price, coef) for t in self.trades)
            rows.append({
                "coefficient": coef,
                "fees": round(alt_fees, 4),
                "net": round(self.realized - alt_fees, 4),
                "note": "fee schedule unverified against Kalshi's published table",
            })
        return rows

    def to_dict(self) -> dict[str, Any]:
        return {
            "starting_cash": self.starting_cash,
            "cash": round(self.cash, 4),
            "realized": round(self.realized, 4),
            "fee_coefficient": self.fee_coefficient,
            "trades": [t.to_dict() for t in self.trades],
        }


def summarise_marks(events: Iterable[Any]) -> dict[str, float]:
    """Last traded price per market ticker, for mark-to-market."""
    out: dict[str, float] = {}
    for e in events:
        if getattr(e, "prices", None):
            out[e.market_ticker] = e.prices[-1].yes_price
    return out
