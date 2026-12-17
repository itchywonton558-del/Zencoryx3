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
    GET  /portfolio/orders              POST /portfolio/events/orders
    DELETE /portfolio/events/orders/{order_id}   GET /portfolio/fills

Everything market-data is unauthenticated; portfolio calls are Ed25519-signed.

Order creation — verified against GitHub-hosted references (2026-12-17):
  * ``Kalshi/kalshi-starter-code-python`` (official starter) confirms the signature
    message is ``timestamp_ms + METHOD + path`` (query excluded, body unsigned).
  * ``ryanfrigo/kalshi-ai-trading-bot`` @ 2026-12-13 documents that the legacy
    ``POST /trade-api/v2/portfolio/orders`` (``side`` yes/no, ``action`` buy/sell,
    ``yes_price``/``no_price`` cents) is deprecated and answers **HTTP 410**. The
    current endpoint is ``POST /trade-api/v2/portfolio/events/orders`` with a
    unified-book payload: ``side`` is ``bid``/``ask``, ``price`` is the YES-leg
    price in dollars (4 dp string) and ``count`` is a 2 dp string.

Mapping used here: buy YES -> bid, sell NO -> bid, sell YES -> ask, buy NO -> ask.
A NO leg priced at ``p`` cents is the YES leg ``100 - p`` cents.

