"""Deterministic market + portfolio simulation engine backing the Kalshi demo emulator.

Everything here is SIMULATED market data (clearly flagged `simulated: true` on the API
surface).  The engine exists so the full signed-HTTP trading loop can run end-to-end in
an environment with no route to Kalshi; GitHub Actions runs the identical client against
the real demo host.

Model
-----
* latent true probability p_true per market (fixed at creation, the "coin"),
* observable mid price follows an Ornstein-Uhlenbeck-style mean reversion around
  p_true with per-market volatility, plus occasional news jumps >= 0.10 that are
  logged with an associated (synthetic, clearly-labelled) news item for the
  dashboard's jump detector,
* deterministic depth schedule derived from the market seed (stable across calls),
* fills against that book with a buying-power check,
* resolution at market close by comparing a seeded uniform draw to p_true,
* full portfolio accounting (cash, positions, realized PnL) persisted as JSON.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import time
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

NOW = time.time


def _seed_from(*parts: str) -> int:
    return int(hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:12], 16)


@dataclass
class NewsItem:
    ts: float
    ticker: str
    delta: float          # signed move applied, e.g. +0.14
    headline: str
    url: str
    source: str = "sim"   # 'sim' = synthetic demo feed; 'web' = real feed in CI


@dataclass
class Fill:
    ts: float
    order_id: str
    ticker: str
    action: str    # buy / sell
    side: str      # yes / no
    price: int     # cents
    count: int


@dataclass
class Order:
    order_id: str
    client_order_id: str
    ticker: str
    action: str
    side: str
    type: str
    price: int
    count: int
    remaining: int
    ts: float
    status: str = "resting"   # resting | filled | canceled | rejected


@dataclass
class Position:
    ticker: str
    side: str
    count: int
    avg_price: int      # cents


@dataclass
class Market:
    ticker: str
    event_ticker: str
    title: str
    category: str       # NBA | NFL | NCAAB | NCAAF (topic grouping)
    subcategory: str = ""
    yes_bid: int = 50
    yes_ask: int = 52
    last_price: int = 51
    p_true: float = 0.5
    open_ts: float = 0.0
    close_ts: float = 0.0
    volume: int = 0
    liquidity: int = 0
    status: str = "open"       # open | settled
    result: Optional[str] = None   # 'yes' | 'no' after settlement
    simulated: bool = True
    mid: float = 0.51
    vol: float = 0.012
    spread: int = 2
    ou_theta: float = 4.0
    seed: int = 0
    history: List[List[float]] = field(default_factory=list)  # [ts, bid, ask, last]
    next_sample: float = 0.0


@dataclass
class Portfolio:
    cash: float = 10_000.0
    positions: Dict[str, Position] = field(default_factory=dict)
    realized_pnl: float = 0.0
    fees_paid: float = 0.0


class SimEngine:
    """Holds all state; serialized to JSON for persistence across runs."""

    def __init__(self, state_path: Optional[str] = None, speed: float = 1.0,
                 seed: int = 20261217):
        self.state_path = state_path
        self.speed = speed
        self.markets: Dict[str, Market] = {}
        self.events: Dict[str, Dict] = {}
        self.orders: Dict[str, Order] = {}
        self.fills: List[Fill] = []
        self.news: List[NewsItem] = []
        self.portfolio = Portfolio()
        self.seed = seed
        self.sim_epoch = NOW()
        self._last_real = NOW()
        self._last_sync = self.sim_epoch
        self.rng = random.Random(seed)
        if state_path and os.path.exists(state_path):
            self.load()
            self._last_sync = self.sim_epoch

    # ---------- time ------------------------------------------------------
    def _tick_clock(self) -> float:
        real = NOW()
        self.sim_epoch += (real - self._last_real) * self.speed
        self._last_real = real
        return self.sim_epoch

    def advance(self, seconds: float) -> float:
        """Advance sim clock (tests + /sim/accelerate). Syncs markets over the jump."""
        self._sync_all(self.sim_epoch + seconds, dt=seconds)
        self.sim_epoch += seconds
        self._last_real = NOW()
        self._last_sync = self.sim_epoch
        self.save()
        return self.sim_epoch

    def maybe_sync(self, min_interval: float = 1.0) -> float:
        """Throttled live tick: called on every API hit so prices/news/resting
        orders evolve in real time without an explicit accelerate call."""
        t = self._tick_clock()
        if t - self._last_sync >= min_interval:
            self._sync_all(t, dt=t - self._last_sync)
            self._last_sync = t
            self.save()
        return t

    # ---------- market creation -------------------------------------------
    def add_event(self, event_ticker: str, title: str, category: str,
                  opens: float, closes: float) -> None:
        self.events[event_ticker] = {
            "event_ticker": event_ticker, "title": title, "category": category,
            "status": "open", "open_ts": round(opens, 2), "close_ts": round(closes, 2),
            "simulated": True,
        }

    def add_market(self, ticker: str, event_ticker: str, title: str, category: str,
                   p_true: float, close_ts: float, open_ts: Optional[float] = None,
                   subcategory: str = "", mid: Optional[float] = None) -> Market:
        seed = _seed_from(ticker, str(self.seed))
        rng = random.Random(seed)
        if mid is None:
            mid = p_true + rng.gauss(0, 0.04)
        mid = min(0.97, max(0.03, mid))
        mid_c = int(round(mid * 100))
        m = Market(
            ticker=ticker, event_ticker=event_ticker, title=title, category=category,
            subcategory=subcategory, p_true=p_true,
            open_ts=open_ts if open_ts is not None else self.sim_epoch,
            close_ts=close_ts, mid=mid, seed=seed,
            yes_bid=max(1, min(98, mid_c - 1)),
            yes_ask=max(2, min(99, mid_c + 1)),
            vol=rng.uniform(0.008, 0.02), spread=rng.choice([1, 2, 2, 3]),
        )
        m.last_price = mid_c
        m.next_sample = m.open_ts
        self.markets[ticker] = m
        return m

    # ---------- order book ---------------------------------------------------
    def book_of(self, m: Market, depth: int = 25) -> Dict[str, List[List[int]]]:
        """Deterministic depth ladder from the market seed.

        yes bids descend from yes_bid; yes asks ascend from yes_ask.
        no side is the mirror: yes + no = 100 for the same contract pair.
        """
        rng = random.Random(m.seed + 7)
        yes_bids: List[List[int]] = []
        p, size = m.yes_bid, 200 + rng.randint(0, 600)
        while p >= 1 and len(yes_bids) < depth:
            yes_bids.append([p, size + rng.randint(0, 300) * len(yes_bids)])
            p -= 1
        yes_asks: List[List[int]] = []
        p, size = m.yes_ask, 200 + rng.randint(0, 600)
        while p <= 99 and len(yes_asks) < depth:
            yes_asks.append([p, size + rng.randint(0, 300) * len(yes_asks)])
            p += 1
        no_bids = sorted([[100 - a[0], a[1]] for a in yes_asks], key=lambda x: -x[0])
        no_asks = sorted([[100 - b[0], b[1]] for b in yes_bids], key=lambda x: x[0])
        return {
            "yes": yes_bids, "no": no_bids,
            "_yes_bids": yes_bids, "_yes_asks": yes_asks,
            "_no_bids": no_bids, "_no_asks": no_asks,
        }

    # ---------- dynamics ---------------------------------------------------
    def _sync_all(self, t: float, dt: float = 0.0) -> None:
        for m in self.markets.values():
            self._sync_market(m, t)
        if dt > 0:
            self._maybe_news(t, dt)
        self._match_resting(t)
        self._maybe_settle(t)

    def _sync_market(self, m: Market, t: float) -> None:
        if m.status != "open":
            return
        last_t = m.history[-1][0] if m.history else m.open_ts
        dt_h = max(1e-6, (t - last_t) / 3600.0)
        dt_h = min(dt_h, 6.0)  # cap per-step pull so big jumps don't overshoot
        shock = self.rng.gauss(0, m.vol * math.sqrt(dt_h))
        m.mid += m.ou_theta * (m.p_true - m.mid) * dt_h + shock
        m.mid = min(0.985, max(0.015, m.mid))
        mid_c = int(round(m.mid * 100))
        m.yes_bid = max(1, min(98, mid_c - 1))
        m.yes_ask = max(m.yes_bid + 1, min(99, mid_c + 1))
        m.last_price = mid_c
        if t >= m.next_sample:
            m.history.append([round(t, 2), m.yes_bid, m.yes_ask, m.last_price])
            if len(m.history) > 5000:
                del m.history[: len(m.history) - 5000]
            m.next_sample = t + 15.0

    def _maybe_news(self, t: float, dt: float) -> None:
        """Sharp moves >= 0.10 in either direction. Rate scales with the open
        market count so a busy slate sees a move every few minutes."""
        open_ms = [m for m in self.markets.values() if m.status == "open"]
        if not open_ms:
            return
        lam = (0.6 + 0.02 * len(open_ms)) * dt / 3600.0
        n = self.rng.poisson(lam) if hasattr(self.rng, "poisson") else (
            1 if self.rng.random() < lam else 0)
        for _ in range(min(n, 3)):
            m = self.rng.choice(open_ms)
            sign = 1 if self.rng.random() < 0.5 else -1
            delta = sign * self.rng.uniform(0.10, 0.24)
            m.mid = min(0.985, max(0.015, m.mid + delta))
            self.news.append(NewsItem(
                ts=t, ticker=m.ticker, delta=round(delta, 3),
                headline=f"[SIMULATED] Sharp move on {m.title}: "
                         f"{'surge' if sign > 0 else 'drop'} {abs(delta):.2f}",
                url=f"https://example.com/sim-news/{m.ticker}/{int(t)}",
                source="sim",
            ))
        if len(self.news) > 2000:
            del self.news[: len(self.news) - 2000]

    # ---------- order matching ---------------------------------------------
    def _match_resting(self, t: float) -> None:
        for o in list(self.orders.values()):
            if o.status == "resting":
                self._try_fill(o, t)

    def _levels_for(self, m: Market, action: str, side: str) -> List[List[int]]:
        b = self.book_of(m)
        if action == "buy" and side == "yes":
            return b["_yes_asks"]
        if action == "buy" and side == "no":
            return b["_no_asks"]
        if action == "sell" and side == "yes":
            return b["_yes_bids"]
        return b["_no_bids"]

    @staticmethod
    def _crosses(action: str, level_price: int, limit: int) -> bool:
        return level_price <= limit if action == "buy" else level_price >= limit

    def _try_fill(self, o: Order, t: float) -> None:
        m = self.markets.get(o.ticker)
        if not m:
            o.status = "rejected"
            return
        if m.status != "open":
            o.status = "canceled"
            return
        filled = 0
        fill_px = None
        for lvl in self._levels_for(m, o.action, o.side):
            if o.remaining <= 0 or not self._crosses(o.action, lvl[0], o.price):
                break
            take = min(o.remaining - filled, lvl[1])
            fill_px, filled = lvl[0], filled + take
            if filled >= o.remaining:
                break
        if filled:
            ok = self._apply_fill(o, fill_px, filled, t, m)
            if ok:
                o.remaining -= filled
                o.status = "filled" if o.remaining == 0 else "resting"
            else:
                o.status = "rejected"   # insufficient buying power

    def _apply_fill(self, o: Order, price: int, count: int, t: float, m: Market) -> bool:
        cost = price * count / 100.0
        key = f"{o.ticker}:{o.side}"
        if o.action == "buy":
            if self.portfolio.cash + 1e-9 < cost:
                return False
            self.portfolio.cash -= cost
            pos = self.portfolio.positions.get(key)
            if pos:
                pos.avg_price = int(round((pos.avg_price * pos.count + price * count)
                                          / (pos.count + count)))
                pos.count += count
            else:
                self.portfolio.positions[key] = Position(ticker=o.ticker, side=o.side,
                                                         count=count, avg_price=price)
        else:
            pos = self.portfolio.positions.get(key)
            if not pos or pos.count < count:
                return False
            self.portfolio.cash += price * count / 100.0
            self.portfolio.realized_pnl += (price - pos.avg_price) * count / 100.0
            pos.count -= count
            if pos.count == 0:
                del self.portfolio.positions[key]
        m.volume += count
        b = self.book_of(m)
        m.liquidity = sum(l[1] for l in b["yes"]) + sum(l[1] for l in b["no"])
        self.fills.append(Fill(ts=t, order_id=o.order_id, ticker=o.ticker,
                               action=o.action, side=o.side, price=price, count=count))
        if len(self.fills) > 5000:
            del self.fills[: len(self.fills) - 5000]
        return True

    def submit_order(self, ticker: str, action: str, side: str, price: int,
                     count: int, order_type: str = "limit",
                     client_order_id: str = "") -> Order:
        self._tick_clock()
        if ticker not in self.markets:
            raise KeyError(f"unknown ticker {ticker}")
        if not (1 <= int(price) <= 99):
            raise ValueError("price must be 1..99 cents")
        oid = f"o{len(self.orders) + 1}-{_seed_from(ticker, client_order_id, str(NOW())) % 10**6}"
        o = Order(order_id=oid, client_order_id=client_order_id or oid, ticker=ticker,
                  action=action, side=side, type=order_type, price=int(price),
                  count=int(count), remaining=int(count), ts=self.sim_epoch)
        self.orders[oid] = o
        if order_type == "market":
            m = self.markets[ticker]
            lvls = self._levels_for(m, action, side)
            if lvls:
                o.price = lvls[0][0]
        self._try_fill(o, self.sim_epoch)
        self.save()
        return o

    def cancel_order(self, order_id: str) -> Order:
        o = self.orders.get(order_id)
        if not o:
            raise KeyError(order_id)
        if o.status == "resting":
            o.status = "canceled"
        self.save()
        return o

    # ---------- settlement --------------------------------------------------
    def _maybe_settle(self, t: float) -> None:
        for m in self.markets.values():
            if m.status == "open" and t >= m.close_ts:
                draw = random.Random(_seed_from(m.ticker, "resolve")).random()
                m.result = "yes" if draw < m.p_true else "no"
                m.status = "settled"
                ev = self.events.get(m.event_ticker)
                if ev and all(x.status == "settled" for x in self.markets.values()
                              if x.event_ticker == m.event_ticker):
                    ev["status"] = "resolved"
                self._settle_positions(m)

    def _settle_positions(self, m: Market) -> None:
        for side in ("yes", "no"):
            key = f"{m.ticker}:{side}"
            pos = self.portfolio.positions.get(key)
            if not pos:
                continue
            payout = pos.count * (1.0 if m.result == side else 0.0)
            self.portfolio.cash += payout
            self.portfolio.realized_pnl += payout - pos.avg_price * pos.count / 100.0
            del self.portfolio.positions[key]

    # ---------- persistence --------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "sim_epoch": self.sim_epoch, "_last_real": self._last_real,
            "seed": self.seed, "speed": self.speed,
            "markets": {k: asdict(v) for k, v in self.markets.items()},
            "events": self.events,
            "orders": {k: asdict(v) for k, v in self.orders.items()},
            "fills": [asdict(f) for f in self.fills],
            "news": [asdict(n) for n in self.news],
            "portfolio": asdict(self.portfolio),
        }

    def save(self) -> None:
        if not self.state_path:
            return
        os.makedirs(os.path.dirname(self.state_path) or ".", exist_ok=True)
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.to_dict(), f)
        os.replace(tmp, self.state_path)

    def load(self) -> None:
        with open(self.state_path) as f:
            d = json.load(f)
        self.sim_epoch = d["sim_epoch"]
        self._last_real = d.get("_last_real", NOW())
        self.seed = d.get("seed", self.seed)
        self.markets = {k: Market(**v) for k, v in d.get("markets", {}).items()}
        self.events = d.get("events", {})
        self.orders = {k: Order(**v) for k, v in d.get("orders", {}).items()}
        self.fills = [Fill(**x) for x in d.get("fills", [])]
        self.news = [NewsItem(**x) for x in d.get("news", [])]
        pd = d.get("portfolio") or {}
        positions = {k: Position(**v) for k, v in (pd.get("positions") or {}).items()}
        self.portfolio = Portfolio(
            cash=pd.get("cash", 10_000.0), positions=positions,
            realized_pnl=pd.get("realized_pnl", 0.0), fees_paid=pd.get("fees_paid", 0.0),
        )
        # resync wall clock so a restart doesn't fast-forward by the downtime
        self._last_real = NOW()
