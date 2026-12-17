"""If the ledger cannot detect an edit, no published result is worth anything."""

import os

import pytest

from pipeline.core.canonical import merkle_root
from pipeline.core.ledger import ZERO_HASH, Ledger, tamper_demo


def make() -> Ledger:
    led = Ledger()
    led.seal_pick("p1", {"market": "M1", "side": "YES", "price": 0.44})
    led.seal_pick("p2", {"market": "M2", "side": "NO", "price": 0.61})
    return led


def test_empty_ledger_head_is_zero_hash():
    assert Ledger().head == ZERO_HASH
    assert Ledger().verify()["ok"] is True


def test_chain_links_each_entry_to_the_previous():
    led = make()
    assert led.entries[0].prev_hash == ZERO_HASH
    assert led.entries[1].prev_hash == led.entries[0].hash
    v = led.verify()
    assert v["ok"] and v["entries"] == 2


def test_payload_tamper_is_detected():
    led = make()
    led.entries[0].payload["price"] = 0.99
    v = led.verify()
    assert not v["ok"]
    assert any("payload hash mismatch" in p for p in v["problems"])


def test_entry_hash_tamper_is_detected():
    led = make()
    led.entries[1].hash = "f" * 64
    v = led.verify()
    assert not v["ok"]


def test_deleting_an_entry_breaks_the_chain():
    led = make()
    del led.entries[0]
    v = led.verify()
    assert not v["ok"]
    assert any("seq" in p for p in v["problems"])


def test_settlement_references_the_seal():
    led = make()
    led.settle("p1", "YES", {"box_score_sha256": "abc"})
    settle = led.find(kind="settlement", subject="p1")
    assert settle is not None
    assert settle.payload["seal_entry_hash"] == led.entries[0].hash
    assert led.verify()["ok"]


def test_unsettled_picks_are_reported():
    led = make()
    led.settle("p1", "NO", {})
    v = led.verify()
    assert v["unsettled"] == ["p2"]


def test_merkle_root_commits_to_the_batch():
    a = merkle_root(["aa", "bb", "cc"])
    assert a == merkle_root(["aa", "bb", "cc"])
    assert a != merkle_root(["aa", "bb", "cd"])
    assert merkle_root([]) is None


def test_save_and_load_round_trip(tmp_path):
    led = make()
    led.settle("p2", "NO", {"src": "test"})
    path = str(tmp_path / "ledger.jsonl")
    led.save(path)
    assert os.path.exists(path)
    again = Ledger.load(path)
    assert again.verify()["ok"]
    assert again.head == led.head


def test_tamper_demo_proves_detection():
    out = tamper_demo()
    assert out["before_ok"] is True
    assert out["after_ok"] is False
    assert out["detected"] is True
