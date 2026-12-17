"""Mock-tested verification: Kalshi signing, ledger, props engine, gates.
Run: python -m pytest python/tests/ -q  (or plain python python/tests/test_all.py)
"""
import base64, json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes

def generate_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)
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

    def request(self, method, url, headers=None, params=None, json=None, timeout=None, allow_redirects=True):
        assert allow_redirects is False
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
    pk = generate_key()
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
    pk.public_key().verify(sig, msg, padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32), hashes.SHA256())  # raises if invalid
    print("PASS signing")


def test_place_order_demo_only():
    c, _, _ = make_client()
    for base in [c.base, "https://demo.evil.invalid/trade-api/v2", "https://api.elections.kalshi.com/trade-api/v2"]:
        c.base = base
        try:
            c.place_order("TEST-1", "bid", 5, 50)
            raise AssertionError("unvalidated execution must be disabled")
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
    assert r["projection"] == [] and len(r["unverified"]) == 2
    assert r["bets"] == []  # market snapshot and upstream verification are absent
    assert implied_prob(-110) > 0.5
    pp = parlay_price([0.8, 0.7], 0.3)
    assert pp["naive_product"] == 0.56 and pp["rho_adjusted"] is not None
    assert parlay_price([0.8, 0.7, 0.6], 0.3)["rho_adjusted"] is None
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


def test_nba_verify_two_source():
    import nba_official as nb
    g = {"game_id": "001", "date_et": "2026-12-16", "season": "2026-27", "label": "Regular Season",
         "away_team": "MIA", "home_team": "TOR", "away_score": 129, "home_score": 105}
    box = {"game": {"gameStatus": 3,
                    "homeTeam": {"teamTricode": "TOR", "score": 105, "periods": [
                        {"period": 1, "periodType": "REGULAR", "score": 23}, {"period": 2, "periodType": "REGULAR", "score": 32},
                        {"period": 3, "periodType": "REGULAR", "score": 25}, {"period": 4, "periodType": "REGULAR", "score": 25}]},
                    "awayTeam": {"teamTricode": "MIA", "score": 129, "periods": [
                        {"period": 1, "periodType": "REGULAR", "score": 30}, {"period": 2, "periodType": "REGULAR", "score": 33},
                        {"period": 3, "periodType": "REGULAR", "score": 34}, {"period": 4, "periodType": "REGULAR", "score": 32}]}}}
    ok, extra, reason = nb.verify_box(g, box)
    assert ok and extra["home_periods"] == "23-32-25-25" and extra["away_periods"] == "30-33-34-32", reason
    bad = dict(g, home_score=106)  # schedule disagrees with boxscore -> must not verify
    assert nb.verify_box(bad, box)[0] is False
    box2 = {"game": {"gameStatus": 3, "homeTeam": dict(box["game"]["homeTeam"], score=105, periods=[{"score": 100}]),
                     "awayTeam": box["game"]["awayTeam"]}}
    assert nb.verify_box(g, box2)[0] is False  # periods don't sum
    print("PASS nba two-source verification")


def test_paper_math():
    import kalshi_paper as kp
    assert abs(kp.taker_fee_cents(50) - 1.75) < 1e-9       # 0.07*0.25 = 0.0175 $ = 1.75c
    assert abs(kp.taker_fee_cents(10) - 0.63) < 1e-9       # 0.07*0.1*0.9 = 0.0063 $
    assert kp.dollars_to_cents("0.0000") is None and kp.dollars_to_cents("0.5600") == 56.0
    prev = {"ts": "2026-12-17T00:00:00Z", "last": 40.0}
    cur = {"ts": "2026-12-17T00:30:00Z", "last": 52.0, "no_ask": 49.0, "no_ask_size": 10, "yes_ask": 53.0, "yes_ask_size": 5}
    j = kp.detect_jump(prev, cur)
    assert j and j["delta_c"] == 12.0
    assert kp.detect_jump(prev, dict(cur, ts="2026-12-17T02:00:00Z")) is None  # gap too long
    e = kp.fade_entry(cur, j["delta_c"])
    assert e["side"] == "no" and e["price_cents"] == 49.0  # jump up -> fade by buying NO
    assert kp.settle_pnl_cents("no", 49.0, 1.75, "no") == 100 - 49 - 1.75
    assert kp.settle_pnl_cents("no", 49.0, 1.75, "yes") == -49 - 1.75
    print("PASS paper math")


def test_kalshi_paging_backoff():
    import kalshi_paper as kp
    class R:
        def __init__(self, code, body=None):
            self.status_code, self._b = code, body or {}
        def json(self): return self._b
        def raise_for_status(self):
            if self.status_code >= 400: raise RuntimeError(self.status_code)
    class S:
        def __init__(self, seq): self.seq, self.calls = list(seq), 0
        def get(self, url, params=None, timeout=None):
            self.calls += 1
            return self.seq.pop(0)
    sleeps = []
    # 429 once, then page 1 with cursor, then page 2 final
    s = S([R(429), R(200, {"markets": [{"ticker": "A"}], "cursor": "c1"}), R(200, {"markets": [{"ticker": "B"}], "cursor": ""})])
    out = kp.fetch_open_markets(s, sleep=sleeps.append)
    assert [m["ticker"] for m in out] == ["A", "B"], out
    assert sleeps[0] == 2 and 1.0 in sleeps  # backoff then page pause
    # persistent 429 -> raises (fail closed)
    try:
        kp.fetch_open_markets(S([R(429)] * 10), sleep=lambda x: None)
        raise AssertionError("should have raised")
    except RuntimeError:
        pass
    print("PASS kalshi paging backoff")

if __name__ == "__main__":
    test_signing_roundtrip(); test_place_order_demo_only(); test_ledger_tamper_evident()
    test_props_scan(); test_gates_fail_closed(); test_pipeline_gates()
    test_nba_verify_two_source(); test_paper_math(); test_kalshi_paging_backoff()
    print("ALL TESTS PASSED")
