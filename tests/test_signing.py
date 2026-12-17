"""Signing tests against the official Kalshi scheme (docs.kalshi.com)."""
import base64
import time

from nacl.signing import SigningKey

from src.kalshi.signing import (headers_for, load_signing_key, presign_text,
                                sign_request, verify_request)
from tests.conftest import KEY_ID, load_pem


def test_presign_strips_query():
    ts = 1766000000000
    assert presign_text(ts, "get", "/trade-api/v2/portfolio/orders?limit=5") == \
        f"{ts}GET/trade-api/v2/portfolio/orders"
    assert presign_text(ts, "POST", "/trade-api/v2/orders") == \
        f"{ts}POST/trade-api/v2/orders"


def test_real_demo_key_loads_and_round_trips():
    k = load_signing_key(load_pem())
    ts = int(time.time() * 1000)
    sig = sign_request(k, ts, "GET", "/trade-api/v2/portfolio/balance")
    # signature must be valid base64 of 64 bytes (Ed25519)
    assert len(base64.b64decode(sig)) == 64
    pub = bytes(k.verify_key).hex()
    ok, reason = verify_request(sig, KEY_ID, KEY_ID, ts, "GET",
                                "/trade-api/v2/portfolio/balance", pub)
    assert ok and reason == "ok"


def test_verify_rejects_tampered_path_and_stale_timestamp():
    k = load_signing_key(load_pem())
    ts = int(time.time() * 1000)
    sig = sign_request(k, ts, "GET", "/trade-api/v2/portfolio/balance")
    pub = bytes(k.verify_key).hex()
    ok, _ = verify_request(sig, KEY_ID, KEY_ID, ts, "GET",
                           "/trade-api/v2/portfolio/positions", pub)
    assert not ok
    ok2, reason2 = verify_request(sig, KEY_ID, KEY_ID, ts - 120_000, "GET",
                                  "/trade-api/v2/portfolio/balance", pub)
    assert not ok2 and "expired" in reason2
    ok3, _ = verify_request(sig, "wrong-key-id", KEY_ID, ts, "GET",
                            "/trade-api/v2/portfolio/balance", pub)
    assert not ok3


def test_headers_for_shape():
    k = SigningKey.generate()
    h = headers_for(k, KEY_ID, "GET", "/trade-api/v2/status?x=1")
    assert set(h) == {"KALSHI-ACCESS-KEY", "KALSHI-ACCESS-TIMESTAMP",
                      "KALSHI-ACCESS-SIGNATURE"}
    assert h["KALSHI-ACCESS-KEY"] == KEY_ID
    assert int(h["KALSHI-ACCESS-TIMESTAMP"]) <= int(time.time() * 1000)
