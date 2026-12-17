"""Kalshi demo REST client with Ed25519 signing.

Demo bases (user-provided):
  https://demo-api.kalshi.co/trade-api/v2
  https://external-api.demo.kalshi.co/trade-api/v2
WebSocket: wss://demo-api.kalshi.co/trade-api/ws/v2

Auth: Ed25519. Headers: KALSHI-ACCESS-KEY, KALSHI-ACCESS-TIMESTAMP (ms),
KALSHI-ACCESS-SIGNATURE (base64 of signature over timestamp+method+path+body).
Private key read from env KALSHI_PRIVATE_KEY only. NEVER log or commit it.
"""
from __future__ import annotations
import base64
import os
import time

try:
    import requests
except ImportError:
    requests = None

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
except ImportError:
    Ed25519PrivateKey = None

BASE_DEMO = "https://demo-api.kalshi.co/trade-api/v2"
BASE_EXTERNAL = "https://external-api.demo.kalshi.co/trade-api/v2"


class KalshiClient:
    def __init__(self, key_id: str | None = None, private_key_pem: str | None = None,
                 base: str = BASE_DEMO, session=None):
        self.key_id = key_id or os.environ.get("KALSHI_KEY_ID", "")
        self.base = base.rstrip("/")
        self._session = session or (requests.Session() if requests else None)
        pem = private_key_pem or os.environ.get("KALSHI_PRIVATE_KEY", "")
        self._key = None
        if pem and Ed25519PrivateKey is not None:
            try:
                self._key = serialization.load_pem_private_key(
                    pem.encode(), password=None)
            except Exception:
                self._key = None  # degrade to public-only; never raise with key material

    @property
    def authenticated(self) -> bool:
        return bool(self.key_id and self._key is not None)

    def _sign(self, timestamp_ms: str, method: str, path: str, body: str) -> str:
        msg = f"{timestamp_ms}{method}{path}{body}".encode()
        sig = self._key.sign(msg)
        return base64.b64encode(sig).decode()

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        if self._session is None:
            raise RuntimeError("requests not installed; cannot call Kalshi API")
        url = self.base + path
        headers = {"Content-Type": "application/json"}
        data = None
        if self.authenticated:
            ts = str(int(time.time() * 1000))
            body_str = ""
            if body is not None:
                import json as _json
                body_str = _json.dumps(body)
                data = body_str
            headers["KALSHI-ACCESS-KEY"] = self.key_id
            headers["KALSHI-ACCESS-TIMESTAMP"] = ts
            headers["KALSHI-ACCESS-SIGNATURE"] = self._sign(ts, method, path, body_str)
        resp = self._session.request(method, url, headers=headers, data=data, timeout=20)
        resp.raise_for_status()
        return resp.json()

    # Public (no auth needed)
    def get_markets(self, limit: int = 100, **params) -> dict:
        q = "&".join(f"{k}={v}" for k, v in {"limit": limit, **params}.items())
        return self._request("GET", f"/markets?{q}")

    def get_market(self, ticker: str) -> dict:
        return self._request("GET", f"/markets/{ticker}")

    def get_orderbook(self, ticker: str, depth: int = 10) -> dict:
        return self._request("GET", f"/markets/{ticker}/orderbook?depth={depth}")

    def get_events(self, limit: int = 100, **params) -> dict:
        q = "&".join(f"{k}={v}" for k, v in {"limit": limit, **params}.items())
        return self._request("GET", f"/events?{q}")

    def get_market_history(self, ticker: str, **params) -> dict:
        q = "&".join(f"{k}={v}" for k, v in params.items())
        suffix = f"?{q}" if q else ""
        return self._request("GET", f"/markets/{ticker}/history{suffix}")

    # Authenticated (demo trading)
    def get_balance(self) -> dict:
        return self._request("GET", "/portfolio/balance")

    def get_positions(self) -> dict:
        return self._request("GET", "/portfolio/positions")

    def get_fills(self) -> dict:
        return self._request("GET", "/portfolio/fills")

    def place_order(self, ticker: str, side: str, count: int, price_cents: int,
                    type_: str = "limit") -> dict:
        return self._request("POST", "/portfolio/orders", {
            "ticker": ticker, "side": side, "count": count,
            "yes_price": price_cents if side == "yes" else None,
            "no_price": price_cents if side == "no" else None,
            "type": type_,
        })

    def cancel_order(self, order_id: str) -> dict:
        return self._request("DELETE", f"/portfolio/orders/{order_id}")