None of this has been accepted by the live demo host from this sandbox (egress is
restricted), so ``probe()`` records the transport result rather than asserting success.
"""

from __future__ import annotations

import json
import os
import re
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
    error_kind: str = ""        # "network" | "http" | "decode" | "signing" | "safety" | ""
    elapsed_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class KalshiClient:
    def __init__(self, env: str = "demo", *, signer: Signer | None = None,
                 base_url: str | None = None, timeout: float = 15.0,
                 key_id_value: str | None = None,
                 allow_demo_mutations: bool = False,
                 min_interval: float = 0.1):
        self.env = env
        self.base_url = (base_url or BASES.get(env, BASES["demo"])).rstrip("/")
        self.timeout = timeout
        self._signer = signer
        self._key_id = key_id_value or (signer.key_id if signer else None)
        # Mutations are disabled by default and require two explicit opt-ins. There is no
        # live-account path: both checks must pass and the environment must be `demo`.
        self.allow_demo_mutations = bool(allow_demo_mutations)
        # Pacing between calls (seconds). The official starter sleeps 100 ms
        # between API calls; pass min_interval=0 to disable (tests).
        self.min_interval = min_interval
        self._last_call_ts: float | None = None

    def _mutations_enabled(self) -> bool:
        parsed = urllib.parse.urlsplit(self.base_url)
        demo_hosts = {"demo-api.kalshi.co", "external-api.demo.kalshi.co"}
        is_demo_url = (parsed.scheme == "https" and parsed.hostname in demo_hosts
                       and parsed.username is None and parsed.password is None
                       and parsed.port in (None, 443) and parsed.path in ("", "/"))
        return (self.env in {"demo", "demo-alt"} and is_demo_url
                and self.allow_demo_mutations
                and os.environ.get("KALSHI_ENABLE_DEMO_ORDERS") == "1")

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

    def _pace(self) -> None:
        """Sleep so consecutive calls are at least min_interval apart."""
        if self.min_interval and self._last_call_ts is not None:
            wait = self.min_interval - (time.monotonic() - self._last_call_ts)
            if wait > 0:
                time.sleep(wait)
        self._last_call_ts = time.monotonic()

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None,
                body: dict[str, Any] | None = None, signed: bool = False,
                extra_headers: dict[str, str] | None = None) -> Response:
        self._pace()
        url, signed_path = self._url(path, params)
        method = method.upper()
        if method not in {"GET", "HEAD", "OPTIONS"} and not self._mutations_enabled():
            return Response(False, None, url, method,
                            error=("order/account mutations disabled; demo requires "
                                   "allow_demo_mutations=True and "
                                   "KALSHI_ENABLE_DEMO_ORDERS=1"),
                            error_kind="safety")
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

    def get_order(self, order_id: str) -> Response:
        return self.request("GET", f"/portfolio/orders/{order_id}", signed=True)

    def find_order_by_client_id(self, client_order_id: str,
                                status: str | None = None
                                ) -> dict[str, Any] | None:
        """GET-only lookup used to reconcile an order whose POST outcome is
        unknown. Returns the order dict or None. Safe to retry."""
        r = self.orders(status=status)
        if not r.ok or not r.data:
            return None
        orders = r.data.get("orders", r.data.get("portfolio_orders", []))
        for o in orders if isinstance(orders, list) else []:
            if isinstance(o, dict) and o.get("client_order_id") == client_order_id:
                return o
        return None

    def fills(self, limit: int = 100) -> Response:
        return self.request("GET", "/portfolio/fills", params={"limit": limit}, signed=True)

    # -- order creation -----------------------------------------------------------------
    @staticmethod
    def _yes_price_dollars(cents: int) -> str:
        return f"{int(cents) / 100:.4f}"

    def _event_order_body(self, *, ticker: str, side: str, action: str, count: int,
                          yes_price: int | None, no_price: int | None,
                          client_order_id: str | None) -> dict[str, Any]:
        """Map the legacy (side, action, yes/no cents) call onto the v2 unified book.

        buy YES / sell NO rest on the bid; sell YES / buy NO rest on the ask. The NO
        leg is expressed as its YES complement (``100 - p`` cents).
        """
        side, action = side.lower(), action.lower()
        if not isinstance(count, int) or isinstance(count, bool) or count <= 0:
            raise ValueError("count must be a positive integer")
        if not ticker or not ticker.strip():
            raise ValueError("ticker must be non-empty")
        if side not in ("yes", "no"):
            raise ValueError(f"side must be 'yes' or 'no', got {side!r}")
        if action not in ("buy", "sell"):
            raise ValueError(f"action must be 'buy' or 'sell', got {action!r}")
        cents = yes_price if side == "yes" else no_price
        if cents is None:
            raise ValueError(f"missing {'yes_price' if side == 'yes' else 'no_price'}")
        if not isinstance(cents, int) or isinstance(cents, bool) or not 1 <= cents <= 99:
            raise ValueError(f"price must be an integer from 1..99 cents, got {cents!r}")
        if side == "no":
            cents = 100 - cents
        book_side = "bid" if (action == "buy") == (side == "yes") else "ask"
        return {
            "ticker": ticker,
            "side": book_side,
            "count": f"{float(count):.2f}",
            "price": self._yes_price_dollars(cents),
            "time_in_force": "good_till_canceled",
            "self_trade_prevention_type": "taker_at_cross",
            "client_order_id": client_order_id or f"zen-{int(time.time()*1000)}",
        }

    def create_order(self, *, ticker: str, side: str, action: str, count: int,
                     yes_price: int | None = None, no_price: int | None = None,
                     order_type: str = "limit", client_order_id: str | None = None,
                     schema: str = "v2") -> Response:
        """Place an order using the current events endpoint only.

        The retained `schema` argument is compatibility-only; the deprecated endpoint is
        deliberately refused and cannot be selected for a request.
        """
        if schema != "v2":
            raise ValueError(f"unsupported or deprecated order schema {schema!r}")
        body = self._event_order_body(ticker=ticker, side=side, action=action,
                                      count=count, yes_price=yes_price,
                                      no_price=no_price,
                                      client_order_id=client_order_id)
        return self.request("POST", "/portfolio/events/orders", body=body, signed=True)

    def cancel_order(self, order_id: str, schema: str = "v2") -> Response:
        if schema != "v2":
            return Response(False, None, self.base_url, "DELETE",
                            error=f"unsupported or deprecated order schema {schema!r}",
                            error_kind="safety")
        if not isinstance(order_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", order_id):
            raise ValueError("order_id must contain only letters, digits, '_' or '-'")
        return self.request("DELETE", f"/portfolio/events/orders/{order_id}", signed=True)

    def resolved_markets(self, **params: Any) -> Response:
        """Markets that already carry a YES/NO result — the resolution feed."""
        return self.request("GET", "/markets",
                            params={k: v for k, v in {**params, "status": "resolved"}.items()
                                    if v is not None})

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
