"""Offline tests for scripts/timeprice_eval.py (DB-03, arena/db44294e).

The contract that makes the holdout evaluation trustworthy:
  1. the pre-registration bytes match their SHA-256 sidecar (frozen rule);
  2. every evaluated event sits on the HOLDOUT split — no explore leakage;
  3. P&L re-derives from the official fee model, and ungraded events never
     carry P&L;
  4. the verdict is logically consistent with gates G1..G5;
  5. thresholds are byte-identical to what was frozen (no post-hoc changes).
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SCRIPT = ROOT / "scripts" / "timeprice_eval.py"


def _load():
    spec = importlib.util.spec_from_file_location("timeprice_eval", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


E = _load()


def test_prereg_sidecar_matches_bytes():
    prereg, sha = E.load_prereg()
    sidecar = (ROOT / "data" / "strategies" /
               "timeprice_jumpfade_far_v1.sha256").read_text().split()[0]
    assert sha == sidecar
    assert prereg["status"] == "frozen_before_holdout"
    assert prereg["multiple_testing"]["k"] == 1


def test_frozen_thresholds_unchanged():
    prereg, _ = E.load_prereg()
    th = prereg["thresholds"]
    assert th["jump_cents"] == 10.0
    assert th["far_t2c_min"] == 1440.0
    assert th["max_gap_min"] == 90.0
    assert th["entry_min_c"] == 5.0
    assert th["entry_max_c"] == 95.0
    assert th["contracts_per_event"] == 1
    assert "G1_power_floor" in prereg["gates"]
    assert "G5_roi_floor" in prereg["gates"]


def test_build_is_valid_and_holdout_only():
    doc = E.build()
    problems = E.validate(doc)
    assert problems == [], problems
    assert doc["schema"] == "timeprice_eval/1"
    assert doc["verdict"] in ("APPROVED", "REJECTED", "INCONCLUSIVE")
    assert doc["prereg"]["sidecar_verified"] is True
    tickers = [e["ticker"] for e in doc["events"]]
    assert len(tickers) == len(set(tickers)), "more than one event per ticker"
    for t in tickers:
        assert E.T.split_of(t) == "holdout", f"explore ticker evaluated: {t}"


def test_pnl_only_on_graded_events_and_re_derives():
    from marketlab.fees import settlement_pnl_cents, taker_fee_cents
    doc = E.build()
    graded = [e for e in doc["events"] if e.get("graded")]
    skipped = [e for e in doc["events"] if e.get("skipped")]
    awaiting = [e for e in doc["events"]
                if not e.get("graded") and not e.get("skipped")]
    assert graded, "expected at least one graded event in the recorded pool"
    # Disjoint three-way partition: graded | awaiting official result | skipped.
    assert len(graded) + len(awaiting) + len(skipped) == len(doc["events"])
    assert all("pnl_cents" not in e for e in awaiting + skipped)
    for e in graded:
        fee = taker_fee_cents(e["entry_cents"], 1)
        expect = settlement_pnl_cents(e["faded_side"], e["entry_cents"],
                                      fee, e["result"])
        assert abs(expect - e["pnl_cents"]) < 1e-6
        assert e["settlement_source"], "graded event lacks settlement source"
    for e in doc["events"]:
        if not e.get("graded"):
            assert "pnl_cents" not in e, "ungraded event carries P&L"


def test_verdict_consistent_with_gates():
    doc = E.build()
    gates = doc["gates"]
    passed = {k: v["passed"] for k, v in gates.items()}
    if doc["verdict"] == "APPROVED":
        assert all(passed.values()), "APPROVED with a failing gate"
    elif doc["verdict"] == "INCONCLUSIVE":
        assert passed["G1_power_floor"] is False
    else:  # REJECTED
        assert passed["G1_power_floor"] is True
        assert any(v is False for k, v in passed.items()
                   if k != "G1_power_floor")


def test_committed_eval_document_matches_contract():
    out = ROOT / "docs" / "data" / "timeprice_eval.json"
    assert out.exists(), "committed docs/data/timeprice_eval.json missing"
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert E.validate(doc) == []
    # The committed artifact's prereg hash must equal the sidecar on disk.
    sidecar = (ROOT / "data" / "strategies" /
               "timeprice_jumpfade_far_v1.sha256").read_text().split()[0]
    assert doc["prereg"]["sha256"] == sidecar
