import base64
import importlib.util
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

SPEC = importlib.util.spec_from_file_location(
    "readonly_auth", Path(__file__).parents[1] / "scripts" / "kalshi_readonly_auth_check.py"
)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def test_probe_signs_demo_balance_get_only(monkeypatch, capsys):
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    monkeypatch.setenv("KALSHI_KEY_ID", "test-key-id")
    monkeypatch.setenv("KALSHI_PRIVATE_KEY", pem)
    captured = {}

    class Response:
        status_code = 200
        text = "must not be printed"

    def fake_get(url, headers, **kwargs):
        captured.update(url=url, headers=headers, kwargs=kwargs)
        signed = (
            headers["KALSHI-ACCESS-TIMESTAMP"] + "GET" + "/trade-api/v2/portfolio/balance"
        ).encode()
        key.public_key().verify(base64.b64decode(headers["KALSHI-ACCESS-SIGNATURE"]), signed)
        return Response()

    monkeypatch.setattr(module.requests, "get", fake_get)
    assert module.main() == 0
    out = capsys.readouterr().out
    assert out.strip() == "KALSHI_DEMO_AUTHENTICATION_SUCCEEDED"
    assert "must not be printed" not in out
    assert captured["url"] == module.BASE + module.PATH
    assert captured["kwargs"]["allow_redirects"] is False
    assert captured["kwargs"]["timeout"] == 20


def test_probe_reports_failure_without_exposing_exception(monkeypatch, capsys):
    monkeypatch.delenv("KALSHI_KEY_ID", raising=False)
    monkeypatch.delenv("KALSHI_PRIVATE_KEY", raising=False)
    assert module.main() == 1
    assert capsys.readouterr().out.strip() == "KALSHI_DEMO_AUTHENTICATION_FAILED"
