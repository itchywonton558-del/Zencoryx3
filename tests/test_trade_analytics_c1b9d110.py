"""Trade analytics: honest categorization rules, evidence-class separation."""
from __future__ import annotations

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_run_produces_stats_with_safety_stamps():
    r = subprocess.run([sys.executable, "scripts/trade_analytics.py"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr + r.stdout
    stats = json.load(open(os.path.join(ROOT, "data", "demo_exec", "trade_analytics.json")))
    assert stats["stamps"]["profitability_claimed"] is False
    assert stats["stamps"]["account_verified"] is False
    assert stats["source_rows"] > 0
    site = json.load(open(os.path.join(ROOT, "docs", "data", "trade_analytics.json")))
    assert site["source_rows"] == stats["source_rows"]


def test_outcomes_only_over_verified_settlement_rows():
    stats = json.load(open(os.path.join(ROOT, "data", "demo_exec", "trade_analytics.json")))
    verified = stats["verified_outcome_rows"]
    # every verified row must actually carry a settlement-source-backed outcome
    for row in verified:
        assert row["won"] in (0, 1)
    for dim, groups in stats["by_type"].items():
        for name, g in groups.items():
            assert g["verified_outcomes"] == g["verified_wins"] + g["verified_losses"]
            if g["verified_outcomes"] == 0:
                assert g["verified_win_rate"] is None  # never invented
            assert "not authenticated" in g["local_pnl_note"]


def test_evidence_classes_cover_every_row():
    stats = json.load(open(os.path.join(ROOT, "data", "demo_exec", "trade_analytics.json")))
    total = sum(stats["evidence_classes"].values())
    assert total == stats["source_rows"]
    for dim in ("direction", "price_band", "gap_band", "family", "writer"):
        dim_total = sum(g["rows"] for g in stats["by_type"][dim].values())
        assert dim_total == stats["source_rows"], dim


def test_flags_surface_the_gap_instead_of_hiding_it():
    stats = json.load(open(os.path.join(ROOT, "data", "demo_exec", "trade_analytics.json")))
    ids = {f["id"] for f in stats["flags"]}
    assert "F-TA-2" in ids  # missing time-price features are flagged as unknown
    unknown = stats["by_type"]["direction"].get("unknown")
    if unknown:
        fta2 = next(f for f in stats["flags"] if f["id"] == "F-TA-2")
        assert fta2["rows"] == unknown["rows"]
