"""Live interactive dashboard (T08).

Talks to the Kalshi demo API (or the local emulator) through the signed client
and exposes simplified live charts for a trader:

  * price over time with selectable x-axis span: 60s / 5m / 30m / 1h / 6h / 24h
    (y = current contract price, 0..100 cents),
  * order-book liquidity: contracts available at each price level,
  * sharp-jump detector: |delta| >= $0.10 in either direction within a rolling
    window, with any linked news story shown beside the move,
  * events grouped by topic (NBA / NFL / NCAAB / NCAAF), tracked open ->
    resolved with the yes/no resolution visible,
  * portfolio + categorized performance pages.

Runs:  python -m src.dashboard.app   (env: KALSHI_BASE_URL, KALSHI_KEY_ID,
KALSHI_PRIVATE_KEY)
"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Dict, List, Optional

from flask import Flask, jsonify, render_template, request

from ..kalshi.client import KalshiClient, KalshiAPIError

JUMP_THRESHOLD = 0.10          # $0.10 either direction (user requirement)
JUMP_WINDOW_S = 600            # rolling window for jump detection
POLL_SECONDS = 3.0

WINDOWS = {
    "60s": 60, "5m": 300, "30m": 1800, "1h": 3600,
    "6h": 21600, "24h": 86400,
}


def create_app(client: KalshiClient) -> Flask:
    app = Flask(__name__)
    app.config["JSON_SORT_KEYS"] = True

    state = {
        "series": {},        # ticker -> list[[ts, price]]
        "books": {},         # ticker -> (ts, book payload)
        "news": [],          # list of news items (server feed if available)
        "last_poll": 0.0,
        "poll_errors": 0,
        "server_history": {},  # ticker -> seeded from emulator /history
        "mode": "unknown",
    }
    lock = threading.Lock()

    # ------------------------------------------------------------- polling
    def poll_loop():  # pragma: no cover - background thread
        while True:
            try:
                st = client.status()
                with lock:
                    state["mode"] = st.get("env", "kalshi-demo")
            except Exception:  # noqa: BLE001
                with lock:
                    state["poll_errors"] += 1
                time.sleep(POLL_SECONDS * 4)
                continue
            try:
                mkts = client.markets(status="open", limit=500).get("markets", [])
                # use the SERVER clock so chart/news/jump timestamps share one
                # time base (the demo sim clock may be offset from wall time)
                try:
                    now = float(client.status().get("sim_epoch", time.time()))
                except Exception:  # noqa: BLE001
                    now = time.time()
                with lock:
                    for m in mkts:
                        s = state["series"].setdefault(m["ticker"], [])
                        price = m.get("last_price") or m.get("yes_bid")
                        if price is None:
                            continue
                        if not s or s[-1][0] < now - 1.0:
                            s.append([round(now, 1), int(price)])
                            del s[:-20000]
                    state["last_poll"] = now
            except Exception:  # noqa: BLE001
                with lock:
                    state["poll_errors"] += 1
            time.sleep(POLL_SECONDS)

    threading.Thread(target=poll_loop, daemon=True).start()

    def seed_all_history():  # pragma: no cover - background thread
        """Seed 15s-sampled server history for open markets once at startup so
        the >=$0.10 jump detector can scan full history, not just live polls."""
        time.sleep(2.0)
        try:
            mkts = client.markets(status="open", limit=500).get("markets", [])
        except KalshiAPIError:
            return
        for m in mkts:
            seed_history(m["ticker"])
            time.sleep(0.02)

    threading.Thread(target=seed_all_history, daemon=True).start()

    def seed_history(ticker: str) -> None:
        """Pull the emulator's 15s-sampled history once per ticker (sim mode)."""
        with lock:
            if ticker in state["server_history"]:
                return
        try:
            h = client.get(f"/markets/{ticker}/history")
            rows = h.get("history") or []
        except KalshiAPIError:
            rows = []
        with lock:
            state["server_history"][ticker] = rows
            if rows and ticker not in state["series"]:
                state["series"][ticker] = [[r[0], r[3]] for r in rows]

    # ------------------------------------------------------------- helpers
    def news_for(ticker: Optional[str], ts: float, radius: float = 300.0
                 ) -> List[dict]:
        with lock:
            items = list(state["news"])
        out = []
        for n in items:
            if abs(n.get("ts", 0) - ts) <= radius and \
                    (ticker is None or n.get("ticker") == ticker):
                out.append(n)
        return out

    def detect_jumps(window_s: float = JUMP_WINDOW_S,
                     threshold: float = JUMP_THRESHOLD) -> List[dict]:
        jumps = []
        with lock:
            series = {k: list(v) for k, v in state["series"].items()}
            seeded = {k: [[r[0], r[3]] for r in v]
                      for k, v in state["server_history"].items()}
        merged: Dict[str, List[list]] = {}
        for src in (seeded, series):
            for tk, pts in src.items():
                merged.setdefault(tk, [])
                merged[tk].extend(pts)
        with lock:
            now = state["last_poll"] or time.time()
        if now < time.time() - 12 * 3600:
            now = time.time()
        for tk, pts in merged.items():
            pts = sorted(p for p in pts if p[0] >= now - window_s * 2)
            if len(pts) < 2:
                continue
            # rolling max move over window
            j = 0
            best = None
            for i in range(len(pts)):
                while pts[i][0] - pts[j][0] > window_s:
                    j += 1
                for k in range(i, len(pts)):
                    if pts[k][0] - pts[i][0] > window_s:
                        break
                    delta = (pts[k][1] - pts[i][1]) / 100.0
                    if abs(delta) >= threshold and (best is None or
                                                    abs(delta) > abs(best[2])):
                        best = (pts[i][0], pts[k][0], delta)
            if best:
                ts_mid = (best[0] + best[1]) / 2
                jumps.append({
                    "ticker": tk, "from_ts": best[0], "to_ts": best[1],
                    "delta": round(best[2], 3),
                    "direction": "up" if best[2] > 0 else "down",
                    "news": news_for(tk, ts_mid, radius=600.0),
                })
        jumps.sort(key=lambda x: -abs(x["delta"]))
        return jumps[:50]

    # ------------------------------------------------------------- pages
    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/market/<path:ticker>")
    def market_page(ticker: str):
        return render_template("market.html", ticker=ticker)

    @app.get("/portfolio")
    def portfolio_page():
        return render_template("portfolio.html")

    @app.get("/performance")
    def performance_page():
        return render_template("performance.html")

    @app.get("/suggestions")
    def suggestions_page():
        return render_template("suggestions.html")

    @app.get("/events")
    def events_page():
        return render_template("events.html")

    # ------------------------------------------------------------- APIs
    @app.get("/api/summary")
    def api_summary():
        try:
            bal = client.balance()
        except KalshiAPIError as exc:
            return jsonify({"error": str(exc)}), 502
        with lock:
            n_series = len(state["series"])
            last = state["last_poll"]
            mode = state["mode"]
        try:
            n_open = len(client.markets(status="open", limit=500)
                         .get("markets", []))
        except KalshiAPIError:
            n_open = None
        return jsonify({
            "balance": bal.get("balance"),
            "portfolio_value": bal.get("portfolio_value"),
            "realized_pnl": bal.get("realized_pnl"),
            "open_markets": n_open,
            "tracked_series": n_series,
            "last_poll": last, "mode": mode,
            "simulated": True if mode == "demo-emulator" else None,
            "server_time": time.time(),
        })

    @app.get("/api/events")
    def api_events():
        status = request.args.get("status", "all")
        try:
            evs = client.events(status=status, limit=200).get("events", [])
        except KalshiAPIError as exc:
            return jsonify({"error": str(exc)}), 502
        topics: Dict[str, list] = {}
        for e in evs:
            cat = e.get("category", "OTHER")
            topics.setdefault(cat, []).append(e)
        return jsonify({"topics": topics, "mode": state["mode"]})

    @app.get("/api/markets")
    def api_markets():
        params = {k: request.args[k] for k in
                  ("status", "category", "tickers") if k in request.args}
        params.setdefault("status", "open")
        params.setdefault("limit", 500)
        try:
            return jsonify(client.markets(**params))
        except KalshiAPIError as exc:
            return jsonify({"error": str(exc)}), 502

    @app.get("/api/market/<path:ticker>")
    def api_market(ticker: str):
        try:
            m = client.market(ticker)
        except KalshiAPIError as exc:
            return jsonify({"error": str(exc)}), 404
        with lock:
            news = [n for n in state["news"] if n.get("ticker") == ticker][-10:]
        return jsonify({"market": m, "news": news})

    @app.get("/api/history/<path:ticker>")
    def api_history(ticker: str):
        span = request.args.get("window", "30m")
        window_s = WINDOWS.get(span, 1800)
        seed_history(ticker)
        with lock:
            now = state["last_poll"] or time.time()
        if now < time.time() - 12 * 3600:   # stale poller fallback
            now = time.time()
        with lock:
            pts = list(state["server_history"].get(ticker, []))
            pts = [[r[0], r[3]] for r in pts] + list(
                state["series"].get(ticker, []))
        pts = sorted(p for p in pts if p[0] >= now - window_s)
        # jump detection on RAW points (bucket-averaging would smooth a
        # >=0.10 single-sample move below the threshold)
        raw_jumps: List[dict] = []
        j = 0
        for i in range(len(pts)):
            while pts[i][0] - pts[j][0] > JUMP_WINDOW_S:
                j += 1
            for k in range(i + 1, len(pts)):
                if pts[k][0] - pts[i][0] > JUMP_WINDOW_S:
                    break
                delta = (pts[k][1] - pts[i][1]) / 100.0
                if abs(delta) >= JUMP_THRESHOLD:
                    # keep the largest move per landing timestamp
                    raw_jumps = [r for r in raw_jumps
                                 if r["ts"] != pts[k][0]
                                 or abs(r["delta"]) >= abs(delta)]
                    if all(r["ts"] != pts[k][0] for r in raw_jumps):
                        raw_jumps.append({"ts": pts[k][0],
                                          "delta": round(delta, 3)})
        # merge markers within 60s (a sustained move would otherwise report
        # once per post-jump sample against the pre-jump anchor)
        raw_jumps.sort(key=lambda x: x["ts"])
        merged_jumps: List[dict] = []
        for r in raw_jumps:
            if merged_jumps and r["ts"] - merged_jumps[-1]["ts"] < 60:
                if abs(r["delta"]) > abs(merged_jumps[-1]["delta"]):
                    merged_jumps[-1] = r
            else:
                merged_jumps.append(r)
        jumps = [{"ts": r["ts"], "delta": r["delta"],
                  "news": news_for(ticker, r["ts"])}
                 for r in sorted(merged_jumps, key=lambda x: -abs(x["delta"]))[:10]]
        # bucket to ~180 points for a clean simplified chart
        if pts:
            span_ts = max(window_s, pts[-1][0] - pts[0][0])
            bucket = max(1.0, span_ts / 180)
            buckets: Dict[int, list] = {}
            for ts, price in pts:
                b = int(ts // bucket)
                buckets.setdefault(b, []).append((ts, price))
            series = [[round(b * bucket, 1),
                       round(sum(p for _, p in v) / len(v), 2)]
                      for b, v in sorted(buckets.items())]
        else:
            series = []
        return jsonify({"ticker": ticker, "window": span,
                        "window_seconds": window_s, "series": series,
                        "jumps": jumps, "granularity_s": bucket if pts else None})

    @app.get("/api/orderbook/<path:ticker>")
    def api_orderbook(ticker: str):
        try:
            ob = client.order_book(ticker)
        except KalshiAPIError as exc:
            return jsonify({"error": str(exc)}), 404
        return jsonify(ob)

    @app.get("/api/jumps")
    def api_jumps():
        window_s = float(request.args.get("window_seconds", JUMP_WINDOW_S))
        threshold = float(request.args.get("threshold", JUMP_THRESHOLD))
        # warm the news cache so jumps come back with their linked stories
        with lock:
            empty_news = not state["news"]
        if empty_news:
            try:
                items = client.get("/news", limit=100).get("news", [])
                with lock:
                    state["news"] = items
            except KalshiAPIError:
                pass
        return jsonify({"threshold": threshold, "window_seconds": window_s,
                        "jumps": detect_jumps(window_s, threshold)})

    @app.get("/api/news")
    def api_news():
        limit = int(request.args.get("limit", 50))
        try:
            payload = client.get("/news", limit=limit)
            items = payload.get("news", [])
            with lock:
                state["news"] = items
        except KalshiAPIError:
            with lock:
                items = state["news"]
        return jsonify({"news": items[:limit]})

    @app.get("/api/portfolio")
    def api_portfolio():
        try:
            bal = client.balance()
            pos = client.positions().get("positions", [])
            orders = client.orders().get("orders", [])[:30]
            trades = client.trades().get("trades", [])[:30]
        except KalshiAPIError as exc:
            return jsonify({"error": str(exc)}), 502
        return jsonify({"balance": bal, "positions": pos, "orders": orders,
                        "trades": trades})

    @app.get("/api/performance")
    def api_performance():
        out = {}
        for path, key in (("reports/performance.json", "performance"),
                          ("data/backtest_report.json", "backtest"),
                          ("data/freshness_report.md", "freshness_md")):
            if os.path.exists(path):
                if path.endswith(".json"):
                    with open(path) as f:
                        out[key] = json.load(f)
                else:
                    with open(path) as f:
                        out[key] = f.read()
        # ledger verification status
        try:
            from ..strategy.ledger import Ledger
            led = Ledger(os.environ.get("LEDGER_PATH", "ledger/picks.jsonl"))
            ok, msg = led.verify()
            out["ledger"] = {"verified": ok, "message": msg,
                             "tip": led.publish_tip(),
                             "entries": len(led.entries)}
        except Exception as exc:  # noqa: BLE001
            out["ledger"] = {"verified": False, "message": str(exc)}
        return jsonify(out)

    @app.get("/api/suggestions")
    def api_suggestions():
        path = "site/content/suggestions.json"
        if os.path.exists(path):
            with open(path) as f:
                return jsonify(json.load(f))
        return jsonify({"suggestions": []})

    return app


def main():  # pragma: no cover - server entry
    key_id = os.environ.get("KALSHI_KEY_ID") or open(
        "secrets/kalshi_demo_key_id.txt").read().strip()
    pem = os.environ.get("KALSHI_PRIVATE_KEY") or open(
        "secrets/kalshi_demo_key.pem").read()
    base = os.environ.get("KALSHI_BASE_URL",
                          "http://127.0.0.1:8099/trade-api/v2")
    client = KalshiClient(key_id=key_id, private_key_pem=pem, base_url=base)
    app = create_app(client)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)),
            threaded=True)


if __name__ == "__main__":
    main()
