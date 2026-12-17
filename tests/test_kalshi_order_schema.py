"""Kalshi order schema: the live client must post the current v2 payload.

The deprecated ``POST /trade-api/v2/portfolio/orders`` answers HTTP 410, so the
client must not use it by default. These tests intercept ``urllib.request.urlopen``
and assert on the exact request that would leave the process — no network, no key.
"""

from __future__ import annotations

import io
import json
import urllib.request

import pytest

from pipeline.kalshi.client import KalshiClient


class _FakeHTTPResponse(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def read(self, *args):
        return super().read(*args)


class Recorder:
    """Stand-in for urlopen that records the outgoing request."""

    def __init__(self, status=200, payload=None):
        self.status = status
        self.payload = payload if payload is not None else {"order_id": "o-1"}
        self.calls = []

    def __call__(self, req, timeout=None):
        body = req.data.decode("utf-8") if req.data else None
        self.calls.append({
            "method": req.get_method(),
            "url": req.full_url,
            "path": req.selector if hasattr(req, "selector") else req.full_url,
            "headers": dict(req.header_items()),
            "body": json.loads(body) if body else None,
        })
        return _FakeHTTPResponse(json.dumps(self.payload).encode("utf-8"))


@pytest.fixture()
def recorder(monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(urllib.request, "urlopen", rec)
    return rec


@pytest.fixture()
def signer():
    """Ephemeral throwaway key — order placement is signed, so a signer is required."""
    crypto = pytest.importorskip("cryptography", reason="optional extra: cryptography")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import (Encoding, NoEncryption,
                                                              PrivateFormat)
    pem = Ed25519PrivateKey.generate().private_bytes(
        encoding=Encoding.PEM, format=PrivateFormat.PKCS8,
        encryption_algorithm=NoEncryption())
    from pipeline.kalshi.signing import Signer
    return Signer(key_id="test-key-id", private_key_pem=pem)


@pytest.fixture()
def client(signer):
    return KalshiClient(env="demo", signer=signer)


def _post_path(rec):
    return [c for c in rec.calls if c["method"] == "POST"][0]


@pytest.mark.parametrize("side,action,yes,no,expect_side,expect_price", [
    ("yes", "buy", 60, None, "bid", "0.6000"),
    ("no", "sell", None, 40, "bid", "0.6000"),   # NO 40c == YES 60c
    ("yes", "sell", 60, None, "ask", "0.6000"),
    ("no", "buy", None, 40, "ask", "0.6000"),
])
def test_v2_order_body_maps_side_action_to_book(recorder, client, side, action, yes, no,
                                                expect_side, expect_price):
    r = client.create_order(ticker="NBA-GAME", side=side, action=action, count=10,
                            yes_price=yes, no_price=no, client_order_id="c-1")
    assert r.ok is True
    post = _post_path(recorder)
    assert post["url"].endswith("/trade-api/v2/portfolio/events/orders")
    assert post["url"].count("?") == 0                      # query excluded from signing
    body = post["body"]
    assert body["ticker"] == "NBA-GAME"
    assert body["side"] == expect_side
    assert body["price"] == expect_price
    assert body["count"] == "10.00"
    assert body["time_in_force"] in ("good_till_canceled", "immediate_or_cancel")
    assert body["client_order_id"] == "c-1"
    assert "yes_price" not in body and "no_price" not in body


def test_default_schema_is_v2_not_the_deprecated_endpoint(recorder, client):
    client.create_order(ticker="T", side="yes", action="buy", count=1, yes_price=50)
    assert "/portfolio/events/orders" in _post_path(recorder)["url"]


def test_legacy_schema_still_available(recorder, client):
    client.create_order(ticker="T", side="yes", action="buy", count=1, yes_price=50,
                        schema="legacy")
    post = _post_path(recorder)
    assert post["url"].endswith("/trade-api/v2/portfolio/orders")
    assert post["body"]["yes_price"] == 50


def test_cancel_uses_events_path(recorder, client):
    client.cancel_order("o-9")
    call = [c for c in recorder.calls if c["method"] == "DELETE"][0]
    assert call["url"].endswith("/trade-api/v2/portfolio/events/orders/o-9")


@pytest.mark.parametrize("kwargs,match", [
    (dict(side="maybe", action="buy", yes_price=50), "side must be"),
    (dict(side="yes", action="hold", yes_price=50), "action must be"),
    (dict(side="yes", action="buy"), "missing yes_price"),
    (dict(side="yes", action="buy", yes_price=0), "1..99"),
    (dict(side="yes", action="buy", yes_price=100), "1..99"),
])
def test_bad_order_input_raises_before_any_request(recorder, client, kwargs, match):
    with pytest.raises(ValueError, match=match):
        client.create_order(ticker="T", count=1, **kwargs)
    assert recorder.calls == []


def test_unknown_schema_raises(recorder, client):
    with pytest.raises(ValueError, match="unknown order schema"):
        client.create_order(ticker="T", side="yes", action="buy", count=1, yes_price=50,
                            schema="v3")
    assert recorder.calls == []


def test_signed_order_carries_kalshi_headers(recorder, client):
    client.create_order(ticker="T", side="yes", action="buy", count=1, yes_price=50)
    headers = {k.lower(): v for k, v in _post_path(recorder)["headers"].items()}
    assert headers["kalshi-access-key"] == "test-key-id"
    assert headers["kalshi-access-signature"]
    assert headers["kalshi-access-timestamp"].isdigit()


def test_resolved_markets_requests_resolved_status(recorder, client):
    client.resolved_markets(limit=5)
    call = recorder.calls[0]
    assert call["url"].endswith("/trade-api/v2/markets?limit=5&status=resolved")
