"""Verification tests for the Kalshi client.

These encode the signed-message and order-schema rules verified against
GitHub-hosted Kalshi references (see docs/VERIFICATION.md). They run fully
offline with a fake session.
"""
import base64
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.kalshi_client import KalshiClient, KalshiError, API_PREFIX


class FakeResp:
    def __init__(self, payload, status=200):
        self._p = payload
        self.status_code = status
        self.text = str(payload)

    def json(self):
        return self._p


class FakeSession:
    def __init__(self, payload=None):
        self.calls = []
        self.payload = payload or {}

    def request(self, method, url, headers=None, data=None, timeout=None):
        self.calls.append({"method": method, "url": url, "headers": headers,
                           "body": data})
        if url.endswith("/markets") or "/markets?" in url:
            return FakeResp({"markets": self.payload.get("markets", [])})
        if url.endswith("/portfolio/events/orders"):
            return FakeResp({"order": {"order_id": "oid", "client_order_id": "cid"}})
        if url.endswith("/portfolio/orders"):
            return FakeResp({"order": {"order_id": "oid-legacy"}})
        return FakeResp({})


def make_client(session, base="https://demo-api.kalshi.co/trade-api/v2"):
    key = Ed25519PrivateKey.generate()
    return KalshiClient(key_id="test-key", private_key_pem=_pem(key),
                        base=base, session=session), key


def _pem(key) -> str:
    from cryptography.hazmat.primitives import serialization
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()


class TestSigning(unittest.TestCase):
    def test_get_signature_excludes_query_and_body(self):
        sess = FakeSession()
        client, key = make_client(sess)
        client.get_markets(limit=5)
        call = sess.calls[0]
        ts = call["headers"]["KALSHI-ACCESS-TIMESTAMP"]
        sig = base64.b64decode(call["headers"]["KALSHI-ACCESS-SIGNATURE"])
        msg = f"{ts}GET{API_PREFIX}/markets".encode()
        key.public_key().verify(sig, msg)  # raises if the scheme is wrong

    def test_post_signature_excludes_body(self):
        sess = FakeSession()
        client, key = make_client(sess)
        client.place_order("TEST-1", "yes", 10, 52)
        call = sess.calls[0]
        self.assertEqual(call["method"], "POST")
        ts = call["headers"]["KALSHI-ACCESS-TIMESTAMP"]
        sig = base64.b64decode(call["headers"]["KALSHI-ACCESS-SIGNATURE"])
        msg = f"{ts}POST{API_PREFIX}/portfolio/events/orders".encode()
        key.public_key().verify(sig, msg)

    def test_public_request_has_no_auth_headers(self):
        sess = FakeSession()
        client = KalshiClient(base="https://demo-api.kalshi.co/trade-api/v2",
                              session=sess)
        client.get_markets()
        self.assertNotIn("KALSHI-ACCESS-KEY", sess.calls[0]["headers"])


class TestOrderSchema(unittest.TestCase):
    def test_v2_payload_is_unified_book(self):
        sess = FakeSession()
        client, _ = make_client(sess)
        client.place_order("TEST-1", "yes", 10, 52)
        body = sess.calls[0]["body"]
        import json
        body = json.loads(body)
        self.assertEqual(sess.calls[0]["url"],
                         "https://demo-api.kalshi.co/trade-api/v2/portfolio/events/orders")
        self.assertEqual(body["ticker"], "TEST-1")
        self.assertEqual(body["side"], "bid")          # buy YES -> bid
        self.assertEqual(body["count"], "10.00")
        self.assertEqual(body["price"], "0.5200")      # YES-leg dollars
        self.assertEqual(body["time_in_force"], "good_till_canceled")
        self.assertIn("client_order_id", body)

    def test_v2_no_leg_maps_to_yes_short(self):
        sess = FakeSession()
        client, _ = make_client(sess)
        client.place_order("TEST-1", "no", 5, 40, action="buy")
        import json
        body = json.loads(sess.calls[0]["body"])
        self.assertEqual(body["side"], "ask")          # buy NO -> ask
        self.assertEqual(body["price"], "0.6000")      # 100 - 40 = 60c YES leg

    def test_legacy_payload(self):
        sess = FakeSession()
        client, _ = make_client(sess)
        client.place_order("TEST-1", "yes", 10, 52, schema="legacy")
        import json
        body = json.loads(sess.calls[0]["body"])
        self.assertEqual(sess.calls[0]["url"],
                         "https://demo-api.kalshi.co/trade-api/v2/portfolio/orders")
        self.assertEqual(body["action"], "buy")
        self.assertEqual(body["yes_price"], 52)
        self.assertIsNone(body["no_price"])

    def test_non_demo_base_refused(self):
        sess = FakeSession()
        client, _ = make_client(sess, base="https://api.elections.kalshi.com/trade-api/v2")
        with self.assertRaises(KalshiError):
            client.place_order("TEST-1", "yes", 1, 50)

    def test_bad_side_or_action_rejected(self):
        sess = FakeSession()
        client, _ = make_client(sess)
        with self.assertRaises(KalshiError):
            client.place_order("TEST-1", "maybe", 1, 50)
        with self.assertRaises(KalshiError):
            client.place_order("TEST-1", "yes", 1, 50, action="hold")


class TestResolutions(unittest.TestCase):
    def test_resolved_markets_keep_only_yes_no(self):
        payload = {"markets": [
            {"ticker": "A", "result": "yes"},
            {"ticker": "B", "result": "no"},
            {"ticker": "C", "result": None},
            {"ticker": "D"},
        ]}
        sess = FakeSession(payload=payload)
        client, _ = make_client(sess)
        resolved = client.get_resolved_markets()
        self.assertEqual({m["ticker"] for m in resolved}, {"A", "B"})


if __name__ == "__main__":
    unittest.main()
