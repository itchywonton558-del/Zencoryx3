"""Kalshi request signing (Ed25519).

Documented convention (Kalshi trade API v2, demo host):

    message   = f"{timestamp_ms}{METHOD}{path}"
    signature = base64(Ed25519_sign(private_key, message))
    headers   = KALSHI-ACCESS-KEY: <key id>
                KALSHI-ACCESS-TIMESTAMP: <timestamp_ms>
                KALSHI-ACCESS-SIGNATURE: <signature>

``path`` is the request path *including* the ``/trade-api/v2`` prefix and excluding the query
string; query parameters are sent as part of the URL and are not signed.

**Verification status: unverified against the live API.** The documentation host is not
reachable from this session's sandbox, so the convention above is implemented but was never
accepted or rejected by Kalshi. ``tests/test_signing.py`` proves the signature is a valid
Ed25519 signature over that exact message using the derived public key — that is a
cryptographic check, not an API acceptance check. See docs/limitations.html and
https://docs.kalshi.com/ for manual review.

Secret handling: the private key is only ever read from ``KALSHI_PRIVATE_KEY`` (PEM string) or
``KALSHI_PRIVATE_KEY_PATH`` (file path). It is never written to disk by this repository and
never included in a request body, log line, or web page.
"""

from __future__ import annotations

import base64
import os
import time
from dataclasses import dataclass

API_PREFIX = "/trade-api/v2"

BASES = {
    "demo": "https://demo-api.kalshi.co",
    "demo-alt": "https://external-api.demo.kalshi.co",
    "prod": "https://api.elections.kalshi.com",
}

WS_BASES = {
    "demo": "wss://demo-api.kalshi.co/trade-api/ws/v2",
    "demo-alt": "wss://external-api-ws.demo.kalshi.co/trade-api/ws/v2",
    "prod": "wss://api.elections.kalshi.com/trade-api/ws/v2",
}


class SigningUnavailable(RuntimeError):
    """Raised when the `cryptography` package (optional extra) is not installed."""


def _load_private_key_material(pem: str | None = None, path: str | None = None) -> bytes:
    if pem:
        return pem.encode("utf-8")
    path = path or os.environ.get("KALSHI_PRIVATE_KEY_PATH")
    if path:
        with open(os.path.expanduser(path), "rb") as fh:
            return fh.read()
    env = os.environ.get("KALSHI_PRIVATE_KEY")
    if env:
        # allow "\n" escapes when the key is stored in a single-line secret
        return env.replace("\\n", "\n").encode("utf-8")
    raise SigningUnavailable(
        "no key material: set KALSHI_PRIVATE_KEY_PATH or KALSHI_PRIVATE_KEY")


def key_id(explicit: str | None = None) -> str:
    kid = explicit or os.environ.get("KALSHI_KEY_ID")
    if not kid:
        raise SigningUnavailable("no key id: set KALSHI_KEY_ID")
    return kid


@dataclass
class Signer:
    key_id: str
    private_key_pem: bytes | None = None

    def __post_init__(self) -> None:
        if self.private_key_pem is None:
            self.private_key_pem = _load_private_key_material()
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
            from cryptography.hazmat.primitives.serialization import load_pem_private_key
        except ModuleNotFoundError as exc:  # pragma: no cover - optional extra
            raise SigningUnavailable(
                "install the optional extra: pip install cryptography") from exc
        key = load_pem_private_key(self.private_key_pem, password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise SigningUnavailable("key is not an Ed25519 private key")
        self._key = key

    # -- core ---------------------------------------------------------------------------
    @staticmethod
    def message(timestamp_ms: int, method: str, path: str) -> bytes:
        if not path.startswith("/"):
            path = "/" + path
        return f"{timestamp_ms}{method.upper()}{path}".encode("utf-8")

    def sign(self, message: bytes) -> str:
        return base64.b64encode(self._key.sign(message)).decode("ascii")

    def headers(self, method: str, path: str, timestamp_ms: int | None = None
                ) -> dict[str, str]:
        ts = int(timestamp_ms if timestamp_ms is not None else time.time() * 1000)
        sig = self.sign(self.message(ts, method, path))
        return {
            "KALSHI-ACCESS-KEY": self.key_id,
            "KALSHI-ACCESS-TIMESTAMP": str(ts),
            "KALSHI-ACCESS-SIGNATURE": sig,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    # -- verification helpers (no network) ----------------------------------------------
    def public_key_hex(self) -> str:
        """Raw 32-byte Ed25519 public key, hex. Safe to publish; the private half is not."""
        from cryptography.hazmat.primitives import serialization
        return self._key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        ).hex()

    def self_check(self, method: str = "GET", path: str = API_PREFIX + "/exchange/status",
                   timestamp_ms: int | None = None) -> dict[str, object]:
        """Sign a sample request and verify the signature with the derived public key."""
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        ts = int(timestamp_ms if timestamp_ms is not None else time.time() * 1000)
        msg = self.message(ts, method, path)
        sig = base64.b64decode(self.sign(msg))
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.public_key_hex()))
        try:
            pub.verify(sig, msg)
            ok = True
            err = ""
        except InvalidSignature as exc:  # pragma: no cover
            ok, err = False, str(exc)
        return {
            "message": msg.decode("utf-8"),
            "signature_b64": base64.b64encode(sig).decode("ascii"),
            "public_key_hex": self.public_key_hex(),
            "verified_locally": ok,
            "error": err,
            "key_id": self.key_id,
            "verified_by_api": False,
            "note": "local cryptographic check only; API acceptance unverified",
        }
