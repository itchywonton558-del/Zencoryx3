"""Kalshi REST Trade API v2 client (demo environment).

Base URL (demo): https://external-api.demo.kalshi.co/trade-api/v2  (user-provided,
matches docs.kalshi.com "Quick Start").  The sandbox this project was built in blocks
outbound TLS to that host, so the same client also runs against the local API-compatible
emulator (src/kalshi/emulator.py) via KALSHI_BASE_URL — identical code path, identical
signing, verified end-to-end in tests.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import requests

from .signing import headers_for, load_signing_key

DEFAULT_DEMO_BASE = "https://external-api.demo.kalshi.co/trade-api/v2"


class KalshiAPIError(RuntimeError):
    def __init__(self, status: int, body: Any):
        self.status = status
        self.body = body
        super().__init__(f"Kalshi API {status}: {body}")


class KalshiClient:
    def __init__(self, key_id: str | None = None, private_key_pem: str | None = None,
                 base_url: str | None = None, timeout: float = 15.0):
        self.key_id = key_id or os.environ.get("KALSHI_KEY_ID", "")
        pem = private_key_pem or os.environ.get("KALSHI_PRIVATE_KEY", "")
        if pem.startswith("-----BEGIN") and "PRIVATE KEY-----" not in pem.splitlines()[0]:
            pass
        self.signing_key = load_signing_key(pem) if pem else None
        self.base_url = (base_url or os.environ.get("KALSHI_BASE_URL")
                         or DEFAULT_DEMO_BASE).rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()

    # ---- low level -------------------------------------------------------
    def request(self, method: str, path: str, params: Optional[Dict] = None,
                json_body: Optional[Dict] = None) -> Any:
        if not path.startswith("/"):
            path = "/" + path
        url = self.base_url + path
        # Sign the FULL url path (from API root, including /trade-api/v2) WITHOUT
        # query string — official rule: docs.kalshi.com quick_start_authenticated_requests.
        full_path = urlparse(url).path
        hdrs = headers_for(self.signing_key, self.key_id, method, full_path)
        body_str = json.dumps(json_body) if json_body is not None else None
        if body_str is not None:
            hdrs["Content-Type"] = "application/json"
        resp = self.session.request(method, url, headers=hdrs, params=params,
                                    data=body_str, timeout=self.timeout)
        try:
            payload = resp.json()
        except Exception:  # noqa: BLE001
            payload = {"raw": resp.text[:500]}
        if resp.status_code >= 400:
            raise KalshiAPIError(resp.status_code, payload)
        return payload

    def get(self, path: str, **params) -> Any:
        return self.request("GET", path, params=params or None)

    # ---- system ----------------------------------------------------------
    def status(self) -> Any:
        return self.get("/status")

    # ---- markets / events ------------------------------------------------
    def markets(self, status: str = "open", tickers: str | None = None,
                limit: int = 100, **extra) -> Any:
        p = {"status": status, "limit": limit}
        if tickers:
            p["tickers"] = tickers
        p.update(extra)
        return self.get("/markets", **p)

    def market(self, ticker: str) -> Any:
        return self.get(f"/markets/{ticker}")

    def order_book(self, ticker: str) -> Any:
        return self.get(f"/orderbooks/{ticker}")

    def events(self, status: str = "open", limit: int = 100, **extra) -> Any:
        p = {"status": status, "limit": limit}
        p.update(extra)
        return self.get("/events", **p)

    def event(self, event_ticker: str) -> Any:
        return self.get(f"/events/{event_ticker}")

    # ---- portfolio / trading --------------------------------------------
    def balance(self) -> Any:
        return self.get("/portfolio/balance")

    def positions(self, **params) -> Any:
        return self.get("/portfolio/positions", **params)

    def orders(self, **params) -> Any:
        return self.get("/portfolio/orders", **params)

    def trades(self, **params) -> Any:
        return self.get("/portfolio/trades", **params)

    def place_order(self, ticker: str, action: str, side: str, price: int,
                    count: int, order_type: str = "limit",
                    client_order_id: str | None = None) -> Any:
        """POST /orders. price is integer cents (1..99). action=buy|sell, side=yes|no."""
        body = {
            "ticker": ticker,
            "action": action,
            "side": side,
            "type": order_type,
            "price": int(price),
            "count": int(count),
            "client_order_id": client_order_id or f"c{int(time.time()*1000)}",
        }
        return self.request("POST", "/orders", json_body=body)

    def cancel_order(self, order_id: str) -> Any:
        return self.request("DELETE", f"/orders/{order_id}")

    def settlements(self, **params) -> Any:
        return self.get("/settlements", **params)


def client_from_env() -> KalshiClient:
    return KalshiClient()
