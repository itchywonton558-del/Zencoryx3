"""Read-only Kalshi demo auth probe. Prints only success/failure.

Requires KALSHI_KEY_ID and KALSHI_PRIVATE_KEY in the environment. This is
intentionally restricted to a GET of /portfolio/balance on the demo host.
"""
from __future__ import annotations

import base64
import os
import time
from urllib.parse import urlparse

import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

BASE = "https://external-api.demo.kalshi.co/trade-api/v2"
PATH = "/portfolio/balance"


def main() -> int:
    try:
        key_id = os.environ["KALSHI_KEY_ID"]
        pem = os.environ["KALSHI_PRIVATE_KEY"].replace("\\n", "\n")
        if not key_id or not pem:
            raise ValueError("missing credentials")
        private_key = serialization.load_pem_private_key(pem.encode("utf-8"), password=None)
        if not isinstance(private_key, Ed25519PrivateKey):
            raise ValueError("unexpected key type")
        timestamp = str(int(time.time() * 1000))
        full_path = urlparse(BASE).path.rstrip("/") + PATH
        message = f"{timestamp}GET{full_path}".encode("utf-8")
        signature = base64.b64encode(private_key.sign(message)).decode("ascii")
        response = requests.get(
            BASE + PATH,
            headers={
                "KALSHI-ACCESS-KEY": key_id,
                "KALSHI-ACCESS-TIMESTAMP": timestamp,
                "KALSHI-ACCESS-SIGNATURE": signature,
                "Accept": "application/json",
            },
            timeout=20,
            allow_redirects=False,
        )
        success = 200 <= response.status_code < 300
    except Exception:
        success = False
    print("KALSHI_DEMO_AUTHENTICATION_SUCCEEDED" if success else "KALSHI_DEMO_AUTHENTICATION_FAILED")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
