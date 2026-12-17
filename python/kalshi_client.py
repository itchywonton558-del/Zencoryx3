"""Kalshi demo API client — REST + WebSocket, Ed25519 signing.

Docs: https://demo-api.kalshi.co/trade-api/v2  (demo)
      https://external-api.demo.kalshi.co/trade-api/v2 (external demo)
      WS: wss://demo-api.kalshi.co/trade-api/ws/v2

Auth headers (per Kalshi API docs):
  KALSHI-ACCESS-KEY: <key id>
  KALSHI-ACCESS-SIGNATURE: base64(Ed25519 sign of "<timestamp_ms><method><path>")
  KALSHI-ACCESS-TIMESTAMP: <ms since epoch>

Credentials come ONLY from env vars KALSHI_KEY_ID / KALSHI_PRIVATE_KEY.
Never commit a private key. If a key was ever pasted in chat, rotate it first.
"""
from __future__ import annotations
import base64, json, os, time
from typing import Any, Optional
from urllib.parse import quote, urlparse

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

DEMO_BASE = "https://demo-api.kalshi.co/trade-api/v2"
EXTERNAL_BASE = "https://external-api.demo.kalshi.co/trade-api/v2"
WS_DEMO = "wss://demo-api.kalshi.co/trade-api/ws/v2"
ALLOWED_DEMO_HOSTS = {"demo-api.kalshi.co", "external-api.demo.kalshi.co"}


class KalshiError(RuntimeError):
    pass


def _load_private_key() -> Any:
    pem = os.environ.get("KALSHI_PRIVATE_KEY", "")
    if not pem:
        raise KalshiError("KALSHI_PRIVATE_KEY env var not set. Refusing to proceed.")
    from cryptography.hazmat.primitives import serialization
    return serialization.load_pem_private_key(pem.encode(), password=None)


def sign_request(private_key: Any, timestamp_ms: str, method: str, path: str) -> str:
    msg = f"{timestamp_ms}{method.upper()}{path}".encode()
    sig = private_key.sign(msg)  # Ed25519
    return base64.b64encode(sig).decode()


class KalshiClient:
    def __init__(self, base: str = DEMO_BASE, key_id: Optional[str] = None,
                 private_key: Any = None, session: Any = None):
        parsed = urlparse(base)
        if parsed.scheme != "https" or parsed.hostname not in ALLOWED_DEMO_HOSTS or parsed.path.rstrip("/") != "/trade-api/v2":
            raise KalshiError("Refusing non-allowlisted Kalshi demo host or API path.")
        self.base = base.rstrip("/")
        self.key_id = key_id or os.environ.get("KALSHI_KEY_ID", "")
        self._pk = private_key or (_load_private_key() if self.key_id else None)
        self._session = session or (requests.Session() if requests else None)
        if self._session is None and session is None:
            raise KalshiError("requests not installed: pip install requests")

    def _headers(self, method: str, path: str) -> dict:
        ts = str(int(time.time() * 1000))
        h = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.key_id and self._pk:
            # Kalshi signs timestamp + method + FULL path (incl. /trade-api/v2 prefix)
            from urllib.parse import urlparse
            full_path = urlparse(self.base).path.rstrip("/") + path
            h["KALSHI-ACCESS-KEY"] = self.key_id
            h["KALSHI-ACCESS-TIMESTAMP"] = ts
            h["KALSHI-ACCESS-SIGNATURE"] = sign_request(self._pk, ts, method, full_path)
        return h

    def request(self, method: str, path: str, params: Optional[dict] = None,
                body: Optional[dict] = None) -> dict:
        if not path.startswith("/") or path.startswith("//") or ".." in path.split("/"):
            raise KalshiError("Refusing malformed API path.")
        url = self.base + path
        r = self._session.request(method, url, headers=self._headers(method, path),
                                  params=params, json=body, timeout=30)
        if r.status_code >= 400:
            raise KalshiError(f"{method} {path} -> {r.status_code}: {r.text[:500]}")
        return r.json()

    # --- public / read endpoints ---
    def exchange_status(self) -> dict:
        return self.request("GET", "/exchange/status")

    def markets(self, **params) -> dict:
        return self.request("GET", "/markets", params=params)

    def market(self, ticker: str) -> dict:
        return self.request("GET", f"/markets/{quote(ticker, safe='')}")

    def market_history(self, ticker: str, **params) -> dict:
        return self.request("GET", f"/markets/{quote(ticker, safe='')}/history", params=params)

    def orderbook(self, ticker: str, depth: int = 10) -> dict:
        return self.request("GET", f"/markets/{quote(ticker, safe='')}/orderbook", params={"depth": depth})

    # --- portfolio (authenticated) ---
    def balance(self) -> dict:
        return self.request("GET", "/portfolio/balance")

    def positions(self) -> dict:
        return self.request("GET", "/portfolio/positions")

    def fills(self, **params) -> dict:
        return self.request("GET", "/portfolio/fills", params=params)

    def orders(self, **params) -> dict:
        return self.request("GET", "/portfolio/orders", params=params)

    def place_order(self, ticker: str, side: str, count: int, yes_price: int,
                    no_price: Optional[int] = None, **extra) -> dict:
        """Order placement is fail-closed until official schema and market mapping are verified.

        The static UI and current workflow never enable these environment flags.
        Do not treat this placeholder as a validated trading adapter.
        """
        if os.environ.get("KALSHI_DEMO_TRADING_ENABLED") != "true":
            raise KalshiError("Demo order placement is disabled; no order was sent.")
        if os.environ.get("KALSHI_ORDER_SCHEMA_VERIFIED") != "true":
            raise KalshiError("Order placement blocked until official request schema is verified.")
        raise KalshiError("Order adapter intentionally disabled pending verified market mapping and audited idempotent order handling.")

    def cancel_order(self, order_id: str) -> dict:
        return self.request("DELETE", f"/portfolio/orders/{quote(order_id, safe='')}")


def snapshot_for_dashboard(client: KalshiClient, out_path: str) -> dict:
    """Pull trending/live markets + orderbooks into a JSON snapshot the static
    dashboard can read without CORS or secrets (public data only)."""
    data = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "markets": [], "orderbooks": {}}
    mkts = client.markets(status="open", limit=100).get("markets", [])
    for m in mkts:
        data["markets"].append({
            "ticker": m.get("ticker"), "title": m.get("title"),
            "category": m.get("category"), "series_ticker": m.get("series_ticker"),
            "yes_bid": m.get("yes_bid"), "yes_ask": m.get("yes_ask"),
            "no_bid": m.get("no_bid"), "no_ask": m.get("no_ask"),
            "last_price": m.get("last_price"), "volume": m.get("volume"),
            "open_interest": m.get("open_interest"),
            "close_time": m.get("close_time"), "status": m.get("status"),
            "result": m.get("result"),
        })
        try:
            data["orderbooks"][m["ticker"]] = client.orderbook(m["ticker"]).get("orderbook", {})
        except KalshiError:
            pass
    with open(out_path, "w") as f:
        json.dump(data, f, indent=2)
    return data


if __name__ == "__main__":
    c = KalshiClient()
    print(json.dumps(c.exchange_status(), indent=2))
