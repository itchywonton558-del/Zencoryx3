"""Ed25519 signing: the local cryptographic check, and the honest ceiling on what it proves.

An ephemeral test key is generated here. No real key material is read, written, or printed.
"""

import base64

import pytest

crypto = pytest.importorskip("cryptography", reason="optional extra: pip install cryptography")

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives.serialization import (  # noqa: E402
    Encoding, NoEncryption, PrivateFormat, PublicFormat)

from pipeline.kalshi.signing import API_PREFIX, Signer, SigningUnavailable  # noqa: E402


@pytest.fixture()
def pem() -> bytes:
    key = Ed25519PrivateKey.generate()
    return key.private_bytes(encoding=Encoding.PEM,
                             format=PrivateFormat.PKCS8,
                             encryption_algorithm=NoEncryption())


def test_message_format_is_timestamp_method_path():
    msg = Signer.message(1700000000123, "get", "/trade-api/v2/exchange/status")
    assert msg == b"1700000000123GET/trade-api/v2/exchange/status"


def test_self_check_verifies_locally(pem):
    s = Signer(key_id="test-key-id", private_key_pem=pem)
    out = s.self_check(timestamp_ms=1700000000123)
    assert out["verified_locally"] is True
    assert out["verified_by_api"] is False       # the honest part
    assert out["key_id"] == "test-key-id"
    assert len(out["public_key_hex"]) == 64


def test_headers_carry_the_documented_fields(pem):
    s = Signer(key_id="kid", private_key_pem=pem)
    h = s.headers("GET", API_PREFIX + "/portfolio/balance", timestamp_ms=1700000000123)
    assert h["KALSHI-ACCESS-KEY"] == "kid"
    assert h["KALSHI-ACCESS-TIMESTAMP"] == "1700000000123"
    sig = base64.b64decode(h["KALSHI-ACCESS-SIGNATURE"])
    assert len(sig) == 64


def test_signature_does_not_verify_against_a_different_key(pem):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    s = Signer(key_id="kid", private_key_pem=pem)
    ts = 1700000000123
    msg = s.message(ts, "GET", API_PREFIX + "/portfolio/balance")
    sig = base64.b64decode(s.headers("GET", API_PREFIX + "/portfolio/balance", ts)
                           ["KALSHI-ACCESS-SIGNATURE"])
    other = Ed25519PrivateKey.generate().public_key()
    with pytest.raises(InvalidSignature):
        other.verify(sig, msg)
    # ...and the real public key does accept it
    pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(s.public_key_hex()))
    pub.verify(sig, msg)


def test_private_key_never_appears_in_self_check_output(pem):
    s = Signer(key_id="kid", private_key_pem=pem)
    out = s.self_check()
    blob = repr(out)
    assert "PRIVATE KEY" not in blob
    assert pem.decode().splitlines()[1][:20] not in blob


def test_missing_key_material_raises(monkeypatch):
    monkeypatch.delenv("KALSHI_PRIVATE_KEY", raising=False)
    monkeypatch.delenv("KALSHI_PRIVATE_KEY_PATH", raising=False)
    with pytest.raises(SigningUnavailable):
        Signer(key_id="kid")


def test_key_id_required(monkeypatch, pem):
    monkeypatch.delenv("KALSHI_KEY_ID", raising=False)
    from pipeline.kalshi.signing import key_id
    with pytest.raises(SigningUnavailable):
        key_id()
