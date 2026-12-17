"""SIMULATED market generator.

Purpose: prove the dashboard, the jump detector, the order-book ladder and the paper engine
all work end to end **without** pretending any of it is real market data. Every artifact this
module writes carries ``"data_class": "SIMULATED"`` and the UI renders it with a watermark.

The process is a bounded random walk in log-odds with occasional jumps, plus a resting-size
book that thins out at the extremes — the qualitative shape of a prediction market, not a
calibration of one. Nothing here is fitted to Kalshi and nothing here should be read as a
price.

Deterministic: same seed → same path, so tests can assert on it.
"""

from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone
from typing import Any

DATA_CLASS = "SIMULATED"

CATEGORIES = [
    ("NBA", "nba"),
    ("NFL", "nfl"),
    ("NCAAF", "ncaaf"),
    ("NCAAB Men", "ncaab-m"),
    ("NCAAB Women", "ncaab-w"),
    ("Kalshi Canvas Trends", "canvas"),
]


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def _expit(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def book_shape(price: float, base_size: int, rng: random.Random) -> dict[str, Any]:
    """Resting size around a price. Size grows away from the mid, and thins at the extremes."""
    depth = []
    for offset in range(1, 5):
        bid = round(max(0.01, price - 0.01 * offset), 2)
        ask = round(min(0.99, price + 0.01 * offset), 2)
        edge_factor = 1.0 + 0.6 * offset
        thin = 1.0 if 0.05 < price < 0.95 else 0.35
        depth.append({
            "bid_price": bid, "bid_contracts": int(max(1, base_size * edge_factor * thin
                                                       * rng.uniform(0.6, 1.4))),
            "ask_price": ask, "ask_contracts": int(max(1, base_size * edge_factor * thin
                                                       * rng.uniform(0.6, 1.4))),
        })
    return {"levels": depth,
            "best_bid": depth[0]["bid_price"], "best_ask": depth[0]["ask_price"],
            "best_bid_size": depth[0]["bid_contracts"],
            "best_ask_size": depth[0]["ask_contracts"],
            "spread": round(depth[0]["ask_price"] - depth[0]["bid_price"], 4)}


def simulate_market(*, seed: int, event_ticker: str, title: str, category: str,
                    market_ticker: str, start_price: float = 0.5,
                    ticks: int = 3600, step_seconds: int = 5,
                    start_time: datetime | None = None,
                    vol: float = 0.02, jump_prob: float = 0.002,
                    base_size: int = 400) -> dict[str, Any]:
    """Generate one market's price history, order book snapshots and jump list."""
    rng = random.Random(seed)
    start = start_time or (datetime.now(timezone.utc) - timedelta(seconds=ticks * step_seconds))
    x = _logit(start_price)
    prices: list[dict[str, Any]] = []
    jumps: list[dict[str, Any]] = []
    prev_price = start_price
    for i in range(ticks):
        ts = start + timedelta(seconds=i * step_seconds)
        x += rng.gauss(0, vol)
        if rng.random() < jump_prob:
            x += rng.choice([-1, 1]) * rng.uniform(0.25, 0.9)     # news jump
        price = round(min(0.97, max(0.03, _expit(x))), 3)
        book = book_shape(price, base_size, rng)
        prices.append({
            "ts": _iso(ts),
            "yes_price": price,
            "yes_bid": book["best_bid"],
            "yes_ask": book["best_ask"],
            "contracts_available": book["best_ask_size"],
            "liquidity_dollars": round(
                sum(l["bid_contracts"] * l["bid_price"] + l["ask_contracts"] * l["ask_price"]
                    for l in book["levels"]), 2),
            "source": "SIMULATED",
        })
        if abs(price - prev_price) >= 0.10 - 1e-9:
            jumps.append({
                "to_ts": _iso(ts), "from_price": prev_price, "to_price": price,
                "delta": round(price - prev_price, 4),
                "direction": "up" if price > prev_price else "down",
                "threshold": 0.10, "cause": None, "cause_status": "unverified",
                "cause_note": "SIMULATED jump; no real cause exists by construction",
            })
        prev_price = price
    last = prices[-1]
    return {
        "data_class": DATA_CLASS,
        "event_ticker": event_ticker,
        "market_ticker": market_ticker,
        "title": title,
        "category": category,
        "step_seconds": step_seconds,
        "window": {"from": prices[0]["ts"], "to": prices[-1]["ts"], "ticks": ticks},
        "prices": prices,
        "jumps": jumps,
        "book": book_shape(last["yes_price"], base_size, random.Random(seed + 1)),
        "last": last,
    }


def simulate_slate(seed: int = 20261217, per_category: int = 2, ticks: int = 720
                   ) -> dict[str, Any]:
    """A small slate across every tracked category, for the dashboard's demo feed."""
    markets: list[dict[str, Any]] = []
    idx = 0
    for label, slug in CATEGORIES:
        for j in range(per_category):
            idx += 1
            markets.append(simulate_market(
                seed=seed + idx * 17,
                event_ticker=f"SIM-{slug.upper()}-{j + 1:02d}",
                title=f"[SIMULATED] {label} sample market {j + 1}",
                category=slug,
                market_ticker=f"SIM-{slug.upper()}-{j + 1:02d}-YES",
                start_price=0.35 + 0.08 * j,
                ticks=ticks,
                step_seconds=60,
                vol=0.03,
                jump_prob=0.004,
            ))
    return {"data_class": DATA_CLASS, "generated_seed": seed, "markets": markets,
            "note": "Synthetic. Not Kalshi data. Not a price. Not tradeable."}
