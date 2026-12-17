"""API-compatible local emulator of the Kalshi demo REST Trade API v2.

Runs the *same* signed HTTP code path as production: every request's Ed25519
signature is verified against the configured key (official scheme, see signing.py).
When the sandbox/GA environment cannot route to external-api.demo.kalshi.co, the
client is pointed here via KALSHI_BASE_URL — no other code changes.

Scope (superset used by this project):
  GET    /trade-api/v2/status
  GET    /trade-api/v2/markets            ?status=&tickers=&limit=
  GET    /trade-api/v2/markets/{ticker}
  GET    /trade-api/v2/markets/{ticker}/orderbook
  GET    /trade-api/v2/orderbooks/{ticker}       (legacy alias)
  GET    /trade-api/v2/events             ?status=&limit=
  GET    /trade-api/v2/events/{ticker}
  GET    /trade-api/v2/portfolio/balance
  GET    /trade-api/v2/portfolio/positions
  GET    /trade-api/v2/portfolio/orders
  GET    /trade-api/v2/portfolio/trades
  POST   /trade-api/v2/portfolio/events/orders   (v2 unified book)
  POST   /trade-api/v2/orders                    (legacy alias)
  DELETE /trade-api/v2/portfolio/events/orders/{id}
  DELETE /trade-api/v2/orders/{id}               (legacy alias)
  GET    /trade-api/v2/settlements
  GET    /trade-api/v2/news               (dashboard jump feed; sim or web sourced)
  POST   /trade-api/v2/sim/accelerate     (demo/test time travel)
  GET    /trade-api/v2/sim/state          (engine snapshot)
"""
from __future__ import annotations

import os
import time
from typing import Callable

from flask import Flask, jsonify, request

from .signing import verify_request, load_signing_key
from .sim_engine import SimEngine, NOW

API_PREFIX = "/trade-api/v2"


def v2_to_legacy_order(body: dict) -> dict:
    """Translate a v2 unified-book order into the engine's legacy order spec.

    The production client (``pipeline/kalshi/client.py``) maps NO legs onto the
    YES leg before sending, so the emulator only ever models the YES leg:
    ``bid`` -> buy YES, ``ask`` -> sell YES. ``price`` is YES-leg dollars
    (``\"0.6000\"``) and ``count`` is a decimal string (``\"10.00\"``).

    Pure function (no flask) so the translation is unit-testable.
    """
    side = str(body.get("side", "")).lower()
    if side not in ("bid", "ask"):
        raise ValueError(f"v2 side must be 'bid' or 'ask', got {body.get('side')!r}")
    try:
        cents = int(round(float(body["price"]) * 100))
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"v2 price must be YES-leg dollars, got {body.get('price')!r}")
    if not 1 <= cents <= 99:
        raise ValueError(f"v2 price must be 1..99 cents, got {cents}")
    try:
        count = int(float(body["count"]))
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"v2 count must be a decimal string, got {body.get('count')!r}")
    if count <= 0:
        raise ValueError("v2 count must be positive")
    tif = str(body.get("time_in_force", "good_till_canceled"))
    return {
        "ticker": body["ticker"],
        "action": "buy" if side == "bid" else "sell",
        "side": "yes",
        "price": cents,
        "count": count,
        "order_type": "market" if tif == "immediate_or_cancel" else "limit",
        "client_order_id": str(body.get("client_order_id", "")),
    }


