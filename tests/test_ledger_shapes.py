"""The legacy src ledger must read both on-disk shapes without corrupting either.

main's committed ``data/ledger.json`` is a wrapper object
``{"schema_version": 1, "feed_status": ..., "entries": [...]}`` written by the newer
``pipeline`` package, while ``src/ledger.py`` historically wrote a bare list. The two
writers share the file, so the reader has to accept both and preserve the wrapper.
"""

from __future__ import annotations

import json

import pytest

from src.ledger import Ledger


PICK = {"player": "A", "league": "NBA", "team": "T", "model_prob": 0.6, "edge": 0.1}


def test_reads_wrapper_and_preserves_it(tmp_path):
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps({"schema_version": 1, "feed_status": "not_connected",
                                "entries": []}))
    led = Ledger(str(path))
    assert led.entries == []
    led.seal(PICK)
    on_disk = json.loads(path.read_text())
    assert on_disk["schema_version"] == 1
    assert on_disk["feed_status"] == "not_connected"
    assert len(on_disk["entries"]) == 1
    assert on_disk["entries"][0]["pick"] == PICK


def test_reads_bare_list(tmp_path):
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps([]))
    led = Ledger(str(path))
    led.seal(PICK)
    assert isinstance(json.loads(path.read_text()), list)


def test_missing_file_starts_empty(tmp_path):
    led = Ledger(str(tmp_path / "nope.json"))
    assert led.entries == []
    led.seal(PICK)
    assert len(json.loads((tmp_path / "nope.json").read_text())) == 1


def test_seal_is_idempotent(tmp_path):
    led = Ledger(str(tmp_path / "ledger.json"))
    a = led.seal(PICK)
    b = led.seal(dict(PICK))
    assert a["hash"] == b["hash"]
    assert len(led.entries) == 1


def test_distinct_slate_date_seals_separately(tmp_path):
    led = Ledger(str(tmp_path / "ledger.json"))
    led.seal({**PICK, "slate_date": "2026-12-16"})
    led.seal({**PICK, "slate_date": "2026-12-17"})
    assert len(led.entries) == 2


def test_verify_ok_on_sealed_chain(tmp_path):
    led = Ledger(str(tmp_path / "ledger.json"))
    led.seal(PICK)
    led.seal({**PICK, "slate_date": "2026-12-17"})
    assert led.verify()["ok"] is True


def test_wrapper_with_non_dict_entry_fails_verify_cleanly(tmp_path):
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps({"schema_version": 1, "entries": ["not-an-entry"]}))
    led = Ledger(str(path))
    out = led.verify()
    assert out["ok"] is False
    assert out["broken_at"] == 0
