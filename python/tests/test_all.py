"""Mock-tested verification: Kalshi signing, ledger, props engine, gates.
Run: python -m pytest python/tests/ -q  (or plain python python/tests/test_all.py)
"""
import base64, json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from kalshi_client import KalshiClient, sign_request, KalshiError
from ledger import hash_pick, append_pick, settle, verify_all
from props_engine import scan_slate, parlay_price, implied_prob
from strategies import evaluate_gates, log_trade
import data_pipeline


class FakeResp:
    def __init__(self, payload, status=200):
        self._p, self.status_code, self.text = payload, status, json.dumps(payload)

    def json(self):
        return self._p


class FakeSession:
    def __init__(self):
        self.calls = []

    def request(self, method, url, headers=None, params=None, json=None, timeout=None):
        self.calls.append((method, url, headers, json))
        if url.endswith("/exchange/status"):
            return FakeResp({"exchange_status": "active"})
        if "/markets/" in url and url.endswith("/orderbook"):
            return FakeResp({"orderbook": {"yes": [[50, 10]], "no": [[49, 5]]}})
        if url.endswith("/markets"):
            return FakeResp({"markets": [{"ticker": "TEST-1", "title": "Test",
                                          "yes_bid": 50, "yes_ask": 52, "last_price": 51}]})
        if url.endswith("/portfolio/orders") and method == "POST":
            return FakeResp({"order": {"order_id": "abc", "ticker": json["ticker"]}})
        return FakeResp({})


def make_client():
    pk = Ed25519PrivateKey.generate()
    sess = FakeSession()
    c = KalshiClient(base="https://demo-api.kalshi.co/trade-api/v2", key_id="test-key",
                     private_key=pk, session=sess)
    return c, sess, pk


def test_signing_roundtrip():
    c, sess, pk = make_client()
    assert c.exchange_status()["exchange_status"] == "active"
    _, _, headers, _ = sess.calls[0]
    assert headers["KALSHI-ACCESS-KEY"] == "test-key"
    sig = base64.b64decode(headers["KALSHI-ACCESS-SIGNATURE"])
    msg = f"{headers['KALSHI-ACCESS-TIMESTAMP']}GET/trade-api/v2/exchange/status".encode()
    pk.public_key().verify(sig, msg)  # raises if invalid
    print("PASS signing")


def test_place_order_demo_only():
    c, _, _ = make_client()
    r = c.place_order("TEST-1", "bid", 5, 50)
    assert r["order"]["order_id"] == "abc"
    try:
        KalshiClient(base="https://api.elections.kalshi.com/trade-api/v2",
                     key_id="k", private_key=Ed25519PrivateKey.generate(),
                     session=FakeSession()).place_order("X", "bid", 1, 50)
        raise AssertionError("live base must be refused")
    except KalshiError:
        pass
    print("PASS demo-only guard")


def test_ledger_tamper_evident():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "ledger.jsonl")
        pick = {"player": "P", "line": 20.5, "league": "NBA"}
        h = append_pick(pick, path)
        assert verify_all(path)["ok"]
        assert settle(h, "won", "https://official.example/final", path)
        assert verify_all(path)["ok"]
        # tamper
        rows = [json.loads(l) for l in open(path)]
        rows[0]["pick"]["line"] = 99
        open(path, "w").write("\n".join(json.dumps(r) for r in rows))
        assert not verify_all(path)["ok"]
    print("PASS ledger")


def _log(stat, n=25):
    return [{"stat": stat, "minutes": 30, "points": 20, "rebounds": 5, "assists": 3, "opponent": "OPP"} for _ in range(n)]


def test_props_scan():
    props = [
        {"league": "NBA", "player": "Star", "market": "points", "line": 20.5, "odds": -110,
         "game_log": _log(25), "source": "https://official.example/stats", "retrieved_at": "2026-12-17T00:00:00Z",
         "rotation_availability": "active"},
        {"league": "NBA", "player": "NoSource", "market": "points", "line": 20.5, "odds": -110,
         "game_log": _log(25)},  # no source -> unverified, never a bet
    ]
    r = scan_slate(props)
    assert len(r["projection"]) == 1 and len(r["unverified"]) == 1
    assert r["bets"] == [] or r["bets"][0]["player"] == "Star"
    assert r["projection"][0]["hit_rate_10"] == 1.0
    assert implied_prob(-110) > 0.5
    pp = parlay_price([0.8, 0.7], 0.3)
    assert "naive_product" in pp and "rho_adjusted" in pp
    print("PASS props scan")


def test_gates_fail_closed():
    g = evaluate_gates("props_9of10", trades=[])
    assert g["all_pass"] is False  # no settled bets -> cannot trade
    print("PASS gates fail closed")


def test_pipeline_gates():
    e = {"kind": "schedule", "name": "nba.json", "source_url": "https://official.example/sched",
         "retrieved_at": "2020-01-01T00:00:00Z"}
    assert data_pipeline.check_gates([e])["pass"] is False  # stale in real time -> fail closed
    e2 = dict(e, source_url="")
    assert data_pipeline.check_gates([e2])["pass"] is False
    print("PASS pipeline gates")


def test_parlay_refuses_unidentified_joint_price():
    result = parlay_price([0.8, 0.7], 0.3)
    assert result["naive_product"] == 0.56
    assert result["rho_adjusted"] is None
    measured = parlay_price([0.8, 0.7], 0.3, empirical_joint_probability=0.61)
    assert measured["rho_adjusted"] == 0.61
    print("PASS parlay price requires observed joint outcomes")


def test_pipeline_timestamp_validation():
    for ts in (None, "not-a-time", "2099-01-01T00:00:00Z", "2020-01-01T00:00:00Z"):
        item = {"kind": "schedule", "name": "x", "source_url": "https://official.example/x"}
        if ts is not None:
            item["retrieved_at"] = ts
        assert not data_pipeline.check_gates([item])["pass"]
    fresh = {"kind": "schedule", "name": "x", "source_url": "https://official.example/x",
             "retrieved_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()}
    assert data_pipeline.check_gates([fresh])["pass"]
    print("PASS timezone-aware freshness validation")


if __name__ == "__main__":
    test_signing_roundtrip(); test_place_order_demo_only(); test_ledger_tamper_evident()
    test_props_scan(); test_gates_fail_closed(); test_pipeline_gates()
    test_parlay_refuses_unidentified_joint_price(); test_pipeline_timestamp_validation()
    print("ALL TESTS PASSED")
