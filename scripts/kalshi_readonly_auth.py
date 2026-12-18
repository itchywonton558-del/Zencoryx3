#!/usr/bin/env python3
"""One-request, read-only authentication probe for the Kalshi demo API.

Emits only AUTHENTICATION_SUCCEEDED or AUTHENTICATION_FAILED. Never logs
credentials, signatures, response bodies, or account/balance data.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.kalshi.signing import headers_for, load_signing_key

BASE_URL = "https://external-api.demo.kalshi.co/trade-api/v2"
API_PATH = "/trade-api/v2/portfolio/balance"


def check_auth(key_id: str, private_key_pem: str, http=requests) -> bool:
    """Return whether the demo API accepts a signed read-only balance request."""
    if not key_id or not private_key_pem:
        return False
    try:
        signing_key = load_signing_key(private_key_pem)
        headers = headers_for(signing_key, key_id, "GET", API_PATH, int(time.time() * 1000))
        response = http.get(
            BASE_URL + "/portfolio/balance",
            headers=headers,
            timeout=20,
            allow_redirects=False,
        )
        return 200 <= response.status_code < 300
    except Exception:  # Deliberately suppress exception text; it may contain sensitive data.
        return False


def main() -> int:
    succeeded = check_auth(
        os.environ.get("KALSHI_KEY_ID", ""),
        os.environ.get("KALSHI_PRIVATE_KEY", ""),
    )
    print("AUTHENTICATION_SUCCEEDED" if succeeded else "AUTHENTICATION_FAILED")
    return 0 if succeeded else 1


if __name__ == "__main__":
    sys.exit(main())
