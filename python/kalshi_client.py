"""Kalshi demo API client — REST + WebSocket, RSA-PSS signing.

Docs: https://demo-api.kalshi.co/trade-api/v2  (demo)
      https://external-api.demo.kalshi.co/trade-api/v2 (external demo)
      WS: wss://demo-api.kalshi.co/trade-api/ws/v2

Auth headers (per Kalshi API docs):
  KALSHI-ACCESS-KEY: <key id>
  KALSHI-ACCESS-SIGNATURE: base64(RSA-PSS sign of "<timestamp_ms><method><path>")
  KALSHI-ACCESS-TIMESTAMP: <ms since epoch>

Credentials come ONLY from env vars KALSHI_KEY_ID / KALSHI_PRIVATE_KEY.
Never commit a private key. If a key was ever pasted in chat, rotate it first.
"""
from __future__ import annotations
import base64, json, os, time
from typing import Any, Optional
from urllib.parse import quote

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

DEMO_BASE = "https://demo-api.kalshi.co/trade-api/v2"
EXTERNAL_BASE = "https://external-api.demo.kalshi.co/trade-api/v2"
WS_DEMO = "wss://demo-api.kalshi.co/trade-api/ws/v2"


class KalshiError(RuntimeError):
    pass


def _load_private_key() -> Any:
    pem = os.environ.get("KALSHI_PRIVATE_KEY", "")
    if not pem:
        raise KalshiError("KALSHI_PRIVATE_KEY env var not set. Refusing to proceed.")
    from cryptography.hazmat.primitives import serialization
    return serialization.load_pem_private_key(pem.encode(), password=None)


def sign_request(private_key: Any, timestamp_ms: str, method: str, path: str) -> str:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    if not isinstance(private_key, rsa.RSAPrivateKey):
        raise KalshiError("RSA private key required by official Kalshi starter client; rotate exposed keys")
    msg = f"{timestamp_ms}{method.upper()}{path.split('?')[0]}".encode()
    sig = private_key.sign(msg, padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                                            salt_length=hashes.SHA256().digest_size), hashes.SHA256())
    return base64.b64encode(sig).decode()


class KalshiClient:
    def __init__(self, base: str = DEMO_BASE, key_id: Optional[str] = None,
                 private_key: Any = None, session: Any = None):
        self.base = base.rstrip("/")
        if self.base not in {DEMO_BASE, EXTERNAL_BASE}:
            raise KalshiError("Refusing to trade or authenticate: not a supported demo endpoint.")
        self.key_id = os.environ.get("KALSHI_KEY_ID", "") if key_id is None else key_id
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
        if method.upper() not in {"GET", "HEAD"}:
            raise KalshiError("Mutation disabled pending lifecycle validation")
        if not path.startswith("/") or path.startswith("//") or ".." in path.split("/") or "?" in path:
            raise KalshiError("Refusing malformed API path")
        url = self.base + path
        r = self._session.request(method, url, headers=self._headers(method, path),
                                  params=params, json=body, timeout=30, allow_redirects=False)
        if not 200 <= r.status_code < 300:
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
        """side: 'bid'|'ask'; prices in cents. Demo only — never call live base."""
        if self.base not in {DEMO_BASE, EXTERNAL_BASE}:
            raise KalshiError("Refusing to trade: base URL is not a demo endpoint.")
        raise KalshiError("Execution disabled pending official order-schema, risk-limit and reconciliation validation")

    def cancel_order(self, order_id: str) -> dict:
        raise KalshiError("Execution disabled pending reconciliation validation")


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
            **{field: m.get(field) for field in (
                "yes_bid_dollars", "yes_ask_dollars", "no_bid_dollars", "no_ask_dollars",
                "last_price_dollars", "volume_fp", "open_interest_fp")},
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
