"""Tests for freshness/provenance gates and injury-report diffing."""
import json
import os
import time

from src.data.freshness import (TIER_OFFICIAL, TIER_WIRE, all_passed, gate,
                                gate_all, write_dataset)
from src.data.injury_diff import diff_reports


def test_write_then_gate_passes(tmp_path):
    p = str(tmp_path / "sched.json")
    write_dataset(p, {"games": [{"id": 1}, {"id": 2}]},
                  source_url="https://www.nba.com/schedule",
                  source_tier=TIER_OFFICIAL)
    r = gate(p, "schedule")
    assert r.passed, r.to_dict()
    assert r.age_hours is not None and r.age_hours < 0.01


def test_tampered_payload_fails_sha256(tmp_path):
    p = str(tmp_path / "sched.json")
    write_dataset(p, {"games": []}, source_url="https://x",
                  source_tier=TIER_OFFICIAL)
    with open(p, "a") as f:
        f.write(" ")
    r = gate(p, "schedule")
    assert not r.passed and any("sha256" in x for x in r.reasons)


def test_missing_provenance_fails(tmp_path):
    p = str(tmp_path / "sched.json")
    with open(p, "w") as f:
        json.dump({"games": []}, f)
    r = gate(p, "schedule")
    assert not r.passed and any("provenance" in x or "meta" in x for x in r.reasons)


def test_wire_tier_rejected(tmp_path):
    p = str(tmp_path / "sched.json")
    write_dataset(p, {"games": []}, source_url="https://wire.example",
                  source_tier=TIER_WIRE)
    r = gate(p, "schedule")
    assert not r.passed and any("tier" in x for x in r.reasons)


def test_stale_dataset_fails(tmp_path):
    p = str(tmp_path / "inj.json")
    write_dataset(p, {"items": []}, source_url="https://official.nba.com",
                  source_tier=TIER_OFFICIAL)
    # backdate fetched_at beyond the 4h injury TTL
    meta_p = p + ".meta.json"
    with open(meta_p) as f:
        meta = json.load(f)
    meta["fetched_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                       time.gmtime(time.time() - 6 * 3600))
    with open(meta_p, "w") as f:
        json.dump(meta, f)
    r = gate(p, "injury_report")
    assert not r.passed and any("stale" in x for x in r.reasons)


def test_gate_all_and_report(tmp_path):
    ok_p = str(tmp_path / "ok.json")
    write_dataset(ok_p, {"games": [1]}, source_url="https://official",
                  source_tier=TIER_OFFICIAL)
    bad_p = str(tmp_path / "bad.json")
    results = gate_all({ok_p: "schedule", bad_p: "schedule"})
    assert all_passed([results[0]]) and not all_passed(results)


def test_injury_diff_detects_status_change(tmp_path):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps({"injuries": [
        {"player": "LeBron James", "status": "QUESTIONABLE"},
        {"player": "Stephen Curry", "status": "OUT"}]}))
    b.write_text(json.dumps({"injuries": [
        {"player": "LeBron James", "status": "OUT"},
        {"player": "Stephen Curry", "status": "OUT"}]}))
    changes = diff_reports(str(a), str(b))
    assert len(changes) == 1
    assert changes[0]["player"] == "LeBron James"
    assert changes[0]["prev_status"] == "QUESTIONABLE"
    assert changes[0]["new_status"] == "OUT"


def test_injury_diff_detects_removal(tmp_path):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps({"injuries": [
        {"player": "Player X", "status": "OUT"}]}))
    b.write_text(json.dumps({"injuries": []}))
    changes = diff_reports(str(a), str(b))
    assert changes and changes[0]["new_status"] == "REMOVED_FROM_REPORT"
