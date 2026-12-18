from __future__ import annotations

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.kalshi_readonly_auth import API_PATH, BASE_URL, check_auth


class Response:
    def __init__(self, status_code: int):
        self.status_code = status_code
        self.text = "SENSITIVE RESPONSE MUST NOT BE PRINTED"


class HttpStub:
    def __init__(self, status_code: int):
        self.status_code = status_code
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return Response(self.status_code)


def ed25519_pem() -> str:
    key = Ed25519PrivateKey.generate()
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()


def test_auth_probe_uses_only_one_authenticated_read_request():
    http = HttpStub(200)
    assert check_auth("test-key-id", ed25519_pem(), http)
    assert len(http.calls) == 1
    url, kwargs = http.calls[0]
    assert url == BASE_URL + "/portfolio/balance"
    assert kwargs["allow_redirects"] is False
    assert kwargs["headers"]["KALSHI-ACCESS-KEY"] == "test-key-id"
    assert "KALSHI-ACCESS-SIGNATURE" in kwargs["headers"]
    assert API_PATH == "/trade-api/v2/portfolio/balance"


def test_auth_probe_fails_closed_without_credentials_or_on_http_failure():
    http = HttpStub(401)
    assert check_auth("", ed25519_pem(), http) is False
    assert http.calls == []
    assert check_auth("test-key-id", ed25519_pem(), http) is False
    assert len(http.calls) == 1


def test_auth_probe_does_not_follow_redirects():
    http = HttpStub(302)
    assert check_auth("test-key-id", ed25519_pem(), http) is False
    assert http.calls[0][1]["allow_redirects"] is False
