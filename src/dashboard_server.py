"""Live interactive dashboard server (stdlib only).

Serves docs/ static site + JSON APIs:
  GET /api/markets        -> Kalshi markets (live or simulated)
  GET /api/orderbook?ticker= -> liquidity depth
  GET /api/history?ticker=  -> price history (time x price)
  GET /api/portfolio      -> demo portfolio performance
  GET /api/picks          -> gated picks (bet surface data)
  GET /api/projections    -> projection surface data (safe to publish)
  GET /api/jumps          -> price jumps >= $0.10 with context links

Binds 0.0.0.0 for live preview. Polling-based (WS stub in kalshi_client).
"""
from __future__ import annotations
import argparse
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
DATA = os.path.join(ROOT, "data")


def load_json(name: str, default):
    try:
        with open(os.path.join(DATA, name)) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def detect_jumps(history: list[dict], threshold: float = 0.10) -> list[dict]:
    """Detect sharp price jumps >= $0.10 in either direction.
    history: [{ts, price}] sorted by ts. Returns jumps with context."""
    jumps = []
    for prev, curr in zip(history, history[1:]):
        delta = curr["price"] - prev["price"]
        if abs(delta) >= threshold:
            jumps.append({
                "ts": curr["ts"], "prev_price": prev["price"],
                "price": curr["price"], "delta": round(delta, 4),
                "direction": "up" if delta > 0 else "down",
                "context_url": f"https://www.google.com/search?q=Kalshi+{curr.get('ticker','market')}+price+move",
                "note": "Verify linked event/news before acting.",
            })
    return jumps


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=DOCS, **kw)

    def log_message(self, fmt, *args):
        pass

    def _json(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        if path == "/api/markets":
            return self._json(load_json("kalshi_markets.json", {"mode": "SIMULATED", "markets": []}))
        if path == "/api/orderbook":
            ticker = qs.get("ticker", [""])[0]
            books = load_json("kalshi_orderbooks.json", {})
            return self._json(books.get(ticker, {"ticker": ticker, "bids": [], "asks": [], "mode": "SIMULATED"}))
        if path == "/api/history":
            ticker = qs.get("ticker", [""])[0]
            hist = load_json("kalshi_history.json", {})
            series = hist.get(ticker, [])
            return self._json({"ticker": ticker, "series": series,
                               "jumps": detect_jumps(series)})
        if path == "/api/portfolio":
            return self._json(load_json("portfolio.json", {"mode": "SIMULATED", "open": 0, "closed": 0, "realized_pnl_cents": 0, "by_category": {}}))
        if path == "/api/picks":
            return self._json(load_json("picks.json", {"mode": "SIMULATED", "picks": []}))
        if path == "/api/projections":
            return self._json(load_json("projections.json", {"mode": "SIMULATED", "projections": []}))
        if path == "/api/jumps":
            hist = load_json("kalshi_history.json", {})
            all_jumps = []
            for ticker, series in hist.items():
                for j in detect_jumps(series):
                    j["ticker"] = ticker
                    all_jumps.append(j)
            return self._json({"jumps": all_jumps})
        if path == "/api/ledger":
            return self._json(load_json("ledger.json", []))
        if path == "/api/leaderboard":
            return self._json(load_json("leaderboard.json", {"mode": "SIMULATED", "board": []}))
        if path == "/api/injuries":
            return self._json(load_json("injuries.json", {"mode": "SIMULATED", "players": [], "diff": []}))
        if path == "/api/results":
            return self._json(load_json("results.json", {"mode": "SIMULATED", "results": []}))
        if path == "/api/resolutions":
            res = load_json("resolutions.json", None)
            if res is not None:
                return self._json(res)
            markets = load_json("kalshi_markets.json", {"markets": []}).get("markets", [])
            return self._json({"resolutions": [
                m for m in markets if m.get("result") in ("yes", "no")]})
        if path == "/api/verification":
            return self._json(load_json("verification/audit.json", {"mode": "unverified", "rows": []}))
        if path == "/":
            self.path = "/index.html"
        return super().do_GET()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    print(f"Dashboard on 0.0.0.0:{args.port} serving {DOCS}")
    server.serve_forever()


if __name__ == "__main__":
    main()
