"""Kalshi demo REST client with Ed25519 (or RSA-PSS) request signing.

Demo bases (user-provided):
  https://demo-api.kalshi.co/trade-api/v2
  https://external-api.demo.kalshi.co/trade-api/v2
WebSocket: wss://demo-api.kalshi.co/trade-api/ws/v2

Signing — verified against GitHub-hosted references:
  * Kalshi/kalshi-starter-code-python (official starter) — signature message is
    ``timestamp_ms + method + path`` with the query string removed. The request
    body is NOT signed.
  * ryanfrigo/kalshi-ai-trading-bot @ 2026-12-13 — Ed25519 keys sign the message
    text directly; RSA keys sign with RSA-PSS over SHA-256.
  * rodlaf/KalshiMarketMaker, zostaff/poly-arbitrage-bot, arshka/pykalshi —
    all sign timestamp+method+path (no body).

Order creation — verified against ryanfrigo/kalshi-ai-trading-bot @ 2026-12-13:
  Kalshi deprecated ``POST /trade-api/v2/portfolio/orders`` (legacy side=yes/no,
  action=buy/sell, prices in cents) with HTTP 410. The current endpoint is
  ``POST /trade-api/v2/portfolio/events/orders`` and quotes the unified order
  book from the YES leg (``side`` is ``bid``/``ask``, ``count`` is a string with
  two decimals, ``price`` is the YES-leg price in dollars as a string).

Private key is read from the ``KALSHI_PRIVATE_KEY`` env var only. It is never
logged, never committed, and never sent to the browser.
"""
from __future__ import annotations

import base64
import os
import time
import uuid
from urllib.parse import quote, urlencode, urlparse

try:
    import requests
except ImportError:  # pragma: no cover - exercised only without requests
    requests = None

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa
except ImportError:  # pragma: no cover
    serialization = None
    hashes = None
    ed25519 = None
    padding = None
    rsa = None

BASE_DEMO = "https://demo-api.kalshi.co/trade-api/v2"
BASE_EXTERNAL = "https://external-api.demo.kalshi.co/trade-api/v2"
API_PREFIX = "/trade-api/v2"


class KalshiError(RuntimeError):
    """Raised on transport errors, HTTP errors, or refused (non-demo) trades."""


def _load_private_key(pem: str):
    """Load an Ed25519 or RSA private key from PEM text."""
    if serialization is None:
        raise KalshiError("cryptography not installed: pip install cryptography")
    return serialization.load_pem_private_key(pem.encode(), password=None)


def sign_text(private_key, text: str) -> str:
    """Base64 signature of ``text`` using the scheme that matches the key type.

    Ed25519 signs the text itself; RSA signs with RSA-PSS over SHA-256.
    Source: Kalshi official starter + ryanfrigo/kalshi-ai-trading-bot.
    """
    message = text.encode("utf-8")
    if isinstance(private_key, ed25519.Ed25519PrivateKey):
        signature = private_key.sign(message)
    elif isinstance(private_key, rsa.RSAPrivateKey):
        signature = private_key.sign(
            message,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                        salt_length=padding.PSS.DIGEST_LENGTH),
            hashes.SHA256(),
        )
    else:
        raise KalshiError("unsupported private key type")
    return base64.b64encode(signature).decode("utf-8")