def create_app(engine: SimEngine, key_id: str, private_key_pem: str,
               demo_key_id: str | None = None) -> Flask:
    app = Flask("kalshi_emulator")
    signing_key = load_signing_key(private_key_pem)
    public_hex = bytes(signing_key.verify_key).hex()
    expected_key_id = demo_key_id or key_id

    def auth(method: str, path: str):
        kid = request.headers.get("KALSHI-ACCESS-KEY", "")
        ts = request.headers.get("KALSHI-ACCESS-TIMESTAMP", "")
        sig = request.headers.get("KALSHI-ACCESS-SIGNATURE", "")
        if not kid or not ts or not sig:
            return jsonify({"error": "missing auth headers",
                            "code": "signature_is_missing_from_headers"}), 401
        try:
            ts_i = int(ts)
        except ValueError:
            return jsonify({"error": "timestamp is not an integer",
                            "code": "header_timestamp_is_invalid"}), 401
        ok, reason = verify_request(sig, kid, expected_key_id, ts_i, method, path,
                                    public_hex)
        if not ok:
            code = "header_timestamp_expired" if "expired" in reason else \
                "authentication_error"
            return jsonify({"error": reason, "code": code,
                            "details": reason}), 401
        return None

    @app.before_request
    def _check():  # type: ignore[no-untyped-def]
        if request.path.startswith(API_PREFIX):
            err = auth(request.method, request.path)
            if err is not None:
                return err
        return None

    # keep the live tick (prices, news, resting orders, settlement) fresh
    @app.before_request
    def _clock():  # type: ignore[no-untyped-def]
        if request.path.startswith(API_PREFIX):
            engine.maybe_sync(min_interval=1.0)
        return None

    def market_json(m) -> dict:  # noqa: ANN001
        return {
            "ticker": m.ticker, "event_ticker": m.event_ticker, "title": m.title,
            "category": m.category, "subcategory": m.subcategory,
            "status": m.status, "result": m.result,
            "yes_bid": m.yes_bid, "yes_ask": m.yes_ask, "last_price": m.last_price,
            "volume": m.volume, "liquidity": m.liquidity,
            "open_ts": m.open_ts, "close_ts": m.close_ts,
            "p_true_DISPLAY_ONLY": round(m.p_true, 4) if m.status == "settled"
            else None,
            "simulated": m.simulated,
        }

    def order_json(o) -> dict:  # noqa: ANN001
        return {"order_id": o.order_id, "client_order_id": o.client_order_id,
                "ticker": o.ticker, "action": o.action, "side": o.side,
                "type": o.type, "price": o.price, "count": o.count,
                "remaining": o.remaining, "status": o.status, "ts": o.ts}

    # ---------------- system ------------------------------------------------
    @app.get(f"{API_PREFIX}/status")
    def status():
        return jsonify({"now_ms": int(NOW() * 1000), "sim_epoch": engine.sim_epoch,
                        "env": "demo-emulator", "matched": True})

    @app.get(f"{API_PREFIX}/exchange/status")
    def exchange_status():
        # Real-path alias so the production client (pipeline/kalshi/client.py)
        # can run its preflight against the emulator unmodified.
        return jsonify({"now_ms": int(NOW() * 1000), "sim_epoch": engine.sim_epoch,
                        "env": "demo-emulator", "matched": True,
                        "simulated": True})

    # ---------------- markets/events ---------------------------------------
    @app.get(f"{API_PREFIX}/markets")
    def markets():
        st = request.args.get("status", "open")
        tickers = request.args.get("tickers")
        cat = request.args.get("category")
        limit = int(request.args.get("limit", 100))
        out = []
        for m in engine.markets.values():
            if st and st != "all" and m.status != st:
                continue
            if tickers and m.ticker not in tickers.split(","):
                continue
            if cat and m.category != cat:
                continue
            out.append(market_json(m))
        out.sort(key=lambda x: x["close_ts"])
        return jsonify({"markets": out[:limit], "count": len(out)})

    @app.get(f"{API_PREFIX}/markets/<path:ticker>")
    def market_one(ticker: str):
        m = engine.markets.get(ticker)
        if not m:
            return jsonify({"error": "market not found"}), 404
        return jsonify(market_json(m))

    def _orderbook_payload(ticker: str):
        m = engine.markets.get(ticker)
        if not m:
            return None
        b = engine.book_of(m)
        return {"orderbook": {"yes": b["yes"], "no": b["no"]},
                "ticker": ticker, "simulated": True}

    # Real v2 route (also the path the production client's orderbook() uses).
    # The /orderbooks/{ticker} alias below is kept so older callers and
    # recorded captures keep working.
    @app.get(f"{API_PREFIX}/markets/<path:ticker>/orderbook")
    def orderbook(ticker: str):
        payload = _orderbook_payload(ticker)
        if payload is None:
            return jsonify({"error": "market not found"}), 404
        return jsonify(payload)

    @app.get(f"{API_PREFIX}/orderbooks/<path:ticker>")
    def orderbook_alias(ticker: str):
        payload = _orderbook_payload(ticker)
        if payload is None:
            return jsonify({"error": "market not found"}), 404
        return jsonify(payload)

    @app.get(f"{API_PREFIX}/markets/<path:ticker>/history")
    def market_history(ticker: str):
        m = engine.markets.get(ticker)
        if not m:
            return jsonify({"error": "market not found"}), 404
        return jsonify({"ticker": ticker, "history": m.history,
                        "granularity": "15s-sample", "simulated": True})

    @app.get(f"{API_PREFIX}/events")
    def events():
        st = request.args.get("status", "open")
        limit = int(request.args.get("limit", 100))
        out = [e for e in engine.events.values()
               if st in ("all", e["status"])]
        out.sort(key=lambda x: x["close_ts"])
        return jsonify({"events": out[:limit], "count": len(out)})

    @app.get(f"{API_PREFIX}/events/<path:et>")
    def event_one(et: str):
        e = engine.events.get(et)
        if not e:
            return jsonify({"error": "event not found"}), 404
        e2 = dict(e)
        e2["markets"] = [market_json(m) for m in engine.markets.values()
                         if m.event_ticker == et]
        return jsonify(e2)

    # ---------------- portfolio --------------------------------------------
    @app.get(f"{API_PREFIX}/portfolio/balance")
    def balance():
        p = engine.portfolio
        open_value = 0.0
        for key, pos in p.positions.items():
            m = engine.markets.get(pos.ticker)
            if m:
                # conservative marks: YES at bid, NO at (100 - yes_ask)
                px = m.yes_bid if pos.side == "yes" else (100 - m.yes_ask)
            else:
                px = pos.avg_price
            open_value += pos.count * max(0, px) / 100.0
        return jsonify({"balance": round(p.cash, 2),
                        "portfolio_value": round(open_value, 2),
                        "realized_pnl": round(p.realized_pnl, 2),
                        "fees_paid": round(p.fees_paid, 2),
                        "simulated": True})

    @app.get(f"{API_PREFIX}/portfolio/positions")
    def positions():
        out = [{"ticker": p.ticker, "side": p.side, "position": p.count,
                "average_price": p.avg_price, "market_status":
                    (engine.markets.get(p.ticker).status
                     if p.ticker in engine.markets else "unknown")}
               for p in engine.portfolio.positions.values()]
        return jsonify({"positions": out, "simulated": True})

    @app.get(f"{API_PREFIX}/portfolio/orders")
    def orders_list():
        st = request.args.get("status")
        out = [order_json(o) for o in engine.orders.values()
               if not st or o.status == st]
        out.sort(key=lambda x: -x["ts"])
        return jsonify({"orders": out, "simulated": True})

    @app.get(f"{API_PREFIX}/portfolio/orders/<path:oid>")
    def order_one(oid: str):
        oo = engine.orders.get(oid)
        if not oo:
            return jsonify({"error": "order not found"}), 404
        return jsonify({"order": order_json(oo), "simulated": True})

    @app.get(f"{API_PREFIX}/portfolio/trades")
    def trades_list():
        out = [{"ts": f.ts, "ticker": f.ticker, "action": f.action, "side": f.side,
                "price": f.price, "count": f.count, "order_id": f.order_id}
               for f in sorted(engine.fills, key=lambda x: -x.ts)]
        return jsonify({"trades": out, "simulated": True})

    # ---------------- trading ------------------------------------------------
    def _submit_v2(b: dict):
        """Convert a v2 unified-book payload to the engine's long-only legs.

        v2 has no yes/no field: ``bid`` is a buy of YES, ``ask`` is a sell of
        YES, which is economically a buy of NO at the complement. The emulator
        only carries long positions, so both map to a buy.
        """
        ticker = b.get("ticker")
        if not ticker:
            return 400, {"error": "ticker is required", "code": "INVALID_PARAMETER"}
        side = str(b.get("side", "")).lower()
        if side not in ("bid", "ask"):
            return 400, {"error": "side must be 'bid' or 'ask'",
                         "code": "INVALID_PARAMETER"}
        try:
            yes_cents = int(round(float(b.get("price")) * 100))
        except (TypeError, ValueError):
            return 400, {"error": "price must be dollars, e.g. 0.57",
                         "code": "INVALID_PARAMETER"}
        if not 1 <= yes_cents <= 99:
            return 400, {"error": "price must be 1..99 cents",
                         "code": "INVALID_PARAMETER"}
        try:
            count = int(float(b.get("count", 1)))
        except (TypeError, ValueError):
            return 400, {"error": "count must be a number",
                         "code": "INVALID_PARAMETER"}
        if count <= 0:
            return 400, {"error": "count must be positive",
                         "code": "INVALID_PARAMETER"}
        if side == "bid":
            action, leg, leg_price = "buy", "yes", yes_cents
        else:
            action, leg, leg_price = "buy", "no", 100 - yes_cents
        order_type = ("market" if str(b.get("time_in_force", ""))
                      == "immediate_or_cancel" else "limit")
        try:
            o = engine.submit_order(
                ticker=ticker, action=action, side=leg, price=leg_price,
                count=count, order_type=order_type,
                client_order_id=b.get("client_order_id", ""))
        except (KeyError, ValueError) as exc:
            return 400, {"error": str(exc), "code": "INVALID_PARAMETER"}
        if o.status == "rejected":
            return 400, {"error": "insufficient buying power",
                         "code": "insufficient_balance"}
        return 201, {"order": order_json(o)}

    @app.post(f"{API_PREFIX}/portfolio/events/orders")
    def place_order_v2():
        status, payload = _submit_v2(request.get_json(silent=True) or {})
        return jsonify(payload), status

    @app.post(f"{API_PREFIX}/orders")
    def place_order():
        # Legacy emulator route kept for recorded captures / older callers.
        b = request.get_json(silent=True) or {}
        try:
            o = engine.submit_order(
                ticker=b["ticker"], action=b.get("action", "buy"),
                side=b.get("side", "yes"), price=int(b.get("price", 50)),
                count=int(b.get("count", 1)), order_type=b.get("type", "limit"),
                client_order_id=b.get("client_order_id", ""))
        except (KeyError, ValueError) as exc:
            return jsonify({"error": str(exc), "code": "INVALID_PARAMETER"}), 400
        if o.status == "rejected":
            return jsonify({"error": "insufficient buying power",
                            "code": "insufficient_balance"}), 400
        return jsonify({"order": order_json(o)}), 201

    @app.delete(f"{API_PREFIX}/portfolio/events/orders/<path:oid>")
    def cancel_v2(oid: str):
        try:
            o = engine.cancel_order(oid)
        except KeyError:
            return jsonify({"error": "order not found"}), 404
        return jsonify({"order": order_json(o)})

    @app.delete(f"{API_PREFIX}/orders/<path:oid>")
    def cancel(oid: str):
        try:
            o = engine.cancel_order(oid)
        except KeyError:
            return jsonify({"error": "order not found"}), 404
        return jsonify({"order": order_json(o)})

    @app.get(f"{API_PREFIX}/settlements")
    def settlements():
        out = [{"ticker": m.ticker, "result": m.result, "status": m.status,
                "settled": m.status == "settled"}
               for m in engine.markets.values() if m.status == "settled"]
        return jsonify({"settlements": out, "simulated": True})

    # ---------------- dashboard feeds ----------------------------------------
    @app.get(f"{API_PREFIX}/news")
    def news():
        limit = int(request.args.get("limit", 100))
        since = float(request.args.get("since_ts", 0))
        out = [{"ts": n.ts, "ticker": n.ticker, "delta": n.delta,
                "headline": n.headline, "url": n.url, "source": n.source}
               for n in sorted(engine.news, key=lambda x: -x.ts)
               if n.ts >= since][:limit]
        return jsonify({"news": out, "simulated": True})

    # ---------------- v2 unified-book orders (real paths) ----------------------
    @app.post(f"{API_PREFIX}/portfolio/events/orders")
    def place_event_order():
        # Accepts the exact v2 payload the production client sends, so the
        # signed end-to-end path is testable locally. YES leg only (the client
        # pre-maps NO legs); everything here is SIMULATED.
        bb = request.get_json(silent=True) or {}
        try:
            spec = v2_to_legacy_order(bb)
            oo = engine.submit_order(**spec)
        except (KeyError, ValueError) as exc:
            return jsonify({"error": str(exc), "code": "INVALID_PARAMETER"}), 400
        if oo.status == "rejected":
            return jsonify({"error": "insufficient buying power",
                            "code": "insufficient_balance"}), 400
        return jsonify({"order": order_json(oo), "simulated": True}), 201

    @app.delete(f"{API_PREFIX}/portfolio/events/orders/<path:eoid>")
    def cancel_event_order(eoid: str):
        try:
            oo = engine.cancel_order(eoid)
        except KeyError:
            return jsonify({"error": "order not found"}), 404
        return jsonify({"order": order_json(oo), "simulated": True})

    # ---------------- sim controls -------------------------------------------
    @app.post(f"{API_PREFIX}/sim/accelerate")
    def accelerate():
        b = request.get_json(silent=True) or {}
        if b.get("to") == "next_close":
            # precise settlement jump: to just past the earliest open close
            closes = [m.close_ts for m in engine.markets.values()
                      if m.status == "open"]
            if not closes:
                return jsonify({"sim_epoch": engine.sim_epoch,
                                "advanced_by": 0.0, "note": "no open markets"})
            target = min(closes) + 1.0
            secs = max(0.0, target - engine.sim_epoch)
            t = engine.advance(secs)
            return jsonify({"sim_epoch": t, "advanced_by": secs,
                            "settled_until": target})
        secs = float(b.get("seconds", 60))
        t = engine.advance(secs)
        return jsonify({"sim_epoch": t, "advanced_by": secs})

    @app.post(f"{API_PREFIX}/sim/load_slate")
    def load_slate():
        """Create markets from signal rows (sim-only control).

        Row contract (produced by src/paper/trader.py):
          {ticker, event_ticker, title, category, market_p, p_true_demo,
           close_in?}  — close_in is a DURATION in seconds; the SERVER sets
        close_ts on its OWN sim clock (never trust a client clock base)."""
        b = request.get_json(silent=True) or {}
        rows = b.get("rows", [])
        close_in = float(b.get("close_in", 21600))
        close_ts = engine.sim_epoch + close_in
        created = 0
        for r in rows:
            tk = r["ticker"]
            if tk in engine.markets:
                continue
            if r.get("event_ticker") and r["event_ticker"] not in engine.events:
                engine.add_event(r["event_ticker"], r.get("event_title", tk),
                                 r.get("category", "?"), engine.sim_epoch,
                                 close_ts)
            m = engine.add_market(
                ticker=tk, event_ticker=r.get("event_ticker", "SIM-SLATE"),
                title=r["title"], category=r.get("category", "?"),
                p_true=float(r["p_true_demo"]),
                close_ts=close_ts,
                subcategory=r.get("subcategory", ""),
                mid=float(r.get("market_p", 0.5)))
            m.mid = float(r.get("market_p", 0.5))
            created += 1
        # seed a few demo jumps so the >=$0.10 jump feed has content to show
        import random as _random
        from .sim_engine import NewsItem
        rng = _random.Random(len(engine.markets))
        fresh = [engine.markets[r["ticker"]] for r in rows
                 if r["ticker"] in engine.markets]
        for m in rng.sample(fresh, min(3, len(fresh))):
            sign = rng.choice([-1, 1])
            delta = sign * rng.uniform(0.11, 0.22)
            m.mid = min(0.985, max(0.015, m.mid + delta))
            mid_c = int(round(m.mid * 100))
            m.yes_bid = max(1, min(98, mid_c - 1))
            m.yes_ask = max(m.yes_bid + 1, min(99, mid_c + 1))
            m.last_price = mid_c
            engine.news.append(NewsItem(
                ts=engine.sim_epoch, ticker=m.ticker, delta=round(delta, 3),
                headline=f"[SIMULATED] Sharp move on {m.title}: "
                         f"{'surge' if sign > 0 else 'drop'} {abs(delta):.2f}",
                url=f"https://example.com/sim-news/{m.ticker}/slate",
                source="sim"))
        engine.save()
        return jsonify({"created": created, "total_markets": len(engine.markets)})

    @app.post(f"{API_PREFIX}/sim/reset_clock")
    def reset_clock():
        """Rebase the sim clock (and every stored timestamp) onto wall time.

        Removes any accumulated fast-forward offset so client-side chart
        timestamps, news timestamps and closes all share one time base."""
        import time as _time
        wall = _time.time()
        delta = wall - engine.sim_epoch          # negative if sim is ahead
        engine.sim_epoch = wall
        engine._last_real = wall
        engine._last_sync = wall
        for m in engine.markets.values():
            m.open_ts += delta
            m.close_ts += delta
            m.next_sample += delta
            for h in m.history:
                h[0] += delta
        for e in engine.events.values():
            e["open_ts"] += delta
            e["close_ts"] += delta
        for n in engine.news:
            n.ts += delta
        for o in engine.orders.values():
            o.ts += delta
        for f in engine.fills:
            f.ts += delta
        engine.save()
        return jsonify({"sim_epoch": engine.sim_epoch, "rebased_by": delta})

    @app.get(f"{API_PREFIX}/sim/state")
    def sim_state():
        return jsonify({
            "sim_epoch": engine.sim_epoch, "speed": engine.speed,
            "markets": len(engine.markets), "orders": len(engine.orders),
            "fills": len(engine.fills), "news": len(engine.news),
            "cash": round(engine.portfolio.cash, 2),
            "realized_pnl": round(engine.portfolio.realized_pnl, 2),
        })

    return app


