"""A pre-registration that can be silently edited is not a pre-registration."""

import json
import os

import pytest

from pipeline.core.prereg import PreregError, freeze, summary, validate, verify

DEF = {
    "signal": {"summary": "over when 9/10", "features": ["last10"], "model": "m"},
    "thresholds": {"min_edge": 0.03, "min_bets": 150, "luck_band_z": 2.0, "min_oos_share": 0.3},
    "universe": {"leagues": ["NBA"]},
    "settlement": {"rule": "official box score", "source": "nba.com", "final_marker": "FINAL"},
    "pricing": {"parlay": "copula"},
}


def test_validate_accepts_complete_definition():
    assert validate(DEF) == []


def test_validate_lists_every_missing_section():
    problems = validate({"signal": {"summary": "x"}})
    assert any("thresholds" in p for p in problems)
    assert any("settlement" in p for p in problems)
    assert any("pricing" in p for p in problems)
    assert any("universe" in p for p in problems)


def test_freeze_writes_and_verifies(tmp_path):
    path = str(tmp_path / "S1.json")
    lock = str(tmp_path / "LOCK.json")
    rec = freeze(DEF, strategy_id="S1", path=path, lockfile=lock,
                 frozen_at="2026-12-17T00:00:00Z")
    assert os.path.exists(path)
    assert len(rec["sha256"]) == 64
    assert verify(path, "S1")["ok"] is True
    assert summary(path)["strategy_id"] == "S1"


def test_editing_a_frozen_file_is_detected(tmp_path):
    path = str(tmp_path / "S2.json")
    lock = str(tmp_path / "LOCK.json")
    freeze(DEF, strategy_id="S2", path=path, lockfile=lock)
    data = json.load(open(path))
    data["definition"]["thresholds"]["min_edge"] = 0.0        # quietly loosen the bar
    json.dump(data, open(path, "w"))
    out = verify(path)
    assert out["ok"] is False
    assert "changed after freezing" in out["reason"]


def test_reregistration_with_a_different_definition_is_refused(tmp_path):
    path = str(tmp_path / "S3.json")
    lock = str(tmp_path / "LOCK.json")
    freeze(DEF, strategy_id="S3", path=path, lockfile=lock)
    changed = json.loads(json.dumps(DEF))
    changed["thresholds"]["min_edge"] = 0.001
    with pytest.raises(PreregError):
        freeze(changed, strategy_id="S3", path=path, lockfile=lock)


def test_incomplete_definition_cannot_be_frozen(tmp_path):
    with pytest.raises(PreregError):
        freeze({"signal": {}}, strategy_id="X", path=str(tmp_path / "X.json"),
               lockfile=str(tmp_path / "L.json"))


def test_lockfile_records_history(tmp_path):
    path = str(tmp_path / "S4.json")
    lock = str(tmp_path / "LOCK.json")
    freeze(DEF, strategy_id="S4", path=path, lockfile=lock)
    freeze(DEF, strategy_id="S5", path=str(tmp_path / "S5.json"), lockfile=lock)
    entries = json.load(open(lock))["frozen"]
    assert [e["strategy_id"] for e in entries] == ["S4", "S5"]


def test_missing_file_verifies_false(tmp_path):
    assert verify(str(tmp_path / "nope.json"))["ok"] is False


def test_repo_preregistrations_verify():
    """The frozen files committed in this repo must currently verify."""
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "prereg"))
    if not os.path.isdir(root):
        pytest.skip("no prereg directory")
    files = [f for f in os.listdir(root) if f.endswith(".json") and f != "LOCKFILE.json"]
    if not files:
        pytest.skip("no frozen pre-registrations yet")
    for fn in files:
        out = verify(os.path.join(root, fn))
        assert out["ok"], f"{fn}: {out['reason']}"
