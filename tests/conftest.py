import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

KEY_ID = "6a77cab2-a10a-41ff-a364-14c9a32fee8d"
KEY_PATH = os.path.join(os.path.dirname(__file__), "..", "secrets",
                        "kalshi_demo_key.pem")
_KEY_CACHE = {"pem": None}


def load_pem() -> str:
    """Demo PEM when present; ephemeral Ed25519 key otherwise (CI has no PEM —
    tests must stay self-sufficient and still exercise real sign/verify)."""
    if _KEY_CACHE["pem"] is not None:
        return _KEY_CACHE["pem"]
    if os.path.exists(KEY_PATH):
        with open(KEY_PATH) as f:
            pem = f.read()
    else:  # pragma: no cover - exercised only in CI (no PEM in the repo)
        import base64
        seed = os.urandom(32)
        # PKCS#8 Ed25519 private key wrapper (RFC 8410 prefix + 32-byte seed)
        der = bytes.fromhex("302e020100300506032b657004220420") + seed
        b64 = base64.b64encode(der).decode()
        pem = ("-----BEGIN PRIVATE KEY-----\n"
               + "\n".join(b64[i:i + 64] for i in range(0, len(b64), 64))
               + "\n-----END PRIVATE KEY-----\n")
    _KEY_CACHE["pem"] = pem
    return pem


def load_key_id() -> str:
    p = os.path.join(os.path.dirname(__file__), "..", "secrets",
                     "kalshi_demo_key_id.txt")
    if not os.path.exists(p):  # pragma: no cover - CI fallback
        return KEY_ID
    with open(p) as f:
        return f.read().strip()