def default_slate(engine: SimEngine) -> None:
    """Seed a labelled demo slate across NBA / NFL / NCAAB / NCAAF if empty.

    Clearly SIMULATED fixtures (not presented as real data).  Real slates replace
    this via data/slates/*.json when the CI data pipeline runs.
    """
    if engine.markets:
        return
    t0 = engine.sim_epoch
    specs = [
        # (category, event, markets)
        ("NBA", "LAL @ BOS", [
            ("Player Points O/U 28.5", 0.54), ("Player Rebounds O/U 9.5", 0.47),
            ("Game Winner", 0.42)]),
        ("NBA", "GSW @ DEN", [
            ("Player Assists O/U 7.5", 0.51), ("Game Total O/U 229.5", 0.50)]),
        ("NFL", "KC @ BUF", [
            ("Player Passing Yards O/U 268.5", 0.53), ("Game Winner", 0.46),
            ("Player TD Passes O/U 1.5", 0.44)]),
        ("NCAAB", "Duke @ UNC", [
            ("Player Points O/U 17.5", 0.52), ("Game Winner", 0.38),
            ("Game Total O/U 154.5", 0.50)]),
        ("NCAAB", "UConn @ Houston", [
            ("Game Winner", 0.44), ("Player Rebounds O/U 8.5", 0.49)]),
        ("NCAAF", "Ohio St @ Michigan", [
            ("Game Winner", 0.57), ("Player Passing Yards O/U 244.5", 0.50)]),
    ]
    for cat, game, props in specs:
        et = f"SIM-{cat}-{abs(hash(game)) % 10**6:06d}"
        closes = t0 + 6 * 3600
        engine.add_event(et, f"[SIM] {game}", cat, t0, closes)
        for i, (title, p) in enumerate(props):
            tk = f"SIM-{cat}-{abs(hash(game + title)) % 10**6:06d}"
            engine.add_market(tk, et, f"[SIM] {game} — {title}", cat, p, closes,
                              open_ts=t0, subcategory=title)
    engine.save()


def run(host: str = "0.0.0.0", port: int = 8099, state_path: str | None = None,
        key_id: str | None = None, private_key_pem: str | None = None,
        speed: float = 1.0) -> Callable[[], None]:  # pragma: no cover - server
    key_id = key_id or os.environ["KALSHI_KEY_ID"]
    private_key_pem = private_key_pem or os.environ["KALSHI_PRIVATE_KEY"]
    engine = SimEngine(state_path=state_path or "data/emulator/state.json",
                       speed=speed)
    default_slate(engine)
    app = create_app(engine, key_id, private_key_pem)
    app.run(host=host, port=port, threaded=True)
    return lambda: None