class KalshiClient:
    def __init__(self, key_id: str | None = None, private_key_pem: str | None = None,
                 base: str = BASE_DEMO, session=None, order_schema: str = "v2"):
        self.key_id = key_id or os.environ.get("KALSHI_KEY_ID", "")
        self.base = base.rstrip("/")
        self.order_schema = order_schema
        self._session = session or (requests.Session() if requests else None)
        pem = private_key_pem or os.environ.get("KALSHI_PRIVATE_KEY", "")
        self._key = None
        if pem:
            try:
                self._key = _load_private_key(pem)
            except Exception:
                # Degrade to public-only; never raise with key material in scope.
                self._key = None

    @property
    def authenticated(self) -> bool:
        return bool(self.key_id and self._key is not None)

    # -------------------------------------------------------------- path safety
    @staticmethod
    def _assert_safe_path(path: str) -> None:
        """Refuse a path that could move a signed request off its endpoint.

        The signature covers ``method + path``. A path that starts with ``//``
        or contains ``..`` would let a caller (or a hostile ticker string) sign
        one endpoint while requesting another, so such paths are rejected
        before anything is signed or sent.
        """
        if not isinstance(path, str) or not path:
            raise KalshiError("request path must be a non-empty string")
        if not path.startswith("/") or path.startswith("//"):
            raise KalshiError(f"request path must be root-relative: {path!r}")
        if "\\" in path:
            raise KalshiError(f"request path must not contain backslashes: {path!r}")
        if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in path):
            raise KalshiError(f"request path must not contain control characters: {path!r}")
        bare = path.split("?")[0]
        if ".." in bare.split("/"):
            raise KalshiError(f"request path must not contain traversal segments: {path!r}")

    @staticmethod
    def _query(params: dict | None) -> str:
        """URL-encode query parameters; tickers and cursors are opaque strings."""
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        return urlencode(clean, doseq=True)

    # ------------------------------------------------------------------ signing
    def _sign(self, timestamp_ms: str, method: str, path: str) -> str:
        # Query string is removed before signing; body is never signed.
        sign_path = path.split("?")[0]
        return sign_text(self._key, f"{timestamp_ms}{method.upper()}{sign_path}")

    def _headers(self, method: str, path: str, body: dict | None) -> dict:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.authenticated:
            ts = str(int(time.time() * 1000))
            prefix = urlparse(self.base).path.rstrip("/")
            headers["KALSHI-ACCESS-KEY"] = self.key_id
            headers["KALSHI-ACCESS-TIMESTAMP"] = ts
            headers["KALSHI-ACCESS-SIGNATURE"] = self._sign(ts, method, prefix + path)
        return headers

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        if self._session is None:
            raise KalshiError("requests not installed; cannot call Kalshi API")
        self._assert_safe_path(path)
        url = self.base + path
        data = None
        if body is not None:
            import json as _json
            data = _json.dumps(body)
        # allow_redirects=False: the request carries signed KALSHI-ACCESS-*
        # headers, so a redirect must never be followed to another host.
        resp = self._session.request(method, url, headers=self._headers(method, path, body),
                                     data=data, timeout=20, allow_redirects=False)
        if 300 <= resp.status_code < 400:
            raise KalshiError(
                f"{method} {path} -> {resp.status_code} redirect refused "
                f"(Location: {resp.headers.get('Location', 'none')})")
        if resp.status_code >= 400:
            raise KalshiError(f"{method} {path} -> {resp.status_code}: {resp.text[:500]}")
        return resp.json()

    # ------------------------------------------------------------------ public
    def get_markets(self, limit: int = 100, **params) -> dict:
        q = self._query({"limit": limit, **params})
        return self._request("GET", f"/markets?{q}")

    def get_market(self, ticker: str) -> dict:
        return self._request("GET", f"/markets/{quote(str(ticker), safe='')}")

    def get_orderbook(self, ticker: str, depth: int = 10) -> dict:
        return self._request("GET", f"/markets/{quote(str(ticker), safe='')}/orderbook?depth={depth}")

    def get_events(self, limit: int = 100, **params) -> dict:
        q = self._query({"limit": limit, **params})
        return self._request("GET", f"/events?{q}")

    def get_market_history(self, ticker: str, **params) -> dict:
        q = self._query(params)
        suffix = f"?{q}" if q else ""
        return self._request("GET", f"/markets/{quote(str(ticker), safe='')}/history{suffix}")

    def get_resolved_markets(self, limit: int = 100, **params) -> list[dict]:
        """Markets that have resolved, with their YES/NO result.

        The demo API returns ``result`` (``"yes"``/``"no"``) on settled markets.
        Anything without a result is left out rather than guessed.
        """
        params.setdefault("limit", limit)
        resp = self.get_markets(**params)
        out = []
        for m in resp.get("markets", []):
            if m.get("result") in ("yes", "no"):
                out.append(m)
        return out

    # ------------------------------------------------------------ authenticated
    def get_balance(self) -> dict:
        return self._request("GET", "/portfolio/balance")

    def get_positions(self, **params) -> dict:
        q = self._query(params)
        return self._request("GET", f"/portfolio/positions?{q}")

    def get_fills(self, **params) -> dict:
        q = self._query(params)
        return self._request("GET", f"/portfolio/fills?{q}")

    def get_orders(self, **params) -> dict:
        q = self._query(params)
        return self._request("GET", f"/portfolio/orders?{q}")

    def get_order(self, order_id: str) -> dict:
        return self._request("GET", f"/portfolio/orders/{quote(str(order_id), safe='')}")

    def get_historical_orders(self, **params) -> dict:
        q = self._query(params)
        return self._request("GET", f"/historical/orders?{q}")

    def get_trades(self, **params) -> dict:
        q = self._query(params)
        return self._request("GET", f"/portfolio/trades?{q}")

    # ------------------------------------------------------------------ trading
    def _check_demo(self) -> None:
        host = urlparse(self.base).netloc
        if "demo" not in host:
            raise KalshiError(f"Refusing to trade: {host} is not a demo endpoint.")

    def place_order(self, ticker: str, side: str, count: int, price_cents: int,
                    action: str = "buy", type_: str = "limit",
                    client_order_id: str | None = None,
                    schema: str | None = None) -> dict:
        """Place a demo order.

        ``side`` is the outcome leg (``"yes"``/``"no"``); ``action`` is
        ``"buy"``/``"sell"``; ``price_cents`` is the price of that leg in cents.

        schema="v2" (default) -> POST /portfolio/events/orders, unified book:
            buy YES -> bid, sell YES -> ask, buy NO -> ask, sell NO -> bid;
            ``price`` is always the YES-leg price in dollars.
        schema="legacy"    -> POST /portfolio/orders (deprecated, HTTP 410).
        """
        self._check_demo()
        schema = schema or self.order_schema
        side_l = side.lower()
        action_l = action.lower()
        if side_l not in ("yes", "no"):
            raise KalshiError(f"side must be 'yes' or 'no', got {side!r}")
        if action_l not in ("buy", "sell"):
            raise KalshiError(f"action must be 'buy' or 'sell', got {action!r}")
        cid = client_order_id or str(uuid.uuid4())
        if schema == "legacy":
            body = {
                "ticker": ticker, "action": action_l, "side": side_l,
                "count": count, "type": type_, "client_order_id": cid,
                "yes_price": price_cents if side_l == "yes" else None,
                "no_price": price_cents if side_l == "no" else None,
            }
            return self._request("POST", "/portfolio/orders", body)
        if schema != "v2":
            raise KalshiError(f"unknown order schema: {schema!r}")
        yes_leg_cents = price_cents if side_l == "yes" else 100 - price_cents
        is_bid = (action_l == "buy" and side_l == "yes") or (action_l == "sell" and side_l == "no")
        tif = "immediate_or_cancel" if type_ == "market" else "good_till_canceled"
        body = {
            "ticker": ticker,
            "side": "bid" if is_bid else "ask",
            "count": f"{float(count):.2f}",
            "price": f"{yes_leg_cents / 100:.4f}",
            "time_in_force": tif,
            "self_trade_prevention_type": "taker_at_cross",
            "client_order_id": cid,
        }
        return self._request("POST", "/portfolio/events/orders", body)

    def cancel_order(self, order_id: str, schema: str = "v2") -> dict:
        self._check_demo()
        if schema == "legacy":
            return self._request("DELETE", f"/portfolio/orders/{order_id}")
        return self._request("DELETE", f"/portfolio/events/orders/{order_id}")
