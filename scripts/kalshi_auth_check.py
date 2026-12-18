#!/usr/bin/env python3
"""Read-only Kalshi DEMO authentication check.

Sends ONE signed GET /portfolio/balance (no order endpoints, no writes) to the
demo hosts and records only whether authentication succeeded.

Official references (verified 2026-12-18):
  * Get Balance: https://docs.kalshi.com/api-reference/portfolio/get-balance
  * API keys / signing (pre-sign = timestamp_ms + METHOD + path without query,
    Ed25519 signs the message directly, timestamp within 30 s):
    https://docs.kalshi.com/getting_started/api_keys

Secrets come from env vars KALSHI_KEY_ID and KALSHI_PRIVATE_KEY (GitHub Actions
secrets). They are never printed, written, or committed. The output artifact
contains only status fields.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

import requests
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    load_der_private_key,
    load_pem_private_key,
)

# Demo hosts only. The production host is deliberately NOT listed.
HOSTS = [
    "https://external-api.demo.kalshi.co",  # docs sample host (demo)
    "https://demo-api.kalshi.co",           # repo demo host
]
PATH = "/trade-api/v2/portfolio/balance"
MAX_ATTEMPTS = 4
BACKOFF_S = [2, 5, 10, 20]
OUT = Path("artifacts/auth_check/kalshi_auth_check.json")


def load_key(raw: str):
    """Accept PEM (PKCS#8) or a bare base64 DER PKCS#8 blob. Returns (key, format)."""
    text = raw.strip().replace("\\n", "\n")
    if "BEGIN" in text:
        key = load_pem_private_key(text.encode("utf-8"), password=None)
        fmt = "pem"
    else:
        der = base64.b64decode("".join(text.split()))
        key = load_der_private_key(der, password=None)
        fmt = "der_base64"
    if not isinstance(key, Ed25519PrivateKey):
        raise UnsupportedAlgorithm("key is not Ed25519")
    return key, fmt


def signed_headers(key: Ed25519PrivateKey, key_id: str, method: str, path: str) -> dict:
    ts = str(int(time.time() * 1000))
    message = f"{ts}{method}{path.split('?')[0]}".encode("utf-8")
    sig = base64.b64encode(key.sign(message)).decode("ascii")
    return {
        "KALSHI-ACCESS-KEY": key_id,
        "KALSHI-ACCESS-TIMESTAMP": ts,
        "KALSHI-ACCESS-SIGNATURE": sig,
        "Accept": "application/json",
    }


def main() -> int:
    key_id = (os.environ.get("KALSHI_KEY_ID") or "").strip()
    raw_key = os.environ.get("KALSHI_PRIVATE_KEY") or ""
    result = {
        "checked_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "check": "read-only GET /portfolio/balance (demo)",
        "orders_placed": 0,
        "attempts": 0,
        "auth_ok": False,
        "http_status": None,
        "host": None,
        "error_code": None,
        "key_format": None,
    }
    if not key_id or not raw_key.strip():
        missing = [n for n, v in (("KALSHI_KEY_ID", key_id), ("KALSHI_PRIVATE_KEY", raw_key.strip())) if not v]
        result["error_code"] = "missing_secret:" + ",".join(missing)
    else:
        try:
            key, fmt = load_key(raw_key)
            result["key_format"] = fmt
        except Exception as exc:  # noqa: BLE001 - never echo the key or the parser text
            result["error_code"] = f"key_parse_failed:{type(exc).__name__}"
            key = None
        if key is not None:
            for host in HOSTS:
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    result["attempts"] = result.get("attempts", 0) + 1
                    try:
                        resp = requests.get(host + PATH,
                                            headers=signed_headers(key, key_id, "GET", PATH),
                                            timeout=20)
                    except requests.RequestException as exc:
                        result["error_code"] = f"network:{type(exc).__name__}"
                        time.sleep(BACKOFF_S[min(attempt - 1, len(BACKOFF_S) - 1)])
                        continue
                    result["host"] = host
                    result["http_status"] = resp.status_code
                    if resp.status_code == 200:
                        result["auth_ok"] = True
                        result["error_code"] = None
                        break
                    try:
                        result["error_code"] = str(resp.json().get("code") or f"http_{resp.status_code}")
                    except ValueError:
                        result["error_code"] = f"http_{resp.status_code}"
                    # Retry only transient failures; a 401/403 is final.
                    if resp.status_code in (429,) or resp.status_code >= 500:
                        time.sleep(BACKOFF_S[min(attempt - 1, len(BACKOFF_S) - 1)])
                        continue
                    break
                if result["auth_ok"]:
                    break
                status = result["http_status"]
                # A final (non-transient) answer from one host is not retried on the fallback host.
                if status is not None and status != 429 and status < 500:
                    break
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    status = "AUTH OK" if result["auth_ok"] else "AUTH FAILED"
    print(f"{status}: host={result['host']} http={result['http_status']} "
          f"error_code={result['error_code']} orders_placed=0")
    return 0 if result["auth_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
