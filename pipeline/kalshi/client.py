"""Minimal Kalshi trade-API v2 client (standard library only for transport).

Live status in this repository: **never successfully called.** The sandbox this project was
built in cannot reach ``demo-api.kalshi.co`` (curl returns 000), so every method here is
implemented but unexercised against a real endpoint. Instead of hiding that, ``probe()``
records the exact failure (exception class, message, elapsed ms, resolved URL) into
``artifacts/`` so the claim "we could not reach it" is evidence rather than a promise.

Endpoints implemented (see docs.kalshi.com for the authoritative schema):

    GET  /exchange/status
    GET  /markets                      GET /markets/{ticker}
    GET  /markets/{ticker}/orderbook    GET /markets/{ticker}/trades
    GET  /portfolio/balance             GET /portfolio/positions
    GET  /portfolio/orders              POST /portfolio/orders
    DELETE /portfolio/orders/{order_id} GET /portfolio/fills

Everything market-data is unauthenticated; portfolio calls are Ed25519-signed.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, asdict
from typing import Any

from .signing import API_PREFIX, BASES, Signer, key_id

USER_AGENT = "Zencoryx3-research/1.0 (+paper research; not trading advice)"


@dataclass
class Response:
    ok: bool
    status: int | None
    url: str
    method: str
    data: dict[str, Any] | None = None
    error: str = ""
    error_kind: str = ""        # "network" | "http" | "decode" | "signing" | ""
    elapsed_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class KalshiClient:
    def __init__(self, env: str = "demo", *, signer: Signer | None = None,
                 base_url: str | None = None, timeout: float = 15.0,
                 key_id_value: str | None = None):
        self.env = env
        self.base_url = (base_url or BASES.get(env, BASES["demo"])).rstrip("/")
        self.timeout = timeout
        self._signer = signer
        self._key_id = key_id_value or (signer.key_id if signer else None)

    # -- auth ---------------------------------------------------------------------------
    @property
    def signer(self) -> Signer:
        if self._signer is None:
            self._signer = Signer(key_id=key_id_value_or(self._key_id))
        return self._signer

    # -- transport ----------------------------------------------------------------------
    def _url(self, path: str, params: dict[str, Any] | None) -> tuple[str, str]:
        if not path.startswith("/"):
            path = "/" + path
        full = path if path.startswith(API_PREFIX) else API_PREFIX + path
        query = ("?" + urllib.parse.urlencode(params)) if params else ""
        return self.base_url + full + query, full

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None,
                body: dict[str, Any] | None = None, signed: bool = False,
                extra_headers: dict[str, str] | None = None) -> Response:
        url, signed_path = self._url(path, params)
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if extra_headers:
            headers.update(extra_headers)
        if signed:
            try:
                headers.update(self.signer.headers(method, signed_path))
            except Exception as exc:  # SigningUnavailable or key errors
                return Response(False, None, url, method,
                                error=f"{type(exc).__name__}: {exc}", error_kind="signing")
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=payload, headers=headers, method=method.upper())
        started = time.time()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as fh:
                raw = fh.read()
                status = fh.status
            ms = int((time.time() - started) * 1000)
            try:
                data = json.loads(raw.decode("utf-8")) if raw else {}
            except json.JSONDecodeError:
                return Response(False, status, url, method, error="response was not JSON",
                                error_kind="decode", elapsed_ms=ms)
            return Response(True, status, url, method, data=data, elapsed_ms=ms)
        except urllib.error.HTTPError as exc:
            ms = int((time.time() - started) * 1000)
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:400]
            except Exception:
                pass
            return Response(False, exc.code, url, method,
                            error=f"HTTP {exc.code}: {detail}".strip(),
                            error_kind="http", elapsed_ms=ms)
        except Exception as exc:  # URLError, timeout, DNS, TLS
            ms = int((time.time() - started) * 1000)
            return Response(False, None, url, method,
                            error=f"{type(exc).__name__}: {exc}",
                            error_kind="network", elapsed_ms=ms)

    # -- public market data -------------------------------------------------------------
    def exchange_status(self) -> Response:
        return self.request("GET", "/exchange/status")

    def markets(self, **params: Any) -> Response:
        return self.request("GET", "/markets", params={k: v for k, v in params.items() if v is not None})

    def market(self, ticker: str) -> Response:
        return self.request("GET", f"/markets/{ticker}")

    def orderbook(self, ticker: str, depth: int | None = None) -> Response:
        return self.request("GET", f"/markets/{ticker}/orderbook",
                            params={"depth": depth} if depth else None)

    def trades(self, ticker: str, limit: int = 100) -> Response:
        return self.request("GET", f"/markets/{ticker}/trades", params={"limit": limit})

    def series(self) -> Response:
        return self.request("GET", "/series")

    def events(self, **params: Any) -> Response:
        return self.request("GET", "/events", params={k: v for k, v in params.items() if v is not None})

    # -- portfolio (signed) -------------------------------------------------------------
    def balance(self) -> Response:
        return self.request("GET", "/portfolio/balance", signed=True)

    def positions(self) -> Response:
        return self.request("GET", "/portfolio/positions", signed=True)

    def orders(self, status: str | None = None) -> Response:
        return self.request("GET", "/portfolio/orders", params={"status": status}, signed=True)

    def fills(self, limit: int = 100) -> Response:
        return self.request("GET", "/portfolio/fills", params={"limit": limit}, signed=True)

    def create_order(self, *, ticker: str, side: str, action: str, count: int,
                     yes_price: int | None = None, no_price: int | None = None,
                     order_type: str = "limit", client_order_id: str | None = None) -> Response:
        body: dict[str, Any] = {
            "ticker": ticker, "client_order_id": client_order_id or f"zen-{int(time.time()*1000)}",
            "side": side.lower(), "action": action.lower(), "count": int(count),
            "type": order_type,
        }
        if yes_price is not None:
            body["yes_price"] = int(yes_price)
        if no_price is not None:
            body["no_price"] = int(no_price)
        return self.request("POST", "/portfolio/orders", body=body, signed=True)

    def cancel_order(self, order_id: str) -> Response:
        return self.request("DELETE", f"/portfolio/orders/{order_id}", signed=True)

    # -- evidence -----------------------------------------------------------------------
    def probe(self) -> dict[str, Any]:
        """Record reachability without raising. This is what artifacts/probe_*.json holds."""
        r = self.exchange_status()
        return {
            "env": self.env,
            "base_url": self.base_url,
            "endpoint": "/trade-api/v2/exchange/status",
            "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "reachable": r.ok,
            "http_status": r.status,
            "error_kind": r.error_kind,
            "error": r.error,
            "elapsed_ms": r.elapsed_ms,
            "key_configured": bool(self._key_id or key_id_present()),
        }


def key_id_value_or(explicit: str | None) -> str:
    return explicit or key_id()


def key_id_present() -> bool:
    import os
    return bool(os.environ.get("KALSHI_KEY_ID"))
