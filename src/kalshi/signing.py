"""Kalshi request signing (Ed25519) — scheme verified against official docs.

Sources (retrieved 2026-12-17 via web_search of docs.kalshi.com):
  https://docs.kalshi.com/getting_started/api_keys
  https://docs.kalshi.com/getting_started/quick_start_authenticated_requests

Pre-sign text  = timestamp_ms + HTTP_METHOD + path   (NO query string)
Signature      = base64(Ed25519_sign(pre_sign_text))   (RFC 8032, 64 bytes)
Headers        = KALSHI-ACCESS-KEY (key id)
                 KALSHI-ACCESS-TIMESTAMP (ms since epoch)
                 KALSHI-ACCESS-SIGNATURE (base64)
Timestamp must be within 30 seconds of Kalshi's clock (401 header_timestamp_expired).
"""
from __future__ import annotations

import base64
import time
from typing import Tuple

from nacl.signing import SigningKey
from nacl.encoding import RawEncoder

# Documented tolerance; enforced client-side so we fail fast.
TIMESTAMP_TOLERANCE_MS = 30_000


def load_signing_key(pem: str) -> SigningKey:
    """Load an Ed25519 PKCS#8 PEM ('-----BEGIN PRIVATE KEY-----') into a SigningKey."""
    import textwrap

    lines = [ln for ln in pem.strip().splitlines() if "-----" not in ln]
    raw = base64.b64decode("".join(lines))
    # PKCS#8 Ed25519: last 32 bytes of DER are the seed.
    if len(raw) < 34 or raw[0] != 0x30:
        raise ValueError("not a PKCS#8 DER document")
    seed = raw[-32:]
    return SigningKey(seed, encoder=RawEncoder)


def presign_text(timestamp_ms: int, method: str, path: str) -> str:
    """Build the pre-sign string: timestamp + method + path (query stripped)."""
    path_no_query = path.split("?")[0]
    return f"{timestamp_ms}{method.upper()}{path_no_query}"


def sign_request(signing_key: SigningKey, timestamp_ms: int, method: str, path: str) -> str:
    """Return base64 Ed25519 signature for the request."""
    msg = presign_text(timestamp_ms, method, path).encode("utf-8")
    signed = signing_key.sign(msg).signature
    return base64.b64encode(signed).decode("ascii")


def verify_request(signature_b64: str, key_id: str, expected_key_id: str,
                   timestamp_ms: int, method: str, path: str,
                   public_key_hex_or_b64: str, now_ms: int | None = None) -> Tuple[bool, str]:
    """Emulator-side verification: signature valid, key matches, timestamp fresh."""
    from nacl.signing import VerifyKey

    if key_id != expected_key_id:
        return False, "INVALID_KEY"
    now = now_ms if now_ms is not None else int(time.time() * 1000)
    if abs(now - timestamp_ms) > TIMESTAMP_TOLERANCE_MS:
        return False, "header_timestamp_expired"
    try:
        sig = base64.b64decode(signature_b64)
        vk = VerifyKey(bytes.fromhex(public_key_hex_or_b64)
                       if all(c in "0123456789abcdefABCDEF" for c in public_key_hex_or_b64)
                       else base64.b64decode(public_key_hex_or_b64))
        vk.verify(presign_text(timestamp_ms, method, path).encode("utf-8"), sig)
        return True, "ok"
    except Exception as exc:  # noqa: BLE001 - any verify failure is auth failure
        return False, f"INCORRECT_API_KEY_SIGNATURE:{exc.__class__.__name__}"


def headers_for(signing_key: SigningKey, key_id: str, method: str, path: str,
                now_ms: int | None = None) -> dict:
    ts = now_ms if now_ms is not None else int(time.time() * 1000)
    return {
        "KALSHI-ACCESS-KEY": key_id,
        "KALSHI-ACCESS-TIMESTAMP": str(ts),
        "KALSHI-ACCESS-SIGNATURE": sign_request(signing_key, ts, method, path),
    }
