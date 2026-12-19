"""Perps x time study: arithmetic, transparency, and no-inference stamps."""
from __future__ import annotations

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run():
    r = subprocess.run([sys.executable, "scripts/perps_time_price.py"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr + r.stdout
    return json.load(open(os.path.join(ROOT, "data", "marketlab", "perps_time_price.json")))


def test_outputs_exist_with_safety_stamps():
    d = _run()
    assert d["schema"] == "perps_time_price/1"
    assert d["stamps"]["profitability_claimed"] is False
    assert d["stamps"]["settlement_claimed"] is False
    assert d["stamps"]["account_verified"] is False
    assert "OBSERVED" in d["data_class"]
    site = json.load(open(os.path.join(ROOT, "docs", "data", "perps_time_price.json")))
    assert site["families"].keys() == d["families"].keys()


def test_family_rows_transparent():
    d = _run()
    for fam, v in d["families"].items():
        assert v["rows_usable"] <= v["rows_total"], fam  # usable never exceeds recorded
        assert "transparency_note" in v
    # the corpus records NO resolutions — the flag must say so, not hide it
    assert any(f["id"] == "F-PP-1" for f in d["flags"])


def test_bucket_arithmetic_consistent():
    d = _run()
    for name, s in d["q2_absdiff_rate_by_time_to_close"].items():
        j = d["q2_jumps_by_time_to_close"][name]
        assert j["n_pairs"] == s["n_pairs"], name
        assert j["up"] + j["down"] <= j["n_pairs"], name  # jumps ⊆ pairs
        if s["mean_abs_diff_per_hour"] is not None:
            assert s["mean_abs_diff_per_hour"] >= 0, name
    # spread/depth bucket rows carry their own n
    for name, s in d["q1_spread_by_time_to_close"].items():
        assert s["n_obs"] >= 0


def test_marks_are_not_settlements():
    d = _run()
    for p in d["q5_position_paths_marked_at_last_quote"]:
        if "mark_note" in p:
            assert "NOT a settlement" in p["mark_note"]
        else:
            assert p.get("mark_status")  # explicit unverified status
    assert all(j["cause_status"] for j in d["annotated_jumps_perp_families"])  # causes never blank-silent
    assert all(j["cause"] is None or j["cause_status"] for j in d["annotated_jumps_perp_families"])
