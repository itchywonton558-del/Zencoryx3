"""Automated paper/simulated trading on Kalshi demo account.
Tracks events until resolved (YES/NO). Categorizes trades by strategy/type.
Analyzes portfolio performance. Emphasis on returning a profit (paper only).
"""
from __future__ import annotations
import json
import os
from datetime import datetime, timezone


def categorize(trade: dict) -> str:
    """Categorize trade by strategy + type for analysis."""
    return f"{trade.get('strategy','unknown')}:{trade.get('type','single')}:{trade.get('league','unknown')}"


class PaperTrader:
    def __init__(self, state_path: str, client=None, mode: str = "simulated",
                 reset: bool = False):
        self.state_path = state_path
        self.client = client
        self.mode = mode
        self.trades: list[dict] = []
        if reset:
            return  # deterministic simulated run: start from an empty book
        try:
            with open(state_path) as f:
                self.trades = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.trades = []

    def place(self, ticker: str, side: str, count: int, price_cents: int,
              strategy: str, type_: str = "single", league: str = "unknown") -> dict:
        trade = {
            "ticker": ticker, "side": side, "count": count,
            "price_cents": price_cents, "strategy": strategy,
            "type": type_, "league": league,
            "placed_at": datetime.now(timezone.utc).isoformat(),
            "status": "open", "resolution": None, "pnl_cents": None,
            "mode": self.mode, "category": "",
        }
        trade["category"] = categorize(trade)
        if self.mode == "live" and self.client is not None and self.client.authenticated:
            try:
                resp = self.client.place_order(ticker, side, count, price_cents)
                trade["order_response"] = resp
            except Exception as e:
                trade["order_error"] = str(e)[:200]
        self.trades.append(trade)
        self._save()
        return trade

    def resolve(self, ticker: str, resolution: str) -> list[dict]:
        """resolution in {yes, no}. Settle open trades on ticker."""
        settled = []
        for t in self.trades:
            if t["ticker"] == ticker and t["status"] == "open":
                t["status"] = "resolved"
                t["resolution"] = resolution
                win = (t["side"] == resolution)
                # Kalshi pays 100c per winning contract
                if win:
                    t["pnl_cents"] = t["count"] * (100 - t["price_cents"])
                else:
                    t["pnl_cents"] = -t["count"] * t["price_cents"]
                settled.append(t)
        self._save()
        return settled

    def portfolio(self) -> dict:
        open_t = [t for t in self.trades if t["status"] == "open"]
        closed = [t for t in self.trades if t["status"] == "resolved"]
        realized = sum(t["pnl_cents"] or 0 for t in closed)
        by_cat: dict[str, dict] = {}
        for t in closed:
            c = t["category"]
            by_cat.setdefault(c, {"n": 0, "pnl_cents": 0, "wins": 0})
            by_cat[c]["n"] += 1
            by_cat[c]["pnl_cents"] += t["pnl_cents"] or 0
            by_cat[c]["wins"] += 1 if (t["pnl_cents"] or 0) > 0 else 0
        return {"open": len(open_t), "closed": len(closed),
                "realized_pnl_cents": realized,
                "by_category": by_cat, "mode": self.mode}

    def _save(self):
        os.makedirs(os.path.dirname(self.state_path) or ".", exist_ok=True)
        with open(self.state_path, "w") as f:
            json.dump(self.trades, f, indent=2)
